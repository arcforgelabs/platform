"""Report one non-sensitive reason from the rehearsal host's support SSH lane."""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys


CA = Path("/etc/ssh/arcforge-access-ca.pub")
PRINCIPALS = Path("/etc/ssh/arcforge-principals/arcforge")


def command(*argv):
    return subprocess.run(argv, capture_output=True, text=True, timeout=8, check=True).stdout


def historical_refusal(identity):
    fingerprint = command("/usr/bin/ssh-keygen", "-lf", str(CA)).split()[1]
    result = subprocess.run(
        ["/usr/bin/journalctl", "--no-pager", "--output=cat", "--since=6 hours ago",
         "-u", "ssh.service", "--grep=Refusing certificate ID", "-n", "100", "--reverse"],
        capture_output=True, text=True, timeout=8,
    )
    if result.returncode == 1 and not result.stderr and result.stdout.strip() in ("", "-- No entries --"):
        return "no-matching-sshd-refusal-in-sample"
    result.check_returncode()
    # OpenSSH adds an error prefix when sending the refusal to syslog.
    # This format names the sign-in and signer, without the listener.
    refusal = re.compile(
        rf'(?:error: )?Refusing certificate ID "{re.escape(identity)}" serial=[0-9]+ '
        rf'signed by \S+ CA {re.escape(fingerprint)}: (?P<reason>.+)'
    )
    for line in result.stdout.splitlines():
        match = refusal.fullmatch(line)
        if not match:
            continue
        reason = match["reason"].lower()
        if "authorized principal" in reason:
            return "historical-sshd-principal-refusal"
        if "expired" in reason or "not yet valid" in reason:
            return "historical-sshd-certificate-time-refusal"
        if "option" in reason:
            return "historical-sshd-certificate-options-refusal"
        return "historical-sshd-certificate-refusal"
    return "no-matching-sshd-refusal-in-sample"


def report(identity, expiry, ca_key):
    if not identity:
        return "named-sign-in-missing"
    if not isinstance(expiry, str) or not re.fullmatch(r"[0-9]{14}", expiry):
        return "grant-missing-expired-or-invalid"
    try:
        until = datetime.strptime(expiry, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return "grant-missing-expired-or-invalid"
    if int(datetime.now(timezone.utc).timestamp()) > int(until.timestamp()):
        return "grant-missing-expired-or-invalid"
    if not PRINCIPALS.is_file():
        return "principals-file-missing"
    principal = identity.split("@", 1)[0]
    expected = f'expiry-time="{expiry}Z" {principal}'
    if PRINCIPALS.read_text(encoding="ascii").strip() != expected:
        return "principals-file-mismatch"
    probe = "import os, sys; print('readable' if os.access(sys.argv[1], os.R_OK) else 'unreadable')"
    readable = command(
        "/usr/sbin/runuser", "-u", "arcforge", "--",
        "/usr/bin/python3", "-I", "-c", probe, str(PRINCIPALS),
    ).strip()
    if readable == "unreadable":
        return "principals-file-unreadable"
    if readable != "readable":
        return "diagnostic-unavailable"
    if not CA.is_file() or CA.read_text(encoding="ascii").split()[:2] != ca_key.split()[:2]:
        return "signing-ca-file-mismatch"
    required = {
        f"trustedusercakeys {CA}",
        "authorizedprincipalsfile /etc/ssh/arcforge-principals/%u",
        "pubkeyauthentication yes",
    }
    # Cloudflared dials localhost. Check either address and account for
    # sshd using either the loopback name or the numeric match host.
    matched = []
    for address in ("127.0.0.1", "::1"):
        for host in (address, "localhost"):
            config = command(
                "/usr/sbin/sshd", "-T", "-C",
                f"user=arcforge,host={host},addr={address},laddr={address},lport=2222",
            ).splitlines()
            matched.append(required.issubset(config))
    if not any(matched):
        return "sshd-on-disk-config-mismatch"
    if not all(matched):
        return "sshd-loopback-config-varies"
    return historical_refusal(identity)


if __name__ == "__main__":
    try:
        expected = json.load(sys.stdin)
        print(report(expected["identity"], expected["expiry"], expected["ca_key"]))
    except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError):
        print("diagnostic-unavailable")
