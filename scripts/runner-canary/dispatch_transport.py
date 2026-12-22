"""Disabled one-order transport. All configuration and job inputs are local."""
from dataclasses import asdict
from hashlib import sha256
from hmac import compare_digest
import re
import ssl
import time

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


class BoundService:
    def __init__(self, local, pin, scope):
        self.local, self.pin, self.scope = local, pin, scope

    def __getattr__(self, name):
        return getattr(self.local, name)

    def reviewed_release(self, scope):
        require(scope == self.scope)
        return self.local.reviewed_release(scope)

    def exclusive(self, pin, scope):
        require(pin == self.pin and scope == self.scope)
        return Client().exclusive(pin, scope)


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
            return engine.dispatch_reviewed(BoundService(service, pin, scope), installed, source,
                                            operation, plan, inputs, approval)
