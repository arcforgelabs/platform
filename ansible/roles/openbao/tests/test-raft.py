#!/usr/bin/env python3
"""Offline rendered configuration and snapshot ownership; synthetic, no network."""
import json
import os
from pathlib import Path
import subprocess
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
            self.assertNotIn("retry_join {", template.render(values))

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


if __name__ == "__main__":
    unittest.main()
