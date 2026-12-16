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

from recovery import Observation, Recovery, match
from writer import Approval, BUCKET, PostgresPermit, Refused, Writer, backend_fingerprint, require_pilot_access


class PilotAccess(unittest.TestCase):
    def test_only_one_exact_staff_request(self):
        access = {"account": "cggeyr", "slot": "bgav8q", "grant": "a12170db-2a1a-414b-8b88-96a48d72b2c1"}
        require_pilot_access(access, **access)
        for field in access:
            wrong = access | {field: "different"}
            with self.assertRaises(Refused):
                require_pilot_access(wrong, **access)
            with self.assertRaises(Refused):
                require_pilot_access(access, **wrong)
            with self.assertRaises(Refused):
                require_pilot_access(wrong, **wrong)


class SavedPlan(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        payload = b"immutable reviewed saved plan"
        plan = root / "original.plan"
        plan.write_bytes(payload)
        self.approval = Approval(UUID(int=1), "c7k2mq", "b4m6qz", hashlib.sha256(payload).hexdigest(),
                                 UUID(int=2), 2000, "https://example.invalid", 3000, 1797000000, "a" * 64)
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

    def test_plan_receipt_for_elsewhere_is_refused_before_reservation(self):
        receipt = backend_fingerprint(self.writer.workspace, self.approval.state_endpoint,
                                      self.approval.slot, self.writer.environment)
        self.writer.approved_backend = receipt
        changed = json.loads(self.backend.read_bytes())
        changed["backend"]["config"]["region"] = "fixture-other"
        self.backend.write_text(json.dumps(changed))
        with self.assertRaisesRegex(Refused, "trusted plan receipt"):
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
        self.permit.record_create_exit.assert_called_once_with(self.approval, "runner_a", 1)
        self.assertEqual(self.writer.create("runner_b", 2), "hold")
        execute.assert_called_once()

    @patch("writer.subprocess.run")
    def test_timed_out_apply_keeps_takeover_held(self, execute):
        self.permit.reserve.return_value = True
        execute.side_effect = subprocess.TimeoutExpired("tofu", 600)
        self.assertEqual(self.writer.create("runner_a", 1), "hold")
        self.permit.record_create_exit.assert_not_called()

    def test_only_current_runner_can_complete_with_verified_observation(self):
        self.writer.recovery = Mock()
        self.permit.can_reconcile.side_effect = [False, True, True]
        self.assertEqual(self.writer.reconcile("runner_a", 1), "hold")
        self.writer.recovery.observe.assert_not_called()
        self.writer.recovery.observe.return_value = None
        self.assertEqual(self.writer.reconcile("runner_b", 2), "hold")
        self.permit.finish.assert_not_called()
        observation = Observation(901, 901, UUID(int=3))
        self.writer.recovery.observe.return_value = observation
        self.permit.finish.return_value = True
        self.assertEqual(self.writer.reconcile("runner_b", 2), "completed")
        self.permit.finish.assert_called_once_with(self.approval, "runner_b", 2, observation)

    def test_provider_and_state_have_to_agree(self):
        expected = {"label": "fixture", "region": "ap-southeast", "type": "g6-standard-2"}
        row = dict(expected, status="running", id=901)
        lookup = {"results": 1, "pages": 1, "page": 1, "data": [row]}
        attributes = dict(expected, id="901")
        instance = {"attributes": attributes}
        resource = {"mode": "managed", "type": "linode_instance", "name": "gateway",
                    "module": 'module.gateway["b4m6qz"].module.host', "instances": [instance]}
        lineage = UUID(int=3)
        state = {"version": 4, "lineage": str(lineage), "resources": [resource]}
        self.assertEqual(match(lookup, state, expected=expected, slot="b4m6qz", lineage=lineage),
                         Observation(901, 901, lineage))
        self.assertIsNone(match(lookup, state, expected=expected, slot="b4m6qz", lineage=UUID(int=4)))
        attributes["id"] = "902"
        self.assertIsNone(match(lookup, state, expected=expected, slot="b4m6qz", lineage=lineage))

    @patch("recovery.subprocess.run")
    @patch("recovery.match")
    @patch("recovery.build_opener")
    def test_readback_holds_when_a_new_plan_would_change_resources(self, opener, matches, execute):
        lookup = opener.return_value.open.return_value.__enter__.return_value
        lookup.read.return_value = b'{"results":1}'
        observation = Observation(901, 901, UUID(int=3))
        matches.return_value = observation
        reader = Recovery(tofu=Path("/test/tofu"), workspace=self.writer.workspace, environment={},
                          slot="b4m6qz", lineage=UUID(int=3), label="fixture", region="ap-southeast",
                          size="g6-standard-2", read_token="fixture", creates=[])
        state = b'{"resources":[]}'
        execute.side_effect = [subprocess.CompletedProcess([], 0, state), subprocess.CompletedProcess([], 2),
                               subprocess.CompletedProcess([], 0, state), subprocess.CompletedProcess([], 0),
                               subprocess.CompletedProcess([], 0, state),
                               subprocess.CompletedProcess([], 0, state), subprocess.CompletedProcess([], 0),
                               subprocess.CompletedProcess([], 0, b'{"serial":2,"resources":[]}')]
        self.assertIsNone(reader.observe())
        self.assertEqual(reader.observe(), observation)
        self.assertIsNone(reader.observe())
        self.assertIn("-lock=false", execute.call_args_list[-2].args[0])
        reader.creates = {'module.gateway["b4m6qz"].module.edge.cloudflare_dns_record.gateway["fixture"]'}
        execute.reset_mock(side_effect=True)
        execute.return_value = subprocess.CompletedProcess([], 0, state)
        self.assertIsNone(reader.observe())
        execute.assert_called_once()


if __name__ == "__main__":
    unittest.main()
