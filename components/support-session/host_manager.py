"""Machine-local lifecycle for an independently authorized Staff job.

Internal library only. The trusted caller owns the reservation, authenticated
lease publisher and operator transport. This module never issues grants,
enrolls a user, installs a key or accepts commands from the network.
"""

from contextlib import contextmanager
from dataclasses import dataclass
import fcntl
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import time

import staff_terminal as terminal


STATE = terminal.JOBS
PIN = Path("/run/arc-support-host/host-instance")


def now():
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def scope_name(job):
    if not isinstance(job, str) or not re.fullmatch(r"maintenance-[a-z0-9]{12,32}", job):
        raise ValueError("invalid reservation")
    return job


@dataclass(frozen=True)
class Permit:
    """Returned only by the trusted local reservation reader."""
    job: str
    instance: bytes
    boot: bytes
    decision_sha256: str
    admit_before_ns: int
    hard_stop_ns: int


@dataclass(frozen=True)
class Observation:
    job: str
    applied: bool
    terminal_active: bool
    guard_active: bool
    sealed: bool

    @property
    def stopped(self):
        return self.sealed and not (self.applied or self.terminal_active or self.guard_active)


def units(job):
    name = scope_name(job)
    return ("arc-staff-terminal@" + name + ".service", "arc-support-lease@" + name + ".service")


def systemctl(*args):
    result = subprocess.run(
        ["/usr/bin/systemctl", "--no-pager", "--no-ask-password", *args],
        env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C"},
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        timeout=12, check=True)
    return result.stdout.decode("ascii")


def active(unit):
    output = systemctl("show", "--property=Id,LoadState,ActiveState,SubState,MainPID,ControlPID,Job,ControlGroup",
                       "--all", unit)
    fields = dict(line.split("=", 1) for line in output.splitlines())
    if fields["Id"] != unit or fields["LoadState"] != "loaded" or fields["Job"]:
        raise RuntimeError("unit state unverified")
    if (fields["ActiveState"] == "active" and fields["SubState"] == "running"
            and int(fields["MainPID"]) > 0 and fields["ControlGroup"]):
        return True
    if (fields["ActiveState"] == "inactive" and fields["SubState"] == "dead"
            and fields["MainPID"] == fields["ControlPID"] == "0" and not fields["ControlGroup"]):
        return False
    raise RuntimeError("unit transition unverified")


def present(path):
    try:
        path.lstat()
        return True
    except FileNotFoundError:
        return False


@contextmanager
def exclusive():
    # Lock the directory itself. A process crash releases the lock but leaves
    # the durable reservation in place for reconciliation.
    terminal.trusted_directory(STATE.parent)
    terminal.trusted_directory(STATE)
    fd = os.open(STATE, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        if os.fstat(fd).st_mode & 0o077:
            raise ValueError("private job directory required")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield fd
    finally:
        os.close(fd)


def mark(path, fd):
    path.touch(mode=0o600, exist_ok=False)
    os.fsync(fd)


def boot_id(raw):
    if (not re.fullmatch(rb"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", raw)
            or raw == b"00000000-0000-0000-0000-000000000000"):
        raise ValueError("invalid boot record")
    return raw


def pending_owner():
    path = STATE / "pending"
    if not present(path):
        return None
    name, boot = terminal.record(path, private=True).split()
    boot_id(boot)
    job = scope_name(name.decode("ascii"))
    if not os.path.samestat(path.lstat(), (STATE / (job + ".intent")).lstat()):
        raise ValueError("unverified pending owner")
    return job


def persist(path, data, fd):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    os.fsync(fd)


def same_owner(job):
    marker = STATE / (job + ".claim")
    current = STATE / "active"
    return present(marker) and present(current) and os.path.samestat(marker.lstat(), current.lstat())


def check_admission(job, permit):
    if (type(permit) is not Permit or permit.job != job
            or type(permit.admit_before_ns) is not int or type(permit.hard_stop_ns) is not int):
        raise ValueError("missing job decision")
    scope = terminal.ROOT / job
    for folder in (terminal.ROOT, scope, terminal.ENROLLED.parent, PIN.parent):
        terminal.trusted_directory(folder)
    boot = terminal.BOOT.read_bytes().strip()
    if (boot != permit.boot or terminal.record(PIN, private=True) != permit.instance + b" " + boot + b"\n"):
        raise ValueError("machine changed")
    public = terminal.record(terminal.ENROLLED)
    host, operator = terminal.local_identity(permit.instance, public)
    terminal.check_machine(host, permit.instance, boot)
    lease = terminal.record(scope / "lease")
    decision = terminal.record(scope / "staff")
    tick = now()
    terminal.binding(job, permit.instance, boot, public, lease, terminal.record(scope / "applied"),
                     decision, tick, host, operator)
    if (hashlib.sha256(decision).hexdigest() != permit.decision_sha256
            or int(lease.split()[-1]) != permit.hard_stop_ns
            or not tick < permit.admit_before_ns <= permit.hard_stop_ns
            or not stat.S_ISSOCK((scope / "in").lstat().st_mode)
            or not stat.S_ISREG((scope / "started").lstat().st_mode)):
        raise ValueError("decision or publisher changed")


def runtime(job, after_reboot):
    scope = terminal.ROOT / job
    if after_reboot:
        owner, previous = terminal.record(STATE / (job + ".intent"), private=True).split()
        current = boot_id(terminal.BOOT.read_bytes().strip())
        if owner != job.encode("ascii") or boot_id(previous) == current:
            raise ValueError("boot change unverified")
        if not present(terminal.ROOT):
            return None
    terminal.trusted_directory(terminal.ROOT)
    if after_reboot and not present(scope):
        return None
    terminal.trusted_directory(scope)
    return scope


def observe(job, *, after_reboot=False):
    connection, guard = units(job)
    terminal_active = active(connection)
    guard_active = active(guard)
    scope = runtime(job, after_reboot)
    return Observation(job, scope is not None and present(scope / "applied"),
                       terminal_active, guard_active, present(STATE / (job + ".sealed")))


def _close(job, fd, after_reboot=False):
    connection, guard = units(job)
    sealed = STATE / (job + ".sealed")
    try:
        if not present(sealed):
            mark(sealed, fd)
        else:
            os.fsync(fd)
    finally:
        try:
            scope = runtime(job, after_reboot)
            if scope is not None:
                (scope / "applied").unlink(missing_ok=True)
        finally:
            try:
                systemctl("stop", connection)
            finally:
                systemctl("stop", guard)
    report = observe(job, after_reboot=after_reboot)
    if not report.stopped:
        raise RuntimeError("local shutdown unverified")
    if same_owner(job):
        (STATE / "active").unlink()
        os.fsync(fd)
    if pending_owner() == job:
        (STATE / "pending").unlink()
        os.fsync(fd)
    return report


def close(job, *, after_reboot=False):
    """Trusted supervisor only. Never clears a different job's reservation."""
    scope_name(job)
    with exclusive() as fd:
        if pending_owner() not in (None, job):
            raise ValueError("another reservation pending")
        if present(STATE / "active") and not same_owner(job):
            raise ValueError("wrong reservation")
        if (after_reboot and pending_owner() != job and not same_owner(job)
                and not present(STATE / (job + ".sealed"))):
            raise ValueError("no reboot record")
        return _close(job, fd, after_reboot)


def start(job, reservation):
    """Consume one already reserved job. Caller must reconcile on any exception."""
    connection, guard = units(job)
    with exclusive() as fd:
        claim = STATE / (job + ".claim")
        if (present(STATE / "pending") or present(STATE / "active")
                or present(STATE / (job + ".sealed")) or present(claim)):
            raise ValueError("occupied or sealed")
        permit = reservation(job)
        if type(permit) is not Permit or permit.job != job:
            raise ValueError("unconfirmed owner")
        try:
            intent = STATE / (job + ".intent")
            boot = boot_id(terminal.BOOT.read_bytes().strip())
            persist(intent, job.encode("ascii") + b" " + boot, fd)
            os.link(intent, STATE / "pending", follow_symlinks=False)
            os.fsync(fd)
            check_admission(job, permit)
            if active(connection) or not active(guard):
                raise ValueError("unexpected supervised state")
            data = permit.boot + b" " + (
                f"{permit.decision_sha256} {permit.admit_before_ns} {permit.hard_stop_ns}\n"
            ).encode("ascii")
            persist(claim, data, fd)
            os.link(claim, STATE / "active", follow_symlinks=False)
            os.fsync(fd)
            if reservation(job) != permit:
                raise ValueError("reservation changed")
            check_admission(job, permit)
            systemctl("start", connection)
            report = observe(job)
            if (not report.applied or not report.guard_active or not report.terminal_active
                    or report.sealed or reservation(job) != permit or now() >= permit.admit_before_ns):
                raise RuntimeError("startup unverified")
            return report
        except BaseException:
            _close(job, fd)
            raise
