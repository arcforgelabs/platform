#!/usr/bin/env python3
"""Offline rendered configuration and snapshot ownership; synthetic, no network."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from jinja2 import Environment, StrictUndefined
import yaml

ROLE = Path(__file__).resolve().parents[1]
ENV = Environment(undefined=StrictUndefined)


class RaftTest(unittest.TestCase):
    def values(self, host="prod-forge-openbao-2", peers=None):
        values = yaml.safe_load((ROLE / "defaults/main.yml").read_text())
        values.update(inventory_hostname=host, ansible_managed="synthetic",
                      openbao_fqdn=host + ".example.ts.net", openbao_seal="transit",
                      openbao_raft_peers=peers or [], openbao_snapshot_prefix="prod-forge-openbao")
        return values

    def test_rendered_join_tls_and_standalone_isolation(self):
        peers = ["prod-forge-openbao", "prod-forge-openbao-2", "prod-forge-openbao-3"]
        template = ENV.from_string((ROLE / "templates/openbao.hcl.j2").read_text())
        for host in peers:
            text = template.render(self.values(host, peers))
            self.assertIn('cluster_addr = "https://' + host + '.example.ts.net:8201"', text)
            self.assertIn('cluster_address = "0.0.0.0:8201"', text)
            self.assertEqual(text.count("retry_join {"), 2)
            for peer in set(peers) - {host}:
                self.assertIn('leader_api_addr       = "https://' + peer + '.example.ts.net:8200"', text)
                self.assertIn('leader_tls_servername = "' + peer + '.example.ts.net"', text)
            self.assertEqual(text.count('leader_ca_cert_file   = "/etc/ssl/certs/ca-certificates.crt"'), 2)
            self.assertIn('seal "transit"', text)
            self.assertNotIn('seal "static"', text)
        for host, seal in (("prod-forge-openbao-drill", "transit"), ("prod-forge-openbao-unseal", "shamir")):
            values = self.values(host)
            values["openbao_seal"] = seal
            values["openbao_seal_key_id"] = "synthetic"
            self.assertNotIn("retry_join {", template.render(values))

    def test_ui_on_transit_main_only(self):
        template = ENV.from_string((ROLE / "templates/openbao.hcl.j2").read_text())
        for host, seal, expected in [
            ("prod-forge-openbao", "transit", "true"),
            ("prod-forge-openbao", "static", "false"),
            ("prod-forge-openbao-unseal", "shamir", "false"),
            ("prod-forge-openbao-drill", "transit", "false"),
            *((f"prod-forge-openbao-{i}", "transit", "false") for i in range(2, 6)),
        ]:
            with self.subTest(host=host, seal=seal):
                values = self.values(host)
                values.update(openbao_seal=seal, openbao_seal_key_id="synthetic")
                config = template.render(values)
                self.assertEqual([row.split("=")[1].strip() for row in config.splitlines()
                                  if row.startswith("ui ")], [expected])

    def test_raft_timing_line_only_when_set_below_the_default(self):
        # The default renders no line, so a role run leaves the file and the
        # voter untouched until the inventory asks for 1.
        template = ENV.from_string((ROLE / "templates/openbao.hcl.j2").read_text())
        peers = ["prod-forge-openbao", "prod-forge-openbao-2", "prod-forge-openbao-3"]
        self.assertNotIn("performance_multiplier", template.render(self.values(peers=peers)))
        values = self.values(peers=peers)
        values["openbao_raft_performance_multiplier"] = 1
        self.assertIn("performance_multiplier = 1", template.render(values))

    def test_production_transit_guard_before_secret_lookup(self):
        # Execute the real first role task only: no SOPS, SSH, facts or keys.
        task = yaml.safe_load((ROLE / "tasks/main.yml").read_text())[0]
        task.update(register="seal_guard", ignore_errors=True)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            drill = yaml.safe_load((ROLE.parents[1] / "inventory/drill.yml").read_text())[
                "all"]["children"]["openbao"]["hosts"]["prod-forge-openbao-drill"]
            for option in ("StrictHostKeyChecking=yes", "ControlPath=none",
                           "openbao-drill.known_hosts", "UpdateHostKeys=no"):
                self.assertIn(option, drill["ansible_ssh_args"])
            inventory = {"all": {"hosts": {
                "prod-forge-openbao-drill": {**drill, "ansible_connection": "local", "expected_failure": False},
                "prod-forge-openbao-2": {"openbao_seal": "static", "expected_failure": True},
                "prod-forge-openbao-3": {"openbao_seal": "transit", "expected_failure": False},
            }, "vars": {**yaml.safe_load((ROLE / "defaults/main.yml").read_text()),
                        "ansible_connection": "local", "openbao_raft_peers": [],
                        "ansible_distribution": "Ubuntu", "ansible_distribution_release": "resolute",
                        "ansible_architecture": "x86_64"}}}
            play = [{"name": "Synthetic seal contract", "hosts": "all", "gather_facts": False,
                     "tasks": [task, {"name": "Check guard result", "ansible.builtin.assert": {
                         "that": ["seal_guard.failed == expected_failure"], "quiet": True}}]}]
            (root / "inventory.yml").write_text(yaml.safe_dump(inventory))
            (root / "play.yml").write_text(yaml.safe_dump(play))
            result = subprocess.run([str(Path(sys.executable).parent / "ansible-playbook"), "-i",
                                     str(root / "inventory.yml"), str(root / "play.yml")],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_drill_checks_identity_paths_and_skips_backup_credentials(self):
        drill = "prod-forge-openbao-drill"
        role_tasks = yaml.safe_load((ROLE / "tasks/main.yml").read_text())
        guard = yaml.safe_load((ROLE / "tasks/drill-admission.yml").read_text())
        backup_tasks = [task for task in role_tasks if any(path in str(task) for path in (
            "/etc/openbao/client", "/etc/openbao/backup", "/var/lib/openbao-backup",
            "openbao-snapshot", "openbao-audit-ship"))]
        # The seal-move snapshot is a production migration task and must stay skipped here too.
        self.assertTrue(backup_tasks)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            guard[1]["loop"] = [str(root / p.lstrip("/")) for p in guard[1]["loop"]]
            consumed_check = next(task for task in guard if task.get("register") == "openbao_drill_consumed")
            consumed = root / "restore-drill.consumed"
            consumed_check["ansible.builtin.stat"]["path"] = str(consumed)
            sops = root / "sops"
            sops.write_text(f"#!/bin/sh\ntouch '{root / 'ran-sops'}'\nexit 88\n")
            sops.chmod(0o755)
            identity = {"MagicDNSSuffix": "example.ts.net", "Self": {
                "HostName": drill, "Tags": ["tag:openbao-drill"], "DNSName": drill + ".example.ts.net."},
                "Peer": {"node": {"DNSName": "prod-forge-openbao-unseal.example.ts.net.",
                                  "Tags": ["tag:openbao-unseal"], "TailscaleIPs": ["100.64.23.7"]}},
            }
            playbook = root / "proof.yml"
            command = ["ansible-playbook", "-i", f"{drill},", "-c", "local", "--check", str(playbook)]
            environment = {**os.environ, "PATH": f"{root}:{os.environ['PATH']}"}

            def run():
                playbook.write_text(yaml.safe_dump([{"hosts": "all", "gather_facts": False,
                    "vars": {"openbao_seal": "transit", "openbao_fqdn": drill + ".example.ts.net",
                             "openbao_unseal_host": "prod-forge-openbao-unseal",
                             "openbao_tailscale_status": {"stdout": json.dumps(identity)}},
                    "tasks": [*guard, *backup_tasks]}]))
                result = subprocess.run(command, cwd=root, env=environment, text=True, capture_output=True, timeout=30)
                self.assertFalse((root / "ran-sops").exists())
                return result

            good = run()
            self.assertEqual(good.returncode, 0, good.stdout + good.stderr)
            identity["Self"]["Tags"].append("tag:openbao")
            self.assertIn("needs its own Tailnet identity", run().stdout)
            identity["Self"]["Tags"].pop()
            peer = identity["Peer"]["node"]
            peer["Tags"] = ["tag:openbao"]
            self.assertIn("Apply and verify the drill network policy", run().stdout)
            peer["Tags"] = ["tag:openbao-unseal"]
            material = root / "etc/openbao/client"
            material.parent.mkdir(parents=True)
            material.symlink_to("missing")
            self.assertIn("contains backup material", run().stdout)
            self.assertTrue(material.is_symlink())
            material.unlink()
            consumed.touch()
            self.assertIn("The drill has been used", run().stdout)

    def test_drill_only_adds_openbao_egress_restriction(self):
        guard = ENV.from_string((ROLE / "templates/openbao-guard.nft.j2").read_text())
        production = guard.render(inventory_hostname="prod-forge-openbao")
        drill = guard.render(inventory_hostname="prod-forge-openbao-drill",
                             openbao_drill_unseal_ipv4=["100.64.23.7"])
        self.assertNotIn("hook output", production)
        self.assertIn('meta skuid "openbao" jump drill_only', drill)
        self.assertIn('oifname "tailscale0" ct direction reply return', drill)
        self.assertIn('oifname "tailscale0" ip daddr 100.64.23.7 tcp dport 8200 return', drill)
        self.assertIn("    reject\n", drill)

    def test_support_approval_route_requires_explicit_boolean_opt_in(self):
        guard = ENV.from_string((ROLE / "templates/openbao-guard.nft.j2").read_text())
        values = self.values()
        self.assertNotIn("support_oidc_backchannel", guard.render(values))
        values["openbao_support_oidc_backchannel_enabled"] = "true"
        self.assertNotIn("support_oidc_backchannel", guard.render(values))
        values["openbao_support_oidc_backchannel_enabled"] = True
        enabled = guard.render(values)
        self.assertIn(
            'meta skuid "openbao" ip daddr 100.125.65.33 tcp dport 8443 dnat ip to 100.125.65.33:8445',
            enabled,
        )
        self.assertIn('tcp dport 8445 meta skuid != "openbao" reject', enabled)

    def test_support_discovery_checks_the_live_route_only_on_apply(self):
        tasks = yaml.safe_load((ROLE / "tasks/main.yml").read_text())
        probe = next(task for task in tasks if task["name"] ==
                     "Verify Staff discovery through this voter's private OpenBao route")
        self.assertGreater(tasks.index(probe), next(i for i, task in enumerate(tasks) if task["name"] ==
                           "Apply the OpenBao port guard rules without a service restart"))
        argv = probe["block"][0]["ansible.builtin.command"]["argv"]
        self.assertEqual(argv[:6], ["/usr/sbin/runuser", "--user", "openbao", "--", "/usr/bin/curl", "--disable"])
        self.assertNotIn("--insecure", argv)
        probe["block"][0]["ansible.builtin.command"]["argv"] = ["/usr/bin/printf", "%s", "{{ discovery_fixture | to_json }}"]
        issuer = "https://prod-staff-keycloak.tail652898.ts.net:8443/realms/staff"
        fixture = {"issuer": issuer, "authorization_endpoint": issuer + "/protocol/openid-connect/auth",
                   "jwks_uri": issuer + "/protocol/openid-connect/certs",
                   "token_endpoint": issuer + "/protocol/openid-connect/token"}
        wrong = {**fixture, "token_endpoint": "https://wrong.example/token"}
        wrong_login = {**fixture, "authorization_endpoint": "https://wrong.example/authorize"}
        with tempfile.TemporaryDirectory() as tmp:
            playbook = Path(tmp) / "play.yml"
            for enabled, body, check, result in ((True, fixture, False, 0), (True, wrong, False, 2),
                                                  (True, wrong_login, False, 2),
                                                  (False, wrong, False, 0), (True, wrong, True, 0)):
                with self.subTest(enabled=enabled, check=check, body=body):
                    playbook.write_text(yaml.safe_dump([{"hosts": "localhost", "connection": "local", "gather_facts": False,
                        "vars": {"openbao_support_oidc_backchannel_enabled": enabled, "discovery_fixture": body},
                        "tasks": [probe]}]))
                    command = [str(Path(sys.executable).parent / "ansible-playbook"), "-i", "localhost,", str(playbook)]
                    run = subprocess.run(command + (["--check"] if check else []), capture_output=True, text=True)
                    self.assertEqual(run.returncode, result, run.stdout + run.stderr)

    def test_snapshot_only_leader_uploads_and_unknown_state_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "r2.env").write_text("R2_ENDPOINT=https://synthetic.invalid\n")
            (root / "curl").write_text('''#!/bin/sh
if [ "$1" = --fail ]; then printf '%s' "$LEADER_STATE"; else echo upload >> "$EVENTS"; fi
''')
            (root / "bao").write_text('''#!/bin/sh
case "$1" in
  login) echo synthetic-token ;;
  operator) printf snapshot > "$5"; echo snapshot >> "$EVENTS" ;;
esac
''')
            for tool in ("curl", "bao"):
                (root / tool).chmod(0o755)
            script = ENV.from_string((ROLE / "templates/openbao-snapshot.sh.j2").read_text()).render(
                self.values(peers=["prod-forge-openbao", "prod-forge-openbao-2", "prod-forge-openbao-3"]))
            script = script.replace("/etc/openbao/backup/", str(root) + "/").replace(
                "/var/lib/openbao-backup", str(root)).replace("/var/lib/arcforge/metrics", str(root))
            for state, rc, events in (({"ha_enabled": True, "is_self": False}, 0, ""),
                                      ({"ha_enabled": True, "is_self": True}, 0, "snapshot\nupload\n"),
                                      ({}, 1, "")):
                event = root / "events"
                event.write_text("")
                result = subprocess.run(["bash", "-c", script], capture_output=True, text=True,
                                        env={**os.environ, "PATH": str(root) + ":" + os.environ["PATH"],
                                             "LEADER_STATE": json.dumps(state), "EVENTS": str(event)})
                self.assertEqual(result.returncode, rc, result.stderr)
                self.assertEqual(event.read_text(), events)
                self.assertNotIn("synthetic-token", result.stdout + result.stderr)

    def test_check_mode_reads_real_values(self):
        """#1206 check 3: a dry run stopped at from_json on a skipped read."""
        tasks = yaml.safe_load((ROLE / "tasks/main.yml").read_text())
        names = ["Read this host's tailnet name", "Set the OpenBao address"]
        picked = [t for t in tasks if t.get("name") in names]
        self.assertEqual([t["name"] for t in picked], names)
        for name in ["Read this host's tailnet name", "Read the active swap areas",
                     "Check that Tailscale SSH is off"]:
            task = next(t for t in tasks if t.get("name") == name)
            self.assertIs(task.get("check_mode"), False, name)
        # These read the state that an earlier, simulated task would change
        # (swapoff, the apt install), so in check mode they stay skipped.
        for name in ["Read the active swap again", "Check the installed version"]:
            task = next(t for t in tasks if t.get("name") == name)
            self.assertNotIn("check_mode", task, name)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stub = root / "tailscale"
            stub.write_text('#!/bin/sh\necho \'{"Self": {"DNSName": "prod-forge-openbao.example.ts.net."}}\'\n')
            stub.chmod(0o755)
            picked.append({"name": "Show", "ansible.builtin.debug": {"msg": "fqdn={{ openbao_fqdn }}"}})
            (root / "play.yml").write_text(yaml.safe_dump(
                [{"hosts": "localhost", "connection": "local", "gather_facts": False, "tasks": picked}]))
            env = {**os.environ, "PATH": f"{root}:{os.environ['PATH']}", "ANSIBLE_NOCOLOR": "1"}
            run = subprocess.run(["ansible-playbook", "-i", "localhost,", "--check", str(root / "play.yml")],
                                 cwd=root, env=env, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn("fqdn=prod-forge-openbao.example.ts.net", run.stdout)


if __name__ == "__main__":
    unittest.main()
