#!/usr/bin/env python3
"""Replays sample events through a running Wazuh manager's logtest socket and
checks which rule fires (platform#185). Run as root on a host with
wazuh-manager 4.14 and the arcforge_*.xml rules installed:

    sudo python3 -I ansible/roles/wazuh-manager/tests/test-rules.py

The deploy source list must hold 100.64.0.10 (the test gateway address).
The samples are synthetic. Field shapes follow files/cloud_audit.py;
provider event names marked "check in a test" in the rules are guesses until
a real record is replayed.
"""
import json
import socket
import struct
import sys

SOCK = "/var/ossec/queue/sockets/logtest"


def ca(source, **kw):
    return json.dumps({"cloud_audit": {"source": source, **kw}})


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
    ("tailscale other", "/var/log/cloud-audit/tailscale.json", "json",
     ca("tailscale", kind="configuration", action="NODE.NAME.UPDATE", actor="samuel"), "100250", 3),
    ("ssh root from outside the deploy path", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 wazuh-1 sshd[1234]: Accepted publickey for root from 100.70.1.1 port 51234 ssh2: ED25519 SHA256:abc",
     "100300", 15),
    ("ssh root from the gateway (deploy path)", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 wazuh-1 sshd[1234]: Accepted publickey for root from 100.64.0.10 port 51234 ssh2: ED25519 SHA256:abc",
     "5715", 3),
    ("ssh arcforge user", "/var/log/auth.log", "syslog",
     "Oct 26 05:00:00 gw sshd[1234]: Accepted publickey for arcforge from 100.70.1.1 port 51234 ssh2: ED25519 SHA256:abc",
     "5715", 3),
    ("openbao generate-root", "/var/log/openbao/audit.log", "json",
     json.dumps({"type": "request", "request": {"operation": "update", "path": "sys/generate-root/attempt"}}), "100401", 15),
    ("openbao root token use", "/var/log/openbao/audit.log", "json",
     json.dumps({"type": "response", "auth": {"policies": ["root"]}, "request": {"operation": "read", "path": "kv/data/x"}}), "100402", 15),
    ("openbao normal read", "/var/log/openbao/audit.log", "json",
     json.dumps({"type": "response", "auth": {"policies": ["default", "gw"]}, "request": {"operation": "read", "path": "kv/data/x"}}), "100400", 3),
    ("keycloak master realm sign-in", "journald", "syslog",
     'Oct 26 05:00:00 prod-staff-keycloak keycloak[99]: 2026-10-26 05:00:00,000 INFO  [org.keycloak.events] (executor-thread-1) type="LOGIN", realmId="m", realmName="master", clientId="security-admin-console", userId="u", ipAddress="100.70.1.1"',
     "100410", 15),
    ("keycloak webauthn registered", "journald", "syslog",
     'Oct 26 05:00:00 prod-staff-keycloak keycloak[99]: 2026-10-26 05:00:00,000 INFO  [org.keycloak.events] (executor-thread-1) type="UPDATE_CREDENTIAL", realmId="s", realmName="staff", clientId="account", userId="u", credential_type="webauthn-passwordless"',
     "100412", 15),
    ("keycloak admin event in staff", "journald", "syslog",
     'Oct 26 05:00:00 prod-staff-keycloak keycloak[99]: 2026-10-26 05:00:00,000 INFO  [org.keycloak.events] (executor-thread-1) operationType="UPDATE", realmId="s", realmName="staff", resourcePath="clients/x"',
     "100413", 15),
    ("manager heartbeat", "arcforge heartbeat", "full_command",
     "ossec: output: 'arcforge heartbeat':\nalive", "100499", 3),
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


def main():
    failed = 0
    for name, location, fmt, event, want_id, want_level in CASES:
        r = call({"version": 1, "origin": {"name": "test-rules", "module": "test"},
                  "command": "log_processing",
                  "parameters": {"event": event, "log_format": fmt, "location": location}})
        rule = ((r.get("data") or {}).get("output") or {}).get("rule") or {}
        got_id, got_level = rule.get("id"), rule.get("level")
        ok = got_id == want_id and got_level == want_level
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name}: rule {got_id} level {got_level}"
              + ("" if ok else f" (want {want_id} level {want_level})"))
    print(f"{len(CASES) - failed}/{len(CASES)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
