"""Offline fixtures for the attended issuer's GitHub readback boundary."""
from copy import deepcopy
import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from github_plan import R2_HOST, Refused
from github_writer_dispatch import (
    ENVIRONMENT_PATH, HOSTED_WRITER, WORKFLOW, WORKFLOW_PATH, WriterInputs, bind_dispatch,
    hosted_create_request, protected_environment, verify_pending,
)
from plan_guard import verify_reviewed_source
from writer import Refused as PlanRefused


SOURCE = "b" * 40
RUN = 58103
WORKFLOW_ID = 5510
RUN_PATH = f"actions/runs/{RUN}"
ENVIRONMENT = "runner-canary-writer-production"
INPUTS = WriterInputs("706066c1-f59e-40fb-b927-42c5fa8e6f70", "a" * 64, "create", "github")
REVIEWERS = [{"type": "Team", "reviewer": {"id": 17535378, "slug": "production-deployers"}}]


class Fixture:
    def __init__(self):
        repo = {
            "id": 1409878220, "full_name": "arcforgelabs/platform", "owner": {"id": 283047083},
        }
        self.response = {
            "workflow_run_id": RUN,
            "run_url": f"https://api.github.com/repos/arcforgelabs/platform/actions/runs/{RUN}",
            "html_url": f"https://github.com/arcforgelabs/platform/actions/runs/{RUN}",
        }
        self.request = INPUTS.dispatch_body()
        self.pages = {
            f"actions/workflows/{WORKFLOW}": {
                "id": WORKFLOW_ID, "path": WORKFLOW_PATH, "state": "active",
            },
            RUN_PATH: {
                "id": RUN, "workflow_id": WORKFLOW_ID, "repository": deepcopy(repo),
                "head_repository": deepcopy(repo), "path": WORKFLOW_PATH, "head_sha": SOURCE,
                "head_branch": "main", "event": "workflow_dispatch", "run_attempt": 1,
                "conclusion": None, "status": "waiting",
            },
            ENVIRONMENT_PATH: {
                "id": 6100, "name": ENVIRONMENT, "updated_at": "2026-12-13T12:00:00Z",
                "can_admins_bypass": False,
                "deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": True},
                "protection_rules": [
                    {"type": "branch_policy"},
                    {"type": "required_reviewers", "reviewers": deepcopy(REVIEWERS)},
                ],
            },
            f"{ENVIRONMENT_PATH}/deployment-branch-policies?per_page=100": {
                "total_count": 1, "branch_policies": [{"name": "main", "type": "branch"}],
            },
            f"{RUN_PATH}/pending_deployments": [
                {"environment": {"id": 6100, "name": ENVIRONMENT}, "reviewers": deepcopy(REVIEWERS)},
            ],
        }

    def get(self, path):
        # An attempt to make a request outside the observed private repo
        # routes also fails unlike a mock that returns a default response.
        return self.pages[path]

    def bind(self):
        return bind_dispatch(
            self.request, self.response, expected=INPUTS, source=SOURCE,
            environment=protected_environment(self.get),
        )


class PendingWriterTests(unittest.TestCase):
    def test_refuse_unverified_compute_before_dispatch(self):
        for operation in ("create", "reconcile"):
            for compute in ("blacksmith", "boat", "local", "self-hosted", "auto"):
                with self.assertRaises(Refused):
                    WriterInputs(INPUTS.grant, INPUTS.plan_sha256, operation, compute)

    def test_planner_rejects_an_unreviewed_checkout(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            workspace = root / "tofu/customers"
            workspace.mkdir(parents=True)
            source_file = workspace / "main.tf"
            source_file.write_text("# reviewed plan source")
            module = root / "tofu/modules/gateway-edge"
            module.mkdir(parents=True)
            (workspace / "runner-canary-credentials.tfoverride").write_text("# approved credentials")
            (module / "runner-canary-r2.tfoverride").write_text("# approved R2")
            argv = ["git", "-C", directory]
            subprocess.run(argv + ["init", "-q"], check=True)
            subprocess.run(argv + ["add", "tofu"], check=True)
            subprocess.run(argv + ["-c", "user.email=fixture@example.invalid", "-c", "user.name=Fixture",
                                   "commit", "-qm", "reviewed source"], check=True)
            commit = subprocess.check_output(argv + ["rev-parse", "HEAD"], text=True).strip()
            (workspace / "runner-canary-credentials_override.tf").write_text("# approved credentials")
            copy = module / "runner-canary-r2_override.tf"
            copy.write_text("# approved R2")
            verify_reviewed_source(workspace.resolve(), commit)
            copy.write_text("# changed override")
            with self.assertRaisesRegex(PlanRefused, "override differs"):
                verify_reviewed_source(workspace.resolve(), commit)
            copy.write_text("# approved R2")
            extra = workspace / "extra.tf"
            extra.write_text("# unreviewed config")
            with self.assertRaisesRegex(PlanRefused, "extra input"):
                verify_reviewed_source(workspace.resolve(), commit)
            extra.unlink()
            source_file.write_text("# changed outside review")
            with self.assertRaises(PlanRefused):
                verify_reviewed_source(workspace.resolve(), commit)

    def test_preserves_inputs_from_trusted_dispatch_without_using_run_input_fields(self):
        fixture = Fixture()
        dispatch = fixture.bind()
        fixture.request["inputs"]["operation"] = "reconcile"
        bound = verify_pending(dispatch, fixture.get)
        self.assertEqual(bound.inputs, INPUTS)
        self.assertEqual(bound.run, RUN)
        self.assertEqual(bound.source, SOURCE)

    def test_dispatch_rejects_changed_input_or_response_run(self):
        for key, value in (
            ("grant", "00000000-0000-0000-0000-000000000000"),
            ("plan_sha256", "e" * 64), ("operation", "reconcile"), ("compute", "blacksmith"),
        ):
            with self.subTest(key=key):
                fixture = Fixture()
                fixture.request["inputs"][key] = value
                with self.assertRaises(Refused):
                    fixture.bind()
        fixture = Fixture()
        fixture.response["workflow_run_id"] += 1
        with self.assertRaises(Refused):
            fixture.bind()

    def test_rejects_replaced_workflow_heads_and_reruns(self):
        for key, value in (
            ("head_repository", {"id": 2, "full_name": "fork/platform", "owner": {"id": 3}}),
            ("repository", {"id": 2, "full_name": "arcforgelabs/platform", "owner": {"id": 283047083}}),
            ("head_sha", "c" * 40), ("head_branch", "topic"), ("event", "push"),
            ("run_attempt", 2), ("status", "in_progress"), ("conclusion", "failure"),
            ("path", ".github/workflows/runner-canary-plan.yml"), ("workflow_id", 90), ("id", RUN + 1),
        ):
            with self.subTest(key=key):
                fixture = Fixture()
                dispatch = fixture.bind()
                fixture.pages[RUN_PATH][key] = value
                with self.assertRaises(Refused):
                    verify_pending(dispatch, fixture.get)

    def test_rejects_environment_drift_and_missing_or_wrong_gate(self):
        for change in (
            lambda f: f.pages[ENVIRONMENT_PATH].update(can_admins_bypass=True),
            lambda f: f.pages[ENVIRONMENT_PATH].update(updated_at="2026-12-13T13:00:00Z"),
            lambda f: f.pages[f"{ENVIRONMENT_PATH}/deployment-branch-policies?per_page=100"][
                "branch_policies"
            ][0].update(name="release"),
            lambda f: f.pages[f"{RUN_PATH}/pending_deployments"].clear(),
            lambda f: f.pages[f"{RUN_PATH}/pending_deployments"][0]["environment"].update(id=6101),
            lambda f: f.pages[f"{RUN_PATH}/pending_deployments"][0]["environment"].update(name="runner-canary-production"),
            lambda f: f.pages[f"{RUN_PATH}/pending_deployments"][0]["reviewers"][0]["reviewer"].update(id=17535379),
        ):
            with self.subTest(change=change.__code__.co_firstlineno):
                fixture = Fixture()
                dispatch = fixture.bind()
                change(fixture)
                with self.assertRaises(Refused):
                    verify_pending(dispatch, fixture.get)

    def test_staff_proof_binds_run_and_exact_plan_bytes(self):
        fixture = Fixture()
        payload = b"fixture-only plan"
        digest = hashlib.sha256(payload).hexdigest()
        terms = WriterInputs(INPUTS.grant, digest, "create", "github")
        dispatch = bind_dispatch(
            terms.dispatch_body(), fixture.response, expected=terms, source=SOURCE,
            environment=protected_environment(fixture.get),
        )
        manifest = {
            "grant": terms.grant, "account": "c23456", "slot": "b23456",
            "plan_sha256": digest, "effect": terms.grant, "monthly_quote_cents": 2900,
            "monthly_cap_cents": 2900, "state_endpoint": f"https://{R2_HOST}",
            "state_lineage": terms.grant, "expires_at": 1200, "linode_label": "fixture",
            "linode_region": "ap-southeast", "linode_size": "g6-standard-2",
            "writer": HOSTED_WRITER, "source": "a" * 40, "deploy": 1,
            "resource_changes_sha256": "a" * 64, "backend_sha256": "b" * 64,
            "configuration_sha256": "c" * 64, "creates": ['module.gateway["b23456"].fixture'],
            "runners": {"a": {"uid": 101, "db_user": "a"}, "b": {"uid": 102, "db_user": "b"}},
        }
        with tempfile.TemporaryDirectory() as directory:
            plan = Path(directory) / "plan"
            plan.write_bytes(payload)
            plan.chmod(0o600)
            args = dispatch, fixture.get, manifest, manifest.copy(), plan, terms.grant
            with patch("github_writer_dispatch.subprocess.run") as ancestry:
                ancestry.return_value.returncode = 0
                options = {"checkout": directory, "clock": lambda: 1000, "nonce": "d" * 64}
                receipt = hosted_create_request(*args, **options)
                self.assertEqual(ancestry.call_args.args[0][-2:], ["a" * 40, SOURCE])
                self.assertEqual(receipt["github_run_id"], str(RUN))
                self.assertEqual(receipt["github_workflow_sha"], SOURCE)
                self.assertEqual(receipt["source"], "a" * 40)
                self.assertNotIn("nonce", receipt)
                other = hosted_create_request(*args, **(options | {"nonce": "e" * 64}))
                self.assertNotEqual(receipt["request_sha256"], other["request_sha256"])
                ancestry.return_value.returncode = 1
                with self.assertRaisesRegex(Refused, "outside the writer history"):
                    hosted_create_request(*args, **options)
                ancestry.return_value.returncode = 0
                args[3]["source"] = "c" * 40
                with self.assertRaisesRegex(Refused, "source is missing"):
                    hosted_create_request(*args, **options)
                args[3]["source"] = manifest["source"]
                with self.assertRaisesRegex(Refused, "expired while checking"):
                    hosted_create_request(*args, **(options | {"clock": iter([1000, 1200]).__next__}))
                plan.write_bytes(b"changed")
                with self.assertRaisesRegex(Refused, "saved plan differs"):
                    hosted_create_request(*args, **options)


if __name__ == "__main__":
    unittest.main()
