"""Launcher only. Verify original Staff identity without loading controller code."""
from hashlib import sha256
import json
from pathlib import Path
import re
import stat
import time

import stage_service as service
import stage_unit as unit

require = service._need
ROOT = Path("/var/lib/writerstage-pickup")
STATE = Path("/var/lib/writerstage-expiry")
INSTALL = Path("/var/lib/writerstage-install")
STAFF = Path("/etc/sudoers.d/writerstage-2059")


def _read(path):
    data = service._record(path)
    row = json.loads(data)
    require(type(row) is dict and service._line(row) == data)
    return row


def _owner(pid, ticks):
    require(type(pid) is int and pid > 1 and type(ticks) is int and ticks > 0)
    fields = Path(f"/proc/{pid}/stat").read_bytes().rsplit(b")", 1)[1].split()
    require(fields[0] not in (b"Z", b"X") and int(fields[19]) == ticks)


def identity(pins, excluded):
    for path in (ROOT, STATE, INSTALL, service._CONTROL):
        unit._trusted(path)
        info = path.lstat()
        require(info.st_gid == 0 and stat.S_IMODE(info.st_mode) == 0o700)
    deadline = _read(STATE / "deadline")
    pickup = _read(STATE / "pickup")
    keys = {"boot", "controller", "ticks", "package", "utc", "elapsed", "mono"}
    require(set(deadline) == keys | {"unit", "attempt", "end"}
            and set(pickup) == keys | {"staff", "reservation"})
    for key in ("boot", "controller", "ticks", "package"):
        require(type(pickup[key]) is type(deadline[key]) and pickup[key] == deadline[key])
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    require(deadline["boot"] == boot and deadline["attempt"] == pins.window.check(pins.attempt)
            and type(deadline["end"]) is int and deadline["end"] == pins.window.end)
    _owner(deadline["controller"], deadline["ticks"])
    for value in (deadline["package"], deadline["unit"], pickup["staff"], pickup["reservation"]):
        require(type(value) is str and re.fullmatch("[0-9a-f]{64}", value) and value != "0"*64)
    unit._trusted(unit.FRAGMENT.parent)
    unit._pinned(unit.FRAGMENT, deadline["unit"])
    for name in ("reserved", "installed"):
        unit._pinned(INSTALL / name, deadline["package"])
    row = _read(ROOT / "claimed")
    pid, ticks = row["pid"], row["ticks"]
    _owner(pid, ticks)
    require(pid not in excluded and pid != deadline["controller"])
    expected = {k: pickup[k] for k in ("package", "staff", "reservation", "boot")}
    require(row == dict(expected, pid=pid, ticks=ticks))
    require(_read(ROOT / "closed") == dict(pin=sha256(service._line(row)).hexdigest())
            and _read(STATE / "picked") == dict(reservation=pickup["reservation"]))
    seen = STATE / "seen"
    require(_read(seen) == dict(boot=boot, attempt=deadline["attempt"], package=deadline["package"],
                                plan=sha256(service._line(deadline)).hexdigest()))
    updated = seen.lstat().st_mtime_ns
    now = time.time_ns(), time.clock_gettime_ns(time.CLOCK_BOOTTIME), time.monotonic_ns()
    require(0 <= now[0] - updated < 4_000_000_000)
    offsets = []
    for value, key in zip(now, ("utc", "elapsed", "mono"), strict=True):
        require(type(pickup[key]) is type(deadline[key]) is int and 0 < pickup[key] <= deadline[key])
        offsets.append(value - deadline[key])
    budget = deadline["end"] * 10**9 - deadline["utc"]
    require(1170 * 10**9 <= budget <= 1200 * 10**9 and min(offsets) >= 0
            and max(offsets) - min(offsets) < 10**9 and max(offsets) < budget - 60 * 10**9)
    for path in (STAFF, STATE/"denied", STATE/"stop-claimed", STATE/"stop-confirmed", service._CONTROL/"withdraw"):
        unit._absent(path)
    return [pid, ticks, 0, 0]
