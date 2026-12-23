"""One planner listener after the original service has armed its watchdog."""
from contextlib import contextmanager, closing
import os
from pathlib import Path
import time

from fence_socket import channel
import stage_linode_ipc as ipc
import stage_state_channel as state
from stage_staff_channel import GROUP
from stage_ledger import require


def _bound(pins, planner):
    pin = ipc.validate(pins)
    me = pins.planner if planner else pins.linode
    require(os.getpid() == me.pid and os.getresuid() == (me.uid,)*3
            and os.getresgid() == (me.gid,)*3 and (planner or not os.getgroups()))
    if planner:
        for peer, group in ((me, GROUP.replace("/peers", "/supervisor")),
                            (pins.linode, GROUP), (pins.watch, GROUP)):
            require(Path(f"/proc/{peer.pid}/cgroup").read_text() == group)
    left = min(5., (pins.deadline_ns - time.monotonic_ns()) / 1e9,
               pins.window.end - time.time())
    require(left > 0)
    return b"\0writerstage-linode-plan-" + bytes.fromhex(pin), left


@contextmanager
def listen(pins):
    """Enter before signalling readiness. Only this planner may accept, once."""
    with channel() as server:
        address, _ = _bound(pins, True)
        server.bind(address)
        server.listen(1)

        @contextmanager
        def accept():
            try:
                expected, left = _bound(pins, True)
                require(server.getsockname() == expected == address)
                server.settimeout(left)
                sock, _ = server.accept()
            finally:
                server.close()
            with sock:
                require(_bound(pins, True)[0] == address)
                sock.setblocking(False)
                with closing(ipc.Planner(sock, pins)) as planner:
                    yield planner
        yield accept


@contextmanager
def connect(pins):
    """Called by the locked worker only after the listening barrier."""
    with channel() as sock:
        address, left = _bound(pins, False)
        sock.settimeout(left)
        sock.connect(address)
        require(_bound(pins, False)[0] == address)
        sock.setblocking(False)
        with closing(ipc.Supervisor(sock, pins)) as supervisor:
            yield supervisor


@contextmanager
def armed_planner(pins, launcher, watchdog, binding):
    """Only a fresh planner child of the armed launcher. Never move an external PID."""
    pin = ipc.validate(pins)

    def current():
        require(os.getppid() == launcher.pid and type(launcher) is type(watchdog) is ipc.Party
                and launcher.uid == launcher.gid == watchdog.uid == watchdog.gid == 0
                and len({p.pid for p in (launcher, watchdog, pins.planner, pins.watch, pins.linode)}) == 5
                and binding.armed(pin, launcher, watchdog, pins) is True)
        launcher.alive()
        watchdog.alive()
        _bound(pins, True)
        group = GROUP.replace("/peers", "/supervisor")
        for p in launcher, watchdog:
            require(Path(f"/proc/{p.pid}/cgroup").read_text() == group)

    current()
    with state.listen(pins.window, pins.attempt) as receive, listen(pins) as accept:
        current()
        require(binding.listening_once(pin, pins.planner) is True)
        current()
        yield receive, accept
        require(binding.completed(pin, pins.planner) is True)
        launcher.alive()