"""Exchange one nonsecret attempt between root Staff and the fixed systemd unit."""
import hashlib
import json
import os
from pathlib import Path
import time

from stage_custody import Window
from stage_owner import Attempt
import stage_service as service
import stage_unit as unit

require = service._need


def record(window, attempt, issued):
    require(type(window) is Window and type(attempt) is Attempt and type(issued) is int
            and issued > 0 and 1170 <= window.end - window.start <= 1200)
    pin = window.check(attempt)
    data = service._line(dict(pin=pin, issued=issued, window=vars(window), attempt=vars(attempt)))
    require(len(data) < 1024)
    return data


def _parse(data, source, bundle, uid):
    row = json.loads(data)
    window = Window(**row["window"])
    attempt = Attempt(**row["attempt"])
    issued = row["issued"]
    require(record(window, attempt, issued) == data
            and (window.source, window.digest, window.uid) == (source, bundle, uid)
            and 0 <= time.monotonic_ns() - issued < 20_000_000_000
            and time.time() + 1170 <= window.end)
    return window, attempt


def reserved_once(source, bundle):
    """The isolated launcher supplies reviewed constants, never command arguments."""
    from stage_launch import accounts
    require(os.getresuid() == os.getresgid() == (0, 0, 0) and not os.getgroups()
            and os.getppid() == 1 and os.getpid() > 1
            and Path("/proc/self/cgroup").read_text() == "0::/system.slice/writerstage.service\n")
    unit._host()
    uid = accounts()["watch"][0]
    # Type=exec returns to the Staff process after exec, before Python runs.
    # Its descriptor lock can still be held briefly while systemctl returns.
    with service._locked(withdrawing=True) as fd:
        require(os.listdir(fd) == ["start"] and not os.listdir(unit.HOLD))
        data = service._record(service._CONTROL / "start")
        window, attempt = _parse(data, source, bundle, uid)
        state = unit._manager()
        require(state["ActiveState"] == "active" and state["SubState"] == "running"
                and state["MainPID"] == str(os.getpid()) and state["NeedDaemonReload"] == "no"
                and state["FragmentPath"] == str(unit.FRAGMENT) and state["DropInPaths"] == "")
        service._claim(fd, "launcher", service._line(dict(
            pid=os.getpid(), start=hashlib.sha256(data).hexdigest())))
        require(service._record(service._CONTROL / "start") == data)
        return _parse(data, source, bundle, uid)
