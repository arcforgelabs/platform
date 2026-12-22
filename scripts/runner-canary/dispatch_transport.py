"""Disabled one-order transport. All configuration and job inputs are local."""
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from hashlib import sha256
from hmac import compare_digest
import json
import re
import ssl
import subprocess
from threading import Event, Lock
import time
from typing import Callable

from dispatch_control import Control
from fence_socket import Client
import pilot_engine as engine


PROTOCOL = "writer-pilot-2059/1"


@dataclass(frozen=True)
class ProofHost:
    address: str
    context: ssl.SSLContext
    register: Callable
    control: Control
    owner: Callable


# Local installation only. No listener, SSH capability or access to owner keys.
PROOF_HOST = None


def require(ok):
    if not ok:
        raise PermissionError("Pilot dispatch refused")


def server_context(cert, key, client_ca):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.num_tickets = 0
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_verify_locations(cafile=client_ca)
    context.load_cert_chain(cert, key)
    context.set_alpn_protocols([PROTOCOL])
    return context


def confirm(conn, fingerprint, scope):
    require(conn.server_side and conn.version() == "TLSv1.3" and not conn.session_reused
            and conn.context.verify_mode == ssl.CERT_REQUIRED
            and conn.selected_alpn_protocol() == PROTOCOL)
    peer = conn.getpeercert(binary_form=True)
    require(peer and re.fullmatch("[a-f0-9]{64}", fingerprint)
            and compare_digest(sha256(peer).hexdigest(), fingerprint))
    # One fixed-length frame per connection. Never parse remote job arguments.
    expected = (scope + "\n").encode("ascii")
    deadline = time.monotonic() + 5
    received = bytearray()
    while len(received) < len(expected):
        remaining = deadline - time.monotonic()
        require(remaining > 0)
        conn.settimeout(remaining)
        part = conn.recv(len(expected) - len(received))
        require(part)
        received.extend(part)
    require(compare_digest(received, expected))


@dataclass(frozen=True)
class _View:
    identity: str
    generation: int
    pause_id: str
    check: Callable[[], bool]


class BoundService:
    def __init__(self, local, pin, scope):
        self.local, self.pin, self.scope = local, pin, scope
        self._lock = Lock()
        self._used = False
        self._active = None

    def __getattr__(self, name):
        return getattr(self.local, name)

    def reviewed_release(self, scope):
        require(scope == self.scope)
        return self.local.reviewed_release(scope)

    @contextmanager
    def exclusive(self, pin, scope):
        require(pin == self.pin and scope == self.scope)
        with self._lock:
            require(not self._used)
            self._used = True
        with Client().exclusive(pin, scope) as lease:
            key = dict(scope=scope, generation=lease.generation, pause_id=lease.pause_id,
                       fence=lease.identity)
            view = _View(lease.identity, lease.generation, lease.pause_id,
                         lambda: self.current_attempt(key))
            with self._lock:
                self._active = (lease, engine.canonical(key))
            try:
                yield view
            finally:
                with self._lock:
                    self._active = None

    def current_attempt(self, key):
        """Serialize evidence and engine checks on the same supervisor connection."""
        with self._lock:
            if self._active is None or type(key) is not dict:
                return False
            lease, expected = self._active
            if engine.canonical(key) != expected:
                return False
            try:
                current = dict(scope=self.scope, generation=lease.generation,
                               pause_id=lease.pause_id, fence=lease.identity)
                if engine.canonical(current) == expected and lease.check() is True:
                    return True
            except Exception:
                pass
            self._active = None
            return False


def _node(endpoint, deadline):
    """Resolve the actual private TCP peer. Never use a self-reported hostname."""
    from github_evidence import _unique
    ip, port = endpoint
    remaining = deadline - time.monotonic()
    require(remaining > 0)
    result = subprocess.run(["/usr/bin/tailscale", "whois", "--json", f"{ip}:{port}"],
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            timeout=remaining, env={"PATH": "/usr/bin:/bin"}, check=True)
    require(0 < len(result.stdout) <= 131072)
    node = json.loads(result.stdout, object_pairs_hook=_unique)["Node"]
    require(type(node["Addresses"]) is list and ip + "/32" in node["Addresses"]
            and type(node["Tags"]) is list and type(node["StableID"]) is str)
    return node["StableID"], tuple(sorted(node["Tags"]))


@contextmanager
def proof_scope(bound, operation, reply):
    """Attach one read handler only for this dispatch's retained lease.

    register(handler) supplies a context for an already isolated private socket
    source. control(nonce, deadline) returns (nonce, tuple_of_live_phases).
    Each independently authenticated tuple is (phase, run, source, operation,
    scope, fence). It receives no expected values. owner(scope, challenge)
    obtains an independently signed owner review for this local scope only.
    """
    import dispatch_channel as channel
    config = PROOF_HOST
    require(type(config) is ProofHost and channel._private(config.address)
            and type(config.context) is ssl.SSLContext and config.context.protocol == ssl.PROTOCOL_TLS_SERVER
            and type(config.control) is Control and config.control.ready() is True
            and all(callable(item) for item in (config.register, config.control, config.owner, reply))
            and operation in ("create", "remove") and bound.pin == engine.writer_release.DELEGATION_SHA256)
    closed = Event()

    def current():
        require(PROOF_HOST is config and not closed.is_set()
                and bound.pin == engine.writer_release.DELEGATION_SHA256)
        row = engine.read(bound.journal, "dispatch-" + operation)
        require(row["order"]["delegation"] == bound.pin and engine.digest(row["order"]) == bound.scope
                and row["order"]["inputs"]["operation"] == operation
                and row["key"]["scope"] == bound.scope and bound.current_attempt(row["key"]) is True)
        return row

    def observe(endpoint, nonce, deadline):
        device, tags = _node(endpoint, deadline)
        observed, assignments = config.control(nonce, deadline)
        require(observed == nonce and type(assignments) is tuple and len(assignments) == 1)
        row = current()
        phase = "release" if tags == ("tag:writer-proof",) else "writer"
        require(assignments[0] == (phase, row["run"], row["order"]["source"], operation,
                                   bound.scope, row["key"]["fence"])
                and not closed.is_set() and time.monotonic() < deadline)
        subject = "ref:refs/heads/main" if phase == "release" else "environment:runner-canary-writer-production"
        enrollment = channel.Enrollment(device, tags, phase,
            "repo:arcforgelabs@283047083/platform@1409878220:" + subject,
            row["run"], operation, bound.scope, row["key"]["fence"])
        enrollment.validate()
        return nonce, endpoint, (enrollment,)

    def owner(nonce):
        current()
        return config.owner(bound.scope, nonce)

    def handle(conn):
        with conn:
            source = current()["order"]["source"]
            endpoint = channel._addresses(conn, config.address, True)
            enrollment = channel._observation(observe, endpoint, time.monotonic() + channel._LIMIT)
            channel.serve_one(conn, config.address, config.context, enrollment, source, observe, reply, owner)

    try:
        with config.register(handle):
            try:
                require(PROOF_HOST is config)
                yield
            finally:
                closed.set()
    finally:
        closed.set()


def serve_one(sock, context, fingerprint, service, installed, source, operation, plan, inputs, approval):
    """Accept one already connected socket. No listener, network release or retry."""
    with sock:
        require(operation in ("create", "remove") and engine.SOURCE.fullmatch(source))
        pin = engine.digest(installed)
        terms = engine.WriterInputs(engine.PILOT, plan, operation, "github")
        scope = engine.digest(dict(source=source, delegation=pin, inputs=asdict(terms)))
        sock.settimeout(5)
        with context.wrap_socket(sock, server_side=True) as conn:
            confirm(conn, fingerprint, scope)
            # Local approval and release checks still precede acquisition. A lost
            # reply cannot authorize replay. Only the local journal records outcome.
            bound = BoundService(service, pin, scope)
            require(callable(service.sign_dispatch))

            def reply(challenge):
                from dispatch_evidence import original
                return original(bound, operation, challenge, service.sign_dispatch)

            # Never reserve or dispatch without an installed private proof host.
            with proof_scope(bound, operation, reply):
                return engine.dispatch_reviewed(bound, installed, source, operation, plan, inputs, approval)
            raise PermissionError("dispatch did not complete")
