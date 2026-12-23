"""Single supervised state read. No CLI, password output or user-selected paths."""
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import re
import stat
import subprocess
import time

import stage_native as native
from stage_process import supervised
import stage_service as service
import stage_unit as unit

require = native.require
_STATE = Path("/etc/arcforge/platform/tofu-state/writer-restore.sops.yaml")
_AGE = Path("/etc/arcforge/secrets/sops/platform.agekey")
_TOOL = Path("/opt/platform-tools/bin/sops")
_DIGEST = "8041cead4833d1734c3ff94d44339c5e9765d616f4807a127622fb1a46af5310"


def _ciphertext():
    unit._trusted(_STATE.parent)
    require(stat.S_IMODE(_STATE.parent.stat().st_mode) == 0o700)
    fd = os.open(_STATE, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1
                and stat.S_IMODE(info.st_mode) == 0o600 and 0 < info.st_size <= 65536)
        data = os.read(fd, 65537)
        require(len(data) == info.st_size and native.digest(data) == _DIGEST)
        return data
    finally:
        os.close(fd)


def _open_once(data, output, pins, tool_digest):
    tool = _TOOL.resolve(strict=True)
    unit._trusted(tool.parent)
    unit._pinned(tool, tool_digest)
    unit._trusted(_AGE.parent)
    info = _AGE.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0
            and info.st_nlink == 1 and not info.st_mode & 0o077)
    # Only pinned ciphertext on stdin. No password in argv, environment or logs.
    with supervised(deadline_ns=pins.deadline_ns, end=pins.window.end) as enter:
        timeout = min(8., (pins.deadline_ns-time.monotonic_ns())/1e9,
                      pins.window.end-time.time())
        require(timeout > 0)
        result = subprocess.run([str(tool), "decrypt", "--input-type", "yaml", "--output-type",
                                 "yaml", "--extract", '["passphrase"]', "--filename-override", _STATE.name],
                                input=data, stdout=output, stderr=subprocess.DEVNULL,
                                env=dict(service._ENV, SOPS_AGE_KEY_FILE=str(_AGE)), cwd="/",
                                timeout=timeout, close_fds=True, preexec_fn=enter)
    require(result.returncode == 0)


@contextmanager
def unlock(execution, tool_digest):
    owner = native.INSTALLATION
    require(os.getresuid() == os.getresgid() == (0,)*3 and not os.getgroups()
            and len(os.listdir("/proc/self/task")) == 1 and owner is not None
            and owner.claimed and not owner.consumed and owner.plan is None
            and owner.attempt is execution.pins.attempt and owner.lock == native.locked()
            and "plan-claimed" in owner.journal.records and "qualified" in owner.journal.records
            and os.path.samestat(os.stat("/dev/null"), os.fstat(7)))
    pin = execution.pin
    owner._check()
    data = _ciphertext()
    with service._locked() as directory:
        unit._absent(service._CONTROL / "withdraw")
        require(execution.current(owner.attempt) is True)
        service._claim(directory, "state-read", service._line(dict(pin=pin, file=_DIGEST)))
    fd = os.memfd_create("writer-restore-state", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    try:
        os.fchmod(fd, 0o600)
        remaining = min(8., (execution.pins.deadline_ns-time.monotonic_ns())/1e9,
                        execution.pins.window.end-time.time())
        require(remaining > 0 and execution.current(owner.attempt) is True)
        _open_once(data, fd, execution.pins, tool_digest)
        fcntl.fcntl(fd, fcntl.F_ADD_SEALS, native.SEALS)
        require(re.fullmatch(b"[a-f0-9]{64}\\n?", os.pread(fd, 66, 0))
                and execution.current(owner.attempt) is True)
        saved = os.dup(7)
        try:
            os.dup2(fd, 7, inheritable=False)
            yield
        finally:
            try:
                os.dup2(saved, 7, inheritable=False)
            finally:
                os.close(saved)
    finally:
        os.close(fd)
