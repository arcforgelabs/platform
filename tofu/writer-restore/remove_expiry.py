"""Withdrawal by the independent controller only. Never load from the files being withdrawn."""
from contextlib import ExitStack
from pathlib import Path
import os
import stat
import time
import subprocess

import package_expiry as expiry
import stage_service as service
import stage_unit as unit
import stage_withdraw as withdrawal

_need = service._need
_PATH = Path("/usr/libexec/writerstage-expiry")
_FILES = {"withdraw", "package_expiry.py", "stage_service.py", "stage_unit.py"}
_TIMER = "writerstage-expiry.timer"
_SERVICE = "writerstage-expiry.service"


def _run(*args):
    return subprocess.run((*service._ARGS,*args), check=True, stdin=service._NULL, stderr=service._NULL,
                          stdout=subprocess.PIPE, timeout=10, cwd="/", env=service._ENV).stdout


def _state(name):
    data = _run("show", "--property=ActiveState,LoadState,SubState,MainPID,ControlPID,Job,FragmentPath",
                "--all", name).decode("ascii")
    return dict(row.split("=",1) for row in data.splitlines())


def _quiet(name):
    row = _state(name)
    _need(row["ActiveState"] == "inactive" and row["SubState"] == "dead"
          and row["LoadState"] == "loaded" and not row.get("Job")
          and row["FragmentPath"] == str(expiry.UNITS / name))
    if name == _SERVICE:
        _need(row["MainPID"] == row["ControlPID"] == "0")


def _denied(owner):
    expiry._stopped()
    _need(service._record(expiry.STATE / 'stop-confirmed') == b'held\n')
    _need(owner.staff_denied() is True and owner.provider_denials() is True
          and owner.package_removed() is True and owner.no_pending_dispatch() is True)


def _check(files):
    _need(set(files) == _FILES)
    unit._trusted(_PATH)
    _need(set(os.listdir(_PATH)) == _FILES)
    for name,digest in files.items():
        unit._pinned(_PATH / name,digest)
        _need(stat.S_IMODE((_PATH/name).lstat().st_mode) == 0o644)
    for name,digest in ((_TIMER,expiry.TIMER),(_SERVICE,expiry.EXPIRY)):
        unit._trusted(expiry.UNITS)
        unit._pinned(expiry.UNITS / name,digest)


def _settled():
    deadline = time.monotonic() + 55
    while True:
        row = _state(_SERVICE)
        if not row.get("Job") and row["ActiveState"] == "inactive":
            _quiet(_SERVICE)
            return
        _need(row["ActiveState"] in ("active","activating","deactivating","inactive")
              and time.monotonic() < deadline)
        time.sleep(0.25)


def _links(owner):
    if expiry._absent(expiry.STATE / "deadline"):
        from claimed_expiry import inactive_pickup
        receipt = inactive_pickup(owner)
        _need(owner.guard_only_retired(receipt) is True
              and owner.no_provider_use(receipt) is True
              and owner.no_outstanding_admission(receipt) is True
              and owner.all_wrappers_retired(receipt) is True)
        unit._absent(expiry.STATE / "seen")
        unit._absent(service._CONTROL)
    else:
        receipt = expiry._plan()
        _need(receipt["package"] == expiry.PACKAGE and receipt["unit"] == expiry.FRAGMENT
              and owner.deadline_matches(receipt) is True)
    for name in (_TIMER, _SERVICE):
        expected = str(expiry.UNITS / name)
        lines = _run("show", "--property=Names,FragmentPath,DropInPaths,NeedDaemonReload",
                     "--all", name).decode("ascii").splitlines()
        _need(len(lines) == 4 and dict(line.split("=",1) for line in lines) == dict(
            Names=name, FragmentPath=expected, DropInPaths="", NeedDaemonReload="no"))
    link = expiry.UNITS / "timers.target.wants" / _TIMER
    unit._trusted(link.parent)
    _need(link.lstat().st_uid == 0 and link.is_symlink()
          and link.resolve(strict=True) == expiry.UNITS / _TIMER
          and owner.only_enablement_link(link) is True)


def remove(files, owner):
    """Exact inverse under exclusive host deployment lock after two independent denials."""
    files = dict(files)
    _need(os.getresuid() == os.getresgid() == (0,)*3 and owner.owns_expiry(files) is True)
    expiry._state()
    _denied(owner)
    _check(files)
    _links(owner)
    expiry._claim("expiry-withdraw",b"held\n")
    _run("disable","--now",_TIMER)
    _quiet(_TIMER)
    unit._absent(expiry.UNITS / "timers.target.wants" / _TIMER)
    _settled()
    _denied(owner)
    _check(files)
    _need(owner.owns_expiry(files) is True)
    with ExitStack() as stack:
        flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
        parent = os.open(_PATH.parent, flags)
        stack.callback(os.close, parent)
        folder = os.open(_PATH.name, flags, dir_fd=parent)
        stack.callback(os.close, folder)
        _need(withdrawal._mount(parent) == withdrawal._mount(folder))
        refs = {name: withdrawal._check_file(folder, name, (0o644,value))
                for name,value in files.items()}
        _need(set(os.listdir(folder)) == set(refs))
        withdrawal._erase([(_PATH,parent,folder,refs)], {_PATH / k:(0o644,v) for k,v in files.items()})
    for name,digest in ((_TIMER,expiry.TIMER),(_SERVICE,expiry.EXPIRY)):
        _quiet(name)
        path = expiry.UNITS / name
        unit._pinned(path,digest)
        path.unlink()
    directory = os.open(expiry.UNITS,os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
    _run("daemon-reload")
    for name in (_TIMER,_SERVICE):
        unit._absent(expiry.UNITS / name)
        row = _state(name)
        _need(row["LoadState"] == "not-found" and row["ActiveState"] == "inactive"
              and not row.get("FragmentPath") and not row.get("Job"))
    unit._absent(_PATH)
    _denied(owner)
    _need(owner.expiry_denied() is True)
    expiry._claim("expiry-removed",b"held\n")
    return True
