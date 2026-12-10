#!/usr/bin/python3 -I
"""Own the temporary Linode and Cloudflare resources for one rehearsal lease."""

import concurrent.futures
import datetime
from decimal import Decimal
import hashlib
import importlib.util
import ipaddress
import json
import math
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
MATCHED_FIREWALL = "linode_firewall.rehearsal[each.key].id"
TAILNET_TAG = "tag:keycloak-rehearsal"
KEY_HOLDER = Path("/etc/arcforge/secrets/platform")
STATE_KEY = "/etc/arcforge/platform/tofu-state/keycloak-rehearsal.sops.yaml"
AGE_KEY = "/etc/arcforge/secrets/sops/platform.agekey"
TOFU = "/opt/platform-tools/bin/tofu"
SOPS = "/opt/platform-tools/bin/sops"
KEYS = {"CLOUDFLARE_API_TOKEN", "TF_VAR_linode_token", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY",
        "TF_VAR_tailscale_oauth_client"}
BASE_ENV = {"PATH": "/opt/platform-tools/bin:/usr/sbin:/usr/bin:/sbin:/bin", "HOME": "/root",
            "LANG": "C.UTF-8", "TF_IN_AUTOMATION": "1"}
CREATE_ADDRESSES = {f'{address}["{node}"]' for node in ("a", "b") for address in (
    "linode_instance.node", "linode_firewall.rehearsal", "tls_private_key.host", "tailscale_tailnet_key.rehearsal",
)} | {"random_bytes.tunnel[0]", "cloudflare_zero_trust_tunnel_cloudflared.rehearsal[0]",
      "cloudflare_zero_trust_tunnel_cloudflared_config.rehearsal[0]", "cloudflare_dns_record.rehearsal[0]"}
DATABASE_CHECK = """
SELECT json_build_object(
  'role', r.rolname,
  'admin', r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication OR r.rolbypassrls,
  'member', EXISTS (SELECT 1 FROM pg_auth_members m WHERE m.member = r.oid),
  'database_create', has_database_privilege(current_database(), 'CREATE'),
  'schema_ok', has_schema_privilege(current_schema(), 'USAGE') AND has_schema_privilege(current_schema(), 'CREATE'),
  'other_create', EXISTS (SELECT 1 FROM pg_namespace n WHERE n.nspname <> current_schema() AND has_schema_privilege(n.oid, 'CREATE')),
  'schema', current_schema(),
  'version', current_setting('server_version_num'),
  'existing_tables', EXISTS (SELECT 1 FROM pg_tables t WHERE t.schemaname = current_schema())
)
FROM pg_roles r WHERE r.rolname = current_user;
"""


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


def durable_json(path, record):
    temporary = path.with_suffix(".new")
    with temporary.open("w") as stream:
        json.dump(record, stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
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
    if not re.fullmatch(r"tskey-client-[A-Za-z0-9]+-[A-Za-z0-9_-]+", result["TF_VAR_tailscale_oauth_client"]):
        raise ValueError("the rehearsal provider file does not contain a Tailscale OAuth client")
    return result


def check_cost(instance_type):
    regional = next((price for price in instance_type["region_prices"] if price["id"] == REGION), instance_type["price"])
    hourly = Decimal(str(regional["hourly"]))
    if not hourly.is_finite() or hourly <= 0:
        raise ValueError("the Sydney compute rate could not be verified")
    return hourly


def check_database_login(login):
    env = {**BASE_ENV, "PGHOST": "aws-ap-southeast-2-1.pg.psdb.cloud", "PGPORT": "5432", "PGDATABASE": "postgres",
           "PGUSER": login["username"], "PGPASSWORD": login["password"], "PGSSLMODE": "verify-full",
           "PGSSLROOTCERT": "/etc/ssl/certs/ca-certificates.crt", "PGSSLNEGOTIATION": "direct",
           "PGOPTIONS": f"-c search_path={SCHEMA}", "PGCONNECT_TIMEOUT": "10"}
    result = command(["/usr/lib/postgresql/18/bin/psql", "-XAtw", "-v", "ON_ERROR_STOP=1", "-c", DATABASE_CHECK],
                     env=env, timeout=20)
    value = json.loads(result.stdout)
    expected = {"role": login["username"].split(".")[0], "admin": False, "member": False, "database_create": False,
                "schema_ok": True, "other_create": False, "schema": SCHEMA, "version": "180007", "existing_tables": False}
    if value != expected:
        raise ValueError("the login does not have the expected limited access to the empty PostgreSQL 18.7 rehearsal schema")


def check_plan(plan, direction, lease_tag=None):
    changed = [change for change in plan.get("resource_changes", [])
               if change["mode"] == "managed" and change["change"]["actions"] != ["no-op"]]
    changes = {change["address"]: change["change"]["actions"] for change in changed}
    expected = set(changes)
    if direction == "create" and expected != CREATE_ADDRESSES:
        raise ValueError("the saved plan does not create exactly the rehearsal resources")
    if expected - CREATE_ADDRESSES or any(actions != [direction] for actions in changes.values()):
        raise ValueError("the saved plan includes changes beyond the requested lease operation")
    if direction == "delete" and lease_tag:
        for resource in changed:
            prior = resource["change"]["before"]
            kind = resource["type"]
            if ((kind in ("linode_instance", "linode_firewall") and lease_tag not in (prior.get("tags") or []))
                    or (kind == "cloudflare_dns_record" and prior.get("comment") != lease_tag)
                    or (kind == "cloudflare_zero_trust_tunnel_cloudflared" and prior.get("name") != lease_tag)):
                raise ValueError("a saved delete targets a resource owned by another lease")
    return bool(changes)


def has_unknown(value):
    if isinstance(value, dict):
        return any(has_unknown(child) for child in value.values())
    if isinstance(value, list):
        return any(has_unknown(child) for child in value)
    return value is True


def source_firewall_binding(main):
    # The plan reference list alone cannot distinguish a direct assignment
    # from an expression that computes another value from the same ID.
    node = re.search(r'^resource "linode_instance" "node" \{\n(.*?)^}', main, re.M | re.S)
    if not node or re.findall(r"^[ \t]*firewall_id[ \t]*=[ \t]*(.*)$", node[1], re.M) != [MATCHED_FIREWALL]:
        raise ValueError("the reviewed source must directly assign each Linode its corresponding firewall")


def plan_settings(plan, tag):
    settings = {"nodes": [], "firewalls": [], "tailnet_keys": []}
    configured = plan.get("configuration", {}).get("root_module", {}).get("resources", [])
    node_firewall = [row.get("expressions", {}).get("firewall_id", {}).get("references", [])
                     for row in configured if row.get("address") == "linode_instance.node"]
    expected_refs = {"linode_firewall.rehearsal", "each.key"}
    firewalls = {resource["address"]: resource["change"] for resource in plan["resource_changes"]
                 if resource["type"] == "linode_firewall"}
    for resource in plan["resource_changes"]:
        after = resource["change"]["after"]
        unknown = resource["change"].get("after_unknown", {})
        kind = resource["type"]
        if kind == "linode_instance":
            if (after.get("region") != REGION or after.get("type") != PLAN or after.get("backups_enabled")
                    or after.get("image") != "linode/ubuntu26.04" or tag not in after.get("tags", [])):
                raise ValueError("saved Linode plan differs from the approved rehearsal shape")
            if len(node_firewall) != 1 or set(node_firewall[0]) != expected_refs:
                raise ValueError("both Linodes must attach to their corresponding reviewed firewall")
            firewall_address = f'linode_firewall.rehearsal[{json.dumps(resource["index"])}]'
            firewall = firewalls.get(firewall_address, {})
            firewall_id = firewall.get("after", {}).get("id")
            if unknown.get("firewall_id"):
                attached = firewall.get("after_unknown", {}).get("id") is True
            else:
                attached = firewall_id is not None and str(after.get("firewall_id")) == str(firewall_id)
            if not attached:
                raise ValueError("a planned Linode does not attach to the reviewed firewall")
            fields = {key: after[key] for key in ("label", "region", "type", "image", "backups_enabled")}
            settings["nodes"].append({**fields, "firewall": firewall_address, "firewall_id_pending": unknown.get("firewall_id") is True})
        elif kind == "linode_firewall":
            if (after.get("inbound_policy") != "DROP" or after.get("inbound") or has_unknown(unknown.get("inbound"))
                    or after.get("outbound_policy") != "ACCEPT"):
                raise ValueError("saved cloud firewall must drop all inbound traffic")
            settings["firewalls"].append({"label": after["label"], "inbound_policy": "DROP", "inbound": [], "outbound_policy": "ACCEPT"})
        elif kind == "tailscale_tailnet_key":
            expected = {"reusable": False, "ephemeral": True, "preauthorized": True, "expiry": 3600, "tags": [TAILNET_TAG]}
            if any(after.get(key) != value for key, value in expected.items()):
                raise ValueError("the plan does not use one-hour ephemeral rehearsal-only tailnet join keys")
            settings["tailnet_keys"].append(expected)
        elif kind == "cloudflare_dns_record":
            if after.get("name") != HOST or not after.get("proxied") or after.get("type") != "CNAME" or after.get("comment") != tag:
                raise ValueError("saved DNS plan differs from the rehearsal route")
            settings["dns"] = {key: after[key] for key in ("name", "type", "proxied")}
        elif kind == "cloudflare_zero_trust_tunnel_cloudflared":
            if after.get("name") != tag or after.get("account_id") != ACCOUNT:
                raise ValueError("saved tunnel plan differs from the rehearsal account and name")
            settings["tunnel"] = {key: after[key] for key in ("name", "account_id")}
        elif kind == "cloudflare_zero_trust_tunnel_cloudflared_config":
            keys = ("hostname", "path", "service")
            ingress = [{key: rule[key] for key in keys if rule.get(key) is not None} for rule in after["config"]["ingress"]]
            expected = [{"hostname": HOST, "path": path, "service": "http://127.0.0.1:8080"}
                        for path in ("^/realms/rehearsal/", "^/resources/")] + [{"service": "http_status:404"}]
            if ingress != expected:
                raise ValueError("saved tunnel ingress differs from the synthetic realm routes")
            settings["ingress"] = ingress
    return settings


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
        token = {name: value for name, value in self.token_env.items() if not name.startswith("TF_VAR_")}
        tailscale = self.token_env["TF_VAR_tailscale_oauth_client"]
        return command([TOFU, *args], cwd=self.stack, timeout=timeout,
                       env={**BASE_ENV, **token, "LINODE_TOKEN": self.token_env["TF_VAR_linode_token"],
                            "TAILSCALE_OAUTH_CLIENT_ID": tailscale.split("-")[2], "TAILSCALE_OAUTH_CLIENT_SECRET": tailscale,
                            "TF_VAR_state_passphrase": passphrase}).stdout

    def saved_plan(self, direction):
        self.tofu("init", "-input=false", "-lockfile=readonly", f"-backend-config=key=leases/{self.record['id']}.tfstate")
        name = f"{direction}.tfplan"
        variables = ("-var-file=rehearsal.tfvars.json",) if direction == "create" else ()
        self.tofu("plan", "-input=false", "-lock-timeout=15s", f"-out={name}", *variables)
        plan = json.loads(self.tofu("show", "-json", name))
        changes = check_plan(plan, direction, self.tag)
        return plan, changes

    def plan_id(self):
        with (self.stack / "create.tfplan").open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()

    def ssh(self, ip, *args, data=None, timeout=18, check=True):
        return command(["/usr/bin/ssh", "-F", "/dev/null", "-p", "2222", "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
                        "-o", "ConnectTimeout=5", "-o", "StrictHostKeyChecking=yes", "-o", "GlobalKnownHostsFile=/dev/null",
                        "-o", f"UserKnownHostsFile={self.root / 'known_hosts'}", "-i", str(self.root / "ssh"),
                        f"rehearsal@{ip}", *args], data=data, timeout=timeout, check=check)

    def guest(self, nodes, node, action, data=None, timeout=18, check=True):
        return self.ssh(nodes[node]["ipv4"], "sudo", "-n", "/usr/bin/python3", "/run/keycloak-rehearsal/guest.py",
                        action, node, data=json.dumps(data).encode() if data is not None else None,
                        timeout=timeout, check=check).returncode == 0

    def tailnet_addresses(self, nodes):
        status = self.tailnet_status()
        if status is None:
            return False
        domain, peers = status
        for name, node in nodes.items():
            dns_name = f"{node['hostname']}.{domain}"
            matches = [p for p in peers if p.get("DNSName", "").rstrip(".") == dns_name and p.get("Online")
                       and set(p.get("Tags") or []) == {TAILNET_TAG}]
            if len(matches) != 1:
                return False
            v4 = next((ipaddress.ip_address(ip) for ip in matches[0]["TailscaleIPs"] if ":" not in ip), None)
            if v4 is None or v4 not in ipaddress.ip_network("100.64.0.0/10"):
                raise ValueError(f"node {name} did not have a private tailnet IPv4 address")
            node["ipv4"] = str(v4)
        return True

    def tailnet_status(self):
        try:
            observed = json.loads(command(["/usr/bin/tailscale", "status", "--json"], timeout=8).stdout)
        except (subprocess.SubprocessError, ValueError):
            return None
        domain = (observed.get("CurrentTailnet") or {}).get("MagicDNSSuffix")
        # Self.Online comes from the live control-plane map poll. Running alone can report cached peers.
        if (observed.get("BackendState") != "Running" or not domain
                or (observed.get("Self") or {}).get("Online") is not True):
            return None
        return domain.rstrip("."), (observed.get("Peer") or {}).values()

    def verify_tailnet_removal(self):
        status = self.tailnet_status()
        if status is None:
            raise RuntimeError("waiting for a live gateway tailnet status to verify device cleanup")
        domain, peers = status
        names = {f"{self.tag}-{node}.{domain}" for node in ("a", "b")}
        if any(peer.get("DNSName", "").rstrip(".") in names for peer in peers):
            raise RuntimeError("waiting for ephemeral rehearsal devices to expire from the tailnet")

    def verify_node(self, row):
        if (row.get("label") not in (f"{NAME}-a", f"{NAME}-b") or row.get("region") != REGION
                or row.get("type") != PLAN or self.tag not in row.get("tags", [])
                or type(row.get("id")) is not int or row["id"] <= 0):
            raise ValueError("Linode is outside the lease ownership boundary")
        return row["id"]

    def plan(self):
        hourly = check_cost(http("https://api.linode.com/v4", f"/linode/types/{PLAN}"))
        if list(self.linodes()) or self.dns()[1] or self.tunnels()[1]:
            raise ValueError("a rehearsal name is already in use")
        command(["/usr/bin/ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(self.root / "ssh")])
        expires = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)
        activation = {"gateway_ssh_public_key": (self.root / "ssh.pub").read_text().strip(),
                      "run_id": self.record["id"], "expires_at": expires.strftime("%Y-%m-%dT%H:%M:%SZ")}
        (self.stack / "rehearsal.tfvars.json").write_text(json.dumps({"keycloak_rehearsal": activation}))
        source_firewall_binding((self.stack / "main.tf").read_text())
        plan, _ = self.saved_plan("create")
        view = {"plan_id": self.plan_id(), "source": self.record["source"], "journal": self.record["journal"],
                **plan_settings(plan, self.tag), "managed_creates": sorted(CREATE_ADDRESSES),
                "hourly_per_node_usd": str(hourly), "pair_two_hours_usd": str(hourly * 4)}
        durable_json(self.root / "plan-receipt.json", view)
        print(json.dumps(view, sort_keys=True))

    def run(self):
        approved_plan = json.loads((self.root / "plan-receipt.json").read_text())
        hourly = check_cost(http("https://api.linode.com/v4", f"/linode/types/{PLAN}"))
        if self.plan_id() != approved_plan["plan_id"] or str(hourly) != approved_plan["hourly_per_node_usd"]:
            raise ValueError("the reviewed plan or Sydney rate changed")
        if list(self.linodes()) or self.dns()[1] or self.tunnels()[1]:
            raise ValueError("a rehearsal name became occupied after planning")
        login = json.loads((self.root / "credentials.json").read_text())
        check_database_login(login)
        probe_module = load_probe(self.source / "scripts/keycloak/rehearsal-oidc.py")
        probe = probe_module.Probe(ISSUER)
        pin_text = (self.source / "versions.yaml").read_text()
        cf_pin = pin_text.split("  cloudflared:\n", 1)[1].split("\ntools:", 1)[0]
        pins = {"cloudflared_url": re.search(r"^    url: (https://\S+\.deb)$", cf_pin, re.M)[1],
                "cloudflared_sha256": re.search(r"^    sha256: ([a-f0-9]{64})$", cf_pin, re.M)[1],
                "keycloak_image": re.search(r"^keycloak_image: (quay.io/keycloak/keycloak:\S+@sha256:[a-f0-9]{64})$",
                                            (self.source / "ansible/roles/keycloak/defaults/main.yml").read_text(), re.M)[1]}
        durable_json(self.root / "write-attempted", {"at": time.time()})
        self.tofu("apply", "-input=false", "-lock-timeout=15s", "create.tfplan", timeout=240)
        durable_json(self.root / "apply-finished", {"at": time.time()})
        outputs = json.loads(self.tofu("output", "-json"))
        nodes = outputs["nodes"]["value"]
        if nodes.keys() != {"a", "b"} or outputs["issuer"]["value"] != ISSUER:
            raise ValueError("unexpected rehearsal stack outputs")
        observed_ids = {row["label"][-1]: self.verify_node(row) for row in self.linodes()}
        if observed_ids != {node: int(row["linode_id"]) for node, row in nodes.items()}:
            raise ValueError("Linode provider readback differed from the saved state")
        for node, identifier in observed_ids.items():
            attached = self.linode(f"/linode/instances/{identifier}/firewalls")["data"]
            if len(attached) != 1 or attached[0].get("label") != f"kc-ha-{self.record['id']}-{node}":
                raise ValueError("the running Linode did not have its reviewed firewall attached")
        probe_module.wait(lambda: self.tailnet_addresses(nodes), "both isolated Tailscale peers", 240)
        (self.root / "known_hosts").write_text("".join(f"[{row['ipv4']}]:2222 {row['ssh_host_key']}\n"
                                                      for row in nodes.values()))
        self.record.update({"linodes": observed_ids, "hourly_per_node_usd": str(hourly)})
        durable_json(self.evidence, self.record)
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
            probe_module.wait(lambda: self.guest(nodes, node, "connected", check=False), f"Cloudflare connector {node}", 120)
            if node == "a":
                probe_module.wait(lambda: probe.discover("a"), "public Cloudflare traffic through A", 120)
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

    def clean_firewall(self):
        firewall_endpoint = "networking/firewalls"
        pending = []
        for node in ("a", "b"):
            firewall_label = f"kc-ha-{self.record['id']}-{node}"
            try:
                for row in self.linode_filtered(firewall_endpoint, firewall_label):
                    if self.tag in row.get("tags", []) and type(row.get("id")) is int and row["id"] > 0:
                        self.linode(f"/{firewall_endpoint}/{row['id']}", "DELETE", True)
                if any(self.tag in row.get("tags", []) for row in self.linode_filtered(firewall_endpoint, firewall_label)):
                    pending.append(node)
            except Exception:
                pending.append(node)
        if pending:
            raise RuntimeError("rehearsal firewall cleanup still pending for " + ", ".join(pending))

    def clean_cloudflare(self):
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

    def clean(self):
        attempted = self.root / "write-attempted"
        if not attempted.exists():
            return
        # Provider cleanup remains independent of OpenTofu and of other providers.
        errors = []
        for operation in (self.clean_linodes, self.clean_cloudflare, self.clean_firewall):
            try:
                operation()
            except Exception:
                errors.append(operation.__name__)
        if errors:
            raise RuntimeError("provider cleanup still pending for " + ", ".join(errors))
        _, changes = self.saved_plan("delete")
        if changes:
            self.tofu("apply", "-input=false", "-lock-timeout=15s", "delete.tfplan", timeout=240)
        self.verify_tailnet_removal()
        if not (self.root / "apply-finished").exists():
            # A successful API create can appear after the first inventory reads.
            # Hold the exact ownership keys for a delayed confirmation.
            confirmed_absence = self.root / "first-uncertain-cleanup"
            if not confirmed_absence.exists():
                durable_json(confirmed_absence, {"at": time.time()})
            if time.time() - confirmed_absence.stat().st_mtime < 900:
                raise RuntimeError("delayed provider confirmation pending after an interrupted apply")


def main(action, root):
    os.umask(0o077)
    lease = Lease(root)
    if action == "plan":
        lease.token_env = provider_env(KEY_HOLDER / "plan/keycloak-rehearsal.env")
        lease.plan()
        return 0
    failed = False
    if action == "run":
        try:
            lease.token_env = provider_env(KEY_HOLDER / "apply/keycloak-rehearsal.env")
            lease.run()
        except Exception as error:
            failed = True
            lease.record["failover"] = "failed"
            lease.record["run_error"] = type(error).__name__
        finally:
            try:
                durable_json(lease.evidence, lease.record)
            except OSError:
                pass
    elif lease.evidence.is_file():
        try:
            observation = json.loads(lease.evidence.read_text())
            for key in ("linodes", "hourly_per_node_usd", "failover", "timings", "run_error", "both_connectors_ready"):
                if key in observation:
                    lease.record[key] = observation[key]
        except (OSError, ValueError, TypeError):
            pass
    (root / "credentials.json").unlink(missing_ok=True)
    try:
        if lease.token_env is None and (root / "write-attempted").exists():
            lease.token_env = provider_env(KEY_HOLDER / "apply/keycloak-rehearsal.env")
        lease.clean()
    except Exception as error:
        print(f"cleanup pending ({type(error).__name__}); recovery timer will retry", file=sys.stderr)
        return 1
    attempted = root / "write-attempted"
    lease.record["cloud_cleanup"] = "verified" if attempted.is_file() else "no-write-attempted"
    if attempted.is_file() and (root / "plan-receipt.json").is_file():
        elapsed = time.time() - json.loads(attempted.read_text())["at"]
        rate = Decimal(json.loads((root / "plan-receipt.json").read_text())["hourly_per_node_usd"])
        lease.record["elapsed_to_verified_cleanup_s"] = round(elapsed, 2)
        lease.record["compute_estimate_usd"] = str(2 * max(1, math.ceil(elapsed / 3600)) * rate)
    lease.record.setdefault("failover", "interrupted")
    receipt = json.dumps(lease.record, sort_keys=True)
    durable_json(root.parent / "last-receipt.json", lease.record)
    shutil.rmtree(root)
    print(receipt)
    return int(failed or lease.record["failover"] != "passed") if action == "run" else 0


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("plan", "run", "clean"):
        sys.exit(2)
    try:
        sys.exit(main(sys.argv[1], Path(sys.argv[2])))
    except Exception as error:
        print(f"rehearsal stopped ({type(error).__name__})", file=sys.stderr)
        sys.exit(1)
