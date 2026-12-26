"""Disabled staging bindings. A protected executable binds exactly one role."""
from contextlib import contextmanager
from dataclasses import dataclass
import os
import stat
import time
from types import SimpleNamespace

from stage_ipc import Party, Pins
from stage_ledger import require
from stage_readback import Readback
import stage_provider as provider
import stage_state_lease as state
import stage_runtime as runtime
import stage_staff as staff
import stage_witness as witness
import stage_report_channels as reports
import stage_staff_channel as handoff


@dataclass(frozen=True)
class Installation:
    role: str
    current: object
    open: object


@dataclass(frozen=True)
class Owner:
    principal: str


@dataclass(frozen=True)
class Broker:
    principal: str
    group: str
    mint: object
    isolated: object
    volatile_scratch: object
    cleanup_armed: object
    private_config: object
    state_gate: object
    serve_state: object
    reports: object


@dataclass(frozen=True)
class Watcher:
    principal: str
    group: str
    reservation_dir: int
    cutoff_dir: int
    read: object
    operator: object
    steps_dir: int


@dataclass(frozen=True)
class Issuer:
    serve_issuer: object


_TYPES = {"owner": Owner, "broker": Broker, "watch": Watcher, "issuer": Issuer}


def _identity(role, pins):
    require(type(pins) is Pins and role in _TYPES and pins.window.uid == pins.watch.uid
            and time.monotonic_ns() < pins.deadline_ns and not os.getgroups())
    me = getattr(pins, role)
    require(type(me) is Party and me.pid == os.getpid() and me.uid > 0 and me.gid > 0
            and os.getresuid() == (me.uid,)*3 and os.getresgid() == (me.gid,)*3)
    me.alive()
    return pins.window.check(pins.attempt)


def _watcher(local):
    require(callable(local.read) and callable(local.operator))
    directories = []
    for fd in (local.reservation_dir, local.cutoff_dir, local.steps_dir):
        require(type(fd) is int and fd >= 3 and not os.get_inheritable(fd))
        info = os.fstat(fd)
        require(stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700
                and info.st_uid == os.getuid() and not os.listdir(fd))
        directories.append(info)
    require(len({(d.st_dev, d.st_ino) for d in directories}) == 3)
    return SimpleNamespace(reservation_dir=local.reservation_dir, cutoff_dir=local.cutoff_dir,
                           evidence=SimpleNamespace(read=local.read), operator=local.operator)


@contextmanager
def _broker(pins, local, current, peer):
    require(type(peer) is Party and peer.uid == peer.gid == 0 and peer.pid > 1
            and peer.pid not in {getattr(pins, r).pid for r in _TYPES}
            and all(callable(f) for f in (local.isolated, local.volatile_scratch,
                                         local.cleanup_armed, local.private_config)))
    peer.alive()
    used = False

    @contextmanager
    def connect(actual):
        nonlocal used
        require(not used and actual is pins)
        used = True
        current()
        peer.alive()
        with handoff.connect(pins, peer) as receiver:
            yield receiver

    require(staff.INSTALLATION is None and state.INSTALLATION is None
            and local.state_gate is not None and callable(local.serve_state))
    require(callable(local.reports))
    staff.INSTALLATION = SimpleNamespace(mint=local.mint, isolated=local.isolated,
        volatile_scratch=local.volatile_scratch, cleanup_armed=local.cleanup_armed,
        private_config=local.private_config, staff_channel=connect)
    with staff.account(pins) as api:
        require(used)
        current()
        with witness.reporting(local.reports, pins) as reporter:
            require(state.INSTALLATION is None)
            state.INSTALLATION = witness.StateGate(local.state_gate, reporter, local.mint, api)
            try:
                with state.lease(pins, local.mint, api) as pair, local.serve_state(pins, pair):
                    current()
                    readback = Readback(pins.window, pins.attempt, local.mint, api)
                    current()
                    yield SimpleNamespace(mint=local.mint, api=api, readback=readback)
            finally:
                state.INSTALLATION = None


def bind(role, implementation):
    """Only a fixed trusted entry may call this, before runtime.run(role)."""
    require(type(implementation) is Installation and implementation.role == role
            and role in _TYPES and runtime.INSTALLATION is None and staff.INSTALLATION is None
            and provider.INSTALLATION is None and provider.PRINCIPAL is provider.GROUP is None
            and callable(implementation.open) and callable(implementation.current))
    used = False

    @contextmanager
    def install(actual, pins, *, reporters=None):
        nonlocal used
        require(not used)
        used = True
        require(role == actual and runtime.INSTALLATION is install)
        if role in ("watch", "broker"):
            expected = {"staff", "linode", "planner"} if role == "watch" else {"staff"}
            require(type(reporters) is dict and set(reporters) == expected)
        else:
            require(reporters is None)
        pin = _identity(role, pins)

        def current():
            require(implementation.current(pins) is True and runtime.INSTALLATION is install
                    and _identity(role, pins) == pin)

        current()
        with implementation.open(pins) as local:
            require(type(local) is _TYPES[role])
            current()
            if role != "issuer":
                provider.PRINCIPAL = provider._id(local.principal)
            if role in ("watch", "broker"):
                provider.GROUP = provider._id(local.group)
            if role == "broker":
                with _broker(pins, local, current, reporters["staff"]) as bound:
                    yield bound
            elif role == "watch":
                view = _watcher(local)
                with reports.collect(pins, local.steps_dir, **reporters) as evidence:
                    view.bind_file = evidence.bind_file
                    yield view
            elif role == "issuer":
                require(callable(local.serve_issuer))
                yield local
            else:
                yield None
    runtime.INSTALLATION = install
