"""Fixed c235hc worker; only the reviewed controller supplies its inputs."""
import fcntl
import hashlib
import os
from pathlib import Path
import stat
import subprocess
import tempfile

CLIENT = Path("/usr/local/libexec/roboforge-operator-client.py")
ENROLLMENT = Path("/var/lib/roboforge-agent-enrollment")
OLD_SHA256 = "fc87f549d83f7868836f64d46b62372d5351a44f6777ae84cc3b10f5bd381257"
NEW_SHA256 = "454e149c5d2c99477248fec650a376e7d2208b605c83a5706cef9d7a1393fdc5"


def trusted_dir(path):
    st = path.lstat()
    if not stat.S_ISDIR(st.st_mode) or (st.st_uid, st.st_gid) != (0, 0) or st.st_mode & 0o022:
        raise ValueError("unsafe directory")


def trusted_file(path, mode=None):
    st = path.lstat()
    if (not stat.S_ISREG(st.st_mode) or (st.st_uid, st.st_gid) != (0, 0)
            or st.st_mode & 0o022 or (mode is not None and stat.S_IMODE(st.st_mode) != mode)):
        raise ValueError("unsafe file")
    return st


def client_digest(path):
    st = trusted_file(path, 0o644)
    if st.st_size > 96 * 1024:
        raise ValueError("unexpected client size")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def refresh(server_id, approved_bytes):
    def read(*argv):
        return subprocess.check_output(argv, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15).decode().strip()

    if (os.geteuid() != 0 or read("/usr/bin/hostnamectl", "--static") != "prod-gw-c235hc-01"
            or read("/usr/bin/cloud-init", "query", "instance_id") != server_id):
        raise ValueError("wrong instance")
    if hashlib.sha256(approved_bytes).hexdigest() != NEW_SHA256:
        raise ValueError("unexpected replacement")
    for path in (CLIENT.parent, ENROLLMENT):
        for directory in reversed((path, *path.parents)):
            trusted_dir(directory)
    lock = ENROLLMENT / "lock"
    trusted_file(lock)
    with lock.open("rb") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return replace_client(approved_bytes)


def replace_client(approved_bytes):
    trusted_file(ENROLLMENT / "enrolled")
    if any(os.path.lexists(ENROLLMENT / leaf) for leaf in ("withdrawn", "pending", "reconcile-issuer")):
        raise ValueError("enrollment must be settled and not withdrawn")

    current = client_digest(CLIENT)
    if current == NEW_SHA256:
        return "already-current"
    if current != OLD_SHA256:
        raise ValueError("unexpected installed version; never downgrade or replace drift")

    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=CLIENT.parent, prefix=".roboforge-client-", delete=False) as stream:
            tmp = Path(stream.name)
            stream.write(approved_bytes)
            stream.flush()
            os.fchown(stream.fileno(), 0, 0)
            os.fchmod(stream.fileno(), 0o644)
            os.fsync(stream.fileno())
        if client_digest(tmp) != NEW_SHA256 or client_digest(CLIENT) != OLD_SHA256:
            raise ValueError("client bytes changed before replacement")
        tmp.replace(CLIENT)
        directory = os.open(CLIENT.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        if client_digest(CLIENT) != NEW_SHA256:
            raise ValueError("post-install verification failed")
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    return "updated"


def report(server_id, approved_bytes):
    try:
        status = refresh(server_id, approved_bytes)
    except (OSError, ValueError, subprocess.SubprocessError):
        raise SystemExit(1) from None
    print(status, NEW_SHA256)
