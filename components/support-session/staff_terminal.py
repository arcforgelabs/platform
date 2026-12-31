"""One local SSH connection under an independently approved Platform lease.

No enrollment, grant issuance, deployment identity or public listener here.
The supervised listener and the SSH child share one systemd control group.
"""

import hashlib
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
import sys
import time


ROOT = Path("/run/arc-support")
ENROLLED = Path("/etc/arc-support/operator.pub")
BOOT = Path("/proc/sys/kernel/random/boot_id")
SSH = "/usr/sbin/sshd"


def hardware_types():
    # Ask the installed OpenSSH suite for plain (non-certificate) FIDO types.
    plain = subprocess.check_output(["/usr/bin/ssh", "-Q", "key-plain"], timeout=2, text=True)
    types = [name for name in plain.splitlines() if name.partition("@")[0] in
             ("sk-ssh-ed25519", "sk-ecdsa-sha2-nistp256") and name.endswith("@openssh.com")]
    if not types:
        raise ValueError("FIDO unavailable")
    return types


def record(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as source:
        info = os.fstat(source.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid or info.st_mode & 0o022
                or not 0 < info.st_size <= 2048):
            raise ValueError("untrusted enrollment")
        return source.read(2049)


def trusted_directory(path):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid or info.st_mode & 0o022:
        raise ValueError("untrusted directory")


def binding(scope, instance, boot, public, lease, applied, decision, now):
    """Match the root-staged Staff decision to the independent lease guard."""
    if not re.fullmatch(r"maintenance-[a-z0-9]{12,32}", scope):
        raise ValueError("wrong job")
    if not re.fullmatch(rb"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", instance):
        raise ValueError("wrong host")
    if not re.fullmatch(rb"sk-(?:ssh-ed25519|ecdsa-sha2-nistp256)@openssh\.com [A-Za-z0-9+/]+=*\n", public):
        raise ValueError("expected one enrolled hardware key")
    prefix = instance + b" " + scope.encode() + b" "
    if not re.fullmatch(rb"[0-9a-f]{32} [0-9a-f]{32}\n", applied):
        raise ValueError("missing applied grant")
    identity = prefix + applied.rstrip() + b" " + boot + b" "
    if not lease.startswith(identity) or not re.fullmatch(rb"[0-9]{1,20} [0-9]{1,20}\n", lease[len(identity):]):
        raise ValueError("lease mismatch")
    soft, hard = map(int, lease[len(identity):].split())
    if not (now < soft <= now + 27_000_000_000 and soft <= hard <= now + 7_200_000_000_000):
        raise ValueError("lease expired or out of range")
    digest = hashlib.sha256(public).hexdigest().encode()
    if decision != identity + b"prod-gw-brtnrg-01 samuel " + digest + b"\n":
        raise ValueError("wrong operator, host or enrollment")


def arguments():
    options = [
        "HostKey=/etc/ssh/ssh_host_ed25519_key", "HostKeyAlgorithms=ssh-ed25519",
        "AllowUsers=samuel", "PermitRootLogin=no", "UsePAM=no",
        "AuthenticationMethods=publickey", "PubkeyAuthentication=yes",
        "PubkeyAcceptedAlgorithms=" + ",".join(hardware_types()), "PubkeyAuthOptions touch-required verify-required",
        "AuthorizedKeysFile=" + str(ENROLLED), "StrictModes=yes",
        "PasswordAuthentication=no", "KbdInteractiveAuthentication=no",
        "PermitEmptyPasswords=no", "DisableForwarding=yes", "PermitTunnel=no",
        "PermitUserRC=no", "PermitUserEnvironment=no", "PermitTTY=yes",
        "MaxSessions=1", "MaxAuthTries=2", "LoginGraceTime=45",
    ]
    return [SSH, "-i", "-e", "-f", "/dev/null", *[item for opt in options for item in ("-o", opt)]]


def serve(job):
    if not re.fullmatch(r"maintenance-[a-z0-9]{12,32}", job):
        raise ValueError("invalid job")
    scope = ROOT / job
    for path in (ROOT, scope, ENROLLED.parent):
        trusted_directory(path)
    boot = BOOT.read_bytes().strip()
    pin = record(Path(os.environ["CREDENTIALS_DIRECTORY"]) / "host-instance")
    instance = pin.split(b" ")[0]
    if pin != instance + b" " + boot + b"\n":
        raise ValueError("stale host pin")

    def verify():
        if not (scope / "started").is_file() or not (scope / "in").is_socket():
            raise ValueError("no active lease publisher")
        binding(job, instance, boot, record(ENROLLED), record(scope / "lease"),
                record(scope / "applied"), record(scope / "staff"),
                time.clock_gettime_ns(time.CLOCK_BOOTTIME))

    argv = arguments()
    verify()
    (scope / "terminal-used").touch(mode=0o600, exist_ok=False)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 2223))
        listener.listen(1)
        listener.settimeout(45)
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as notify:
            address = os.environ["NOTIFY_SOCKET"]
            notify.sendto(b"READY=1", "\0" + address[1:] if address.startswith("@") else address)
        connection, _ = listener.accept()
    with connection:
        verify()
        os.dup2(connection.fileno(), 0)
        os.dup2(connection.fileno(), 1)
    os.execve(SSH, argv, {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C"})


if __name__ == "__main__":
    try:
        serve(sys.argv[1])
    except (KeyError, IndexError, ValueError, OSError, subprocess.SubprocessError):
        sys.exit("Staff terminal unavailable. Check enrollment and the original reservation.")
