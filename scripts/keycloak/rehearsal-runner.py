#!/usr/bin/python3 -I
"""Own the temporary Linode and Cloudflare resources for one rehearsal lease."""

import concurrent.futures
import datetime
from decimal import Decimal
import importlib.util
import ipaddress
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener


NAME = "keycloak-ha-rehearsal"
HOST = f"{NAME}.arcforge.au"
ISSUER = f"https://{HOST}/realms/rehearsal"
REGION = "ap-southeast"
PLAN = "g6-standard-2"
ACCOUNT = "fdc03af65091401927c0557d895df743"
SCHEMA = "keycloak_ha_rehearsal"
ENV_PATH = Path("/etc/arcforge/secrets/platform/apply/keycloak-rehearsal.env")
STATE_KEY = "/etc/arcforge/platform/tofu-state/keycloak-rehearsal.sops.yaml"
AGE_KEY = "/etc/arcforge/secrets/sops/platform.agekey"
TOFU = "/opt/platform-tools/bin/tofu"
SOPS = "/opt/platform-tools/bin/sops"
KEYS = {"CLOUDFLARE_API_TOKEN", "TF_VAR_linode_token", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"}
BASE_ENV = {"PATH": "/opt/platform-tools/bin:/usr/sbin:/usr/bin:/sbin:/bin", "HOME": "/root",
            "LANG": "C.UTF-8", "TF_IN_AUTOMATION": "1"}
CREATE_ADDRESSES = {"linode_instance.node[\"a\"]", "linode_instance.node[\"b\"]",
                    "tls_private_key.host[\"a\"]", "tls_private_key.host[\"b\"]", "linode_firewall.rehearsal[0]",
                    "random_bytes.tunnel[0]", "cloudflare_zero_trust_tunnel_cloudflared.rehearsal[0]",
                    "cloudflare_zero_trust_tunnel_cloudflared_config.rehearsal[0]", "cloudflare_dns_record.rehearsal[0]"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def http(base, route, token=None, method="GET", missing_ok=False):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with build_opener(NoRedirect()).open(Request(f"{base}{route}", headers=headers, method=method), timeout=15) as result:
            return json.load(result) if result.status != 204 else {}
    except HTTPError as error:
        if error.code == 404 and missing_ok:
            return None
        raise RuntimeError(f"provider {method} returned HTTP {error.code}") from None


def command(args, *, cwd=None, env=None, data=None, timeout=60, check=True):
    return subprocess.run(args, cwd=cwd, env=env or BASE_ENV, input=data, capture_output=True,
                          timeout=timeout, check=check)


def load_probe(path):
    spec = importlib.util.spec_from_file_location("rehearsal_oidc", path)
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    return probe


def mark_write_attempt(root):
    with (root / "write-attempted").open("xb") as marker:
        os.fsync(marker.fileno())
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def provider_env(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid or info.st_mode & 0o077:
        raise ValueError("rehearsal provider key file must be root-owned and private")
    result = {}
    for line in path.read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        key, _, value = line.partition("=")
        if key not in KEYS or key in result or not value or any(c.isspace() for c in value):
            raise ValueError("unexpected rehearsal provider key field")
        result[key] = value
    if result.keys() != KEYS:
        raise ValueError("rehearsal provider key file is incomplete")
    return result


def check_cost(instance_type):
    regional = next((price for price in instance_type["region_prices"] if price["id"] == REGION), instance_type["price"])
    hourly = Decimal(str(regional["hourly"]))
    if not hourly.is_finite() or hourly <= 0 or 2 * hourly * 24 > Decimal("2"):
        raise ValueError("the two Linodes exceed the US$2 ceiling at the current Sydney rate")
    return hourly


def check_plan(plan, direction):
    changes = {change["address"]: change["change"]["actions"] for change in plan.get("resource_changes", [])
               if change["mode"] == "managed" and change["change"]["actions"] != ["no-op"]}
    expected = set(changes)
    if direction == "create" and expected != CREATE_ADDRESSES:
        raise ValueError("the saved plan does not create exactly the rehearsal resources")
    if expected - CREATE_ADDRESSES or any(actions != [direction] for actions in changes.values()):
        raise ValueError("the saved plan includes changes beyond the requested lease operation")
    return bool(changes)


class Lease:
    def __init__(self, root):
        self.root = root
        self.source = root / "source"
        self.stack = self.source / "tofu/keycloak-rehearsal"
        self.record = json.loads((root / "lease.json").read_text())
        self.tag = f"{NAME}-{self.record['id']}"
        self.evidence = root / "evidence.json"
        self.token_env = None

    def linode(self, route, method="GET", missing_ok=False):
        return http("https://api.linode.com/v4", route, self.token_env["TF_VAR_linode_token"], method, missing_ok)

    def cloudflare(self, route, method="GET", missing_ok=False):
        response = http("https://api.cloudflare.com/client/v4", route, self.token_env["CLOUDFLARE_API_TOKEN"], method, missing_ok)
        if response is None:
            return None
        if not response.get("success"):
            raise RuntimeError("Cloudflare API request failed")
        return response["result"]

    def linode_filtered(self, endpoint, label):
        req = Request(f"https://api.linode.com/v4/{endpoint}", headers={
            "X-Filter": json.dumps({"label": label}),
            "Authorization": f"Bearer {self.token_env['TF_VAR_linode_token']}",
        })
        with build_opener(NoRedirect()).open(req, timeout=15) as response:
            result = json.load(response)
        if result.get("pages", 1) > 1 or any(row.get("label") != label for row in result["data"]):
            raise ValueError("Linode listing did not honor its exact label filter")
        return result["data"]

    def linodes(self):
        for node in ("a", "b"):
            yield from self.linode_filtered("linode/instances", f"{NAME}-{node}")

    def zone(self):
        zones = self.cloudflare("/zones?name=arcforge.au")
        if len(zones) != 1 or zones[0].get("name") != "arcforge.au" or zones[0]["account"]["id"] != ACCOUNT:
            raise ValueError("the rehearsal DNS zone did not match Platform's account")
        return zones[0]["id"]

    def dns(self):
        scope = f"/zones/{self.zone()}/dns_records"
        return scope, self.cloudflare(f"{scope}?{urlencode({'name.exact': HOST})}")

    def tunnels(self):
        scope = f"/accounts/{ACCOUNT}/cfd_tunnel"
        params = urlencode({"name": self.tag, "is_deleted": "false"})
        return scope, self.cloudflare(f"{scope}?{params}")

    def tofu(self, *args, timeout=100):
        passphrase = command([SOPS, "decrypt", "--extract", '["passphrase"]', STATE_KEY], cwd="/",
                             env={**BASE_ENV, "SOPS_AGE_KEY_FILE": AGE_KEY}).stdout.decode().strip()
        return command([TOFU, *args], cwd=self.stack, timeout=timeout,
                       env={**BASE_ENV, **self.token_env, "TF_VAR_state_passphrase": passphrase}).stdout

    def apply(self, direction):
        self.tofu("init", "-input=false", "-lockfile=readonly")
        additions = ("-var-file=rehearsal.tfvars.json",) if direction == "create" else ()
        self.tofu("plan", "-input=false", "-lock-timeout=15s", "-out=rehearsal.tfplan", *additions)
        plan = json.loads(self.tofu("show", "-json", "rehearsal.tfplan"))
        if check_plan(plan, direction):
            self.tofu("apply", "-input=false", "-lock-timeout=15s", "rehearsal.tfplan", timeout=240)

    def ssh(self, ip, *args, data=None, timeout=18, check=True):
        return command(["/usr/bin/ssh", "-F", "/dev/null", "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
                        "-o", "ConnectTimeout=5", "-o", "StrictHostKeyChecking=yes", "-o", "GlobalKnownHostsFile=/dev/null",
                        "-o", f"UserKnownHostsFile={self.root / 'known_hosts'}", "-i", str(self.root / "ssh"),
                        f"rehearsal@{ip}", *args], data=data, timeout=timeout, check=check)

    def guest(self, nodes, node, action, data=None, timeout=18, check=True):
        return self.ssh(nodes[node]["ipv4"], "sudo", "-n", "/usr/bin/python3", "/run/keycloak-rehearsal/guest.py",
                        action, node, data=json.dumps(data).encode() if data is not None else None,
                        timeout=timeout, check=check).returncode == 0

    def verify_node(self, row):
        if (row.get("label") not in (f"{NAME}-a", f"{NAME}-b") or row.get("region") != REGION
                or row.get("type") != PLAN or self.tag not in row.get("tags", [])
                or type(row.get("id")) is not int or row["id"] <= 0):
            raise ValueError("Linode is outside the lease ownership boundary")
        return row["id"]

    def run(self):
        hourly = check_cost(http("https://api.linode.com/v4", f"/linode/types/{PLAN}"))
        if list(self.linodes()) or self.dns()[1] or self.tunnels()[1]:
            raise ValueError("a rehearsal name is already in use")
        login = json.loads((self.root / "credentials.json").read_text())
        probe_module = load_probe(self.source / "scripts/keycloak/rehearsal-oidc.py")
        probe = probe_module.Probe(ISSUER)
        pin_text = (self.source / "versions.yaml").read_text()
        cf_pin = pin_text.split("  cloudflared:\n", 1)[1].split("\ntools:", 1)[0]
        pins = {"cloudflared_url": re.search(r"^    url: (https://\S+\.deb)$", cf_pin, re.M)[1],
                "cloudflared_sha256": re.search(r"^    sha256: ([a-f0-9]{64})$", cf_pin, re.M)[1],
                "keycloak_image": re.search(r"^keycloak_image: (quay.io/keycloak/keycloak:\S+@sha256:[a-f0-9]{64})$",
                                            (self.source / "ansible/roles/keycloak/defaults/main.yml").read_text(), re.M)[1]}
        command(["/usr/bin/ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(self.root / "ssh")])
        trace = command(["/usr/bin/curl", "-fsS4", "--max-time", "12", "https://www.cloudflare.com/cdn-cgi/trace"]).stdout.decode()
        ip = ipaddress.IPv4Address(re.search(r"^ip=([0-9.]+)$", trace, re.M)[1])
        if not ip.is_global:
            raise ValueError("gateway egress did not resolve to a public IPv4 address")
        expires = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)
        activation = {"gateway_ipv4": str(ip), "gateway_ssh_public_key": (self.root / "ssh.pub").read_text().strip(),
                      "run_id": self.record["id"], "expires_at": expires.strftime("%Y-%m-%dT%H:%M:%SZ")}
        (self.stack / "rehearsal.tfvars.json").write_text(json.dumps({"keycloak_rehearsal": activation}))
        mark_write_attempt(self.root)
        self.apply("create")
        outputs = json.loads(self.tofu("output", "-json"))
        nodes = outputs["nodes"]["value"]
        if nodes.keys() != {"a", "b"} or outputs["issuer"]["value"] != ISSUER:
            raise ValueError("unexpected rehearsal stack outputs")
        observed_ids = {row["label"][-1]: self.verify_node(row) for row in self.linodes()}
        if observed_ids != {node: int(row["linode_id"]) for node, row in nodes.items()}:
            raise ValueError("Linode provider readback differed from the saved state")
        (self.root / "known_hosts").write_text("".join(f"{ipaddress.IPv4Address(row['ipv4'])} {row['ssh_host_key']}\n"
                                                      for row in nodes.values()))
        self.record.update({"linodes": observed_ids, "hourly_per_node_usd": str(hourly)})
        self.evidence.write_text(json.dumps(self.record))
        guest_source = (self.source / "scripts/keycloak/rehearsal-guest.py").read_bytes()

        def prepare(node):
            ip = nodes[node]["ipv4"]
            probe_module.wait(lambda: self.ssh(ip, "true", check=False).returncode == 0, f"pinned SSH on node {node}", 180)
            self.ssh(ip, "sudo", "-n", "sh", "-c",
                     "'umask 077; install -d -m 0700 /run/keycloak-rehearsal; cat > /run/keycloak-rehearsal/guest.py'", data=guest_source)
            self.guest(nodes, node, "prepare", pins, timeout=480)

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(prepare, ("a", "b")))

        password = secrets.token_urlsafe(24)
        config = {"image": pins["keycloak_image"], "host": HOST, "schema": SCHEMA, "db_user": login["username"],
                  "db_password": login["password"], "tunnel_token": outputs["tunnel_token"]["value"],
                  "realm": probe_module.realm(password, probe.callback)}
        # Import once on A before B runs Liquibase against the shared schema.
        for node in ("a", "b"):
            self.guest(nodes, node, "start", config, timeout=60)
            probe_module.wait(lambda: self.guest(nodes, node, "ready", check=False), f"database readiness on {node}", 180)
            self.guest(nodes, node, "connect")
            probe_module.wait(lambda: probe.discover(node), f"Cloudflare traffic through {node}", 120)
            if node == "a":
                probe.before_outage(password)

        if not all(self.guest(nodes, node, "connected", check=False) for node in ("a", "b")):
            raise ValueError("both Cloudflare connectors must be ready before stopping node A")
        self.record["both_connectors_ready"] = True
        stopped_at = time.monotonic()
        a, b = observed_ids["a"], observed_ids["b"]
        self.linode(f"/linode/instances/{a}/shutdown", "POST")
        probe_module.wait(lambda: self.linode(f"/linode/instances/{a}")["status"] == "offline", "Linode A offline", 60)
        if self.linode(f"/linode/instances/{b}")["status"] != "running":
            raise ValueError("Linode B was not running after node A stopped")
        timings = probe.after_outage(password, stopped_at)
        self.record.update({"failover": "passed", "timings": timings})

    def clean_linodes(self):
        errors = []
        for row in list(self.linodes()):
            if self.tag not in row.get("tags", []):
                continue
            try:
                self.linode(f"/linode/instances/{self.verify_node(row)}", "DELETE", True)
            except Exception as error:
                errors.append(type(error).__name__)
        if errors or any(self.tag in row.get("tags", []) for row in self.linodes()):
            raise RuntimeError("Linode deletion still needs reconciliation")
        for identifier in self.record.get("linodes", {}).values():
            if self.linode(f"/linode/instances/{identifier}", missing_ok=True) is not None:
                raise RuntimeError("Linode remains addressable by its leased ID")

    def clean(self):
        if not (self.root / "write-attempted").exists():
            return
        # Out-of-state instances can exist after an uncertain provider create.
        # Delete them first using ownership tags, even if the state store is down.
        self.clean_linodes()
        firewall_endpoint = "networking/firewalls"
        firewall_label = f"kc-ha-{self.record['id']}"
        for row in self.linode_filtered(firewall_endpoint, firewall_label):
            if self.tag in row.get("tags", []) and type(row.get("id")) is int and row["id"] > 0:
                self.linode(f"/{firewall_endpoint}/{row['id']}", "DELETE", True)
        if any(self.tag in row.get("tags", []) for row in self.linode_filtered(firewall_endpoint, firewall_label)):
            raise RuntimeError("the rehearsal firewall is still visible after deletion")
        dns_path, dns = self.dns()
        for row in dns:
            if row.get("name") == HOST and row.get("comment") == self.tag:
                self.cloudflare(f"{dns_path}/{row['id']}", "DELETE", True)
        tunnel_path, tunnels = self.tunnels()
        for row in tunnels:
            if row.get("name") == self.tag and not row.get("deleted_at"):
                self.cloudflare(f"{tunnel_path}/{row['id']}", "DELETE", True)
        if (any(row.get("comment") == self.tag for row in self.dns()[1])
                or any(row.get("name") == self.tag and not row.get("deleted_at") for row in self.tunnels()[1])):
            raise RuntimeError("Cloudflare rehearsal route is still visible after deletion")
        self.apply("delete")


def main(action, root):
    os.umask(0o077)
    lease = Lease(root)
    failed = False
    if action == "run":
        try:
            lease.token_env = provider_env(ENV_PATH)
            lease.run()
        except Exception as error:
            failed = True
            lease.record["failover"] = "failed"
            lease.record["run_error"] = type(error).__name__
        finally:
            lease.evidence.write_text(json.dumps(lease.record))
            (root / "credentials.json").unlink(missing_ok=True)
    elif lease.evidence.is_file():
        lease.record.update(json.loads(lease.evidence.read_text()))
    (root / "credentials.json").unlink(missing_ok=True)
    try:
        if lease.token_env is None and (root / "write-attempted").exists():
            lease.token_env = provider_env(ENV_PATH)
        lease.clean()
    except Exception as error:
        print(f"cleanup pending ({type(error).__name__}); recovery timer will retry", file=sys.stderr)
        return 1
    lease.record["cloud_cleanup"] = "verified" if (root / "write-attempted").is_file() else "no-write-attempted"
    lease.record.setdefault("failover", "interrupted")
    receipt = json.dumps(lease.record, sort_keys=True)
    temporary = root.parent / "last-receipt.new"
    temporary.write_text(receipt + "\n")
    temporary.replace(root.parent / "last-receipt.json")
    shutil.rmtree(root)
    print(receipt)
    return int(failed or lease.record["failover"] != "passed") if action == "run" else 0


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("run", "clean"):
        sys.exit(2)
    try:
        sys.exit(main(sys.argv[1], Path(sys.argv[2])))
    except Exception as error:
        print(f"rehearsal stopped ({type(error).__name__})", file=sys.stderr)
        sys.exit(1)
