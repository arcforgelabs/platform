"""Durable, single-use SQL reservations for the isolated issuer only.

Provision a private persistent directory under a protected parent. Never
recreate, clear or restore it from stale data after an uncertain result.
Neither the supervisor database nor the restore journal is an issuer store.
No replay, unlock, reconciliation or provisioning entry point.
"""
from contextlib import ExitStack, contextmanager
import os
from pathlib import Path
import pwd
import stat

from install_service import require
from supervised_install import canonical

ROOT = Path("/var/lib/writer-issuer")


def _uid():
    uid = pwd.getpwnam("writer-issuer").pw_uid
    require(uid > 0 and os.getuid() == os.geteuid() == uid)
    return uid


def _private(directory, uid):
    info = os.fstat(directory)
    require(ROOT.is_absolute() and ROOT.resolve(strict=True) == ROOT
            and os.path.samestat(info, ROOT.lstat()) and _uid() == uid
            and stat.S_ISDIR(info.st_mode) and info.st_uid == uid
            and stat.S_IMODE(info.st_mode) == 0o700)


def _append(directory, name, body, handles):
    fd = os.open(name, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
    handles.callback(os.close, fd)
    require(os.write(fd, body) == len(body))
    os.fsync(fd)
    os.fsync(directory)
    return fd


@contextmanager
def once(operation, run, evidence, recheck):
    """The exclusive names are independent of approval, plan and dispatch retries."""
    require(operation in ("create", "remove") and type(run) is int and run > 0)
    body = canonical(dict(operation=operation, run=run, evidence=evidence))
    uid = _uid()
    with ExitStack() as handles:
        directory = os.open(ROOT, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY)
        handles.callback(os.close, directory)
        _private(directory, uid)
        reservations = {}
        for name in ("operation-" + operation, "run-" + str(run)):
            reservations[name] = _append(directory, name, body, handles)

        def owned():
            # Reauthenticate the *same* live attempt after durable reservation.
            # Never infer current authority from a previous successful insert.
            require(recheck() is True)
            _private(directory, uid)
            for name, fd in reservations.items():
                st = os.fstat(fd)
                require(stat.S_ISREG(st.st_mode) and st.st_uid == uid and st.st_nlink == 1
                        and stat.S_IMODE(st.st_mode) == 0o600
                        and os.path.samestat(st, os.stat(name, dir_fd=directory, follow_symlinks=False))
                        and os.pread(fd, len(body) + 1, 0) == body)

        owned()
        yield
        owned()
        # Only after successful SQL and its independent post-check. All
        # exceptions leave both reservations in place, including fsync loss.
        _append(directory, "confirmed-" + operation, body, handles)
