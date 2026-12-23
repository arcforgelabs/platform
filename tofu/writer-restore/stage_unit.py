"""Read-only host admission and post-removal checks. No service control."""
import hashlib
import grp
import os
from pathlib import Path
import pwd
import stat
import subprocess


UNIT = "writerstage.service"
FRAGMENT = Path("/etc/systemd/system") / UNIT
BASE = Path("/usr/libexec/writerstage")
HOLD = Path("/var/lib/writerstage-deadline")
GROUP = Path("/sys/fs/cgroup/system.slice") / UNIT
ROLES = ("owner", "watch", "broker", "issuer", "linode")
_QUIET = dict(Id=UNIT, Names=UNIT, ActiveState="inactive", SubState="dead",
              MainPID="0", ControlPID="0", NeedDaemonReload="no", DropInPaths="",
              TriggeredBy="")
_EXPECTED = dict(LoadState="loaded", UnitFileState="static", FragmentPath=str(FRAGMENT),
                 Type="exec", Slice="system.slice", Delegate="yes", DelegateSubgroup="",
                 Restart="no", KillMode="control-group", KillSignal="9", SendSIGKILL="yes",
                 RuntimeMaxUSec="19min", RuntimeRandomizedExtraUSec="0",
                 LimitCORE="0", LimitCORESoft="0", UMask="0077", StandardInput="null",
                 StandardOutput="null", StandardError="null", NoNewPrivileges="yes",
                 User="", Group="", Environment="", PassEnvironment="")
# systemctl can omit empty structured values. The fragment hash, absence of
# drop-ins and NeedDaemonReload remain mandatory even for an empty command list.
_EMPTY = {"Job", "EnvironmentFiles", "ExecStartPre", "ExecStartPost",
          "ExecCondition", "ExecStop", "ExecStopPost"}


def _check(value):
    if not value:
        raise RuntimeError("Staging service verification refused")


def _manager():
    keys = sorted(set(_QUIET) | set(_EXPECTED) | _EMPTY | {"ExecStart"})
    data = subprocess.run(
        ["/usr/bin/systemctl", "--system", "--no-pager", "--no-ask-password",
         "show", "--all", "--property=" + ",".join(keys), UNIT],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        check=True, timeout=5, cwd="/", env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})
    values = {}
    for line in data.stdout.decode("ascii").splitlines():
        key, sep, value = line.partition("=")
        _check(sep and key in keys and key not in values)
        values[key] = value
    return values


def _effective(values, removed):
    _check(not any(values.get(key) for key in _EMPTY))
    expected = dict(_QUIET)
    if removed:
        expected.update(LoadState="masked", UnitFileState="masked")
        _check(not values.get("ExecStart"))
    else:
        expected.update(_EXPECTED)
        command = values["ExecStart"]
        _check(command.startswith("{ path=/usr/bin/python3 ; argv[]=/usr/bin/python3 -I -B "
                                  "/usr/libexec/writerstage/launch ; ignore_errors=no ; ")
               and command.count("{") == command.count("}") == 1)
    _check(all(values.get(k) == v for k, v in expected.items()))


def _absent(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return
    raise RuntimeError("Staging object remains")


def _trusted(path):
    for directory in (path, *path.parents):
        info = directory.lstat()
        _check(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022)


def _pinned(path, digest):
    info = path.lstat()
    _check(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1
           and not info.st_mode & 0o022 and hashlib.sha256(path.read_bytes()).hexdigest() == digest)


def _readable(path, directory=False):
    mode = stat.S_IMODE(path.lstat().st_mode)
    _check((mode & 0o111 == 0o111 if directory else mode == 0o644)
           and "system.posix_acl_access" not in os.listxattr(path, follow_symlinks=False))


def _process(status, cgroup, uids, gids):
    uid, = [line.split()[1:] for line in status.splitlines() if line.startswith(b"Uid:")]
    _check(len(uid) == 4 and uids.isdisjoint(map(int, uid)))
    gid, = [line.split()[1:] for line in status.splitlines() if line.startswith(b"Gid:")]
    groups, = [line.split()[1:] for line in status.splitlines() if line.startswith(b"Groups:")]
    _check(len(gid) == 4 and gids.isdisjoint(map(int, gid + groups)))
    _check(cgroup.startswith(b"0::/") and b"/system.slice/writerstage.service" not in cgroup)


def _quiet(worker_uids, worker_gids):
    for mapping in (worker_uids, worker_gids):
        _check(set(mapping) == set(ROLES) and len(set(mapping.values())) == len(ROLES)
               and all(type(n) is int and n > 0 for n in mapping.values()))
    uids, gids = set(worker_uids.values()), set(worker_gids.values())
    _absent(GROUP)
    for proc in Path("/proc").iterdir():
        if not proc.name.isdecimal():
            continue
        try:
            _process((proc / "status").read_bytes(), (proc / "cgroup").read_bytes(), uids, gids)
        except (FileNotFoundError, ProcessLookupError):
            _absent(proc)  # Missing evidence for an existing process is fatal.
    _absent(GROUP)


def _host():
    _check(os.getuid() == os.geteuid() == 0)
    for name in ("pid", "mnt", "cgroup"):
        _check(os.path.samefile("/proc/self/ns/" + name, "/proc/1/ns/" + name))
    _check(Path("/proc/1/comm").read_text() == "systemd\n"
           and Path("/sys/fs/cgroup/cgroup.controllers").is_file())
    for path in (FRAGMENT.parent, BASE.parent, HOLD, GROUP.parent):
        _trusted(path)
    _check(stat.S_IMODE(HOLD.stat().st_mode) == 0o700)


def _locked(role, uid, gid):
    _check(role in ROLES)
    account = "writer-stage-" + role
    status = subprocess.run(
        ["/usr/bin/passwd", "-S", account], stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5,
        check=True, cwd="/", env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})
    rows = status.stdout.decode("ascii").splitlines()
    group = grp.getgrgid(gid)
    _check(group.gr_name == account and not group.gr_mem and grp.getgrnam(account).gr_gid == gid
           and pwd.getpwuid(uid).pw_name == account
           and len(rows) == 1 and rows[0].split()[:2] == [account, "L"]
           and os.getgrouplist(account, gid) == [gid])


def accounts():
    result = {}
    for role in ROLES:
        entry = pwd.getpwnam("writer-stage-" + role)
        _check(entry.pw_uid > 0 and entry.pw_gid > 0
                and entry.pw_shell in ("/usr/sbin/nologin", "/bin/false")
                and entry.pw_dir == "/nonexistent")
        result[role] = entry.pw_uid, entry.pw_gid
    _check(len(set(u for u, _ in result.values())) == len(set(g for _, g in result.values())) == 5)
    return result


def _reserved(worker_uids, worker_gids):
    ids = accounts()
    _check(worker_uids == {k: v[0] for k, v in ids.items()}
           and worker_gids == {k: v[1] for k, v in ids.items()})
    for role in ROLES:
        _locked(role, *ids[role])


def admit(unit_sha256, entry_hashes, worker_uids, worker_gids):
    """Outside the inactive unit, using independently reviewed pins."""
    _host()
    _effective(_manager(), False)
    _trusted(BASE)
    for directory in (BASE, *BASE.parents):
        _readable(directory, directory=True)
    for role in ROLES:
        _readable(BASE / role)
    _pinned(FRAGMENT, unit_sha256)
    _check(set(os.listdir(BASE)) == set(entry_hashes) == {"launch", *ROLES})
    for name in ("launch", *ROLES):
        _pinned(BASE / name, entry_hashes[name])
    _check(not os.listdir(HOLD))
    _reserved(worker_uids, worker_gids)
    _quiet(worker_uids, worker_gids)
    _effective(_manager(), False)
    return True


def stopped(worker_uids, worker_gids):
    """Verify shutdown while all five original identities are still reserved."""
    _host()
    _effective(_manager(), True)
    _reserved(worker_uids, worker_gids)
    _quiet(worker_uids, worker_gids)
    _effective(_manager(), True)
    return True


def _retired(worker_uids, worker_gids):
    _check(pwd.getpwnam("root").pw_uid == 0 and grp.getgrnam("root").gr_gid == 0)
    for role in ROLES:
        name = "writer-stage-" + role
        for lookup, key in ((pwd.getpwnam, name), (pwd.getpwuid, worker_uids[role]),
                            (grp.getgrnam, name), (grp.getgrgid, worker_gids[role])):
            try:
                lookup(key)
            except KeyError:
                continue
            raise RuntimeError("Staging identity still assigned")


def removed(worker_uids, worker_gids, hold_sha256):
    """After external stop, entry removal, mask and reload. Never starts the unit."""
    _host()
    _effective(_manager(), True)
    _check(set(worker_uids) == set(ROLES) and FRAGMENT.lstat().st_uid == 0
           and os.readlink(FRAGMENT) == "/dev/null")
    _absent(BASE)
    _pinned(HOLD / "hold", hold_sha256)
    # Either verified natural exhaustion or an independently observed cutoff.
    # The latter proves local emptiness only, never a successful setup.
    marker, = {"empty", "cutoff-empty"}.intersection(os.listdir(HOLD))
    _pinned(HOLD / marker, hold_sha256)
    _quiet(worker_uids, worker_gids)
    _retired(worker_uids, worker_gids)
    _effective(_manager(), True)
    return True
