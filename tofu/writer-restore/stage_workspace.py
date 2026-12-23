"""Root child only. Enter a private tree from the exact installed main source."""
from contextlib import contextmanager
import os
from pathlib import Path
import re
import stat

import stage_native as native
import stage_unit as unit

_ROOT = Path("/var/lib/platform-tofu-source")
require = native.require


def _bound(job, source):
    require(type(source) is str and re.fullmatch("[a-f0-9]{40}",source)
            and job.parent == _ROOT and re.fullmatch(r"writer-restore\.[a-zA-Z0-9]{6}",job.name))
    tree = job / "tree"
    cwd = tree / "tofu" / "writer-restore"
    home = job / "home"
    unit._trusted(home)
    unit._trusted(cwd)
    for directory in job,tree,tree/"tofu",cwd,home:
        require(stat.S_IMODE(directory.lstat().st_mode)==0o700)
    marker = tree / ".platform-approved-source"
    unit._pinned(marker, native.digest((source+"\n").encode("ascii")))
    unit._pinned(cwd / "versions.tf",native.VERSIONS)
    return cwd,home


@contextmanager
def workspace(job, source, authority):
    """The marker is not authorization. Verify the installed owner's job first."""
    require(os.getresuid() == os.getresgid() == (0,)*3 and not os.getgroups()
            and len(os.listdir("/proc/self/task")) == 1)
    lock = native.locked()
    require(type(authority) is SourceOwner)
    require(authority.strict_main(job, source, lock) is True)
    cwd,home = _bound(job,source)
    require(not os.listdir(home))
    previous = os.open(".",os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    old = os.environ.get("HOME")
    try:
        os.chdir(cwd)
        os.environ["HOME"] = str(home)
        require(Path.cwd() == cwd and native.locked() == lock)
        yield
        require(Path.cwd() == cwd and os.environ.get("HOME") == str(home)
                and native.locked() == lock and _bound(job,source)==(cwd,home))
    finally:
        try:
            if old is None:
                os.environ.pop("HOME",None)
            else:
                os.environ["HOME"] = old
            os.fchdir(previous)
        finally:
            os.close(previous)


class SourceOwner:
    """One fresh copy. The installed parent alone supplies the admission and snapshot APIs."""
    def __init__(self, approved, admission, source, snapshot):
        self.approved, self.admission = approved, admission
        self.source, self.snapshot = source, snapshot
        self.used = False

    def strict_main(self, job, source, lock):
        require(not self.used)
        self.used = True
        require(source == self.source and re.fullmatch(r"[0-9a-f]{40}", source)
                and native.locked() == lock and job.parent == _ROOT
                and re.fullmatch(r"writer-restore\.[A-Za-z0-9]{6}", job.name))
        unit._trusted(_ROOT)
        require(stat.S_IMODE(_ROOT.stat().st_mode) == 0o700
                and not os.statvfs(_ROOT).f_flag & os.ST_NOEXEC)
        unit._absent(job)
        floor = Path("/var/lib/platform-tofu-applied")
        unit._trusted(floor)
        unit._absent(floor / "writer-restore")
        require(self.admission.strict_main_once(source, self.snapshot, lock) is True)
        approved = self.approved
        require(approved.selected() == source and approved.snapshot(source) == self.snapshot)
        job.mkdir(mode=0o700)
        (job / "home").mkdir(mode=0o700)
        tree = str(job / "tree")
        require(approved.checkout(source, tree) == tree)
        require(approved.verify_job_copy(source, tree) == tree)
        before = approved.manifest(self.snapshot)
        after = approved.manifest(tree)
        require(after.pop(".platform-approved-source")[0] == "file" and before == after)
        require(native.locked() == lock and approved.selected() == source
                and approved.snapshot(source) == self.snapshot)
        unit._absent(floor / "writer-restore")
        return True
