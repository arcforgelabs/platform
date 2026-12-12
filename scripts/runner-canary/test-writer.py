"""Offline tests for the independent writer's apply admission."""
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch
from uuid import UUID

from writer import Approval, BUCKET, PostgresPermit, Refused, Writer


class SavedPlan(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        payload = b"immutable reviewed saved plan"
        plan = root / "original.plan"
        plan.write_bytes(payload)
        self.approval = Approval(UUID(int=1), "c7k2mq", "b4m6qz", hashlib.sha256(payload).hexdigest(),
                                 UUID(int=2), 2000, "https://example.invalid")
        self.backend = root / ".terraform/terraform.tfstate"
        self.backend.parent.mkdir()
        self.backend.write_text(json.dumps({"backend": {"type": "s3", "config": {
            "bucket": BUCKET, "workspace_key_prefix": "boxes", "key": "terraform.tfstate",
            "use_lockfile": True, "endpoints": {"s3": self.approval.state_endpoint},
        }}}))
        self.permit = Mock(spec=PostgresPermit)
        self.writer = Writer(self.approval, self.permit, Path("/test/tofu"), root, plan,
                             {"TF_WORKSPACE": "box-b4m6qz"})

    def test_changed_plan_and_wrong_workspace_never_reserve(self):
        self.writer.approval = replace(self.approval, plan_sha256="f" * 64)
        with self.assertRaisesRegex(Refused, "saved plan bytes"):
            self.writer.create("runner_a", 1)
        self.writer.environment["TF_WORKSPACE"] = "default"
        with self.assertRaisesRegex(Refused, "backend"):
            self.writer.create("runner_a", 1)
        self.permit.reserve.assert_not_called()

    def test_wrong_state_endpoint_never_reserves(self):
        self.writer.approval = replace(self.approval, state_endpoint="https://another.invalid")
        with self.assertRaisesRegex(Refused, "backend"):
            self.writer.create("runner_a", 1)
        self.permit.reserve.assert_not_called()

    @patch("writer.subprocess.run")
    def test_refused_or_unverified_permit_never_applies(self, execute):
        self.permit.reserve.return_value = False
        self.assertEqual(self.writer.create("runner_b", 2), "hold")
        self.permit.reserve.side_effect = Refused("permit result could not be verified")
        with self.assertRaisesRegex(Refused, "permit result"):
            self.writer.create("runner_a", 1)
        execute.assert_not_called()

    @patch("writer.subprocess.run")
    def test_committed_permit_runs_exact_bytes_once(self, execute):
        self.permit.reserve.side_effect = [True, False]

        def inspect(command, **options):
            self.permit.reserve.assert_called_once_with(self.approval, "runner_a", 1)
            self.assertEqual(command[1:4], ["apply", "-input=false", "-no-color"])
            self.assertEqual(Path(command[-1]).read_bytes(), self.writer.plan.read_bytes())
            return subprocess.CompletedProcess(command, 1)

        execute.side_effect = inspect
        self.assertEqual(self.writer.create("runner_a", 1), "reconcile")
        self.assertEqual(self.writer.create("runner_b", 2), "hold")
        execute.assert_called_once()


if __name__ == "__main__":
    unittest.main()
