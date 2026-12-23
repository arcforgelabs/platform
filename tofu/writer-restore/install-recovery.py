import base64
from datetime import datetime, timezone
import hashlib
import http.client
import json
import os
from pathlib import Path
import pwd
import re
import subprocess
import ssl
from urllib.parse import quote
import sys

ROLES = ("writer-observer", "writer-supervisor", "writer-restore", "writer-dispatch", "writer-jwks", "writer-issuer")
CODE = Path("/opt/writer-recovery")
STATE = Path("/var/lib")
STAGE = Path("/run")
MASKS = Path("/etc/systemd/system")
RULE = Path("/etc/tmpfiles.d/writer-jwks.conf")
UNITS = Path("/usr/local/lib/systemd/system")


def unpack(raw, expected, root):
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("Recovery bundle digest mismatch")
    data_files = {"openbao/" + f for f in ("oidc-role.json", "approver.hcl", "requester.hcl.tmpl")}
    files = json.loads(raw)
    if not isinstance(files, dict) or not {"restore_service.py", "restore_collector.py", "dispatch_fence.py",
        "cloud_listener.py", "cloud_readers.py", "cloud_assignment.py", "cloud_responder.py",
        "cloud_https.py", "cloud_relay.py", "cloud_peer.py", "dispatch_transport.py", "dispatch_windows.py", "host_registration.py", "host_registry.py", "host_registry_authority.py", "host_registry_pair.py", "host_google.py", "pilot_engine.py",
        "requester_peer.py", "issuer_projection.py", "issuer_release.py", "issuer_journal.py", "issuer_service.py",
        "release_snapshot.py", "check.py", "dispatch_jwks.py", "jwks_service.py", *data_files} <= files.keys():
        raise ValueError("Incomplete recovery bundle")
    root.mkdir(mode=0o755)
    (root / "openbao").mkdir(mode=0o755)
    for name, source in files.items():
        if name not in data_files and not re.fullmatch("[a-z_]+[.]py", name):
            raise ValueError("Unexpected recovery file")
        with (root / name).open("x", encoding="utf-8") as out:
            out.write(source)


def render(template, account):
    others = " ".join(str(STATE / name) for name in ROLES if name != account)
    access = {
        "writer-supervisor": "RuntimeDirectory=writer-supervisor\nRuntimeDirectoryMode=0750\nGroup=writer-fence",
        "writer-restore": "SupplementaryGroups=writer-fence",
        "writer-dispatch": "SupplementaryGroups=writer-fence",
    }
    if account == "writer-jwks":
        template = template.replace("ReadWritePaths=/var/lib/@ACCOUNT@", "ReadWritePaths=/run/writer-jwks")
        access[account] = "IPAddressDeny=any\nSocketBindDeny=any\nRestrictNamespaces=yes\nLimitCORE=0"
    template = template.replace("@SOCKET@", access.get(account, ""))
    return template.replace("@ACCOUNT@", account).replace("@OTHER_STATE@", others)


def delivery_path(ticket, expected, now):
    if not re.fullmatch("[a-f0-9]{64}", expected) or set(ticket) != {"issued", "key_id", "session_token", "signature"}:
        raise ValueError("Invalid delivery")
    issued = datetime.strptime(ticket["issued"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    key, signature = ticket["key_id"], ticket["signature"]
    if not (0 <= now - issued.timestamp() < 900 and re.fullmatch("[a-zA-Z0-9_-]{16,128}", key)
            and re.fullmatch("[a-zA-Z0-9._~+/=-]{16,2048}", ticket["session_token"])
            and re.fullmatch("[a-f0-9]{64}", signature)):
        raise ValueError("Invalid delivery")

    path = (f"/arcforge-platform-tfstate-writer-restore/boot/{expected}.json"
            f"?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential={key}%2F{issued:%Y%m%d}%2Fauto%2Fs3%2Faws4_request"
            f"&X-Amz-Date={issued:%Y%m%dT%H%M%SZ}&X-Amz-Expires=900&X-Amz-SignedHeaders=host"
            f"&X-Amz-Security-Token={quote(ticket['session_token'], safe='')}&X-Amz-Signature={signature}")
    return path


def download(ticket, expected, now):
    path = delivery_path(ticket, expected, now)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_verify_locations(cafile="/etc/ssl/certs/ca-certificates.crt")
    client = http.client.HTTPSConnection("fdc03af65091401927c0557d895df743.r2.cloudflarestorage.com", timeout=15, context=ctx)
    try:
        client.request("GET", path)
        response = client.getresponse()
        if response.status != 200:
            raise ValueError("Delivery unavailable")
        body = response.read(1048577)
        if len(body) > 1048576 or hashlib.sha256(body).hexdigest() != expected:
            raise ValueError("Invalid delivery")
        return body
    finally:
        client.close()


def install(expected):
    os.umask(0o022)
    names = [name + ".service" for name in ROLES]
    for name in names:
        (MASKS / name).symlink_to("/dev/null")
    for name in names:
        if os.readlink(MASKS / name) != "/dev/null":
            raise PermissionError("Recovery unit is not masked")
    try:
        ticket = json.loads(base64.b64decode((STAGE / "recovery.ticket").read_bytes().strip(), validate=True))
        body = download(ticket, expected, datetime.now(timezone.utc).timestamp())
    except Exception:
        raise SystemExit("Recovery delivery refused") from None
    unpack(body, expected, CODE)
    template = (STAGE / "recovery.service.in").read_text()
    UNITS.mkdir(parents=True, exist_ok=True)
    subprocess.run(["groupadd", "--system", "writer-fence"], check=True)
    for account in ROLES:
        subprocess.run(["useradd", "--system", "--user-group", "--no-create-home",
                        "--home-dir", "/nonexistent", "--shell", "/usr/sbin/nologin", account], check=True)
        user = pwd.getpwnam(account)
        directory = STATE / account
        directory.mkdir(mode=0o700)
        os.chown(directory, user.pw_uid, user.pw_gid)
        with (UNITS / (account + ".service")).open("x") as out:
            out.write(render(template, account))
    identities = [pwd.getpwnam(name) for name in ROLES]
    if (len({user.pw_uid for user in identities}) != len(ROLES)
            or len({user.pw_gid for user in identities}) != len(ROLES)
            or any(not user.pw_uid or not user.pw_gid or user.pw_shell != "/usr/sbin/nologin" for user in identities)):
        raise PermissionError("Recovery identities must be separate and locked")
    subprocess.run(["passwd", "-l", "writer-jwks"], check=True)
    subprocess.run(["passwd", "-l", "writer-issuer"], check=True)
    if os.path.lexists(STAGE / "writer-issuer") or os.path.lexists(STAGE / "writer-requester"):
        raise FileExistsError("Unexpected issuer runtime")
    if os.path.lexists(STAGE / "writer-jwks"):
        raise FileExistsError("Unexpected JWKS runtime")
    with RULE.open("x") as out:
        out.write("d /run/writer-jwks 2750 writer-jwks writer-dispatch -\nd /run/writer-issuer 0700 writer-issuer writer-issuer -\nd /run/writer-requester 2710 writer-issuer writer-dispatch -\n")
    subprocess.run(["systemd-tmpfiles", "--create", str(RULE)], check=True)
    subprocess.run(["systemctl", "daemon-reload"], check=True)
    for account in ROLES:
        subprocess.run(["runuser", "-u", account, "--", "/usr/bin/python3", "-I", "-B",
                        str(CODE / "check.py"), account], check=True)


if __name__ == "__main__":
    if Path(__file__) == Path("/run/install-recovery.py") and os.geteuid() == 0:
        install(sys.argv[1])
    else:
        raise SystemExit(1)
