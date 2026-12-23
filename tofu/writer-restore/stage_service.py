"""One fixed system service. Disabled until bound by the reviewed root package."""
from contextlib import contextmanager, ExitStack
import fcntl
import hashlib
import json
import os
from pathlib import Path
import select
import stat
import subprocess
import time

import stage_unit as unit


INSTALLATION = None
_CONTROL = Path("/var/lib/writerstage-control")
_ARGS = ("/usr/bin/systemctl", "--system", "--no-ask-password", "--no-pager")
_ENV = {"LC_ALL": "C", "PATH": "/usr/bin:/bin"}
_NULL = subprocess.DEVNULL


def _need(value):
    if not value:
        raise RuntimeError("Temporary staging service refused")


def _root():
    _need(INSTALLATION is not None and os.getresuid() == os.getresgid() == (0, 0, 0))
    return INSTALLATION


def _line(row):
    return json.dumps(row, separators=(",", ":"), sort_keys=True).encode() + b"\n"


@contextmanager
def _locked(*, withdrawing=False):
    unit._trusted(_CONTROL)
    fd = os.open(_CONTROL, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        _need(stat.S_IMODE(os.fstat(fd).st_mode) == 0o700)
        limit = time.monotonic() + 10
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                _need(withdrawing and time.monotonic() < limit)
                time.sleep(0.05)
        yield fd
    finally:
        os.close(fd)


def _claim(fd, name, data):
    out = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                  0o600, dir_fd=fd)
    try:
        _need(os.write(out, data) == len(data))
        os.fsync(out)
    finally:
        os.close(out)
    os.fsync(fd)


def _record(path):
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        _need(info.st_uid == 0 and info.st_nlink == 1 and stat.S_ISREG(info.st_mode)
              and stat.S_IMODE(info.st_mode) == 0o600 and 0 < info.st_size < 1024)
        data = os.read(fd, 1024)
        _need(len(data) == info.st_size)
        return data
    finally:
        os.close(fd)


def _proof(local, pin, issued):
    armed = _record(unit.HOLD / "armed")
    row = json.loads(armed)
    _need(set(row) == {"pin", "deadline_ns", "end", "launcher", "watchdog", "planner", *unit.ROLES}
          and armed == _line(row) and row["pin"] == pin and row["end"] == local.window.end
          and all(type(row[k]) is int for k in row if k != "pin")
          and time.monotonic_ns() < row["deadline_ns"] <= issued + 1200_000_000_000)
    pids = [row[k] for k in ("launcher", "watchdog", "planner", *unit.ROLES)]
    _need(min(pids) > 1 and len(set(pids)) == len(pids))
    hold = _line({k: row[k] for k in ("pin", "deadline_ns", "end")})
    _need(_record(unit.HOLD / "hold") == hold)
    return row, hashlib.sha256(hold).hexdigest()


def _alive(fds):
    _need(not select.select(fds, [], [], 0)[0])


def _identities(stack, row, local):
    from stage_launch import accounts
    ids = accounts()
    _need(set(ids) == set(unit.ROLES) and {k:v[0] for k,v in ids.items()} == local.worker_uids
          and {k:v[1] for k,v in ids.items()} == local.worker_gids)
    fds = []
    for key in ("launcher", "watchdog", "planner", *unit.ROLES):
        pid = row[key]
        fd = os.pidfd_open(pid)
        stack.callback(os.close, fd)
        fds.append(fd)
        proc = Path("/proc") / str(pid)
        subgroup = "peers" if key in ids else "supervisor"
        _need((proc / "cgroup").read_text() ==
              "0::/system.slice/writerstage.service/" + subgroup + "\n")
        fields = dict(line.split(":", 1) for line in (proc / "status").read_text().splitlines())
        uid, gid = ids.get(key, (0, 0))
        _need(fields["Uid"].split() == [str(uid)] * 4
              and fields["Gid"].split() == [str(gid)] * 4
              and int(fields["PPid"]) == (1 if key == "launcher" else row["launcher"]))
    state = unit._manager()
    _need(state["ActiveState"] == "active" and state["SubState"] == "running"
          and state["MainPID"] == str(row["launcher"]) and state["NeedDaemonReload"] == "no"
          and state["FragmentPath"] == str(unit.FRAGMENT) and state["DropInPaths"] == "")
    _alive(fds)
    return fds


class _Handoff:
    def __init__(self, local, channel, row, fds):
        self.local, self.channel, self.row, self.fds = local, channel, row, fds
        self.phase = 0

    def _guard(self, expected):
        _need(self.phase == expected)
        self.phase = -1
        _need(self.local.current() is True
              and self.local.window.check(self.local.attempt) == self.row["pin"]
              and time.monotonic_ns() < self.row["deadline_ns"])
        unit._absent(_CONTROL / "withdraw")
        _alive(self.fds)

    def ready(self):
        self._guard(0)
        _need(self.channel.ready() is True)
        self.phase = 1
        return True

    def consume_once(self, wrapped):
        self._guard(1)
        _need(self.channel.consume_once(wrapped) is True)
        self.phase = 2
        return True

    def accept_once(self):
        self._guard(2)
        _need(self.channel.accept_once() is True)
        self.phase = 3
        return True


@contextmanager
def start_once():
    import stage_listener
    local = _root()
    with stage_listener.bound(local.window, local.attempt) as connect_once:
        with _start(local, connect_once) as handoff:
            yield handoff


@contextmanager
def _start(local, connect_once):
    _need(local.current() is True and
          unit.admit(local.unit_sha256, local.entry_hashes, local.worker_uids, local.worker_gids) is True)
    with _locked() as fd:
        _need(not os.listdir(fd) and local.current() is True)
        pin = local.window.check(local.attempt)
        issued = time.monotonic_ns()
        from stage_start import record
        start = record(local.window, local.attempt, issued)
        _claim(fd, "start", start)
        _need(local.current() is True and local.window.check(local.attempt) == pin)
        _need(1170 <= local.window.end - time.time() <= 1200)
        subprocess.run((*_ARGS, "start", "writerstage.service"), timeout=8,
                       check=True, cwd="/", env=_ENV, stdin=_NULL, stdout=_NULL, stderr=_NULL)
    while True:
        _need(time.monotonic_ns() < issued + 45_000_000_000
              and local.window.check(local.attempt) == pin)
        unit._absent(_CONTROL / "withdraw")
        try:
            (unit.HOLD / "armed").lstat()
        except FileNotFoundError:
            time.sleep(0.05)
            continue
        break
    row, digest = _proof(local, pin, issued)
    with ExitStack() as stack:
        fds = _identities(stack, row, local)
        with _locked() as fd:
            unit._absent(_CONTROL / "withdraw")
            _need(_record(_CONTROL / "start") == start
                  and _record(_CONTROL / "launcher") == _line(dict(
                      pid=row["launcher"], start=hashlib.sha256(start).hexdigest())))
            _claim(fd, "observed", _line({"hold": digest, "pin": pin}))
        _need(local.current() is True and time.monotonic_ns() < row["deadline_ns"])
        _alive(fds)
        with connect_once(row) as channel:
            handoff = _Handoff(local, channel, row, fds)
            yield handoff
            _need(handoff.phase == 3)


def _mask(local):
    target = unit.FRAGMENT
    unit._trusted(target.parent)
    try:
        info = target.lstat()
    except FileNotFoundError:
        os.symlink("/dev/null", target)
    else:
        if stat.S_ISLNK(info.st_mode):
            _need(info.st_uid == 0 and os.readlink(target) == "/dev/null")
        else:
            unit._pinned(target, local.unit_sha256)
            temp = target.with_name(".writerstage.service-mask")
            os.symlink("/dev/null", temp)
            os.replace(temp, target)
    parent = os.open(target.parent, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        os.fsync(parent)
    finally:
        os.close(parent)


def withdraw():
    """Independent withdrawal authority only, even on failed or uncertain start."""
    local = _root()
    try:
        with _locked(withdrawing=True) as fd:
            _claim(fd, "withdraw", b"held\n")
    finally:
        try:
            subprocess.run((*_ARGS, "stop", "writerstage.service"), timeout=10,
                           check=True, cwd="/", env=_ENV, stdin=_NULL, stdout=_NULL, stderr=_NULL)
        finally:
            _mask(local)
            subprocess.run((*_ARGS, "daemon-reload"), timeout=10,
                           check=True, cwd="/", env=_ENV, stdin=_NULL, stdout=_NULL, stderr=_NULL)
    return True


def verified(hold_sha256):
    """Separate readback after package and volatile broker directory removal."""
    local = _root()
    with _locked():
        _need(_record(_CONTROL / "withdraw") == b"held\n")
        start = json.loads(_record(_CONTROL / "start"))
        _need(_record(_CONTROL / "observed") ==
              _line({"hold": hold_sha256, "pin": start["pin"]}))
        unit._absent(Path("/run/writerstage-broker"))
        _need(unit.removed(local.worker_uids, local.worker_gids, hold_sha256) is True)
    return True
