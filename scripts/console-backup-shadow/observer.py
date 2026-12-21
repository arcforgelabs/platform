"""Console backup monitor. The caller supplies an isolated inspection adapter."""
import datetime as dt
import fcntl
import hashlib
import os
from pathlib import Path
import re
import tempfile
import time

PREFIX = "arcforge_console_shadow_"
FIELDS = ("backup_newest_timestamp_seconds", "restore_test_last_success_timestamp_seconds",
          "watch_last_run_timestamp_seconds", "restore_passed")
FILE = "console_shadow.prom"


class Refused(Exception):
    """A sanitized failure. Never log upstream payloads."""


def require(condition):
    if not condition:
        raise Refused("invalid observation")


def number(n):
    return type(n) is int and 0 <= n <= 2**53 - 1


def overdue(last, now, threshold):
    return last == 0 or now - last > threshold


def select_copy(answer, now):
    require(type(answer) is dict and set(answer) == {"backups"})
    rows = answer["backups"]
    require(type(rows) is list and len(rows) <= 7)
    seen = set()
    for row in rows:
        require(type(row) is dict and set(row) == {"object", "bytes", "uploaded", "key_id", "tables", "rows"})
        require(all(number(row[k]) for k in ("uploaded", "bytes", "tables", "rows")))
        require(row["bytes"] > 0 and row["tables"] > 0 and 0 < row["uploaded"] <= now * 1000)
        require(isinstance(row["key_id"], str) and re.fullmatch("[0-9a-f]{16}", row["key_id"]))
        name = row["object"]
        require(isinstance(name, str) and name not in seen)
        seen.add(name)
        try:
            stamp = dt.datetime.strptime(name.split("/")[-1], "%Y%m%dT%H%M%SZ.acpg")
        except ValueError:
            raise Refused("invalid backup reference") from None
        require(name == stamp.strftime("console/%Y/%m/%d/%Y%m%dT%H%M%SZ.acpg"))
        require(stamp.replace(tzinfo=dt.timezone.utc).timestamp() <= row["uploaded"] / 1000)
    return max(rows, key=lambda r: (r["uploaded"], r["object"]), default=None)


def check_result(row, answer):
    require(type(answer) is dict and set(answer) == {"object", "written", "match", "tables"})
    require(answer["object"] == row["object"] and answer["written"] is False and answer["match"] is True)
    tables = answer["tables"]
    # Later schema versions may introduce additional empty tables.
    require(type(tables) is list and row["tables"] <= len(tables) <= 4096)
    seen = set()
    total = 0
    for t in tables:
        require(type(t) is dict and set(t) == {"table", "backup", "postgres", "match"})
        name = t["table"]
        require(isinstance(name, str) and re.fullmatch("[a-z_][a-z0-9_]{0,62}", name) and name not in seen)
        seen.add(name)
        require(number(t["backup"]) and number(t["postgres"]))
        require(t["match"] is True and t["backup"] == t["postgres"])
        total += t["backup"]
    require(total == row["rows"])
    require(sum(t["backup"] > 0 for t in tables) <= row["tables"])


def previous(path, now):
    if not path.exists():
        return 0
    times = {}
    for line in path.read_text(encoding="ascii").splitlines():
        name, _, raw = line.partition(" ")
        require(name.startswith(PREFIX) and raw.isdecimal() and len(raw) <= 12)
        field = name[len(PREFIX):]
        require(field in FIELDS and field not in times)
        times[field] = int(raw)
    require(set(times) == set(FIELDS) and times[FIELDS[3]] in (0, 1))
    require(max(times[FIELDS[0]], times[FIELDS[1]]) <= times[FIELDS[2]] <= now)
    return times[FIELDS[1]]


def publish(path, newest, tested, now, passed):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=".check-", delete=False) as tmp:
        try:
            for key, value in zip(FIELDS, (newest, tested, now, int(passed)), strict=True):
                tmp.write(f"{PREFIX}{key} {value}\n")
            tmp.flush()
            os.fchmod(tmp.fileno(), 0o640)
            os.fsync(tmp.fileno())
            tmp.close()
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def observe(directory, adapter, clock=time.time):
    """One pass in a private directory. None from listing means unconfirmed/off."""
    path = Path(directory) / FILE
    with (path.parent / ".observer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        answer = adapter.list_copies()
        if answer is None:
            return {"result": "unavailable"}
        observed = clock()
        now = int(observed)
        tested = previous(path, now)
        row = select_copy(answer, observed)
        newest = row["uploaded"] // 1000 if row else 0
        # Publish freshness before the slow test. No stale success on failure.
        publish(path, newest, tested, now, False)
        if not row:
            return {"result": "empty", "checked": now}
        request = {"object": row["object"], "write": False}
        receipt = {"checked": now, "uploaded_ms": row["uploaded"],
                   "reference_sha256": hashlib.sha256(row["object"].encode()).hexdigest()}
        try:
            check_result(row, adapter.test_copy(request))
        except (Refused, TimeoutError):
            return dict(receipt, result="test_failed")
        publish(path, newest, now, now, True)
        return dict(receipt, result="passed")
