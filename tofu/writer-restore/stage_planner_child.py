"""One post-arm root child. A private pipe proves readiness to the launcher."""
import ctypes
import os
import select
import signal
import time

import fence_socket as wire
from stage_ipc import Party, require
from stage_linode_ipc import Pins
from stage_linode_wire import armed_planner


def _receipt(pins, pid):
    return wire.encode(dict(pin=pins.window.check(pins.attempt), planner=pid,
                            deadline_ns=pins.deadline_ns)) + b"\n"


def _ready(pins, planner, watchdog, pipe):
    left = min(5., (pins.deadline_ns-time.monotonic_ns())/1e9, pins.window.end-time.time())
    require(left > 0 and select.select([pipe, planner.pidfd, watchdog.pidfd], [], [], left)[0] == [pipe])
    require(os.read(pipe, 1024) == _receipt(pins, planner.pid))
    planner.alive()
    watchdog.alive()
    require(time.monotonic_ns() < pins.deadline_ns and time.time() < pins.window.end)


def _child(pins, linode, launcher, watchdog, binding, pipe):
    import stage_launch as launch
    # PR_SET_PDEATHSIG, then close the race with parent exit before prctl.
    require(ctypes.CDLL(None).prctl(1, signal.SIGKILL, 0, 0, 0) == 0
            and os.getppid() == launcher.pid)
    parties = (launcher, watchdog, linode, *(getattr(pins, role) for role in launch.ROLES))
    keep = {0, 1, 2, pipe, *(p.pidfd for p in parties)}
    for fd in launch._descriptors() - keep:
        os.close(fd)
    require(launch._descriptors() == keep and len(keep) == len(parties)+4)
    launch._private()
    for party in parties:
        party.alive()
    from stage_slots import reserve
    pins, linode, launcher, watchdog, pipe = reserve(pins, linode, launcher, watchdog, pipe)
    me = Party(os.getpid(), 0, 0, os.pidfd_open(os.getpid()))
    peers = Pins(me, linode, pins.watch, pins.window, pins.attempt, pins.deadline_ns, binding.account)
    with armed_planner(peers, launcher, watchdog, binding) as (receive, accept):
        row = _receipt(pins, me.pid)
        require(os.write(pipe, row) == len(row))
        os.close(pipe)
        require(binding.run_once(pins, peers, receive, accept) is True)
    require(time.monotonic_ns() < pins.deadline_ns and time.time() < pins.window.end)


def start(pins, linode, pid, fd, binding):
    """After the durable hold. Launcher exits on every exception, never respawns."""
    require(binding is not None)
    watchdog = Party(pid, 0, 0, fd)
    watchdog.alive()
    launcher = Party(os.getpid(), 0, 0, os.pidfd_open(os.getpid()))
    read, write = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        child = os.fork()
        if not child:
            try:
                _child(pins, linode, launcher, watchdog, binding, write)
                os._exit(0)
            finally:
                os._exit(1)
        planner = Party(child, 0, 0, os.pidfd_open(child))
        _ready(pins, planner, watchdog, read)
        return planner
    finally:
        os.close(launcher.pidfd)
        os.close(write)
        os.close(read)


def finish(planner):
    # By the time all workers drain the planner must already have exited.
    try:
        require(select.select([planner.pidfd], [], [], 0)[0] == [planner.pidfd])
        return os.waitpid(planner.pid, 0) == (planner.pid, 0)
    finally:
        os.close(planner.pidfd)
