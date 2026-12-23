"""Disabled XForge approval receiver. Provision locally for one pilot order."""
from contextvars import ContextVar
from dataclasses import asdict, dataclass
import fcntl
from hashlib import sha256
import os
import re
import socket
import ssl
import struct
from threading import Lock
import time

from dispatch_channel import _private, _bounded
from dispatch_fence import private
import dispatch_launch as launch
import dispatch_transport as transport
from dispatch_transport import require
from fence_socket import account
from install_service import record

_WINDOWS = "100.110.10.90"
_TAGS = ("tag:remote-desktop", "tag:workstation")
_INTERFACE = b"tailscale0\0"
_PORT = 9445
_ONCE = Lock()
_ACTIVE = ContextVar("dispatch_socket", default=None)


@dataclass(frozen=True)
class Installation:
    runtime: launch.Runtime
    device_sha256: str
    context: ssl.SSLContext
    fingerprint: str
    service: object
    installed: dict
    source: str
    plan: str
    inputs: dict
    approval: object


INSTALLATION = None


def _current(job, end):
    require(time.monotonic() < end and job is INSTALLATION and job.runtime is launch.INSTALLATION
            and job.runtime.order.pin.receiver == os.getpid()
            and job.service.journal == launch.STATE)
    private(launch.STATE)
    operation = job.runtime.order.operation
    pin = job.runtime.order.pin
    engine = transport.engine
    terms = engine.WriterInputs(engine.PILOT, job.plan, operation, "github")
    require(operation in ("create", "remove") and engine.SOURCE.fullmatch(job.source)
            and re.fullmatch("[a-f0-9]{64}", job.plan)
            and pin.delegation == engine.digest(job.installed) == engine.writer_release.DELEGATION_SHA256
            and pin.scope == engine.digest(dict(source=job.source, delegation=pin.delegation, inputs=asdict(terms)))
            and not any((launch.STATE / (name + operation)).exists()
                        for name in ("signal-", "handoff-", "intent-", "release-"))
            and (operation != "remove" or (launch.STATE / "complete-create").is_file()))


def _local(sock, address):
    info = fcntl.ioctl(sock, 0x8915, struct.pack("256s", _INTERFACE))
    require(sock.family == socket.AF_INET and not sock.get_inheritable()
            and sock.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_STREAM
            and sock.getsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, 16) == _INTERFACE
            and sock.getsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT) == 0
            and socket.inet_ntoa(info[20:24]) == address and sock.getsockname() == (address, _PORT))


def _peer(sock, job, end):
    _local(sock, job.runtime.order.pin.address)
    peer = sock.getpeername()
    require(peer[0] == _WINDOWS and 0 < peer[1] <= 65535)
    cutoff = min(end, time.monotonic() + 1)
    device, tags = transport._node(peer, cutoff)
    require(re.fullmatch('[A-Za-z0-9_-]{1,128}', device) and tags == _TAGS
            and sha256(device.encode('ascii')).hexdigest() == job.device_sha256
            and time.monotonic() < cutoff and sock.getpeername() == peer)


@dataclass(frozen=True)
class Session:
    job: Installation
    fd: int
    end: float

    def claim(self, conn, scope):
        # Exactly one record followed by authenticated TLS close_notify.
        job = self.job
        order = job.runtime.order
        require(_ACTIVE.get() is self and conn.fileno() == self.fd and scope == order.pin.scope
                and conn.context is job.context and not conn.suppress_ragged_eofs)
        _current(job, self.end)
        conn.settimeout(self.end - time.monotonic())
        require(conn.recv(1) == b"")
        _peer(conn, job, self.end)
        require(_bounded(lambda: job.service.approved(scope, job.approval), self.end) is True)
        _current(job, self.end)
        record(launch.STATE, "signal-" + order.operation,
               dict(scope=scope, delegation=order.pin.delegation, device_sha256=job.device_sha256))
        # The receipt consumes only the signal. Never retry even if shutdown fails.
        conn.settimeout(self.end - time.monotonic())
        with conn.unwrap():
            pass
        require(time.monotonic() < self.end and job is INSTALLATION and job.runtime is launch.INSTALLATION)


def session(sock, context, fingerprint, service, installed, source, operation, plan, inputs, approval):
    active = _ACTIVE.get()
    require(type(active) is Session and sock.fileno() == active.fd)
    job = active.job
    _current(job, active.end)
    require(context is job.context and fingerprint == job.fingerprint and service is job.service
            and installed is job.installed and source == job.source and operation == job.runtime.order.operation
            and plan == job.plan and inputs is job.inputs and approval is job.approval)
    return active


def serve():
    """Dedicated short-lived process. No caller-selected job or configuration."""
    job = INSTALLATION
    end = time.monotonic() + 8
    require(type(job) is Installation and type(job.runtime) is launch.Runtime
            and _ONCE.acquire(blocking=False)
            and os.getuid() == os.geteuid() == account("writer-dispatch")
            and re.fullmatch("[a-f0-9]{64}", job.device_sha256)
            and re.fullmatch("[a-f0-9]{64}", job.fingerprint)
            and type(job.context) is ssl.SSLContext and job.context is not job.runtime.context
            and job.context.protocol == ssl.PROTOCOL_TLS_SERVER
            and job.context.minimum_version == ssl.TLSVersion.TLSv1_3
            and job.context.verify_mode == ssl.CERT_REQUIRED and job.context.num_tickets == 0)
    order = job.runtime.order
    address = order.pin.address
    require(_private(address) and address != _WINDOWS)
    _current(job, end)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, _INTERFACE)
        listener.bind((address, _PORT))
        _local(listener, address)
        listener.listen(1)
        listener.settimeout(min(4, end - time.monotonic()))
        sock, _ = listener.accept()
    with sock:
        _peer(sock, job, end)
        token = _ACTIVE.set(Session(job, sock.fileno(), end))
        try:
            return transport.serve_one(sock, job.context, job.fingerprint, job.service, job.installed,
                                       job.source, order.operation, job.plan, job.inputs, job.approval)
        finally:
            _ACTIVE.reset(token)
