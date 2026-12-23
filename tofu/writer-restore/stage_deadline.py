"""Independent one-window watchdog. No network, credential or reset operation."""
from contextlib import ExitStack
import ctypes as c
import fcntl
import json
import os
from pathlib import Path
import select
import stat
import time


_ROOT = Path("/sys/fs/cgroup")
_UNIT = "/system.slice/writerstage.service"
_HOLD = "/var/lib/writerstage-deadline"
_DIRECTORY = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
_SECOND = 1_000_000_000


def _need(value):
    if not value:
        raise RuntimeError("Staging deadline refused")


def _keep(stack, fd):
    stack.callback(os.close, fd)
    return fd


def _inhibit(stack):
    """Only this watchdog owns a sleep lock. No activation or interactive auth."""
    _need(not any(k.startswith(("DBUS_", "LD_")) for k in os.environ))
    sd = c.CDLL("libsystemd.so.0")
    sd.sd_bus_close_unref.restype = sd.sd_bus_message_unref.restype = c.c_void_p
    sd.sd_bus_message_get_sender.restype = c.c_char_p
    name, path, interface = (b"org.freedesktop.login1", b"/org/freedesktop/login1",
                             b"org.freedesktop.login1.Manager")
    bus, request, reply = c.c_void_p(), c.c_void_p(), c.c_void_p()
    with ExitStack() as calls:
        _need(sd.sd_bus_open_system(c.byref(bus)) >= 0 and bus.value)
        calls.callback(sd.sd_bus_close_unref, bus)
        _need(sd.sd_bus_set_method_call_timeout(bus, c.c_uint64(1_000_000)) >= 0)
        _need(sd.sd_bus_message_new_method_call(
            bus, c.byref(request), name, path, interface, b"Inhibit") >= 0 and request.value)
        calls.callback(sd.sd_bus_message_unref, request)
        _need(sd.sd_bus_message_set_auto_start(request, 0) >= 0
              and sd.sd_bus_message_set_allow_interactive_authorization(request, 0) >= 0
              and sd.sd_bus_message_append(request, b"ssss", b"sleep", b"writerstage",
                                           b"Attended setup #2059", b"block") >= 0)
        _need(sd.sd_bus_call(bus, request, c.c_uint64(1_000_000), None,
                             c.byref(reply)) >= 0 and reply.value)
        calls.callback(sd.sd_bus_message_unref, reply)
        borrowed, preparing = c.c_int(-1), c.c_int(-1)
        sender = sd.sd_bus_message_get_sender(reply)
        _need(sender and sender.startswith(b":")
              and sd.sd_bus_message_has_signature(reply, b"h") > 0
              and sd.sd_bus_message_read_basic(reply, c.c_char(b"h"), c.byref(borrowed)) > 0
              and borrowed.value >= 3)
        # Query the same unique logind instance. A lock cannot undo pending sleep.
        _need(sd.sd_bus_get_property_trivial(bus, sender, path, interface, b"PreparingForSleep",
                                             None, c.c_char(b"b"), c.byref(preparing)) >= 0
              and preparing.value == 0)
        fd = _keep(stack, fcntl.fcntl(borrowed.value, fcntl.F_DUPFD_CLOEXEC, 3))
    _need(not os.get_inheritable(fd) and stat.S_ISFIFO(os.fstat(fd).st_mode)
          and fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE == os.O_WRONLY)
    return fd


def _held(fd):
    check = select.poll()
    check.register(fd, 0)  # POLLERR/HUP/NVAL on lost logind reader or descriptor
    return not check.poll(0)


def _timer(stack, clock, ns):
    # Linux LP64 struct itimerspec = interval, then absolute expiration.
    _need(c.sizeof(c.c_long) == 8)
    libc = c.CDLL(None)
    fd = libc.timerfd_create(clock, os.O_NONBLOCK | os.O_CLOEXEC)
    _need(fd >= 0)
    _keep(stack, fd)
    spec = (c.c_long * 4)(0, 0, *divmod(ns, _SECOND))
    flags = 1 | (2 if clock == time.CLOCK_REALTIME else 0)  # ABSTIME | CANCEL_ON_SET
    _need(libc.timerfd_settime(fd, flags, c.byref(spec), None) == 0)
    return fd


def _bounds(pins):
    start, end, deadline = pins.window.start, pins.window.end, pins.deadline_ns
    mono = time.monotonic_ns()
    utc = time.time_ns()
    _need(all(type(v) is int for v in (start, end, deadline))
          and 1170 <= end - start <= 1200 and start * _SECOND <= utc < end * _SECOND
          and mono < deadline <= mono + 1200 * _SECOND)
    return min(deadline, mono + end * _SECOND - utc), end * _SECOND


def _trusted(info):
    _need(info.st_uid == 0 and not info.st_mode & 0o022)


def _open_tree(stack):
    _need(os.getuid() == os.geteuid() == 0
          and Path("/proc/self/cgroup").read_text() == f"0::{_UNIT}/supervisor\n")
    mounts = [line.split() for line in Path("/proc/self/mountinfo").read_text().splitlines()
              if line.split()[4] == str(_ROOT) or line.split()[4].startswith(str(_ROOT) + "/")]
    _need(len(mounts) == 1 and mounts[0][3:5] == ["/", str(_ROOT)]
          and mounts[0][mounts[0].index("-") + 1] == "cgroup2")
    group = _keep(stack, os.open(_ROOT, _DIRECTORY))
    for name in ("system.slice", "writerstage.service", "peers"):
        _trusted(os.fstat(group))
        group = _keep(stack, os.open(name, _DIRECTORY, dir_fd=group))
    _trusted(os.fstat(group))
    kill = _keep(stack, os.open("cgroup.kill", os.O_WRONLY | os.O_NOFOLLOW, dir_fd=group))
    _trusted(os.fstat(kill))
    return group, kill


def _read(group, name):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=group)
    with os.fdopen(fd, "rb") as stream:
        return stream.read()


def _peers(pins, group, *, linode=None):
    from stage_ipc import Pins, Party, Window
    _need(type(pins) is Pins and type(pins.window) is Window
          and pins.window.uid == pins.watch.uid)
    pin = pins.window.check(pins.attempt)
    pids, uids, gids = set(), set(), set()
    python = os.stat("/usr/bin/python3")
    _trusted(python)
    parties = {name: getattr(pins, name) for name in ("owner", "watch", "broker", "issuer")}
    if linode is not None:
        parties["linode"] = linode
    for name, party in parties.items():
        _need(type(party) is Party and party.pid > 1
              and all(type(v) is int and v > 0 for v in vars(party).values()))
        party.alive()
        pids.add(party.pid)
        uids.add(party.uid)
        gids.add(party.gid)
        proc = Path("/proc") / str(party.pid)
        script = Path("/usr/libexec/writerstage") / name
        _trusted(script.parent.lstat())
        info = script.lstat()
        _trusted(info)
        _need(stat.S_ISREG(info.st_mode) and stat.S_ISDIR(script.parent.lstat().st_mode)
              and os.path.samestat(python, (proc / "exe").stat())
              and (proc / "cmdline").read_bytes() ==
              b"/usr/bin/python3\x00-I\x00-B\x00" + bytes(script) + b"\x00"
              and (proc / "cgroup").read_text() == f"0::{_UNIT}/peers\n")
        fields = dict(row.split(":", 1) for row in (proc / "status").read_text().splitlines())
        _need(fields["Uid"].split() == [str(party.uid)] * 4
              and fields["Gid"].split() == [str(party.gid)] * 4
              and not fields["Groups"].split() and fields["NoNewPrivs"].strip() == "1"
              and all(int(fields[k], 16) == 0 for k in ("CapInh", "CapPrm", "CapEff", "CapAmb")))
        party.alive()
    _need(len(pids) == len(uids) == len(gids) == len(parties)
          and _read(group, "cgroup.type") == b"domain\n"
          and sorted(map(int, _read(group, "cgroup.procs").split())) == sorted(pids)
          and b"nr_descendants 0" in _read(group, "cgroup.stat").splitlines())
    return pin


def _empty(events):
    rows = os.pread(events, 4096, 0).splitlines()
    flags = [row for row in rows if row.startswith(b"populated ")]
    _need(flags in ([b"populated 0"], [b"populated 1"]))
    return flags == [b"populated 0"]


def _store(directory, name, row):
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                 0o600, dir_fd=directory)
    try:
        _need(os.write(fd, row) == len(row))
        os.fsync(fd)
    finally:
        os.close(fd)
    os.fsync(directory)


def _arm(stack, pins, ready, group, events):
    pin = _peers(pins, group)
    flags = fcntl.fcntl(ready, fcntl.F_GETFL)
    _need(not os.get_inheritable(ready) and stat.S_ISFIFO(os.fstat(ready).st_mode)
          and os.readlink(f"/proc/self/fd/{ready}").startswith("pipe:[")
          and flags & os.O_NONBLOCK and flags & os.O_ACCMODE == os.O_WRONLY)
    directory = _keep(stack, os.open(_HOLD, _DIRECTORY))
    info = os.fstat(directory)
    _need(info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o700
          and not os.listdir(directory))
    deadline, end = _bounds(pins)
    inhibitor = _inhibit(stack)
    _need(_held(inhibitor) and time.monotonic_ns() < deadline and time.time_ns() < end)
    timers = (_timer(stack, time.CLOCK_MONOTONIC, deadline),
              _timer(stack, time.CLOCK_REALTIME, end))
    row = json.dumps(dict(pin=pin, deadline_ns=deadline, end=pins.window.end),
                     sort_keys=True, separators=(",", ":")).encode() + b"\n"
    _store(directory, "hold", row)
    _need(_peers(pins, group) == pin and not _empty(events) and _held(inhibitor)
          and not select.select(timers, [], [], 0)[0]
          and time.monotonic_ns() < deadline and time.time_ns() < end)
    _need(os.write(ready, row) == len(row))
    return timers, directory, row, inhibitor


def _wait(timers, events, inhibitor):
    poll = select.poll()
    poll.register(inhibitor, 0)
    for fd in timers:
        poll.register(fd, select.POLLIN)
    poll.register(events, select.POLLPRI)
    while True:
        notices = poll.poll()
        if any(fd != events or not mask & select.POLLPRI for fd, mask in notices):
            return False
        if _empty(events):
            return _held(inhibitor) and not select.select(timers, [], [], 0)[0]


def supervise(pins, ready_fd=3):
    """Watchdog child only. True means local empty before deadline, never release."""
    try:
        with ExitStack() as stack:
            group, kill = _open_tree(stack)
            try:
                events = _keep(stack, os.open("cgroup.events", os.O_RDONLY | os.O_NOFOLLOW,
                                              dir_fd=group))
                timers, directory, row, inhibitor = _arm(stack, pins, ready_fd, group, events)
                normal = _wait(timers, events, inhibitor)
            finally:
                # One kernel operation covers all threads, forks and nested groups.
                # No peer is singled out. Individual exit does not cancel cleanup.
                _need(os.write(kill, b"1") == 1)
            _need(_empty(events))
            _store(directory, "empty" if normal else "cutoff-empty", row)
            return normal
    except BaseException:
        return False  # Never infer absence on kill submission or missing evidence.
