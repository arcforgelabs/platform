"""Disabled recovery package. Only an independent pinned deployment may call this."""
from hashlib import sha256
import ctypes
import os
from pathlib import Path
import pwd
import re
import runpy
import subprocess

import stage_entries
import stage_service as service
import stage_unit as unit
import stage_withdraw as inverse

RECEIPTS = Path("/var/lib/writerstage-install")
RESERVE = Path("/var/lib/platform-writer-stage")
_need = service._need


def build(wheel_dir=None):
    """Offline only, in the reviewed source tree. Never read checkout code as root on target."""
    here = Path(__file__).resolve().parent
    files = {unit.BASE / name: data for name, data in stage_entries.entries().items()}
    if wheel_dir is not None:
        import stage_sdk
        files.update(stage_sdk.wheels(wheel_dir))
    for path in sorted(here.glob("stage_*.py")):
        if path.name not in ("stage_package.py", "stage_withdraw.py"):
            files[inverse.LIB / path.name] = path.read_bytes()
    files[inverse.LIB / "fence_socket.py"] = (
        here.parents[1] / "scripts/runner-canary/fence_socket.py").read_bytes()
    files[inverse.LIB / "install-recovery.py"] = (here / "install-recovery.py").read_bytes()
    body = runpy.run_path(str(here / "prepare-bundle.py"))["payload"]()
    files[inverse.LIB / "prepare-bundle.py"] = b"def payload():\n    return " + repr(body).encode("ascii") + b"\n"
    return (here / "writerstage.service.in").read_bytes(), files


def manifest(files):
    return {p: (0o644, sha256(data).hexdigest()) for p, data in files.items()}


def _receipt(local, files):
    inverse._manifest(local, files)
    return service._line(dict(unit=local.unit_sha256, uids=local.worker_uids,
                              gids=local.worker_gids, files={str(p): v for p, v in files.items()}))


def _sync(path):
    fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _directory(path, mode, uid=0, gid=0):
    path.mkdir(mode=0o700)
    fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        _need(not set(os.listxattr(fd)).intersection(("system.posix_acl_access", "system.posix_acl_default")))
        os.fchmod(fd, mode)
        os.fchown(fd, uid, gid)
        os.fsync(fd)
    finally:
        os.close(fd)
    _sync(path.parent)


def _write(path, body, mode=0o600):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        _need("system.posix_acl_access" not in os.listxattr(fd))
        _need(stream.write(body) == len(body))
        stream.flush()
        os.fchmod(fd, mode)
        os.fsync(fd)
    _sync(path.parent)
    unit._pinned(path, sha256(body).hexdigest())


def _run(*argv):
    subprocess.run(argv, check=True, timeout=10, cwd="/", env=service._ENV,
                   stdin=service._NULL, stdout=service._NULL, stderr=service._NULL)


def _account(role, uid, gid):
    name = "writer-stage-" + role
    _run("/usr/sbin/groupadd", "--system", "--gid", str(gid), name)
    _run("/usr/sbin/useradd", "--system", "--no-create-home", "--home-dir", "/nonexistent",
         "--shell", "/usr/sbin/nologin", "--uid", str(uid), "--gid", str(gid),
         "--no-user-group", "--no-log-init", "--password", "!", name)
    unit._locked(role, uid, gid)


def retire_once(role, uid, gid):
    """Under the independent account lock after full receipt and quiet checks."""
    local = service._root()
    _need(role in unit.ROLES and (uid, gid) == (local.worker_uids[role], local.worker_gids[role]))
    unit._locked(role, uid, gid)
    name = "writer-stage-" + role
    _need(pwd.getpwnam(name).pw_gid == gid)
    _run("/usr/sbin/userdel", name)
    # userdel may already have removed the same-name private group.
    import grp
    try:
        group = grp.getgrnam(name)
    except KeyError:
        pass
    else:
        _need(group.gr_gid == gid and not group.gr_mem)
        _run("/usr/sbin/groupdel", name)
    return True


def _ready(local, files):
    unit._reserved(local.worker_uids, local.worker_gids)
    from contextlib import ExitStack
    with ExitStack() as stack:
        inverse._inventory(stack, local, files)
    _need(unit.admit(local.unit_sha256, local.entry_hashes, local.worker_uids,
                     local.worker_gids) is True)


def _proof(local, files):
    return sha256(_receipt(local, files)).hexdigest()


def installed(local, files):
    """Verify protected receipts again after withdrawal, before erasing package files."""
    unit._trusted(RECEIPTS)
    digest = _proof(local, files)
    _need(digest == local.package_sha256)
    for name in ("reserved", "installed"):
        unit._pinned(RECEIPTS / name, digest)
    for role in unit.ROLES:
        _need(service._record(RECEIPTS / role) == service._line([local.worker_uids[role], local.worker_gids[role]]))
    return True


def install(local, fragment, contents, authority):
    """Caller holds deployment/account locks and independent cutoff through withdrawal."""
    _need(service._root() is local and type(fragment) is bytes
          and sha256(fragment).hexdigest() == local.unit_sha256)
    import stage_sdk
    contents = dict(contents)
    _need(all(inverse.LIB / name in contents for name in stage_sdk.PINS))
    _need(all(type(data) is bytes and data for data in contents.values()))
    files = manifest(contents)
    receipt = _receipt(local, files)
    pin = sha256(receipt).hexdigest()
    _need(re.fullmatch("[0-9a-f]{64}", local.package_sha256) and pin == local.package_sha256)
    uids, gids = local.worker_uids, local.worker_gids
    _need(all(1 <= n < 1000 for n in (*uids.values(), *gids.values())))
    for path in (RECEIPTS, RESERVE, unit.HOLD, service._CONTROL, unit.BASE, inverse.LIB,
                 inverse.SCRATCH, unit.FRAGMENT):
        unit._trusted(path.parent)
        unit._absent(path)
    unit._retired(uids, gids)
    _need(all(u.pw_gid not in gids.values() and u.pw_uid not in uids.values() for u in pwd.getpwall()))
    unit._quiet(uids, gids)
    state = unit._manager()
    _need(state.get("LoadState") == "not-found" and not state.get("FragmentPath")
          and all(state.get(k) == v for k, v in unit._QUIET.items()))
    _need(authority.staff_denied() is True and authority.armed(pin) is True)
    _directory(RECEIPTS, 0o700)
    _write(RECEIPTS / "reserved", receipt)
    for path in (service._CONTROL, unit.HOLD, RESERVE):
        _directory(path, 0o700)
    unit._host()
    for role in unit.ROLES:
        _need(authority.armed(pin) is True)
        _account(role, uids[role], gids[role])
        _write(RECEIPTS / role, service._line([uids[role], gids[role]]))
    unit._reserved(uids, gids)
    _directory(inverse.SCRATCH, 0o700, uids["broker"], gids["broker"])
    for path in (unit.BASE, inverse.LIB):
        _directory(path, 0o755)
    for path, data in contents.items():
        _write(path, data, 0o644)
    with service._locked():
        _need(not os.listdir(service._CONTROL) and authority.staff_denied() is True
              and authority.armed(pin) is True)
        _publish(fragment)
        _run(*service._ARGS, "daemon-reload")
        _ready(local, files)
        _need(authority.armed(pin) is True and authority.staff_denied() is True)
        _write(RECEIPTS / "installed", receipt)
    return installed(local, files)


def _publish(fragment):
    temp = unit.FRAGMENT.with_name(".writerstage-pending")
    _write(temp, fragment, 0o644)
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    # AT_FDCWD, RENAME_NOREPLACE. A concurrent mask must win.
    _need(rename(-100, os.fsencode(temp), -100, os.fsencode(unit.FRAGMENT), 1) == 0)
    unit._pinned(unit.FRAGMENT, sha256(fragment).hexdigest())
    _sync(unit.FRAGMENT.parent)
