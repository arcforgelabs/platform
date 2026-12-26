"""Single-use staging workers. No CLI, deployment bindings or credential loaders."""
from concurrent.futures import ThreadPoolExecutor
import os
import select
import socket
import time
from types import SimpleNamespace

import stage_custody as custody
import stage_ipc as ipc
import stage_launch
from stage_denial import Observer, Probes
from stage_ledger import Cutoff, IssuerPort, require
import stage_provider as provider
from stage_sessions import Issuer
from stage_vault import OwnerPort
from stage_watch import Watch

# One fixed, role-local context factory per protected image. Never job data.
INSTALLATION = None


def _left(pins):
    left = min((pins.deadline_ns - time.monotonic_ns()) / 1e9, pins.window.end - time.time())
    require(left > 0)
    return left


def _owner(ports, local):
    p, s = ports.pins, ports.sockets
    verification = ipc.owner_cutoff(s["owner_cutoff"], p)

    def serve(pin, parent, expiry):
        require(pin == p.window.check(p.attempt) and parent == expiry.parent)
        require(ipc.serve_expiry(s["watch_expiry"], p, expiry) is True)
        # Wait for Cutoff.retire to verify independent denial after the reply.
        return verification.verified(p.attempt) is True

    require(provider.INSTALLATION is None)
    provider.INSTALLATION = SimpleNamespace(
        window=p.window, attempt=p.attempt, serve=serve,
        broker=ipc.owner_broker(s["owner_broker"], p),
        ledger=ipc.owner_ledger(s["owner_ledger"], p),
        observer=ipc.owner_observer(s["owner_observer"], p))
    return provider.provision()


def _broker(ports, local):
    p, s = ports.pins, ports.sockets
    broker = provider.Resident(p.window, p.attempt, local.mint, local.api,
                               ipc.broker_ledger(s["broker_ledger"], p),
                               ipc.broker_issuer(s["broker_issuer"], p))
    # The watcher calls current under its ledger lock while the owner thread
    # may be awaiting a ledger reply. It must also drain after caller death.
    require(local.readback.api is local.api and local.readback.window is p.window
            and local.readback.attempt is p.attempt and local.readback.pin == broker.pin)
    with ThreadPoolExecutor(3) as pool:
        pool.submit(ipc.serve_watch_readback, s["watch_readback"], p, local.readback)
        pool.submit(ipc.serve_watch_broker, s["watch_broker"], p, broker)
        pool.submit(ipc.serve_owner_broker, s["owner_broker"], p, broker)
    # EOF cannot certify withdrawal. Report only local broker shutdown.
    return (broker.drained and broker.value is None and broker.deleting
            and local.readback.removed and not local.readback.failed)


def _issuer(ports, local):
    p, s = ports.pins, ports.sockets
    source = OwnerPort(p.window, p.attempt, ipc.issuer_ledger(s["issuer_ledger"], p))
    remote = ipc.issuer_cutoff(s["issuer_cutoff"], p)
    with ThreadPoolExecutor(2) as pool:
        parent_result = pool.submit(ipc.serve_watch_parent, s["watch_parent"], p, source)
        server = pool.submit(ipc.serve_broker_issuer, s["broker_issuer"], p, source)
        # Read only the public ID after the local seal. Leave the separate
        # server available to drain, even on operator or issuer session loss.
        while True:
            with source._lock:
                require(not source._stopped and not server.done())
                if source._vault is not None:
                    parent = source._vault._parent
                    break
            time.sleep(min(0.02, _left(p)))
        issuer = Issuer(p.window, parent, IssuerPort(remote, source))
        probes = Probes(p.window, p.attempt, parent, issuer)
        try:
            require(local.serve_issuer(p.attempt, issuer.current, probes.credentials) is True and issuer.used)
        finally:
            # A lost planner reply never reverses issuance. Keep the separate
            # denial path available without converting loss into success.
            if probes.pair is not None:
                require(ipc.serve_watch_probes(s["watch_probes"], p, probes) is True)
        require(probes.used is True)
    return (parent_result.result() is True and source._stopped
            and source._vault._value is None and not source._vault._busy)


def _active(monitor, pins):
    ledger = monitor.ledger
    while not monitor.done.is_set():
        with ledger.lock:
            ledger._check()
            require(not ledger.stopped)
            if "watch-active" in ledger.records:
                require(monitor.parent is not None and monitor.parent == ledger.parent)
                return monitor.parent
        monitor.done.wait(min(0.02, _left(pins)))
    raise RuntimeError("Reservation unavailable")


def _shutdown(sock):
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass  # An already closed transport confers no certification.


class _Bound:
    """Reject a different nonce before Cutoff consumes its first intent."""
    def __init__(self, cutoff, expected):
        self.cutoff, self.expected = cutoff, expected

    def arm(self, attempt, end):
        require(attempt == self.expected)
        return self.cutoff.arm(attempt, end)

    def armed(self, attempt):
        return self.cutoff.armed(attempt)

    def retire(self, attempt):
        return self.cutoff.retire(attempt)


def _watch(ports, local):
    p, s = ports.pins, ports.sockets
    monitor = Watch(local.reservation_dir, p.window, p.attempt, p.owner.pid,
                    ipc.watch_readback(s["watch_readback"], p), local.evidence,
                    ipc.watch_broker(s["watch_broker"], p), ipc.watch_parent(s["watch_parent"], p))
    p.owner.alive()
    servers = (
        ("broker_ledger", ipc.serve_broker_ledger, monitor.ledger),
        ("issuer_ledger", ipc.serve_issuer_ledger, monitor.ledger),
        ("owner_observer", ipc.serve_owner_observer, monitor),
        ("owner_ledger", ipc.serve_owner_ledger, monitor.ledger),
    )
    with ThreadPoolExecutor(6) as pool:
        supervision = pool.submit(monitor.supervise)
        try:
            require(monitor.ready.wait(min(5, _left(p))) and not monitor.done.is_set())
            for name, serve, target in servers:
                pool.submit(serve, s[name], p, target)
            parent = _active(monitor, p)
            cutoff = Cutoff(local.cutoff_dir, p.window, parent,
                            ipc.watch_expiry(s["watch_expiry"], p), Observer(monitor, ipc.watch_probes(s["watch_probes"], p)))
            local.bind_file(monitor, cutoff)
            pool.submit(ipc.serve_issuer_cutoff, s["issuer_cutoff"], p, cutoff)
            with local.operator(p.attempt) as conn:
                custody.serve(conn, p.window, _Bound(cutoff, p.attempt))
            # Delay the owner reply until supervise has observed closed. Otherwise
            # a fast owner exit can wake its pidfd before the monitor reads closed.
            require(cutoff.verified(p.attempt) is True and supervision.result(timeout=_left(p)) is True)
            require(ipc.serve_owner_cutoff(s["owner_cutoff"], p, cutoff) is True)
            # The owner checks our pidfd after receiving the verified reply.
            require(select.select([p.owner.pidfd], [], [], _left(p))[0])
        finally:
            _shutdown(s["watch_probes"])
            _shutdown(s["watch_expiry"])
            _shutdown(s["owner_cutoff"])
            try:
                # done is set BEFORE _lost. Never close the broker or ledger
                # while independent cleanup may still be recording deletion.
                normal = supervision.result(timeout=_left(p))
            finally:
                # The watcher must stay alive to answer the supervisor. Release
                # both broker servers now so retirement can finish before that.
                _shutdown(s["watch_readback"])
                _shutdown(s["watch_broker"])
                _shutdown(s["watch_parent"])
                for name, _, _ in servers:
                    _shutdown(s[name])
                _shutdown(s["issuer_cutoff"])
    return normal is True and cutoff.verified(p.attempt) is True


def run(role):
    """Use only a fixed role literal in a pinned executable. Exit immediately."""
    services = {"owner": _owner, "broker": _broker, "issuer": _issuer, "watch": _watch}
    try:
        require(role in services and INSTALLATION is not None)
        ports = stage_launch.receive_window(role)
        try:
            p = ports.pins
            require(getattr(p, role).pid == os.getpid())
            kwargs = {"reporters": ports.reporters} if role in ("watch", "broker") else {}
            with INSTALLATION(role, p, **kwargs) as local:
                require(services[role](ports, local) is True)
                _left(p)
                return True
        finally:
            ports.close()
    except BaseException:
        pass
    return False  # No traceback or underlying provider failure crosses roles.
