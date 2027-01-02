"""Read one company box. Return a private projection to the calling job only."""

import ipaddress
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from http.client import HTTPSConnection
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parents[2]
DIRECT = ROOT / "tofu/modules/team-cloud/direct"


def require(ok):
    if not ok:
        raise ValueError("Existing server evidence unavailable or inconsistent")


def uuid(value):
    require(str(UUID(value)) == value and UUID(value).int)
    return value


def backend():
    # Reuse the production backend and encryption key provider names. No
    # customers resources, provider credentials, tfvars or state copies.
    versions = (ROOT / "tofu/customers/versions.tf").read_text()
    block = versions.split('  backend "s3" {', 1)[1].split("\n}", 1)[0]
    require('use_lockfile                = true' in block and block.count("enforced = true") == 2)
    return ('terraform {\n  required_version = "1.13.1"\n  backend "s3" {' + block +
            '\n}\nvariable "state_passphrase" {\n  sensitive = true\n  type      = string\n}\n')


def environment(prefix):
    # Do not inherit CLI overrides, alternate endpoints or unrelated provider secrets.
    require(len(os.environ[prefix + "_PASSPHRASE"]) >= 32)
    require(os.environ[prefix + "_SESSION_TOKEN"])
    return dict(PATH=os.environ["PATH"], TF_IN_AUTOMATION="1",
                AWS_ACCESS_KEY_ID=os.environ[prefix + "_ACCESS_KEY_ID"],
                AWS_SECRET_ACCESS_KEY=os.environ[prefix + "_SECRET_ACCESS_KEY"],
                AWS_SESSION_TOKEN=os.environ[prefix + "_SESSION_TOKEN"],
                TF_VAR_state_passphrase=os.environ[prefix + "_PASSPHRASE"])


def tofu(folder, env, *args, codes=(0,)):
    result = subprocess.run(["tofu", *args], cwd=folder, env=env, stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=180)
    require(result.returncode in codes)
    return result.stdout


def gateways(box):
    require(re.fullmatch(r"[bc][0-9a-hjkmnp-tv-z]{5}", box))
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "main.tf").write_text(backend())
        env = dict(environment("INVENTORY"), TF_WORKSPACE="box-" + box)
        tofu(tmp, env, "init", "-input=false")
        return json.loads(tofu(tmp, env, "output", "-json", "gateways"))


def get(host, path, credential):
    conn = HTTPSConnection(host, timeout=8)
    try:
        conn.request("GET", path, headers={"Authorization": "Bearer " + os.environ[credential]})
        response = conn.getresponse()
        require(response.status == 200)
        return json.loads(response.read())
    finally:
        conn.close()


def project(owner, account_id, disk_id, size_gb):
    started = time.time()
    box, generation = owner["box"], owner["generation"]
    require(owner["owner"] == "arcforgelabs" and owner["active"] is True)
    require(type(generation) is int and 1 <= generation <= 99)
    require(re.fullmatch("[a-f0-9]{32}", account_id))
    server_id = uuid(owner["server_id"])
    disk_id = uuid(disk_id)
    require(type(size_gb) is int and size_gb > 0)
    rows = gateways(box)
    require(list(rows) == [box])
    row = rows[box]
    host = f"prod-gw-{box}-{generation:02}"
    require(row["account"] == owner["account"] and row["host"] == host)
    require(row["linode_id"] is None and row["server_id"] == server_id)
    ip, = row["public_ips"]
    require(str(ipaddress.IPv4Address(ip)) == ip)
    tunnel_id = uuid(row["tunnel_id"])
    server = get("api.vultr.com", "/v2/instances/" + server_id, "VULTR_READ")["instance"]
    require(server["id"] == server_id and server["label"] == host and server["main_ip"] == ip)
    require(server["status"] == "active" and server["power_status"] == "running")
    disk = get("api.vultr.com", "/v2/blocks/" + disk_id, "VULTR_READ")["block"]
    require(disk["id"] == disk_id and disk["attached_to_instance"] == server_id)
    require(disk["label"] == host + "-worktrees" and disk["size_gb"] == size_gb)
    require(disk["region"] == server["region"] and disk["block_type"] == "high_perf")
    response = get("api.cloudflare.com", f"/client/v4/accounts/{account_id}/cfd_tunnel/{tunnel_id}",
                   "CLOUDFLARE_READ")
    tunnel = response["result"]
    require(response["success"] is True and tunnel["id"] == tunnel_id)
    require(tunnel["status"] == "healthy" and not tunnel.get("deleted_at"))
    require(0 <= time.time() - started <= 60)
    fields = "account host linode_id server_id public_ips tunnel_id support_open ssh_group_support support_expiry"
    return dict(readAt=started, gateways={box: {k: row[k] for k in fields.split()}},
                vultr={k: server[k] for k in ("id", "label", "main_ip", "status", "power_status")},
                tunnel=dict(id=tunnel_id, status="healthy"),
                workDisk=dict(id=disk_id, size_gb=size_gb, attached_to_instance=server_id))


if __name__ == "__main__":
    try:
        require(os.name == "posix" and len(sys.argv) == 2)
        result = project(**json.load(sys.stdin))
        fd = os.open(sys.argv[1], os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w") as output:
            json.dump(result, output)
    except Exception:
        sys.exit("Stop. No verified inventory. Check the named asset, reader and provider records.")
