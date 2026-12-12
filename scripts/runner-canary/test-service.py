"""Check service configuration without opening production files or sockets."""
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest

from service import configuration
from writer import Refused


class ServiceConfiguration(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.credentials = self.root / "credentials"
        self.credentials.mkdir()
        self.state = self.root / "state"
        workspace = self.state / "job"
        self.manifest = {
            "grant": "10000000-0000-0000-0000-000000000000", "account": "c7k2mq",
            "slot": "b4m6qz", "effect": "20000000-0000-0000-0000-000000000000",
            "plan_sha256": "a" * 64, "monthly_quote_cents": 2000, "workspace": str(workspace),
            "monthly_cap_cents": 3000, "expires_at": 1797000000, "writer": socket.gethostname(), "source": "b" * 40,
            "deploy": 781, "resource_changes_sha256": "d" * 64,
            "backend_sha256": "e" * 64, "creates": ['module.gateway["b4m6qz"].module.host.linode_instance.gateway'],
            "configuration_sha256": "f" * 64,
            "plan": str(workspace / "approved.plan"), "state_endpoint": "https://fixture.invalid",
            "state_lineage": "30000000-0000-0000-0000-000000000000",
            "linode_label": "fixture", "linode_region": "ap-southeast", "linode_size": "g6-standard-2",
            "runners": {"a": {"uid": 41001, "db_user": "writer_fixture_z"},
                        "b": {"uid": 41002, "db_user": "writer_fixture_a"}},
        }
        self.staff_proof = self.manifest | {"operation": "runner-canary-create"}
        (self.credentials / "linode-read-token").write_text("fixture-read")
        self.write_credentials = {"AWS_ACCESS_KEY_ID": "write-id", "AWS_SECRET_ACCESS_KEY": "write-key",
                                  "CLOUDFLARE_API_TOKEN": "write-cloudflare",
                                  "TF_VAR_tailscale_oauth_client": "write-tailscale"}
        self.read_credentials = {"AWS_ACCESS_KEY_ID": "read-id", "AWS_SECRET_ACCESS_KEY": "read-key",
                                 "CLOUDFLARE_API_TOKEN": "read-cloudflare",
                                 "TF_VAR_tailscale_oauth_client": "read-tailscale"}

    def prepare(self, environment):
        (self.credentials / "approval.json").write_text(json.dumps(self.manifest))
        (self.credentials / "staff-approval.json").write_text(json.dumps(self.staff_proof))
        (self.credentials / "tofu-environment.json").write_text(
            json.dumps({"TF_VAR_linode_token": "fixture-write"} | self.write_credentials | environment))
        (self.credentials / "tofu-read-environment.json").write_text(json.dumps(self.read_credentials))
        return configuration(self.credentials, self.state)

    def test_exact_workspace_and_split_credentials(self):
        writer, runners = self.prepare({"TF_VAR_state_passphrase": "fixture-only"})
        self.assertEqual(writer.environment["TF_WORKSPACE"], "box-b4m6qz")
        self.assertNotIn("PGSERVICEFILE", writer.environment)
        self.assertNotIn("TF_VAR_state_passphrase", writer.permit.environment)
        self.assertEqual(writer.recovery.environment["TF_VAR_linode_token"], "fixture-read")
        self.assertEqual(writer.recovery.environment["AWS_ACCESS_KEY_ID"], "read-id")
        self.assertEqual(writer.recovery.environment["CLOUDFLARE_API_TOKEN"], "read-cloudflare")
        self.assertEqual(writer.recovery.environment["TF_VAR_tailscale_oauth_client"], "read-tailscale")
        self.assertEqual(runners, {41001: "writer_fixture_z", 41002: "writer_fixture_a"})

    def test_recovery_rejects_apply_credentials(self):
        self.read_credentials["CLOUDFLARE_API_TOKEN"] = self.write_credentials["CLOUDFLARE_API_TOKEN"]
        with self.assertRaisesRegex(Refused, "distinct read-only"):
            self.prepare({})

    def test_override_and_outside_plan_are_refused(self):
        with self.assertRaisesRegex(Refused, "environment"):
            self.prepare({"AWS_ENDPOINT_URL_S3": "https://other.invalid"})
        with self.assertRaisesRegex(Refused, "environment"):
            self.prepare({"TF_VAR_vultr_api_key": "unused-fixture-key"})
        self.manifest["plan"] = str(self.root / "unrelated.plan")
        with self.assertRaisesRegex(Refused, "private workspace"):
            self.prepare({})

    def test_writer_cannot_impersonate_a_runner(self):
        self.manifest["runners"]["a"]["uid"] = os.geteuid()
        with self.assertRaisesRegex(Refused, "share a runner UID|distinct enrolled users"):
            self.prepare({})

    def test_changed_scope_and_foreign_writer_are_refused(self):
        for field, value in (("monthly_cap_cents", 3100), ("expires_at", 1797000001), ("plan_sha256", "d" * 64)):
            with self.subTest(field=field):
                old = self.manifest[field]
                self.manifest[field] = value
                with self.assertRaisesRegex(Refused, "different canary"):
                    self.prepare({})
                self.manifest[field] = old
        self.manifest["writer"] = self.staff_proof["writer"] = "different-writer"
        with self.assertRaisesRegex(Refused, "different canary"):
            self.prepare({})


if __name__ == "__main__":
    unittest.main()
