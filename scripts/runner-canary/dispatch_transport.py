"""Disabled one-order transport. All configuration and job inputs are local."""
from contextlib import contextmanager, nullcontext
from dataclasses import asdict, dataclass
from hashlib import sha256
from hmac import compare_digest
import re
import ssl
from threading import Lock
import time
from typing import Callable

from fence_socket import Client
import pilot_engine as engine


PROTOCOL = "writer-pilot-2059/1"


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


def serve_one(sock, context, fingerprint, service, installed, source, operation, plan, inputs, approval,
              *, evidence_scope=None):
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

            def reply(challenge):
                from dispatch_evidence import original
                return original(bound, operation, challenge, service.sign_dispatch)

            # Installation may temporarily register the challenge-only callback.
            # It has no lease acquisition, retry or release capability.
            with (nullcontext() if evidence_scope is None else evidence_scope(reply)):
                return engine.dispatch_reviewed(bound, installed, source, operation, plan, inputs, approval)
            raise PermissionError("dispatch did not complete")
