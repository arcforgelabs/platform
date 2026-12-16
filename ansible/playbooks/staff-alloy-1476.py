"""One-time #1476 transaction. Input is the two public Alloy config fragments."""
import fcntl
import hashlib
import http.client
import os
import pwd
import re
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path("/etc/alloy")
SAVE = Path("/var/lib/arcforge-alloy-1476")
NAMES = ("base.alloy", "keycloak.alloy")
OLD = ("72ab6311f0274f1fbcab41dd7cf35076cd6589c66d521e03c282689800e5b3fa",
       "2b29856490df165fcf38957cd934c6aa87a00df740e92df7d2216ff604a2f5e9")
NEW = ("950f08c82e7d90a511732ca32304bd041b909cc11b3cb65763db215cd387c4c4",
       "8eb3ebffeec5714fc5bd6d16f3a40c96f7f4b87116057532b5eeaee28652c8cf")


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def hashes(files):
    return tuple(hashlib.sha256(data).hexdigest() for data in files)


def read(folder):
    require(not folder.is_symlink() and folder.stat().st_uid == 0
            and not folder.stat().st_mode & 0o022, "unsafe directory")
    require(sorted(p.name for p in folder.glob("*.alloy")) == list(NAMES), "unexpected files")
    result = []
    for name in NAMES:
        p = folder / name
        require(p.is_file() and not p.is_symlink() and p.stat().st_uid == 0
                and not p.stat().st_mode & 0o022, "unsafe fragment")
        result.append(p.read_bytes())
    return tuple(result)


def write(folder, files):
    for name, data in zip(NAMES, files, strict=True):
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.fchmod(tmp.fileno(), 0o644)
        os.replace(tmp.name, folder / name)


def endpoint(path, method="GET"):
    conn = http.client.HTTPConnection("127.0.0.1", 12345, timeout=15)
    try:
        conn.request(method, path)
        require(conn.getresponse().status == 200, "Alloy endpoint failed " + path)
    finally:
        conn.close()


def install(files):
    write(ROOT, files)
    require(read(ROOT) == files, "write verification failed")
    endpoint("/-/reload", "POST")
    endpoint("/-/healthy")


def main(mode, candidate):
    require(mode in ("preview", "apply", "restore", "restore-preview"), "unknown operation")
    require(hashes(candidate) == NEW, "reviewed source changed")
    lock = os.open(ROOT, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        transact(mode, candidate)
    finally:
        os.close(lock)


def transact(mode, candidate):
    pid = subprocess.check_output(["systemctl", "show", "-p", "MainPID", "--value", "alloy"],
                                  text=True).strip()
    require(pid.isdecimal() and int(pid) > 1, "service inactive")
    proc = Path("/proc") / pid
    require((proc / "exe").resolve() == Path("/usr/bin/alloy")
            and b"/etc/alloy" in (proc / "cmdline").read_bytes().split(b"\0"), "unexpected service")
    require(subprocess.check_output(["pgrep", "-x", "alloy"], text=True).split() == [pid],
            "unexpected Alloy process count")
    account = pwd.getpwnam("alloy")
    require(account.pw_uid > 0 and account.pw_gid > 0 and proc.stat().st_uid == account.pw_uid,
            "unexpected service account")
    # Only forward explicit sys.env references from the hash-pinned candidate.
    keys = set(re.findall(rb'sys[.]env\("([A-Z0-9_]+)"\)', b"\n".join(candidate)))
    service_env = dict(x.split(b"=", 1) for x in (proc / "environ").read_bytes().split(b"\0") if x)
    env = {key: service_env[key] for key in keys if key in service_env}
    require(keys == env.keys(), "missing service setting")
    require(env.get(b"ARCFORGE_HOST") == b"prod-staff-keycloak", "wrong host")
    before = read(ROOT)
    print("Current SHA256", *hashes(before), flush=True)
    if mode.startswith("restore"):
        require(all(h in pair for h, pair in zip(hashes(before), zip(OLD, NEW), strict=True)), "unexpected live configuration")
        candidate = read(SAVE)
        require(hashes(candidate) == OLD, "invalid rollback files")
    else:
        endpoint("/-/healthy")
        require(hashes(before) == OLD, "stop for drift or already deployed")
        require(not SAVE.exists(), "prior transaction exists")
    with tempfile.TemporaryDirectory(dir="/run") as stage:
        write(Path(stage), candidate)
        os.chown(stage, 0, account.pw_gid)
        os.chmod(stage, 0o750)
        for folder in ((stage,) if mode.startswith("restore") else (ROOT, stage)):
            result = subprocess.run(["/usr/bin/alloy", "validate", str(folder)], env=env,
                                    user=account.pw_uid, group=account.pw_gid, extra_groups=[],
                                    cwd="/", stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
            require(result.returncode == 0, "validation failed")
    if mode.endswith("preview"):
        print("Validated candidate SHA256", *hashes(candidate))
        return
    require(read(ROOT) == before, "concurrent edit")
    if mode == "apply":
        SAVE.mkdir(mode=0o700)
        write(SAVE, before)
        require(read(SAVE) == before, "backup failed")
    try:
        install(candidate)
    except BaseException:
        if mode == "apply":
            install(before)
            print("Restored previous files and reloaded", flush=True)
        raise
    print("Reloaded SHA256", *hashes(candidate))


if __name__ == "__main__":
    import base64
    main(sys.argv[1], tuple(base64.b64decode(s, validate=True) for s in sys.stdin.read().split()))
