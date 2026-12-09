"""Report one non-sensitive reason from the rehearsal host's support SSH lane."""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys


CA = Path("/etc/ssh/arcforge-access-ca.pub")
PRINCIPALS = Path("/etc/ssh/arcforge-principals/arcforge")
# Signer and algorithms observed in the support certificate actually offered to
# b2ka0z. The state-to-file check alone does not compare the client's signer.
OBSERVED_SIGNER = "SHA256:W2VkHIpTXYGwytHPpYjK45gPjrPhxDmTN82BQ5uwQXM"
CERT_ALGORITHM = "ecdsa-sha2-nistp256-cert-v01@openssh.com"
SIGNER_ALGORITHM = "ecdsa-sha2-nistp256"


def command(*argv):
    return subprocess.run(argv, capture_output=True, text=True, timeout=8, check=True).stdout


def historical_refusal(identity, fingerprint):
    loopback = r"(?:127\.0\.0\.1|::1)"
    result = subprocess.run(
        ["/usr/bin/journalctl", "--no-pager", "--output=cat", "--since=6 hours ago",
         "--unit=ssh.service", "--unit=sshd.service",
         "--identifier=sshd", "--identifier=sshd-session", "--identifier=sshd-auth",
         rf"--grep=Refusing certificate ID|Failed publickey for arcforge from {loopback} port ",
         "-n", "100", "--reverse"],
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
    failed_login = re.compile(
        rf"Failed publickey for arcforge from {loopback} port [0-9]+ ssh2: "
        rf"\S+-CERT \S+ ID {re.escape(identity)} \(serial [0-9]+\) "
        rf"CA \S+ {re.escape(fingerprint)}(?: \[preauth\])?"
    )
    certificate_failed = False
    for line in result.stdout.splitlines():
        certificate_failed |= failed_login.fullmatch(line) is not None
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
    if certificate_failed:
        return "historical-sshd-certificate-failed-without-reason"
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
    fingerprint = command("/usr/bin/ssh-keygen", "-lf", str(CA)).split()[1]
    if fingerprint != OBSERVED_SIGNER:
        return "ca-differs-from-observed-support-certificate"
    required = {
        f"trustedusercakeys {CA}",
        "authorizedprincipalsfile /etc/ssh/arcforge-principals/%u",
        "pubkeyauthentication yes",
    }
    # Cloudflared dials localhost. Check either address and account for
    # sshd using either the loopback name or the numeric match host.
    matched = []
    algorithms_match = []
    for address in ("127.0.0.1", "::1"):
        for host in (address, "localhost"):
            config = command(
                "/usr/sbin/sshd", "-T", "-C",
                f"user=arcforge,host={host},addr={address},laddr={address},lport=2222",
            ).splitlines()
            matched.append(required.issubset(config))
            settings = dict(line.split(" ", 1) for line in config if " " in line)
            algorithms_match.append(
                CERT_ALGORITHM in settings.get("pubkeyacceptedalgorithms", "").split(",")
                and SIGNER_ALGORITHM in settings.get("casignaturealgorithms", "").split(",")
            )
    if not any(matched):
        return "sshd-on-disk-config-mismatch"
    if not all(matched):
        return "sshd-loopback-config-varies"
    if not any(algorithms_match):
        return "sshd-on-disk-rejects-support-certificate-algorithm"
    if not all(algorithms_match):
        return "sshd-loopback-config-varies"
    return historical_refusal(identity, fingerprint)


if __name__ == "__main__":
    try:
        expected = json.load(sys.stdin)
        print(report(expected["identity"], expected["expiry"], expected["ca_key"]))
    except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError):
        print("diagnostic-unavailable")
