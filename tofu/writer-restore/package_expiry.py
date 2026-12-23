"""Fixed emergency cutoff for the one recovery installation. No operator interface."""
import json
from hashlib import sha256
import fcntl
import subprocess
import os
from pathlib import Path
import stat
import sys
import time

import stage_service as service
import stage_unit as unit

STATE = Path("/var/lib/writerstage-expiry")
BOOT = Path("/proc/sys/kernel/random/boot_id")
CUSTODY = Path("/proc/self/cgroup")
# Replace in the separate, reviewed controller release. Never take values from argv.
PACKAGE = FRAGMENT = TIMER = EXPIRY = None
UNITS = Path("/etc/systemd/system")
STAFF = Path("/etc/sudoers.d/writerstage-2059")
STAFF_SHA256 = None
_NEED = service._need
_SEC = 1_000_000_000


def _pins():
    import re
    for value in (PACKAGE, FRAGMENT, TIMER, EXPIRY, STAFF_SHA256):
        _NEED(type(value) is str and re.fullmatch("[a-f0-9]{64}", value) and value != "0"*64)
    _NEED(PACKAGE != FRAGMENT)


def _state():
    _pins()
    unit._trusted(STATE)
    info = STATE.lstat()
    _NEED(info.st_uid == info.st_gid == 0 and stat.S_IMODE(info.st_mode) == 0o700)


def _boot():
    return BOOT.read_text(encoding="ascii").strip()


def _owner(pid):
    row = Path("/proc", str(pid), "stat").read_text().rsplit(")",1)[1].split()
    _NEED(row[0] not in ("Z", "X") and type(pid) is int and pid > 1)
    return int(row[19])


def _clock():
    return time.time_ns(), time.clock_gettime_ns(time.CLOCK_BOOTTIME), time.monotonic_ns()


def _shape(row):
    import re
    _NEED(type(row) is dict and set(row) == {"boot", "controller", "ticks", "package", "unit", "attempt",
                       "utc", "elapsed", "mono", "end"})
    _NEED(row["package"] == PACKAGE and row["unit"] == FRAGMENT and row["boot"] == _boot())
    _NEED(type(row["controller"]) is int and row["controller"] > 1
          and type(row["attempt"]) is str and re.fullmatch("[0-9a-f]{64}", row["attempt"])
          and row["attempt"] != "0"*64)
    _NEED(all(type(row[key]) is int and row[key] > 0 for key in ("ticks","utc","elapsed","mono","end")))
    budget = row["end"] * _SEC - row["utc"]
    _NEED(1170 * _SEC <= budget <= 1200 * _SEC)
    return budget


def _active(row):
    budget = _shape(row)
    _NEED(_owner(row["controller"]) == row["ticks"])
    offsets = [t - row[k] for t,k in zip(_clock(), ("utc","elapsed","mono"), strict=True)]
    _NEED(min(offsets) >= 0 and max(offsets) < budget - 60 * _SEC
          and max(offsets) - min(offsets) < _SEC)


def _claim(name, body):
    _state()
    fd = os.open(STATE, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        service._claim(fd, name, body)
    finally:
        os.close(fd)


def _plan():
    _state()
    body = service._record(STATE / "deadline")
    row = json.loads(body)
    _NEED(service._line(row) == body)
    return row


def _open(row):
    unit._absent(STAFF)
    unit._absent(STATE / "denied")
    unit._absent(STATE / "stop-claimed")
    unit._absent(service._CONTROL / "withdraw")
    _active(row)


def _manager():
    for name,digest in (("timer", TIMER), ("service", EXPIRY)):
        path = UNITS / ("writerstage-expiry." + name)
        unit._trusted(path.parent)
        unit._pinned(path, digest)
        props = dict(FragmentPath=str(path), LoadState="loaded", NeedDaemonReload="no",
                     DropInPaths="", Id=path.name)
        if name == "timer":
            props.update(UnitFileState="enabled", ActiveState="active", Unit="writerstage-expiry.service")
        else:
            props.update(RefuseManualStart="yes")
        response = subprocess.run((*service._ARGS, "show", "--all",
                                   "--property="+",".join(props), path.name),
                                  stdin=service._NULL, stdout=subprocess.PIPE, stderr=service._NULL,
                                  check=True, timeout=2, env=service._ENV, cwd="/")
        lines = response.stdout.decode("ascii").splitlines()
        _NEED(len(lines) == len(props) and dict(row.split("=",1) for row in lines) == props)


def _beat(row):
    # Only the independently managed service writes the protected acknowledgement.
    return service._line(dict(attempt=row["attempt"], package=PACKAGE, boot=row["boot"],
                              plan=sha256(service._line(row)).hexdigest()))


def admitted(local):
    """Required at every admission, Staff handoff and subsequent lease check."""
    row = _plan()
    _NEED(local.package_sha256 == PACKAGE and local.unit_sha256 == FRAGMENT
          and local.window.end == row["end"]
          and local.window.check(local.attempt) == row["attempt"])
    _manager()
    _NEED(service._record(STATE / "seen") == _beat(row))
    _NEED(0 <= time.time_ns() - (STATE / "seen").lstat().st_mtime_ns < 4 * _SEC)
    _open(row)
    return True


def _fence():
    # The marker is a permanent veto for the original admission. Never remove it.
    try:
        _claim("denied", b"held\n")
    except FileExistsError:
        _NEED(service._record(STATE / "denied") == b"held\n")


def _absent(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return True
    return False


def _pending():
    return STAFF.parent / ".writerstage-2059.pending"


def _cancel_publication():
    # The only possible source of the no-replace rename. If the publisher
    # already won, the final name is withdrawn below. Never skip either.
    unit._trusted(STAFF.parent)
    try:
        unit._pinned(_pending(), STAFF_SHA256)
        _pending().unlink()
    except FileNotFoundError:
        pass
    unit._absent(_pending())


def _staff_off():
    unit._trusted(STAFF.parent)
    if not _absent(STAFF):
        unit._pinned(STAFF, STAFF_SHA256)
        STAFF.unlink()
        folder = os.open(STAFF.parent, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
        try:
            os.fsync(folder)
        finally:
            os.close(folder)
    unit._absent(STAFF)


def _stopped():
    unit._effective(unit._manager(), True)
    _NEED(unit.FRAGMENT.lstat().st_uid == 0 and os.readlink(unit.FRAGMENT) == "/dev/null")
    unit._absent(unit.GROUP)
    unit._absent(_pending())
    unit._absent(STAFF)
    _NEED(service._record(STATE / "denied") == b"held\n")


def emergency():
    # Serialize with the normal path. An existing claim permits readback only.
    _state()
    fd = os.open(STATE, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False  # Another owner is reconciling. No additional stop.
        try:
            _fence()
        finally:
            try:
                try:
                    _cancel_publication()
                finally:
                    _staff_off()
            finally:
                if _absent(STATE / "stop-claimed") and _absent(service._CONTROL / "withdraw"):
                    try:
                        _claim("stop-claimed", b"held\n")
                    finally:
                        _shutdown()
        _stopped()
        if _absent(STATE / "stop-confirmed"):
            _claim("stop-confirmed", b"held\n")
        _NEED(service._record(STATE / "stop-confirmed") == b"held\n")
        return True
    finally:
        os.close(fd)


def _shutdown():
    from types import SimpleNamespace
    local = SimpleNamespace(unit_sha256=FRAGMENT)
    if _absent(unit.FRAGMENT):
        unit._absent(unit.GROUP)
        service._mask(local)
        subprocess.run((*service._ARGS,"daemon-reload"), check=True, timeout=10,
                       stdin=service._NULL, stdout=service._NULL, stderr=service._NULL,
                       cwd="/", env=service._ENV)
        return
    if stat.S_ISLNK(unit.FRAGMENT.lstat().st_mode):
        _stopped()
        return
    unit._pinned(unit.FRAGMENT, FRAGMENT)
    state = unit._manager()
    _NEED(state["Id"] == unit.UNIT and state["Names"] == unit.UNIT
          and state["FragmentPath"] == str(unit.FRAGMENT) and not state["DropInPaths"]
          and state["NeedDaemonReload"] == "no")
    original = service.INSTALLATION
    _NEED(original is None or original.unit_sha256 == FRAGMENT)
    service.INSTALLATION = local
    try:
        _NEED(service.withdraw() is True)
    finally:
        service.INSTALLATION = original


def _pickup_record():
    body = service._record(STATE / "pickup")
    record = json.loads(body)
    _NEED(body == service._line(record) and set(record) == {
        "boot","controller","ticks","utc","elapsed","mono","staff","package","reservation"})
    _NEED(record["boot"] == _boot() and record["staff"] == STAFF_SHA256
          and record["package"] == PACKAGE and _owner(record["controller"]) == record["ticks"])
    offsets = [now-record[key] for now,key in zip(_clock(),("utc","elapsed","mono"),strict=True)]
    _NEED(min(offsets) >= 0 and max(offsets)-min(offsets) < _SEC and max(offsets) < 300*_SEC)
    for name in ("denied","stop-claimed","stop-confirmed"):
        unit._absent(STATE / name)
    if not _absent(STATE / "picked") or max(offsets) >= 60*_SEC:
        unit._absent(STAFF)
    return record, max(offsets)


def prepare_pickup(reservation):
    """Only the external owner can arm the no-provider phase, before publishing access."""
    import re
    _state()
    unit._absent(STAFF)
    _NEED(not os.listdir(STATE) and re.fullmatch("[0-9a-f]{64}",reservation))
    utc,elapsed,mono = _clock()
    pid = os.getpid()
    row = dict(boot=_boot(),controller=pid,ticks=_owner(pid),utc=utc,elapsed=elapsed,
               mono=mono,staff=STAFF_SHA256,package=PACKAGE,reservation=reservation)
    _claim("pickup",service._line(row))
    _NEED(_pickup_record()[0] == row)


def _pickup_tick():
    row,_ = _pickup_record()
    path = STATE / "watching"
    if _absent(path):
        _claim("watching",service._line(row))
    _NEED(service._record(path)==service._line(row))
    os.utime(path,follow_symlinks=False)


def guarded(reservation):
    _state()
    _manager()
    unit._absent(STATE / "deadline")
    row,elapsed = _pickup_record()
    path = STATE / "watching"
    _NEED(row["reservation"] == reservation and service._record(path) == service._line(row)
          and 0 <= time.time_ns()-path.lstat().st_mtime_ns < 4*_SEC)
    if _absent(STATE/"picked"):
        _NEED(elapsed < 60*_SEC)
    return True


def picked(reservation):
    unit._absent(STAFF)
    _NEED(guarded(reservation) is True)
    _claim("picked",service._line(dict(reservation=reservation)))
    _NEED(guarded(reservation) is True)


def expire():
    """Timer service only. Never acquire provider credentials or start a worker."""
    _NEED(len(sys.argv) == 1 and os.getppid() == 1 and not os.getgroups()
          and os.getresuid() == os.getresgid() == (0,)*3
          and CUSTODY.read_text() == "0::/system.slice/writerstage-expiry.service\n")
    _state()
    try:
        if _absent(STATE/"deadline") and not _absent(STATE/"pickup"):
            _pickup_tick()
            return
        row = _plan()
        _open(row)
        if _absent(STATE / "seen"):
            _claim("seen", _beat(row))
        _NEED(service._record(STATE / "seen") == _beat(row))
        os.utime(STATE / "seen", follow_symlinks=False)
        return
    except Exception:
        pass
    if emergency() is False:
        return  # Timer remains armed. This is never accepted as proof of shutdown.


def arm(local):
    """External controller only, with exclusive ownership and withdrawal already owed."""
    _state()
    _NEED(local.package_sha256 == PACKAGE and local.unit_sha256 == FRAGMENT)
    _NEED(set(os.listdir(STATE)) == {"pickup","watching","picked"})
    unit._absent(STAFF)
    row,_ = _pickup_record()
    _NEED(row["controller"] == os.getpid() and local.reservation==row["reservation"]
          and guarded(local.reservation) is True
          and service._record(STATE/"picked")==service._line(dict(reservation=row["reservation"])))
    pid = os.getpid()
    utc, elapsed, mono = _clock()
    row = dict(boot=_boot(), controller=pid, ticks=_owner(pid), package=PACKAGE, unit=FRAGMENT,
               attempt=local.window.check(local.attempt), utc=utc, elapsed=elapsed, mono=mono,
               end=local.window.end)
    _active(row)
    # A tick may run during publication. Never expose an empty deadline.
    _claim("deadline.pending", service._line(row))
    import ctypes
    rename = ctypes.CDLL(None,use_errno=True).renameat2
    rename.argtypes = (ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint)
    rename.restype = ctypes.c_int
    fd = os.open(STATE,os.O_DIRECTORY|os.O_RDONLY|os.O_NOFOLLOW)
    try:
        _NEED(guarded(local.reservation) is True)
        _NEED(rename(fd,b"deadline.pending",fd,b"deadline",1)==0)
        os.fsync(fd)
    finally:
        os.close(fd)
    _NEED(_plan() == row)
    # Keep the original timer running and wait for its next acknowledgement.
    return True


if __name__ == "__main__":
    try:
        expire()
    except BaseException:
        raise SystemExit(1) from None


def running(pin):
    """Controller liveness independent of installer traffic."""
    row = _plan()
    _NEED(pin == (PACKAGE + ":" + row["attempt"]).encode("ascii"))
    _NEED(service._record(STATE / "seen") == _beat(row))
    _NEED(0 <= time.time_ns() - (STATE / "seen").lstat().st_mtime_ns < 4 * _SEC)
    _open(row)
    return True
