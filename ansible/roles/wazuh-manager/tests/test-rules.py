#!/usr/bin/env python3
"""Replays sample events through a running Wazuh manager's logtest socket and
checks which rule fires. Run as root on a host with
wazuh-manager 4.14 and the arcforge_*.xml rules installed:

    sudo python3 -I ansible/roles/wazuh-manager/tests/test-rules.py

The deploy source list must hold 100.64.0.10 (the test gateway address),
the person-device list 100.70.1.1 and the operator-device list 100.70.1.1
and 100.70.1.2. The Keycloak decoder must be installed.
The samples are synthetic. Field shapes follow files/cloud_audit.py;
provider event names marked "check in a test" in the rules are guesses until
a real record is replayed.

Before the replay it reads platform_operators in ansible/inventory/hosts.yml:
each key must parse, hold no placeholder, a security key must carry
verify-required, and rule 100305 must pin the fingerprint of the samuel key
(#1106). That check alone needs no Wazuh manager and no root:

    python3 -I ansible/roles/wazuh-manager/tests/test-rules.py --operator-keys

logtest does not run the file integrity decoder, so a case with log format
"fim" goes another way: the event goes to analysisd's queue socket as an
agent's file integrity message, and the case reads the new alert from
alerts.json. Its location is the agent name.
"""
import base64
import hashlib
import json
import os
import re
import socket
import struct
import sys
import time

SOCK = "/var/ossec/queue/sockets/logtest"
QUEUE = "/var/ossec/queue/sockets/queue"
ALERTS = "/var/ossec/logs/alerts/alerts.json"

HERE = os.path.dirname(os.path.abspath(__file__))
INVENTORY = os.path.join(HERE, "..", "..", "..", "inventory", "hosts.yml")
HOSTS_RULES = os.path.join(HERE, "..", "files", "rules", "arcforge_hosts.xml")
KEY_TYPE = re.compile(r"(?:^|\s)((?:sk-)?(?:ssh|ecdsa)-[A-Za-z0-9@.-]+)\s+(\S+)")
SK_ED25519 = "sk-ssh-ed25519@openssh.com"


def parse_key(line):
    """(options, key type, SHA256 fingerprint as sshd logs it) of one
    authorized_keys line. Raises ValueError when sshd could not read it."""
    found = KEY_TYPE.search(line)
    if not found:
        raise ValueError("no key type")
    options, kind = line[:found.start(1)].strip(), found.group(1)
    try:
        blob = base64.b64decode(found.group(2), validate=True)
    except ValueError:
        raise ValueError("the key is not base64") from None
    parts, rest = [], blob
    while rest:
        if len(rest) < 4 or len(rest) < 4 + int.from_bytes(rest[:4], "big"):
            raise ValueError("the key is cut short")
        size = int.from_bytes(rest[:4], "big")
        parts.append(rest[4:4 + size])
        rest = rest[4 + size:]
    if not parts or parts[0] != kind.encode():
        raise ValueError("the key does not match its type")
    if "ed25519" in kind and (len(parts) != (3 if kind.startswith("sk-") else 2) or len(parts[1]) != 32):
        raise ValueError("not an Ed25519 public key")
    return options, kind, base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")


def operator_keys():
    """Checks the gateway operator keys in the inventory against sshd's
    format and against rule 100305 (every samuel key, backups included).
    Returns (errors, the fingerprint of samuel's first key)."""
    errors, samuel = [], None
    with open(INVENTORY) as f:
        block = re.search(r"^( +)platform_operators:\n((?:\1  .*\n)+)", f.read(), re.M)
    rows = re.findall(r"- name: (\S+)\n +ssh_public_key: (.+)\n((?: +ssh_backup_keys:\n(?: +- .+\n)+)?)",
                      block.group(2)) if block else []
    if "samuel" not in {name for name, _, _ in rows}:
        errors.append("platform_operators has no samuel row")
    keys = [(name, line) for name, first, backups in rows
            for line in [first] + re.findall(r"^ +- (.+)$", backups, re.M)]
    samuel_fps = []
    for name, line in keys:
        if "__" in line:
            errors.append(f"operator {name}: the key is still a placeholder")
            continue
        try:
            options, kind, fingerprint = parse_key(line)
        except ValueError as e:
            errors.append(f"operator {name}: sshd cannot read the key ({e})")
            continue
        if kind.startswith("sk-") and "verify-required" not in options.split(","):
            errors.append(f"operator {name}: a security key needs the verify-required option")
        if name == "samuel":
            if kind != SK_ED25519:
                errors.append(f"operator samuel: the key type is {kind}, not {SK_ED25519}")
                continue
            samuel = samuel or fingerprint
            samuel_fps.append(fingerprint.replace("+", "\\+"))
    if samuel_fps:
        # One key: the plain fingerprint. With backup keys: (?:first|backup|...).
        want = ": ED25519-SK SHA256:" + (samuel_fps[0] if len(samuel_fps) == 1
                                         else "(?:" + "|".join(samuel_fps) + ")") + "$"
        with open(HOSTS_RULES) as f:
            rule = re.search(r'<rule id="100305".*?</rule>', f.read(), re.S)
        got = re.search(r"<match[^>]*>(.*?)</match>", rule.group(0)) if rule else None
        if not got or got.group(1) != want:
            errors.append(f"rule 100305 does not pin the samuel key in the inventory; its match must be: {want}")
    return errors, samuel


OPERATOR_ERRORS, SAMUEL_KEY = operator_keys()
# As sshd logs the samuel key. Without a readable key the replay still runs.
SAMUEL_SK = "ED25519-SK SHA256:" + (SAMUEL_KEY or "abc")


def ca(source, **kw):
    return json.dumps({"cloud_audit": {"source": source, **kw}})


def bao(operation, path, ip, error=None, policies=("default", "gw")):
    """An OpenBao audit log response line (values HMAC'd in real life)."""
    line = {"type": "response", "auth": {"policies": list(policies), "display_name": "cert-gw"},
            "request": {"operation": operation, "path": path, "remote_address": ip}}
    if error:
        line["error"] = error
    return json.dumps(line)


def fim(path, change="modified"):
    """A file integrity event as an agent sends it (attributes only, as
    report_changes is off)."""
    now = int(time.time())
    attrs = {"type": "file", "size": 10, "perm": "rw-r-----", "uid": "0", "gid": "0",
             "user_name": "root", "group_name": "root", "inode": 1, "mtime": now,
             "hash_md5": "0" * 32, "hash_sha1": "0" * 40, "hash_sha256": "0" * 64, "checksum": "0" * 40}
    data = {"path": path, "version": 2.0, "mode": "realtime", "type": change, "timestamp": now, "attributes": attrs}
    if change == "modified":
        data["changed_attributes"] = ["size"]
        data["old_attributes"] = dict(attrs, size=9)
    return json.dumps({"type": "event", "data": data})


GATEWAY, STAFF, CUSTOMER = "prod-forge-gateway", "prod-staff-keycloak", "prod-keycloak"


def kc(host, level, body):
    """A Keycloak event line as the journal hands it to Wazuh."""
    return (f"Oct 26 05:00:00 {host} keycloak[99]: 2026-10-26 05:00:00,000 {level:<5} "
            f"[org.keycloak.events] (executor-thread-1) {body}")


def kv(**kw):
    return ", ".join(f'{k}="{v}"' for k, v in kw.items())


def kc_user(host, type_, realm, client, ip, error=None, **details):
    body = kv(type=type_, realmId="r1", realmName=realm, clientId=client, userId="u1",
              sessionId="s1", ipAddress=ip)
    if error:
        body += ", " + kv(error=error)
    if details:
        body += ", " + kv(**details)
    return kc(host, "WARN" if error else "INFO", body)


def kc_admin(host, op, realm, client, rtype, path):
    return kc(host, "INFO", kv(operationType=op, realmId="r0", realmName=realm, clientId=client,
                               userId="u0", ipAddress="100.64.0.10", resourceType=rtype, resourcePath=path))


CASES = [
    # (name, location, log_format, event, expected rule id, expected level)
    ("linode breakglass sign-in", "/var/log/cloud-audit/linode.json", "json",
     ca("linode", kind="login", action="login", actor="breakglass-1", ip="203.0.113.5",
        breakglass="yes", first_seen_ip="yes"), "100110", 15),
    ("linode sign-in from a new address", "/var/log/cloud-audit/linode.json", "json",
     ca("linode", kind="login", action="login", actor="samuel", ip="203.0.113.6", first_seen_ip="yes"), "100111", 12),
    ("linode root password reset", "/var/log/cloud-audit/linode.json", "json",
     ca("linode", kind="event", action="password_reset", actor="samuel", target="prod-forge-gateway"), "100120", 15),
    ("linode rebuild", "/var/log/cloud-audit/linode.json", "json",
     ca("linode", kind="event", action="linode_rebuild", actor="x", target="bao-1"), "100120", 15),
    ("linode rescue boot", "/var/log/cloud-audit/linode.json", "json",
     ca("linode", kind="event", action="linode_boot", actor="x", target="bao-1", message="Booted into Rescue Mode"), "100121", 15),
    ("linode normal boot", "/var/log/cloud-audit/linode.json", "json",
     ca("linode", kind="event", action="linode_boot", actor="x", target="bao-1", message="Linode booted"), "100100", 3),
    ("linode host restart", "/var/log/cloud-audit/linode.json", "json",
     ca("linode", kind="event", action="host_reboot", actor="", target="prod-forge-gateway"), "100127", 12),
    ("linode watchdog reboot", "/var/log/cloud-audit/linode.json", "json",
     ca("linode", kind="event", action="lassie_reboot", target="prod-arc-haven"), "100127", 12),
    ("linode host downtime ticket", "/var/log/cloud-audit/linode.json", "json",
     ca("linode", kind="ticket", action="ticket_open", id="27896690", actor="linode",
        target="prod-forge-gateway", message="Emergency Maintenance - Host Downtime"), "100128", 12),
    ("linode other ticket", "/var/log/cloud-audit/linode.json", "json",
     ca("linode", kind="ticket", action="ticket_open", id="27889896", actor="samuel", message="SMTP restrictions"), "100100", 3),
    ("linode lish boot", "/var/log/cloud-audit/linode.json", "json",
     ca("linode", kind="event", action="lish_boot", actor="x", target="bao-1"), "100122", 12),
    ("linode user create", "/var/log/cloud-audit/linode.json", "json",
     ca("linode", kind="event", action="user_create", actor="x", target="eve"), "100123", 15),
    ("linode 2FA off", "/var/log/cloud-audit/linode.json", "json",
     ca("linode", kind="event", action="tfa_disabled", actor="x"), "100123", 15),
    ("linode token create", "/var/log/cloud-audit/linode.json", "json",
     ca("linode", kind="event", action="token_create", actor="x"), "100124", 12),
    ("linode firewall rules", "/var/log/cloud-audit/linode.json", "json",
     ca("linode", kind="event", action="firewall_rules_update", actor="x", target="fw"), "100125", 12),
    ("cloudflare retired token used", "/var/log/cloud-audit/cloudflare.json", "json",
     ca("cloudflare", kind="audit", action="update", actor_id="tok1", retired_token="yes", target_type="zone"), "100210", 15),
    ("cloudflare global api key view", "/var/log/cloud-audit/cloudflare.json", "json",
     ca("cloudflare", kind="audit", action="API_key_view", actor="samuel@example.test", target_type="user"), "100211", 15),
    ("cloudflare member add", "/var/log/cloud-audit/cloudflare.json", "json",
     ca("cloudflare", kind="audit", action="add", actor="x", target_type="account_member"), "100212", 15),
    ("cloudflare R2 lock change", "/var/log/cloud-audit/cloudflare.json", "json",
     ca("cloudflare", kind="audit", action="bucket_lock_update", actor="x", target_type="r2_bucket", target="arcforge-wazuh-archive"), "100213", 15),
    ("cloudflare sign-in", "/var/log/cloud-audit/cloudflare.json", "json",
     ca("cloudflare", kind="audit", action="login", actor="x", target_type="user"), "100214", 12),
    ("cloudflare arcforge.au TXT added by a person", "/var/log/cloud-audit/cloudflare.json", "json",
     ca("cloudflare", kind="audit", action="rec_add", actor="x", target_type="DNS_record", zone="arcforge.au", dns_by_other="yes"), "100219", 15),
    ("cloudflare arcforge.au record by OpenTofu", "/var/log/cloud-audit/cloudflare.json", "json",
     ca("cloudflare", kind="audit", action="rec_set", actor="tofu", target_type="DNS_record", zone="arcforge.au", by_tofu="yes"), "100222", 8),
    ("cloudflare arcforge.au zone setting by a person", "/var/log/cloud-audit/cloudflare.json", "json",
     ca("cloudflare", kind="audit", action="update", actor="x", target_type="zone", zone="arcforge.au", by_tofu="no"), "100220", 15),
    ("cloudflare DNSSEC turned off", "/var/log/cloud-audit/cloudflare.json", "json",
     ca("cloudflare", kind="audit", action="dnssec_disable", actor="tofu", target_type="zone", zone="arcforge.au", by_tofu="yes"), "100221", 15),
    ("cloudflare token create", "/var/log/cloud-audit/cloudflare.json", "json",
     ca("cloudflare", kind="audit", action="create", actor="x", target_type="API_token"), "100215", 12),
    ("cloudflare access policy", "/var/log/cloud-audit/cloudflare.json", "json",
     ca("cloudflare", kind="audit", action="update", actor="x", target_type="access_policy"), "100216", 12),
    ("cloudflare tunnel", "/var/log/cloud-audit/cloudflare.json", "json",
     ca("cloudflare", kind="audit", action="delete", actor="x", target_type="tunnel"), "100217", 12),
    ("cloudflare DNS by another actor", "/var/log/cloud-audit/cloudflare.json", "json",
     ca("cloudflare", kind="audit", action="rec_add", actor="x", target_type="DNS_record", dns_by_other="yes"), "100218", 12),
    ("cloudflare other", "/var/log/cloud-audit/cloudflare.json", "json",
     ca("cloudflare", kind="audit", action="rec_add", actor="tofu", target_type="DNS_record"), "100200", 3),
    ("tailscale policy change", "/var/log/cloud-audit/tailscale.json", "json",
     ca("tailscale", kind="configuration", action="TAILNET.ACL.UPDATE", actor="samuel", target_type="TAILNET"), "100260", 12),
    ("tailscale device added", "/var/log/cloud-audit/tailscale.json", "json",
     ca("tailscale", kind="configuration", action="NODE.-.CREATE", actor="samuel", target="wazuh-1"), "100261", 12),
    ("tailscale oauth client", "/var/log/cloud-audit/tailscale.json", "json",
     ca("tailscale", kind="configuration", action="OAUTH_CLIENT.-.CREATE", actor="samuel", target_type="OAUTH_CLIENT"), "100262", 12),
    ("tailscale role change", "/var/log/cloud-audit/tailscale.json", "json",
     ca("tailscale", kind="configuration", action="USER.ROLE.UPDATE", actor="samuel"), "100263", 15),
    ("tailscale logstream removed", "/var/log/cloud-audit/tailscale.json", "json",
     ca("tailscale", kind="configuration", action="TAILNET.LOGSTREAM_ENDPOINT.DELETE", actor="samuel"), "100264", 15),
    ("tailscale webhook in details", "/var/log/cloud-audit/tailscale.json", "json",
     ca("tailscale", kind="configuration", action="TAILNET.-.UPDATE", actor="samuel",
        details="Update subscribed events for webhook endpoint"), "100265", 15),
    ("tailscale token by unlisted client", "/var/log/cloud-audit/tailscale.json", "json",
     ca("tailscale", kind="configuration", action="OAUTH_ACCESS_TOKEN.-.CREATE", actor="kOther1CNTRL",
        known_client="no"), "100266", 12),
    ("tailscale token by listed client", "/var/log/cloud-audit/tailscale.json", "json",
     ca("tailscale", kind="configuration", action="OAUTH_ACCESS_TOKEN.-.CREATE", actor="kAudit1CNTRL",
        known_client="yes"), "100250", 3),
    ("tailscale tag change", "/var/log/cloud-audit/tailscale.json", "json",
     ca("tailscale", kind="configuration", action="NODE.TAGS.UPDATE", actor="samuel", target="wazuh-1"), "100267", 12),
    ("tailscale device approval off", "/var/log/cloud-audit/tailscale.json", "json",
     ca("tailscale", kind="configuration", action="TAILNET.DEVICE_APPROVAL.UPDATE", actor="samuel"), "100268", 12),
    ("tailscale other", "/var/log/cloud-audit/tailscale.json", "json",
     ca("tailscale", kind="configuration", action="NODE.NAME.UPDATE", actor="samuel"), "100250", 3),
    ("ssh root from outside the deploy path", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 wazuh-1 sshd[1234]: Accepted publickey for root from 100.70.1.1 port 51234 ssh2: ED25519 SHA256:abc",
     "100300", 15),
    ("ssh root from the gateway (deploy path)", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 wazuh-1 sshd[1234]: Accepted publickey for root from 100.64.0.10 port 51234 ssh2: ED25519 SHA256:abc",
     "5715", 3),
    ("ssh on the staff keycloak box, deploy path too", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 prod-staff-keycloak sshd[1234]: Accepted publickey for root from 100.64.0.10 port 51234 ssh2: ED25519 SHA256:abc",
     "100301", 15),
    ("gateway operator samuel with a plain key from an operator device", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 prod-forge-gateway sshd-session[1234]: Accepted publickey for samuel from 100.70.1.2 port 51234 ssh2: ED25519 SHA256:abc",
     "100302", 12),
    ("gateway operator samuel from another address", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 prod-forge-gateway sshd-session[1234]: Accepted publickey for samuel from 100.99.1.1 port 51234 ssh2: ED25519 SHA256:abc",
     "100300", 15),
    ("samuel from an operator device on another box", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 wazuh-1 sshd[1234]: Accepted publickey for samuel from 100.70.1.2 port 51234 ssh2: ED25519 SHA256:abc",
     "100300", 15),
    ("other user on the gateway from an operator device", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 prod-forge-gateway sshd-session[1234]: Accepted publickey for root from 100.70.1.2 port 51234 ssh2: ED25519 SHA256:abc",
     "100300", 15),
    ("gateway operator samuel with the YubiKey key from an operator device", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 prod-forge-gateway sshd-session[1234]: Accepted publickey for samuel from 100.70.1.2 port 51234 ssh2: " + SAMUEL_SK,
     "100305", 10),
    ("gateway operator samuel with the YubiKey key from another address", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 prod-forge-gateway sshd-session[1234]: Accepted publickey for samuel from 100.99.1.1 port 51234 ssh2: " + SAMUEL_SK,
     "100300", 15),
    ("samuel with the YubiKey key from an operator device on another box", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 wazuh-1 sshd[1234]: Accepted publickey for samuel from 100.70.1.2 port 51234 ssh2: " + SAMUEL_SK,
     "100300", 15),
    ("gateway operator samuel with another ED25519-SK key (not the inventory key)", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 prod-forge-gateway sshd-session[1234]: Accepted publickey for samuel from 100.70.1.2 port 51234 ssh2: ED25519-SK SHA256:otherSecurityKey",
     "100302", 12),
    ("gateway operator samuel with text after the pinned fingerprint", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 prod-forge-gateway sshd-session[1234]: Accepted publickey for samuel from 100.70.1.2 port 51234 ssh2: " + SAMUEL_SK + "x",
     "100302", 12),
    ("gateway operator samuel with an ECDSA security key (not ED25519-SK)", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 prod-forge-gateway sshd-session[1234]: Accepted publickey for samuel from 100.70.1.2 port 51234 ssh2: ECDSA-SK SHA256:abc",
     "100302", 12),
    ("gateway forge-agent from an operator device", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 prod-forge-gateway sshd-session[1234]: Accepted publickey for forge-agent from 100.70.1.2 port 51234 ssh2: ED25519 SHA256:abc",
     "100304", 12),
    ("gateway forge-agent with a security key stays high", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 prod-forge-gateway sshd-session[1234]: Accepted publickey for forge-agent from 100.70.1.2 port 51234 ssh2: " + SAMUEL_SK,
     "100304", 12),
    ("gateway forge-agent from another address", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 prod-forge-gateway sshd-session[1234]: Accepted publickey for forge-agent from 100.99.1.1 port 51234 ssh2: ED25519 SHA256:abc",
     "100300", 15),
    ("forge-agent from an operator device on another box", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 wazuh-1 sshd[1234]: Accepted publickey for forge-agent from 100.70.1.2 port 51234 ssh2: ED25519 SHA256:abc",
     "100300", 15),
    ("gateway user forge-agent2 is not forge-agent", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 prod-forge-gateway sshd-session[1234]: Accepted publickey for forge-agent2 from 100.70.1.2 port 51234 ssh2: ED25519 SHA256:abc",
     "100300", 15),
    ("gateway user xsamuel with a security key is not samuel", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 prod-forge-gateway sshd-session[1234]: Accepted publickey for xsamuel from 100.70.1.2 port 51234 ssh2: " + SAMUEL_SK,
     "100300", 15),
    ("gateway root with a security key from an operator device", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 prod-forge-gateway sshd-session[1234]: Accepted publickey for root from 100.70.1.2 port 51234 ssh2: " + SAMUEL_SK,
     "100300", 15),
    ("gateway arc-operator with the OpenBao certificate", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 prod-forge-gateway sshd-session[1234]: Accepted publickey for arc-operator from 100.99.1.1 port 51234 ssh2: "
     "ED25519-CERT SHA256:abc ID vault-arc-0a1b (serial 42) CA ED25519 SHA256:C1lMn35PaW7xep4jCu4CGVD9up0l+GYBmrHMMbrKS1I",
     "100303", 12),
    ("gateway arc-operator with another CA", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 prod-forge-gateway sshd-session[1234]: Accepted publickey for arc-operator from 100.99.1.1 port 51234 ssh2: "
     "ED25519-CERT SHA256:abc ID x (serial 1) CA ED25519 SHA256:C1lMn35PaW7xep4jCu4CGVD9up0l+GYBmrHMMbrKS1I (serial 2) CA ED25519 SHA256:other",
     "100300", 15),
    ("gateway arc-operator with a plain key", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 prod-forge-gateway sshd-session[1234]: Accepted publickey for arc-operator from 100.99.1.1 port 51234 ssh2: ED25519 SHA256:abc",
     "100300", 15),
    ("ssh arcforge user", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 gw sshd[1234]: Accepted publickey for arcforge from 100.70.1.1 port 51234 ssh2: ED25519 SHA256:abc",
     "5715", 3),
    ("openbao generate-root", "/var/log/openbao/audit.log", "json",
     json.dumps({"type": "request", "request": {"operation": "update", "path": "sys/generate-root/attempt"}}), "100401", 15),
    ("openbao root token use", "/var/log/openbao/audit.log", "json",
     json.dumps({"type": "response", "auth": {"policies": ["root"]}, "request": {"operation": "read", "path": "kv/data/x"}}), "100402", 15),
    ("openbao audit device off", "/var/log/openbao/audit.log", "json",
     bao(operation="delete", path="sys/audit/file", ip="100.64.0.10"), "100403", 15),
    ("openbao canary read", "/var/log/openbao/audit.log", "json",
     bao(operation="read", path="secret/data/break-glass/3f9a1c07", ip="100.70.1.1"), "100404", 15),
    ("openbao canary list, denied", "/var/log/openbao/audit.log", "json",
     bao(operation="list", path="secret/metadata/break-glass/", ip="100.64.0.10", error="permission denied"), "100404", 15),
    ("openbao policy change not from the gateway", "/var/log/openbao/audit.log", "json",
     bao(operation="update", path="sys/policies/acl/gw", ip="100.70.9.9"), "100405", 15),
    ("openbao policy change by tofu", "/var/log/openbao/audit.log", "json",
     bao(operation="update", path="sys/policies/acl/gw", ip="100.64.0.10"), "100406", 8),
    ("openbao one permission denied", "/var/log/openbao/audit.log", "json",
     bao(operation="read", path="kv/data/x", ip="100.70.9.8", error="1 error occurred:\n\t* permission denied\n\n"),
     "100407", 5),
    ("openbao permission denied burst", "/var/log/openbao/audit.log", "json",
     [bao(operation="read", path=f"kv/data/x{i}", ip="100.70.9.7", error="permission denied") for i in range(10)],
     "100408", 12),
    ("openbao staff sign-in keys changed not from the gateway", "/var/log/openbao/audit.log", "json",
     bao(operation="update", path="auth/jwt-staff/config", ip="100.70.9.9"), "100409", 15),
    ("openbao mint job role changed not from the gateway", "/var/log/openbao/audit.log", "json",
     bao(operation="update", path="auth/jwt-github/role/cloudflare-mint", ip="100.70.9.9"), "100409", 15),
    ("openbao staff sign-in keys changed by tofu", "/var/log/openbao/audit.log", "json",
     bao(operation="update", path="auth/jwt-staff/config", ip="100.64.0.10"), "100441", 12),
    ("openbao job role changed by tofu", "/var/log/openbao/audit.log", "json",
     bao(operation="update", path="auth/jwt-staff/role/wazuh-host", ip="100.64.0.10"), "100440", 8),
    ("openbao staff sign-in is not a settings change", "/var/log/openbao/audit.log", "json",
     bao(operation="update", path="auth/jwt-staff/login", ip="100.70.1.1"), "100400", 3),
    ("openbao kv-admin read not from the gateway", "/var/log/openbao/audit.log", "json",
     bao(operation="read", path="kv-admin/data/cloudflare/master", ip="100.70.1.1"), "100442", 15),
    ("openbao kv-admin denied not from the gateway", "/var/log/openbao/audit.log", "json",
     bao(operation="read", path="kv-admin/data/cloudflare/master", ip="100.70.9.9", error="permission denied"), "100442", 15),
    ("openbao kv-admin read by the mint job", "/var/log/openbao/audit.log", "json",
     bao(operation="read", path="kv-admin/data/cloudflare/master", ip="100.64.0.10"), "100443", 8),
    ("openbao control group approval", "/var/log/openbao/audit.log", "json",
     bao(operation="update", path="sys/control-group/authorize", ip="100.70.1.1"), "100444", 5),
    ("openbao normal read", "/var/log/openbao/audit.log", "json",
     json.dumps({"type": "response", "auth": {"policies": ["default", "gw"]}, "request": {"operation": "read", "path": "kv/data/x"}}), "100400", 3),
    # Keycloak (decoders/arcforge_keycloak.xml). The person-device list holds
    # 100.70.1.1; the deploy source list holds 100.64.0.10.
    ("keycloak master realm sign-in", "journald", "syslog",
     kc_user(STAFF, "LOGIN", "master", "security-admin-console", "100.70.1.1", username="samuel"), "100410", 15),
    ("keycloak staff tofu-admin sign-in from a person device", "journald", "syslog",
     kc_user(STAFF, "LOGIN", "master", "tofu-admin", "100.70.1.1", username="samuel"), "100428", 5),
    ("keycloak staff tofu-admin sign-in from a server", "journald", "syslog",
     kc_user(STAFF, "LOGIN", "master", "tofu-admin", "100.64.0.10", username="samuel"), "100417", 15),
    ("keycloak staff device-flow token", "journald", "syslog",
     kc_user(STAFF, "OAUTH2_DEVICE_CODE_TO_TOKEN", "master", "tofu-admin", "100.70.1.1"), "100427", 5),
    ("keycloak staff openbao-cli sign-in from a person device", "journald", "syslog",
     kc_user(STAFF, "LOGIN", "staff", "openbao-cli", "100.70.1.1", username="samuel"), "100428", 5),
    ("keycloak staff openbao-cli sign-in from a server", "journald", "syslog",
     kc_user(STAFF, "LOGIN", "staff", "openbao-cli", "100.64.0.10", username="samuel"), "100417", 15),
    ("keycloak staff openbao-cli device-flow token", "journald", "syslog",
     kc_user(STAFF, "OAUTH2_DEVICE_CODE_TO_TOKEN", "staff", "openbao-cli", "100.70.1.1"), "100427", 5),
    ("keycloak staff admin change by openbao-cli", "journald", "syslog",
     kc_admin(STAFF, "UPDATE", "staff", "openbao-cli", "USER", "users/u9"), "100422", 15),
    ("keycloak staff user created by tofu-admin", "journald", "syslog",
     kc_admin(STAFF, "CREATE", "master", "tofu-admin", "USER", "users/u9"), "100425", 15),
    ("keycloak staff role granted by tofu-admin", "journald", "syslog",
     kc_admin(STAFF, "CREATE", "master", "tofu-admin", "REALM_ROLE_MAPPING", "users/u9/role-mappings/realm"), "100425", 15),
    ("keycloak staff client deleted (lock-down)", "journald", "syslog",
     kc_admin(STAFF, "DELETE", "master", "platform-tofu", "CLIENT", "clients/c1"), "100425", 15),
    ("keycloak staff flow change by tofu-admin", "journald", "syslog",
     kc_admin(STAFF, "UPDATE", "master", "tofu-admin", "AUTH_FLOW", "authentication/flows/f1"), "100424", 15),
    ("keycloak staff other change by tofu-admin", "journald", "syslog",
     kc_admin(STAFF, "UPDATE", "master", "tofu-admin", "CLIENT", "clients/c2"), "100426", 8),
    ("keycloak temporary admin", "journald", "syslog",
     kc_user(CUSTOMER, "CLIENT_LOGIN", "arcforge", "x", "100.70.1.1", username="temp-admin"), "100411", 15),
    ("keycloak admin console in another realm", "journald", "syslog",
     kc_user(CUSTOMER, "LOGIN", "arcforge", "security-admin-console", "203.0.113.9", username="eve"), "100414", 15),
    ("keycloak tofu client from elsewhere", "journald", "syslog",
     kc_user(STAFF, "CLIENT_LOGIN", "master", "platform-tofu", "100.70.9.9"), "100416", 15),
    ("keycloak tofu client from the gateway", "journald", "syslog",
     kc_user(STAFF, "CLIENT_LOGIN", "master", "platform-tofu", "100.64.0.10"), "100436", 3),
    ("keycloak staff security key registered", "journald", "syslog",
     kc_user(STAFF, "UPDATE_CREDENTIAL", "staff", "account-console", "100.70.1.1",
             credential_type="webauthn-passwordless", username="samuel"), "100412", 15),
    ("keycloak customer passkey registered", "journald", "syslog",
     kc_user(CUSTOMER, "UPDATE_CREDENTIAL", "arcforge", "account-console", "203.0.113.9",
             credential_type="webauthn-passwordless", username="c1"), "100436", 3),
    ("keycloak staff sign-in from a server", "journald", "syslog",
     kc_user(STAFF, "LOGIN", "staff", "linode", "100.80.0.5", username="samuel"), "100417", 15),
    ("keycloak staff sign-in from a person device", "journald", "syslog",
     kc_user(STAFF, "LOGIN", "staff", "linode", "100.70.1.1", username="samuel"), "100436", 3),
    ("keycloak customer sign-in", "journald", "syslog",
     kc_user(CUSTOMER, "LOGIN", "arcforge", "console", "203.0.113.9", username="c1"), "100436", 3),
    ("keycloak lockout", "journald", "syslog",
     kc_user(CUSTOMER, "USER_DISABLED_BY_TEMPORARY_LOCKOUT", "arcforge", "console", "203.0.113.9", username="c1"),
     "100419", 12),
    ("keycloak one failed sign-in", "journald", "syslog",
     kc_user(CUSTOMER, "LOGIN_ERROR", "arcforge", "console", "203.0.113.20", error="invalid_user_credentials",
             username="c2"), "100418", 5),
    ("keycloak failed sign-ins from one address", "journald", "syslog",
     [kc_user(CUSTOMER, "LOGIN_ERROR", "arcforge", "console", "203.0.113.21", error="user_not_found",
              username=f"guess{i}") for i in range(8)], "100420", 12),
    ("keycloak failed sign-ins for one user", "journald", "syslog",
     [kc_user(CUSTOMER, "LOGIN_ERROR", "arcforge", "console", f"198.51.100.{i}", error="invalid_user_credentials",
              username="c3") for i in range(5)], "100421", 12),
    ("keycloak staff admin event not by tofu", "journald", "syslog",
     kc_admin(STAFF, "UPDATE", "staff", "admin-cli", "USER", "users/u1"), "100422", 15),
    ("keycloak master admin event not by tofu", "journald", "syslog",
     kc_admin(CUSTOMER, "CREATE", "master", "admin-cli", "USER", "users/u9"), "100423", 15),
    ("keycloak flow change not by tofu", "journald", "syslog",
     kc_admin(CUSTOMER, "UPDATE", "arcforge", "console-admin", "AUTH_FLOW", "authentication/flows/f1"), "100424", 15),
    ("keycloak customer user change by the console", "journald", "syslog",
     kc_admin(CUSTOMER, "CREATE", "arcforge", "console-admin", "USER", "users/u5"), "100437", 3),
    ("keycloak admin event by tofu", "journald", "syslog",
     kc_admin(STAFF, "UPDATE", "master", "platform-tofu", "REALM", ""), "100413", 8),
    ("manager heartbeat", "arcforge heartbeat", "full_command",
     "ossec: output: 'arcforge heartbeat':\nalive", "100499", 3),
    # File integrity (location: the agent name).
    ("sudoers change on the gateway", GATEWAY, "fim", fim("/etc/sudoers"), "100314", 15),
    ("new sudoers.d file on the gateway", GATEWAY, "fim", fim("/etc/sudoers.d/90-platform", "added"), "100314", 15),
    ("sudoers.d file deleted on the gateway", GATEWAY, "fim", fim("/etc/sudoers.d/91-arc", "deleted"), "100314", 15),
    ("operator trust file change on the gateway", GATEWAY, "fim",
     fim("/etc/arcforge/platform/arc-operator.authorized_keys"), "100314", 15),
    ("sudoers change on another host", CUSTOMER, "fim", fim("/etc/sudoers.d/90-platform"), "100310", 12),
    ("sudoers change on a host named like the gateway", "prod-forge-gateway-02", "fim", fim("/etc/sudoers"), "100310", 12),
    ("sshd_config change on the gateway", GATEWAY, "fim", fim("/etc/ssh/sshd_config"), "100310", 12),
    ("root authorized_keys change", STAFF, "fim", fim("/root/.ssh/authorized_keys"), "100310", 12),
    ("secret file change", GATEWAY, "fim", fim("/etc/arcforge/secrets/sops/platform.agekey"), "100311", 12),
    ("systemd unit change", CUSTOMER, "fim", fim("/etc/systemd/system/keycloak.service"), "100312", 12),
    ("gateway job script change", GATEWAY, "fim", fim("/usr/local/libexec/platform-runner/platform-box-users-sync"), "100312", 12),
    ("gateway mint script change", GATEWAY, "fim", fim("/usr/local/sbin/platform-mint", "added"), "100312", 12),
    ("gateway tool change", GATEWAY, "fim", fim("/opt/platform-tools/bin/tofu"), "100312", 12),
    ("gateway runner config change", GATEWAY, "fim", fim("/etc/arcforge/platform/runner.json"), "100312", 12),
    ("openbao seal key change", "prod-forge-openbao", "fim", fim("/etc/openbao/seal/static.key"), "100313", 15),
]


def call(payload):
    data = json.dumps(payload).encode()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.connect(SOCK)
        s.sendall(struct.pack("<I", len(data)) + data)
        size = struct.unpack("<I", s.recv(4))[0]
        buf = b""
        while len(buf) < size:
            buf += s.recv(size - len(buf))
    return json.loads(buf)


def fim_alert(agent, event):
    """Send one file integrity event as agent and return the rule of the
    alert it makes (None when no alert is written in 10 seconds)."""
    agent_id = f"{sum(agent.encode()) % 900 + 100:03d}"
    path = json.loads(event)["data"]["path"]
    with open(ALERTS, "rb") as f:
        start = f.seek(0, 2)
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
        s.connect(QUEUE)
        s.send(f"8:[{agent_id}] ({agent}) any->syscheck:{event}".encode())
    deadline = time.time() + 10
    while time.time() < deadline:
        with open(ALERTS, "rb") as f:
            f.seek(start)
            for line in f:
                # analysisd may still be writing the last line: skip a
                # part line and read it again on the next poll.
                if not line.endswith(b"\n"):
                    break
                try:
                    alert = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if (alert.get("agent") or {}).get("name") == agent and (alert.get("syscheck") or {}).get("path") == path:
                    return alert.get("rule") or {}
        time.sleep(0.2)
    return None


def main():
    for error in OPERATOR_ERRORS:
        print(f"FAIL operator keys: {error}")
    if sys.argv[1:] == ["--operator-keys"]:
        print("operator keys: " + (f"{len(OPERATOR_ERRORS)} failed" if OPERATOR_ERRORS else "ok"))
        return 1 if OPERATOR_ERRORS else 0
    failed = 0
    for name, location, fmt, event, want_id, want_level in CASES:
        if fmt == "fim":
            rule = fim_alert(location, event) or {}
            got_id, got_level = rule.get("id"), rule.get("level")
            ok = got_id == want_id and got_level == want_level
            failed += not ok
            print(f"{'ok  ' if ok else 'FAIL'} {name}: rule {got_id} level {got_level}"
                  + ("" if ok else f" (want {want_id} level {want_level})"))
            continue
        # A list is one session: frequency rules count the earlier events.
        token = None
        for one in event if isinstance(event, list) else [event]:
            params = {"event": one, "log_format": fmt, "location": location}
            if token:
                params["token"] = token
            r = call({"version": 1, "origin": {"name": "test-rules", "module": "test"},
                      "command": "log_processing", "parameters": params})
            token = (r.get("data") or {}).get("token") or token
        output = (r.get("data") or {}).get("output") or {}
        rule = output.get("rule") or {}
        got_id, got_level = rule.get("id"), rule.get("level")
        ok = got_id == want_id and got_level == want_level
        # Grafana picks the critical route by the text arcforge_critical in
        # the alert line: a lower level must not carry it (a child rule of
        # a critical rule, such as 100302 or 100305).
        if want_level < 15 and "arcforge_critical" in json.dumps(output):
            ok = False
            got_level = f"{got_level} with arcforge_critical"
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name}: rule {got_id} level {got_level}"
              + ("" if ok else f" (want {want_id} level {want_level})"))
    print(f"{len(CASES) - failed}/{len(CASES)} passed")
    return 1 if failed or OPERATOR_ERRORS else 0


if __name__ == "__main__":
    sys.exit(main())
