"""Check service configuration without opening production files or sockets."""
import json
import os
from pathlib import Path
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
            "plan": str(workspace / "approved.plan"), "state_endpoint": "https://fixture.invalid",
            "state_lineage": "30000000-0000-0000-0000-000000000000",
            "linode_label": "fixture", "linode_region": "ap-southeast", "linode_size": "g6-standard-2",
            "runners": {"41001": "runner_a", "41002": "runner_b"},
        }
        (self.credentials / "linode-read-token").write_text("fixture-only")

    def prepare(self, environment):
        (self.credentials / "approval.json").write_text(json.dumps(self.manifest))
        (self.credentials / "tofu-environment.json").write_text(json.dumps({"TF_VAR_linode_token": "fixture-only"} | environment))
        return configuration(self.credentials, self.state)

    def test_exact_workspace_and_split_credentials(self):
        writer, runners = self.prepare({"TF_VAR_state_passphrase": "fixture-only"})
        self.assertEqual(writer.environment["TF_WORKSPACE"], "box-b4m6qz")
        self.assertNotIn("PGSERVICEFILE", writer.environment)
        self.assertNotIn("TF_VAR_state_passphrase", writer.permit.environment)
        self.assertEqual(set(runners.values()), {"runner_a", "runner_b"})

    def test_override_and_outside_plan_are_refused(self):
        with self.assertRaisesRegex(Refused, "environment"):
            self.prepare({"AWS_ENDPOINT_URL_S3": "https://other.invalid"})
        self.manifest["plan"] = str(self.root / "unrelated.plan")
        with self.assertRaisesRegex(Refused, "private workspace"):
            self.prepare({})

    def test_writer_cannot_impersonate_a_runner(self):
        self.manifest["runners"] = {str(os.geteuid()): "runner_a", "41002": "runner_b"}
        with self.assertRaisesRegex(Refused, "share a runner UID"):
            self.prepare({})


if __name__ == "__main__":
    unittest.main()
