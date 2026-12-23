"""Independent controller only. No CLI or provider operation.

The external owner holds deployment and manager exclusion throughout.
claimed_idle must independently prove an exact spent start claim, the
original controller and installer gone, no timer or service invocation,
no queued activation, no provider use since reservation,
and complete link history (never created or exactly receipted and present).
No admission is possible before the guard runs. Any pickup requires the
separate active-guard reconciliation path, even when already closed.
no_enablement_links must cover both units and aliases across all manager roots.
Neither missing files nor current inactivity establish this historical fact.
cancel_claimed_once must atomically bind those proofs to an irreversible
withdrawal reservation. Any ambiguity after it requires manual reconciliation.
"""
import os
import stat
import json
import re

import install_expiry as stage
import package_expiry as expiry
import remove_expiry as inverse
import stage_unit as unit

_need = expiry._NEED


def inactive_pickup(owner):
    """Verify original public pickup evidence without requiring a live controller."""
    expiry._state()
    raw = expiry.service._record(expiry.STATE / "pickup")
    row = json.loads(raw)
    _need(type(row) is dict and raw == expiry.service._line(row) and set(row) == {
        "boot", "controller", "ticks", "utc", "elapsed", "mono", "staff", "package", "reservation"})
    _need(row["boot"] == expiry._boot() and row["staff"] == expiry.STAFF_SHA256
          and row["package"] == expiry.PACKAGE and type(row["reservation"]) is str
          and re.fullmatch("[0-9a-f]{64}", row["reservation"]) and row["reservation"] != "0"*64)
    _need(all(type(row[k]) is int and row[k] > 0
              for k in ("controller", "ticks", "utc", "elapsed", "mono"))
          and row["controller"] > 1 and owner.pickup_deadline_matches(row) is True)
    return row


def _proof(owner, row):
    _need(inactive_pickup(owner) == row)
    _need(owner.original_boot_custody(row) is True
          and owner.no_provider_use(row) is True
          and owner.no_outstanding_admission(row) is True)
    pickup = owner.staff_history(row)
    _need(type(pickup) is str and pickup == "never-admitted")
    return pickup


def _snapshot(owner, files, row):
    stage._prearm(owner, files)
    pickup = _proof(owner, row)
    paths = stage._paths(files)
    _need(owner.staged_exact(paths) is True and os.listdir(expiry.STATE) == ["pickup"])
    inverse._check(files)
    for path in (expiry.STATE, inverse._PATH, *paths):
        _need(owner.created_exact(path, path.lstat()) is True)
    for name in (inverse._TIMER, inverse._SERVICE):
        inverse._quiet(name)
        data = inverse._run("show", "--all", "--property=Names,DropInPaths,NeedDaemonReload", name)
        lines = data.decode("ascii").splitlines()
        _need(len(lines) == 3 and set(lines) == {"Names="+name, "DropInPaths=", "NeedDaemonReload=no"})
    link = stage._link()
    identity = None
    if not expiry._absent(link):
        info = link.lstat()
        _need(stat.S_ISLNK(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1
              and os.readlink(link) == str(expiry.UNITS / inverse._TIMER)
              and owner.created_exact(link, info) is True
              and owner.only_enablement_link(link) is True)
        identity = (info.st_dev, info.st_ino, info.st_ctime_ns)
    else:
        _need(owner.no_enablement_links() is True)
    _need(owner.claimed_idle(paths, row, identity) is True)
    return identity, pickup


def reconcile_claimed(owner, files):
    """Retire a complete stage only before any actual start. Never retry."""
    files = dict(files)
    stage._prearm(owner, files)
    row = inactive_pickup(owner)
    paths = stage._paths(files)
    identity, pickup = _snapshot(owner, files, row)
    _need(owner.cancel_claimed_once(paths, row, identity, pickup) is True)
    _need(_snapshot(owner, files, row) == (identity, pickup))
    expiry._claim("denied", b"held\n")
    link = stage._link()
    if identity is not None:
        info = link.lstat()
        _need((info.st_dev, info.st_ino, info.st_ctime_ns) == identity
              and owner.created_exact(link, info) is True)
        link.unlink()
        stage._sync(link.parent)
    unit._absent(link)
    _need(owner.no_enablement_links() is True)
    for name in (inverse._TIMER, inverse._SERVICE):
        inverse._quiet(name)
    for path in reversed(paths):
        unit._pinned(path, paths[path])
        _need(owner.created_exact(path, path.lstat()) is True)
        path.unlink()
        stage._sync(path.parent)
    inverse._PATH.rmdir()
    stage._sync(inverse._PATH.parent)
    inverse._run("daemon-reload")
    stage._unloaded()
    for path in (inverse._PATH, link, *paths):
        unit._absent(path)
    stage._prearm(owner, files)
    _need(_proof(owner, row) == pickup and owner.no_enablement_links() is True
          and set(os.listdir(expiry.STATE)) == {"pickup", "denied"}
          and expiry.service._record(expiry.STATE / "denied") == b"held\n"
          and owner.expiry_denied() is True)
    expiry._claim("claimed-retired", b"held\n")
    return True
