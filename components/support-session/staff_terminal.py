"""One local SSH connection under an independently approved Platform lease.

No enrollment, grant issuance, deployment identity or public listener here.
The supervised listener and the SSH child share one systemd control group.
"""

import base64
import hashlib
import json
import os
import pwd
from pathlib import Path
import re
import socket
import stat
import subprocess
import sys
import time


ROOT = Path("/run/arc-support")
ENROLLED = Path("/etc/arc-support/operator.pub")
JOBS = Path("/var/lib/arc-support/jobs")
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


def record(path, *, private=False):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as source:
        info = os.fstat(source.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid or info.st_mode & 0o022
                or (private and stat.S_IMODE(info.st_mode) not in (0o400, 0o600))
                or not 0 < info.st_size <= 2048):
            raise ValueError("untrusted enrollment")
        return source.read(2049)


def trusted_directory(path):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid or info.st_mode & 0o022:
        raise ValueError("untrusted directory")


def check_machine(host, instance, boot):
    """Compare local observations to private enrollment, never to caller input."""
    if (not re.fullmatch(rb"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", boot)
            or boot == instance or boot == b"00000000-0000-0000-0000-000000000000"):
        raise ValueError("invalid boot")
    if record(Path("/var/lib/cloud/data/instance-id")).strip() != instance:
        raise ValueError("instance changed")
    raw = record(Path("/etc/ssh/ssh_host_ed25519_key.pub"))
    if len(raw.splitlines()) != 1:
        raise ValueError("ambiguous host key")
    key = b" ".join(raw.split()[:2])
    if (not re.fullmatch(rb"ssh-ed25519 [A-Za-z0-9+/]{68}", key)
            or not base64.b64decode(key.split()[1], validate=True).startswith(
                bytes.fromhex("0000000b7373682d6564323535313900000020"))):
        raise ValueError("invalid host key")
    # The private gateway journal uses this exact, versioned serialization.
    machine = hashlib.sha256(json.dumps(["host-v1", host.decode("ascii"),
        instance.decode("ascii"), key.decode("ascii")], separators=(",", ":")).encode()).hexdigest().encode()
    current = hashlib.sha256(b"boot-v1:" + machine + b":" + boot).hexdigest().encode()
    if record(ENROLLED.parent / "machine", private=True) != machine + b" " + current + b"\n":
        raise ValueError("enrolled machine or boot changed")


def local_identity(instance, public):
    """Private provisioning record, never a name supplied by the session."""
    current = socket.gethostname().encode("ascii")
    if not re.fullmatch(rb"prod-gw-[bc][0-9abcdefghjkmnpqrstvwxyz]{5}-[0-9]{2}", current):
        raise ValueError("invalid machine name")
    line = record(ENROLLED.parent / "operator", private=True)
    match = re.fullmatch(rb"([a-z][a-z0-9_-]{1,30}) " + re.escape(instance + b" " + current)
                         + b" " + hashlib.sha256(public).hexdigest().encode() + rb"\n", line)
    if not match:
        raise ValueError("operator not enrolled here")
    operator = match[1].decode("ascii")
    user = pwd.getpwnam(operator)
    if user.pw_name != operator or not 1000 <= user.pw_uid < 65534:
        raise ValueError("expected a personal operator account")
    return current, operator


def binding(scope, instance, boot, public, lease, applied, decision, now, host, operator):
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
    if decision != identity + host + b" " + operator.encode("ascii") + b" " + digest + b"\n":
        raise ValueError("wrong operator, host or enrollment")


def arguments(operator):
    options = [
        "HostKey=/etc/ssh/ssh_host_ed25519_key", "HostKeyAlgorithms=ssh-ed25519",
        "AllowUsers=" + operator, "PermitRootLogin=no", "UsePAM=no",
        "AuthenticationMethods=publickey", "PubkeyAuthentication=yes",
        "PubkeyAcceptedAlgorithms=" + ",".join(hardware_types()), "PubkeyAuthOptions touch-required verify-required",
        "AuthorizedKeysFile=" + str(ENROLLED), "StrictModes=yes",
        "PasswordAuthentication=no", "KbdInteractiveAuthentication=no",
        "PermitEmptyPasswords=no", "DisableForwarding=yes", "PermitTunnel=no",
        "PermitUserRC=no", "PermitUserEnvironment=no", "PermitTTY=yes",
        "MaxSessions=1", "MaxAuthTries=2", "LoginGraceTime=45",
    ]
    return [SSH, "-i", "-e", "-f", "/dev/null", *[item for opt in options for item in ("-o", opt)]]


def claim_data(job):
    data = record(JOBS / (job + ".claim"), private=True)
    uuid = rb"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"
    if not re.fullmatch(uuid + rb" [a-f0-9]{64} [0-9]{1,20} [0-9]{1,20}\n", data):
        raise ValueError("malformed claim")
    boot, digest, deadline, hard = data.split()
    return boot, digest, int(deadline), int(hard)


def require_claim(job, decision, lease, boot):
    trusted_directory(JOBS.parent)
    trusted_directory(JOBS)
    if JOBS.stat().st_mode & 0o077:
        raise ValueError("non-private reservation")
    try:
        (JOBS / (job + ".sealed")).lstat()
    except FileNotFoundError:
        pass
    else:
        raise ValueError("job closed")
    claim = (JOBS / (job + ".claim")).lstat()
    if (not stat.S_ISREG(claim.st_mode) or claim.st_uid or claim.st_mode & 0o077
            or not os.path.samestat(claim, (JOBS / "active").lstat())):
        raise ValueError("job not reserved")
    expected, digest, deadline, hard = claim_data(job)
    if (boot != expected or hashlib.sha256(decision).hexdigest().encode() != digest
            or int(lease.split()[-1]) != hard
            or not time.clock_gettime_ns(time.CLOCK_BOOTTIME) < deadline <= hard):
        raise ValueError("stale or changed decision")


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

    public = record(ENROLLED)
    host, operator = local_identity(instance, public)

    def verify():
        check_machine(host, instance, boot)
        if record(ENROLLED) != public or local_identity(instance, public) != (host, operator):
            raise ValueError("enrollment changed")
        if not (scope / "started").is_file() or not (scope / "in").is_socket():
            raise ValueError("no active lease publisher")
        lease = record(scope / "lease")
        decision = record(scope / "staff")
        binding(job, instance, boot, public, lease,
                record(scope / "applied"), decision,
                time.clock_gettime_ns(time.CLOCK_BOOTTIME), host, operator)
        require_claim(job, decision, lease, boot)

    argv = arguments(operator)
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
