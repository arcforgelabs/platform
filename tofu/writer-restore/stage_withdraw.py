"""One-shot package inverse run from a separate protected root release.

The fixed root entry point supplies all arguments, never operator input.
First withdraw Staff admission and independently call stage_service.withdraw
even on failed setup. Never load the verifier from the package being removed.
The caller keeps the deployment/account lock throughout, including readback.
The independently provisioned authority must implement literal True checks:

* owns(local, files) checks exclusive inverse ownership and complete committed
  installation receipts for this window, fragment, accounts, directories and
  files. A supplied list or matching disk contents alone cannot establish this.
* staff_denied() checks actual withdrawal of the setup command and Staff route.
* retire_once(role, uid, gid) retires only the receipted local user and matching
  group under the account lock, without force, home deletion or UID reuse.

Missing evidence leaves the mask and holds intact for independent reconciliation.
Any post-claim failure is unresolved. Never resume deletion or service execution.
Local success does not certify provider cleanup, credential denial or purchase.
"""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import stat

import stage_service as service
import stage_unit as unit


LIB = Path("/usr/lib/writerstage")
SCRATCH = Path("/run/writerstage-broker")
_need = service._need


def _masked(authority):
    _need(service._record(service._CONTROL / "withdraw") == b"held\n")
    unit._trusted(unit.FRAGMENT.parent)
    info = unit.FRAGMENT.lstat()
    _need(stat.S_ISLNK(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1
          and os.readlink(unit.FRAGMENT) == "/dev/null")
    unit._effective(unit._manager(), True)
    _need(authority.staff_denied() is True)


def _hold(digest):
    if digest is None:
        # Only an unstarted installation can lack an observed hold.
        for name in ("start", "launcher", "observed"):
            unit._absent(service._CONTROL / name)
        _need(not os.listdir(unit.HOLD))
        return
    _need(re.fullmatch("[a-f0-9]{64}", digest))
    start = json.loads(service._record(service._CONTROL / "start"))
    _need(service._record(service._CONTROL / "observed") ==
          service._line(dict(hold=digest, pin=start["pin"])))
    marker, = {"empty", "cutoff-empty"}.intersection(os.listdir(unit.HOLD))
    for name in ("hold", marker):
        unit._pinned(unit.HOLD / name, digest)


def _manifest(local, files):
    import stage_sdk
    wheels = {p.name: d for p, (_, d) in files.items() if p.parent == LIB and p.suffix == ".whl"}
    _need(not wheels or wheels == stage_sdk.PINS)
    entries = {}
    for path, (mode, digest) in files.items():
        _need(isinstance(path, Path) and path.parent in (unit.BASE, LIB)
              and mode == 0o644 and re.fullmatch("[a-f0-9]{64}", digest))
        if path.parent == unit.BASE:
            entries[path.name] = digest
        else:
            _need(path.name in wheels or path.name in ("prepare-bundle.py", "install-recovery.py") or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*\.py", path.name))
    _need(entries == local.entry_hashes and set(entries) == {"launch", *unit.ROLES}
          and len(files) > len(entries) and re.fullmatch("[a-f0-9]{64}", local.unit_sha256))


def _mount(fd):
    value, = [s.split()[1] for s in Path(f"/proc/self/fdinfo/{fd}").read_text().splitlines()
              if s.startswith("mnt_id:")]
    return int(value)


def _identity(fd):
    info = os.fstat(fd)
    return info.st_dev, info.st_ino, info.st_ctime_ns


def _check_file(fd, name, expected):
    info = os.stat(name, dir_fd=fd, follow_symlinks=False)
    _need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
          and info.st_uid == info.st_gid == 0 and stat.S_IMODE(info.st_mode) == expected[0])
    raw = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(raw, "rb") as stream:
        ref = _identity(raw)
        _need(ref == (info.st_dev, info.st_ino, info.st_ctime_ns)
              and _mount(raw) == _mount(fd)
              and hashlib.file_digest(stream, "sha256").hexdigest() == expected[1]
              and ref == _identity(raw))
        return ref


def _inventory(stack, local, files):
    inventory = []
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
    for path in (unit.BASE, LIB, SCRATCH):
        unit._trusted(path.parent)
        parent = os.open(path.parent, flags)
        stack.callback(os.close, parent)
        fd = os.open(path.name, flags, dir_fd=parent)
        stack.callback(os.close, fd)
        info = os.fstat(fd)
        expected = ((local.worker_uids["broker"], local.worker_gids["broker"], 0o700)
                    if path == SCRATCH else (0, 0, 0o755))
        _need((info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == expected
              and _mount(parent) == _mount(fd))
        names = sorted(p.name for p in files if p.parent == path)
        _need(sorted(os.listdir(fd)) == names)
        refs = {name: _check_file(fd, name, files[path / name]) for name in names}
        inventory.append((path, parent, fd, refs))
    return inventory


def _erase(inventory, files):
    for path, parent, fd, refs in inventory:
        _need(sorted(os.listdir(fd)) == sorted(refs))
        for name, ref in refs.items():
            _need(_check_file(fd, name, files[path / name]) == ref)
            os.unlink(name, dir_fd=fd)
        os.fsync(fd)
        _need(os.path.samestat(os.fstat(fd), os.stat(path.name, dir_fd=parent,
                                                     follow_symlinks=False)))
        os.rmdir(path.name, dir_fd=parent)
        os.fsync(parent)


def _claim(local, digest):
    return service._line(dict(unit=local.unit_sha256, hold=digest))


def remove(local, files, authority, hold_sha256):
    """Require stop, persistent mask, live denial and full ownership before deletion."""
    _need(service._root() is local)
    files = dict(files)
    _manifest(local, files)
    uids, gids = local.worker_uids, local.worker_gids
    with service._locked() as control:
        _masked(authority)
        unit._absent(service._CONTROL / "inverse")
        unit._absent(service._CONTROL / "retired")
        _need(authority.owns(local, files) is True)
        _need(unit.stopped(uids, gids) is True)
        _hold(hold_sha256)
        for user in pwd.getpwall():
            if user.pw_gid in gids.values() or user.pw_uid in uids.values():
                _need(any((user.pw_name, user.pw_uid, user.pw_gid) ==
                          ("writer-stage-" + role, uids[role], gids[role]) for role in unit.ROLES))
        with ExitStack() as stack:
            inventory = _inventory(stack, local, files)
            _masked(authority)
            service._claim(control, "inverse", _claim(local, hold_sha256))
            _erase(inventory, files)
        for role in unit.ROLES:
            unit._quiet(uids, gids)
            unit._locked(role, uids[role], gids[role])
            _need(authority.retire_once(role, uids[role], gids[role]) is True)
        unit._retired(uids, gids)
        service._claim(control, "retired", _claim(local, hold_sha256))
    return verified(local, authority, hold_sha256)


def verified(local, authority, hold_sha256):
    """Fresh local denial check. None is valid only when setup never started."""
    _need(service._root() is local)
    with service._locked():
        _masked(authority)
        _need(service._record(service._CONTROL / "inverse") ==
              service._record(service._CONTROL / "retired") == _claim(local, hold_sha256))
        unit._host()
        _hold(hold_sha256)
        for path in (unit.BASE, LIB, SCRATCH):
            unit._trusted(path.parent)
            unit._absent(path)
        unit._quiet(local.worker_uids, local.worker_gids)
        unit._retired(local.worker_uids, local.worker_gids)
        _masked(authority)
    return hold_sha256 is None or service.verified(hold_sha256) is True
