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
import sys

ROLES = ("writer-observer", "writer-supervisor", "writer-restore", "writer-dispatch")
CODE = Path("/opt/writer-recovery")
STATE = Path("/var/lib")
STAGE = Path("/run")
MASKS = Path("/etc/systemd/system")
UNITS = Path("/usr/local/lib/systemd/system")


def unpack(raw, expected, root):
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("Recovery bundle digest mismatch")
    data_files = {"openbao/" + f for f in ("oidc-role.json", "approver.hcl", "requester.hcl.tmpl")}
    files = json.loads(raw)
    if not isinstance(files, dict) or not {"restore_service.py", "restore_collector.py", "dispatch_fence.py",
        "cloud_https.py", "cloud_peer.py", "dispatch_transport.py", "pilot_engine.py",
        "release_snapshot.py", *data_files} <= files.keys():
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
    template = template.replace("@SOCKET@", access.get(account, ""))
    return template.replace("@ACCOUNT@", account).replace("@OTHER_STATE@", others)


def check(account):
    if account not in ROLES or os.geteuid() != pwd.getpwnam(account).pw_uid or not os.geteuid():
        raise PermissionError("Wrong recovery identity")
    for name in ROLES:
        directory = STATE / name
        if name == account:
            info = directory.lstat()
            if info.st_uid != os.geteuid() or info.st_mode & 0o7777 != 0o700:
                raise PermissionError("Unsafe recovery directory")
        elif any(os.access(directory, bit) for bit in (os.R_OK, os.W_OK, os.X_OK)):
            raise PermissionError("Shared recovery state")
    sys.path.insert(0, str(CODE))
    from fence_socket import Client, serve
    if account == "writer-dispatch":
        from dispatch_transport import serve_one
        import cloud_https, cloud_peer, release_snapshot, dispatch_channel, dispatch_evidence, github_evidence
        from jwt.algorithms import get_default_algorithms
        get_default_algorithms()["RS256"]
        return Client, serve_one, release_snapshot.owner, cloud_https.Stream, cloud_peer.google
    if account == "writer-supervisor":
        from dispatch_fence import Authority
        return Authority.release, serve
    if account == "writer-observer":
        from restore_collector import Collector
        return Collector
    from restore_service import restore
    from writer_control import role
    role("00000000-0000-4000-8000-000000000001", "100.64.0.10", "restore")
    return restore


def delivery_path(ticket, expected, now):
    if not re.fullmatch("[a-f0-9]{64}", expected) or set(ticket) != {"issued", "key_id", "signature"}:
        raise ValueError("Invalid delivery")
    issued = datetime.strptime(ticket["issued"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    key, signature = ticket["key_id"], ticket["signature"]
    if not (0 <= now - issued.timestamp() < 900 and re.fullmatch("[a-f0-9]{32}", key)
            and re.fullmatch("[a-f0-9]{64}", signature)):
        raise ValueError("Invalid delivery")

    path = (f"/arcforge-platform-tfstate-writer-restore/boot/{expected}.json"
            f"?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential={key}%2F{issued:%Y%m%d}%2Fauto%2Fs3%2Faws4_request"
            f"&X-Amz-Date={issued:%Y%m%dT%H%M%SZ}&X-Amz-Expires=900&X-Amz-SignedHeaders=host&X-Amz-Signature={signature}")
    return path


def download(ticket, expected, now):
    path = delivery_path(ticket, expected, now)
    client = http.client.HTTPSConnection("fdc03af65091401927c0557d895df743.r2.cloudflarestorage.com", timeout=15)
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
    with (CODE / "check.py").open("xb") as out:
        out.write(Path(__file__).read_bytes())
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
            or any(not user.pw_uid or user.pw_shell != "/usr/sbin/nologin" for user in identities)):
        raise PermissionError("Recovery identities must be separate and locked")
    subprocess.run(["systemctl", "daemon-reload"], check=True)
    for account in ROLES:
        subprocess.run(["runuser", "-u", account, "--", "/usr/bin/python3", "-I", "-B",
                        str(CODE / "check.py"), account], check=True)


if __name__ == "__main__":
    if Path(__file__) == CODE / "check.py":
        check(sys.argv[1])
    elif Path(__file__) == Path("/run/install-recovery.py") and os.geteuid() == 0:
        install(sys.argv[1])
    else:
        raise SystemExit(1)
