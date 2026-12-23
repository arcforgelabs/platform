"""Root deployment component only. No arguments from operators or service processes."""
from hashlib import sha256
import os
import stat
import time

import package_expiry as x
import remove_expiry as inverse
import stage_unit as unit

_need = x._NEED


def _sync(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _create(path, body):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        _need("system.posix_acl_access" not in os.listxattr(fd))
        _need(stream.write(body) == len(body))
        stream.flush()
        os.fchmod(fd, 0o644)
        os.fsync(fd)
    _sync(path.parent)
    unit._pinned(path, sha256(body).hexdigest())


def _paths(files):
    _need(set(files) == inverse._FILES)
    return {**{inverse._PATH / k: v for k,v in sorted(files.items())},
            x.UNITS / inverse._SERVICE: x.EXPIRY, x.UNITS / inverse._TIMER: x.TIMER}


def _link():
    return x.UNITS / "timers.target.wants" / inverse._TIMER


def _prearm(owner, files):
    x._pins()
    _need(os.getresuid() == os.getresgid() == (0,)*3 and owner.owns_expiry(files) is True)
    _need(owner.staff_denied() is True and owner.no_pending_dispatch() is True
          and owner.no_provider_access() is True)
    for parent in (x.UNITS, _link().parent, inverse._PATH.parent, x.STATE.parent):
        unit._trusted(parent)
    for path in (x.STAFF, unit.FRAGMENT, unit.GROUP, x.service._CONTROL):
        unit._absent(path)


def _unloaded():
    for name in (inverse._TIMER, inverse._SERVICE):
        row = inverse._state(name)
        _need(row["LoadState"] == "not-found" and row["ActiveState"] == "inactive"
              and not row.get("Job") and not row.get("FragmentPath"))


def stage(owner, files, contents):
    """Stage inactive files only after an exclusive external reservation."""
    files, contents = dict(files), dict(contents)
    _prearm(owner, files)
    paths = _paths(files)
    _need({p:sha256(b).hexdigest() for p,b in contents.items()} == paths)
    for path in (inverse._PATH, x.STATE, _link(), *paths):
        unit._absent(path)
    _unloaded()
    _need(owner.reserve_once(paths) is True)
    for folder in (x.STATE, inverse._PATH):
        folder.mkdir(mode=0o700)
        _sync(folder.parent)
        _need(not os.listxattr(folder) and stat.S_IMODE(folder.lstat().st_mode)==0o700)
        _need(owner.created(folder, folder.lstat()) is True)
    for path in paths:
        _create(path, contents[path])
        _need(owner.created(path, path.lstat()) is True)
    inverse._check(files)
    inverse._run("daemon-reload")
    for name in (inverse._TIMER, inverse._SERVICE):
        inverse._quiet(name)
    _prearm(owner, files)
    _need(owner.staged(paths) is True)
    return True


def start_guard(owner, files, reservation):
    """Only after a sealed stage receipt. A start claim is never replayable."""
    files = dict(files)
    _prearm(owner, files)
    _need(owner.staged_exact(_paths(files)) is True)
    inverse._check(files)
    for name in (inverse._TIMER, inverse._SERVICE):
        inverse._quiet(name)
    unit._absent(_link())
    x.prepare_pickup(reservation)
    _need(owner.pickup_deadline_matches(x._pickup_record()[0]) is True)
    _need(owner.commit_start_once() is True)
    os.symlink(str(x.UNITS / inverse._TIMER), _link())
    _sync(_link().parent)
    _need(owner.created(_link(), _link().lstat()) is True)
    inverse._run("daemon-reload")
    _need(owner.only_enablement_link(_link()) is True)
    inverse._run("start", inverse._TIMER)
    end = time.monotonic() + 4
    while x._absent(x.STATE / "watching"):
        _need(time.monotonic() < end)
        time.sleep(0.05)
    _need(x.guarded(reservation) is True)
    return True


def start_timer(owner, files, local):
    """Keep the same timer running. Never publish Staff without the guard."""
    files = dict(files)
    _prearm(owner, files)
    _need(owner.staged_exact(_paths(files)) is True)
    inverse._check(files)
    _need(owner.pickup_closed(local) is True)
    _need(x.guarded(local.reservation) is True)
    _need(x.arm(local) is True)
    inverse._links(owner)
    end = time.monotonic() + 4
    while x._absent(x.STATE / "seen"):
        _need(time.monotonic() < end)
        time.sleep(0.05)
    _need(x.admitted(local) is True)
    return True


def reconcile_before_start(owner, files):
    """Never use after a start claim, boot change, uncertain ownership or provider access."""
    from claimed_expiry import inactive_pickup, _proof
    files = dict(files)
    _prearm(owner, files)
    paths = _paths(files)
    _need(owner.original_boot_unstarted(paths) is True)
    for name in (inverse._TIMER, inverse._SERVICE):
        row = inverse._state(name)
        _need(row["ActiveState"]=="inactive" and not row.get("Job")
              and row["LoadState"] in ("not-found","loaded"))
        if row["LoadState"] == "loaded":
            inverse._quiet(name)
            data = inverse._run("show", "--all", "--property=Names,DropInPaths", name)
            lines = data.decode("ascii").splitlines()
            _need(len(lines) == 2 and set(lines) == {"Names="+name,"DropInPaths="})
        else:
            _need(not row.get("FragmentPath"))
    pickup = None
    if not x._absent(x.STATE):
        _need(owner.created_exact(x.STATE, x.STATE.lstat()) is True)
        x._state()
        _need(set(os.listdir(x.STATE)) <= {"pickup"})
        if not x._absent(x.STATE/"pickup"):
            pickup = inactive_pickup(owner)
            _proof(owner, pickup)
    if not x._absent(inverse._PATH):
        unit._trusted(inverse._PATH)
        _need(set(os.listdir(inverse._PATH)) <= inverse._FILES)
        _need(owner.created_exact(inverse._PATH, inverse._PATH.lstat()) is True)
    current = [p for p in paths if not x._absent(p)]
    for path in current:
        unit._pinned(path, paths[path])
        _need(owner.created_exact(path, path.lstat()) is True)
    unit._absent(_link())
    _need(owner.no_enablement_links() is True)
    _need(owner.cancel_unstarted_once(paths) is True)
    unit._absent(_link())
    _need(owner.no_enablement_links() is True)
    if pickup is not None:
        _need(os.listdir(x.STATE) == ["pickup"])
        _proof(owner, pickup)
    for path in reversed(current):
        unit._pinned(path, paths[path])
        _need(owner.created_exact(path, path.lstat()) is True)
        path.unlink()
        _sync(path.parent)
    if not x._absent(inverse._PATH):
        inverse._PATH.rmdir()
        _sync(inverse._PATH.parent)
    inverse._run("daemon-reload")
    _unloaded()
    for path in (inverse._PATH, _link(), *paths):
        unit._absent(path)
    _prearm(owner, files)
    _need(owner.no_enablement_links() is True and owner.expiry_denied() is True)
    return True
