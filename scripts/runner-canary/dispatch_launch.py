"""Disabled one-order peer launch. Independently provision both process identities."""
from contextlib import contextmanager
from dataclasses import dataclass
import os
from pathlib import Path
import select
import ssl
import stat
from threading import Lock

import dispatch_handoff as handoff
import fence_socket as ipc
from install_service import record
import writer_release


STATE = Path("/var/lib/writer-dispatch")
_ONCE = Lock()


@dataclass(frozen=True)
class Order:
    pin: handoff.Handoff
    operation: str


@dataclass(frozen=True)
class Runtime:
    order: Order
    context: ssl.SSLContext
    observer: object
    owner: object


# Provision the host with Order only. The sandbox receives Runtime instead.
INSTALLATION = None


def require(condition):
    if not condition:
        raise PermissionError("Private pilot launch refused")


@contextmanager
def _identity(order, sending):
    require(type(order) is Order and type(order.pin) is handoff.Handoff
            and order.operation in ("create", "remove") and handoff.INSTALLATION is None
            and _ONCE.acquire(blocking=False))
    pin = order.pin
    uid = ipc.account("writer-dispatch")
    info = STATE.lstat()
    require(os.getuid() == os.geteuid() == uid == info.st_uid
            and all(uid != ipc.account(name) for name in ("writer-supervisor", "writer-observer", "writer-restore"))
            and stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700
            and STATE.resolve(strict=True) == STATE and os.getpid() == (pin.sender if sending else pin.receiver)
            and writer_release.DELEGATION_SHA256 == pin.delegation)
    handoff.INSTALLATION = pin
    try:
        yield str(STATE / ("peer-" + order.operation + ".sock"))
    finally:
        handoff.INSTALLATION = None


def host_once():
    """Dedicated short-lived host process. Exit after delivery or on any error."""
    order = INSTALLATION
    with _identity(order, True) as path, ipc.channel() as local:
        local.bind(path)
        linked = True
        try:
            os.chmod(path, 0o600)
            local.listen(1)
            local.settimeout(10)
            conn, _ = local.accept()
            with conn:
                local.close()
                handoff._peer(conn, order.pin, True)
                os.unlink(path)
                linked = False
                # Persist before TCP creation. Never remove it on exceptions.
                # The private peer cannot supply the operation or the scope.
                record(STATE, "handoff-" + order.operation,
                       dict(scope=order.pin.scope, delegation=order.pin.delegation))
                handoff.deliver(conn)
        finally:
            if linked:
                os.unlink(path)


def host_main():
    """Terminal entry for a dedicated host process, never a parent service."""
    try:
        host_once()
    except BaseException:
        raise SystemExit(1) from None
    raise SystemExit(0)


@contextmanager
def _registered(host):
    import dispatch_transport as transport
    require(type(host) is transport.ProofHost and transport.PROOF_HOST is None)
    transport.PROOF_HOST = host
    try:
        yield
        require(transport.PROOF_HOST is host)
    finally:
        transport.PROOF_HOST = None


@contextmanager
def scoped(service, operation, pin, scope, approval):
    """Enter only after authenticated transport confirms the same original order."""
    import dispatch_transport as transport
    runtime = INSTALLATION
    require(type(runtime) is Runtime and transport.PROOF_HOST is None)
    order = runtime.order
    with runtime.observer, _identity(order, False) as path, ipc.channel() as conn:
        require(order.operation == operation and order.pin.scope == scope and order.pin.delegation == pin
                and service.journal == STATE and not (STATE / ("intent-" + operation)).exists()
                and not (STATE / ("release-" + operation)).exists()
                and not (STATE / ("handoff-" + operation)).exists()
                and (operation != "remove" or (STATE / "complete-create").is_file())
                and service.approved(scope, approval) is True)
        control = transport.Control(runtime.observer)
        conn.settimeout(2)
        conn.connect(path)
        handoff._peer(conn, order.pin, False)
        pidfd = os.pidfd_open(order.pin.sender)
        try:
            with transport.prepare_host(conn, runtime.context, control, runtime.owner) as host:
                # Ownership transfer is incomplete until the original host
                # process has terminated. Never signal a numeric PID or retry.
                require(select.select([pidfd], [], [], 2)[0] == [pidfd]
                        and host.register.scope == scope and control.ready() is True
                        and INSTALLATION is runtime)
                with _registered(host):
                    yield
        finally:
            os.close(pidfd)
