"""Root planner only. Hold the same stack and role locks as platform-tofu."""
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import stat
import subprocess

import stage_native as native
import stage_service as service
import stage_unit as unit

require = native.require


def _quiet():
    result = subprocess.run((*service._ARGS, "list-units", "--plain", "--no-legend",
                             "--type=service", "--state=active,activating,deactivating,reloading",
                             "platform-apply-writer-restore-*"),
                            check=True, timeout=2, cwd="/", env=service._ENV,
                            stdin=service._NULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    require(result.stdout.strip() == result.stderr.strip() == b"")


@contextmanager
def _lock(path, exclusive=False):
    fd = os.open(path, os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC | os.O_CREAT, 0o600)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1
                and not (info.st_mode & (0o077 if exclusive else 0o022)))
        # A contested window cannot be extended, queued or retried.
        fcntl.flock(fd, fcntl.LOCK_NB | (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH))
        require(os.path.samestat(path.lstat(), info))
        yield fd
        require(os.path.samestat(path.lstat(), info))
    finally:
        os.close(fd)


@contextmanager
def held():
    require(os.getresuid() == os.getresgid() == (0,)*3 and not os.getgroups()
            and len(os.listdir("/proc/self/task")) == 1)
    directory = native.LOCK.parent
    unit._trusted(directory)
    require(stat.S_IMODE(directory.lstat().st_mode) == 0o700)
    for fd in (7,8,9):
        require(not os.get_inheritable(fd) and os.path.samestat(os.stat("/dev/null"), os.fstat(fd)))
    with _lock(directory / "gateway-role.intent"):
        pass
    with _lock(native.LOCK, True) as stack, _lock(directory / "gateway-role.lock"):
        saved = fcntl.fcntl(9, fcntl.F_DUPFD_CLOEXEC, 10)
        try:
            os.dup2(stack, 9, inheritable=False)
            original = native.locked()
            _quiet()
            require(native.locked() == original)
            yield original
            require(native.locked() == original)
        finally:
            try:
                os.dup2(saved, 9, inheritable=False)
            finally:
                os.close(saved)
