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
from types import SimpleNamespace

from dispatch_control import Control
from dispatch_handoff import receive as receive_provider
from dispatch_socket import Provider
from fence_socket import Client
import pilot_engine as engine


PROTOCOL = "writer-pilot-2059/1"


@dataclass(frozen=True)
class ProofHost:
    address: str
    context: ssl.SSLContext
    register: Provider
    control: Control
    owner: Callable


# Local installation only. No listener, SSH capability or access to owner keys.
PROOF_HOST = None


def require(ok):
    if not ok:
        raise PermissionError("Pilot dispatch refused")


@contextmanager
def prepare_host(conn, context, control, owner):
    """Build a scoped host value. Never register or activate it here."""
    with conn:
        require(PROOF_HOST is None and type(control) is Control and control.ready() is True
                and type(context) is ssl.SSLContext and context.protocol == ssl.PROTOCOL_TLS_SERVER
                and callable(owner))
        with receive_provider(conn) as provider:
            yield ProofHost(provider.address, context, provider, control, owner)


def server_context(cert, key, client_ca):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.num_tickets = 0
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_verify_locations(cafile=client_ca)
    context.load_cert_chain(cert, key)
    context.set_alpn_protocols([PROTOCOL])
    return context


def confirm(conn, fingerprint, scope, end):
    require(conn.server_side and conn.version() == "TLSv1.3" and not conn.session_reused
            and conn.context.verify_mode == ssl.CERT_REQUIRED
            and conn.selected_alpn_protocol() == PROTOCOL)
    peer = conn.getpeercert(binary_form=True)
    require(peer and re.fullmatch("[a-f0-9]{64}", fingerprint)
            and compare_digest(sha256(peer).hexdigest(), fingerprint))
    # One fixed-length frame per connection. Never parse remote job arguments.
    expected = (scope + "\n").encode("ascii")
    deadline = min(end, time.monotonic() + 5)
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
    def __init__(self, local, pin, scope, host):
        self.local, self.pin, self.scope = local, pin, scope
        self._host, self._held = host, Event()
        self.api = SimpleNamespace(get=self._guard(local.api.get), post=self._guard(local.api.post))
        self._lock = Lock()
        self._used = False
        self._active = None

    def __getattr__(self, name):
        target = getattr(self.local, name)
        return self._guard(target) if callable(target) else target

    def _live(self):
        if self._held.is_set():
            return False
        try:
            if PROOF_HOST is self._host and self._host.register.current() is True:
                return not self._held.is_set()
        except Exception:
            pass
        self._held.set()
        return False

    def _guard(self, call):
        def checked(*args, **kwargs):
            require(self._live())
            value = call(*args, **kwargs)
            require(self._live())
            return value
        return checked

    def reviewed_release(self, scope):
        require(scope == self.scope)
        return self._guard(self.local.reviewed_release)(scope)

    def finish(self, key, completion):
        # The only successful shutdown is a joined, idle worker with both
        # verified peers. No subsequent callback may use this order.
        require(self.current_attempt(key))
        self._held.set()
        require(PROOF_HOST is self._host and self._host.register.seal() is True)
        with self._lock:
            require(self._active is not None)
            lease, expected = self._active
            self._active = None
            require(expected == engine.canonical(key) and lease.check() is True and PROOF_HOST is self._host)
        return self.local.finish(key, completion)

    @contextmanager
    def exclusive(self, pin, scope):
        require(pin == self.pin and scope == self.scope)
        with self._lock:
            require(not self._used and self._live())
            self._used = True
        with Client().exclusive(pin, scope) as lease:
            key = dict(scope=scope, generation=lease.generation, pause_id=lease.pause_id,
                       fence=lease.identity)
            view = _View(lease.identity, lease.generation, lease.pause_id,
                         lambda: self.current_attempt(key))
            with self._lock:
                require(self._live())
                self._active = (lease, engine.canonical(key))
            try:
                yield view
            finally:
                self._held.set()
                with self._lock:
                    self._active = None

    def current_attempt(self, key):
        """Serialize evidence and engine checks on the same supervisor connection."""
        with self._lock:
            if self._active is None or type(key) is not dict or not self._live():
                return False
            lease, expected = self._active
            if engine.canonical(key) != expected:
                return False
            try:
                current = dict(scope=self.scope, generation=lease.generation,
                               pause_id=lease.pause_id, fence=lease.identity)
                if engine.canonical(current) == expected and lease.check() is True and self._live():
                    return True
            except Exception:
                pass
            self._held.set()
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
            and type(config.register) is Provider and config.register.address == config.address
            and config.register.scope == bound.scope
            and type(config.control) is Control and config.control.ready() is True
            and all(callable(item) for item in (config.register, config.control, config.owner, reply))
            and operation in ("create", "remove") and bound.pin == engine.writer_release.DELEGATION_SHA256)
    closed = Event()

    def current():
        require(PROOF_HOST is config and config.register.current() and not closed.is_set()
                and bound.pin == engine.writer_release.DELEGATION_SHA256)
        row = engine.read(bound.journal, "dispatch-" + operation)
        require(row["order"]["delegation"] == bound.pin and engine.digest(row["order"]) == bound.scope
                and row["order"]["inputs"]["operation"] == operation
                and row["key"]["scope"] == bound.scope and bound.current_attempt(row["key"]) is True)
        return row

    def observe(session, endpoint, nonce, deadline):
        require(not closed.is_set() and PROOF_HOST is config and config.register.owns(session) is True)
        device, tags = _node(endpoint, deadline)
        require(not closed.is_set() and config.register.owns(session) is True)
        config.register.check_peer(endpoint, device, tags)
        observed, assignments = config.control(nonce, deadline)
        require(config.register.owns(session) is True and observed == nonce
                and type(assignments) is tuple and len(assignments) == 1)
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

    def handle(conn):
        with conn:
            source = current()["order"]["source"]
            session = config.register.session()
            endpoint = channel._addresses(conn, config.address, True)
            def observe_session(peer, nonce, deadline):
                return observe(session, peer, nonce, deadline)

            enrollment = channel._observation(observe_session, endpoint, time.monotonic() + channel._LIMIT)

            def checked(call):
                def answer(challenge):
                    current()
                    require(config.register.session() is session)
                    value = call(challenge)
                    current()
                    require(config.register.session() is session)
                    return value
                return answer

            def first(challenge):
                config.register.admit(enrollment)
                return reply(challenge)

            channel.serve_one(conn, config.address, config.context, enrollment, source, observe_session,
                              checked(first), checked(lambda challenge: config.owner(bound.scope, challenge)))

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
        from dispatch_windows import session
        signal = session(sock, context, fingerprint, service, installed, source, operation, plan, inputs, approval)
        sock.settimeout(min(5, signal.end - time.monotonic()))
        with context.wrap_socket(sock, server_side=True, suppress_ragged_eofs=False) as conn:
            confirm(conn, fingerprint, scope, signal.end)
            signal.claim(conn, scope)
            # Local approval and release checks still precede acquisition. A lost
            # reply cannot authorize replay. Only the local journal records outcome.
            require(callable(service.sign_dispatch))
            from dispatch_launch import scoped
            with scoped(service, operation, pin, scope, approval):
                bound = BoundService(service, pin, scope, PROOF_HOST)

                def reply(challenge):
                    from dispatch_evidence import original
                    return original(bound, operation, challenge, bound.sign_dispatch)

                # Never reserve or dispatch without an installed private proof host.
                with proof_scope(bound, operation, reply):
                    return engine.dispatch_reviewed(bound, installed, source, operation, plan, inputs, approval)
            raise PermissionError("dispatch did not complete")
