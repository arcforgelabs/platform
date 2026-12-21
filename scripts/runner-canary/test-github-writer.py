"""Verify the hosted writer's trust and receipt boundaries without live credentials."""

import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from github_plan import R2_HOST
from github_plan_role import configurations
from github_writer import AUDIENCE, WRITER, authorization, job_identity, pg_environment, unpack_workspace
from staff_approval import OPERATION, request_for
from writer import Refused


NOW = 1797000000
RUN = "123456789"
SHA = "b" * 40
GRANT = "20000000-0000-0000-0000-000000000002"
DIGEST = "a" * 64
REPO = "arcforgelabs/platform"
WORKFLOW = ".github/workflows/runner-canary-write.yml"


def hosted_record():
    scope = request_for({
        "grant": GRANT, "account": "c7k2mq", "slot": "b4m6qz", "plan_sha256": DIGEST,
        "effect": "20000000-0000-0000-0000-000000000003",
        "monthly_quote_cents": 2000, "monthly_cap_cents": 3000, "state_endpoint": f"https://{R2_HOST}",
        "state_lineage": "20000000-0000-0000-0000-000000000004", "expires_at": NOW + 90,
        "linode_label": "fixture", "linode_region": "ap-southeast", "linode_size": "g6-standard-2",
        "writer": WRITER, "source": SHA, "deploy": 781, "resource_changes_sha256": "d" * 64,
        "backend_sha256": "e" * 64, "configuration_sha256": "f" * 64,
        "creates": ['module.gateway["b4m6qz"].module.host.linode_instance.gateway'],
        "runners": {"a": {"uid": 41001, "db_user": "fixture_a"}, "b": {"uid": 41002, "db_user": "fixture_b"}},
    }, "20000000-0000-0000-0000-000000000001", hostname=WRITER, now=NOW, nonce="fixture")
    return {
        "operation": "create", "run": RUN, "source": SHA, "expires_at": NOW + 120,
        "staff_proof": json.dumps(scope, indent=2), "plan_receipt": scope,
    }


class HostedWriter(unittest.TestCase):
    def test_workflow_and_openbao_use_the_attended_writer_environment(self):
        from github_writer_dispatch import ENVIRONMENT
        workflow = (Path(__file__).resolve().parents[2] / WORKFLOW).read_text()
        self.assertIn(f"    environment: {ENVIRONMENT}", workflow.splitlines())
        for operation in ("create", "reconcile"):
            role, _ = configurations(RUN, SHA, "github", operation=operation)
            self.assertTrue(role["bound_subject"].endswith(f":environment:{ENVIRONMENT}"))

    def test_writer_policy_is_separate_from_the_plan_reader(self):
        read_role, read_policy = configurations(RUN, SHA, "github")
        role, policy = configurations(RUN, SHA, "blacksmith", operation="reconcile")
        self.assertNotEqual(role["bound_subject"], read_role["bound_subject"])
        self.assertEqual(role["bound_subject"],
                         "repo:arcforgelabs@283047083/platform@1409878220:environment:runner-canary-writer-production")
        self.assertNotEqual(role["bound_audiences"], read_role["bound_audiences"])
        self.assertEqual(role["bound_audiences"], [AUDIENCE])
        claims = role["bound_claims"]
        self.assertEqual(claims["workflow_ref"], f"{REPO}/{WORKFLOW}@refs/heads/main")
        self.assertEqual(claims["workflow_sha"], SHA)
        self.assertEqual(claims["run_id"], RUN)
        self.assertEqual(claims["runner_environment"], "self-hosted")
        self.assertEqual(claims["run_attempt"], "1")
        self.assertNotIn("github-writes", read_policy)
        self.assertEqual(policy, f'path "runner-canary/data/github-writes/reconcile/{RUN}" {{\n  capabilities = ["read"]\n}}\n')

    def test_create_binds_the_attended_receipt_byte_for_byte(self):
        record = hosted_record()
        scope, approval = authorization(record, "create", RUN, SHA, GRANT, DIGEST, NOW)
        self.assertEqual(scope["operation"], OPERATION)
        self.assertEqual(approval.staff_approval_sha256, hashlib.sha256(record["staff_proof"].encode()).hexdigest())

    def test_staff_expiry_cannot_outlast_custody(self):
        record = hosted_record()
        for expiry in (NOW, NOW + 89, NOW + 601):
            with self.subTest(expiry=expiry), self.assertRaises(Refused):
                authorization(record | {"expires_at": expiry}, "create", RUN, SHA, GRANT, DIGEST, NOW)
        authorization(record | {"expires_at": NOW + 90}, "create", RUN, SHA, GRANT, DIGEST, NOW)
        authorization(record | {"expires_at": NOW + 120, "operation": "reconcile"},
                      "reconcile", RUN, SHA, GRANT, DIGEST, NOW + 91)

    def test_other_run_or_saved_plan_is_refused(self):
        record = hosted_record()
        for changed in ({"run": "2"}, {"operation": "reconcile"}, {"source": "c" * 40}):
            with self.subTest(changed=changed), self.assertRaises(Refused):
                authorization(record | changed, "create", RUN, SHA, GRANT, DIGEST, NOW)
        with self.assertRaises(Refused):
            authorization(record, "create", RUN, SHA, GRANT, "0" * 64, NOW)
        with self.assertRaises(Refused):
            authorization(record | {"plan_receipt": record["plan_receipt"] | {"slot": "b8m6qz"}},
                          "create", RUN, SHA, GRANT, DIGEST, NOW)

    def test_run_attempt_and_postgres_tls_are_fixed(self):
        env = {"GITHUB_REPOSITORY": REPO, "GITHUB_REF": "refs/heads/main",
               "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_RUN_ATTEMPT": "1",
               "GITHUB_RUN_ID": RUN, "GITHUB_SHA": SHA}
        self.assertEqual(job_identity(env), (RUN, SHA))
        with self.assertRaises(Refused):
            job_identity(env | {"GITHUB_RUN_ATTEMPT": "2"})
        with tempfile.TemporaryDirectory() as temp:
            connection = {"user": "pscale_api_runnera.branch123456", "host": "db.example.psdb.cloud", "password": "fixture:x"}
            result = pg_environment(connection, Path(temp), "runner")
            self.assertIn("user=pscale_api_runnera.branch123456\n", Path(result["PGSERVICEFILE"]).read_text())
            self.assertIn(":pscale_api_runnera.branch123456:", Path(result["PGPASSFILE"]).read_text())
            for bad in ("fixture_a.branch123456", "pscale_api_runnera.", "pscale_api_runnera.a.b",
                        "pscale_api_runnera.branch123456\n", "pscale_api_runnera.branch123456:extra"):
                with self.subTest(bad=bad), self.assertRaises(Refused):
                    pg_environment(connection | {"user": bad}, Path(temp), "bad")
            self.assertIn("sslmode=verify-full", Path(result["PGSERVICEFILE"]).read_text())
            self.assertIn(r"fixture\:x", Path(result["PGPASSFILE"]).read_text())
            with self.assertRaises(Refused):
                pg_environment(connection | {"host": "evil.example"}, Path(temp), "other")

    def test_recovery_uses_approved_plan_source_after_main_moves(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            checkout, private = root / "repo", root / "private"
            checkout.mkdir()
            private.mkdir()

            def git(*args):
                return subprocess.run(
                    ["/usr/bin/git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", *args],
                    cwd=checkout, capture_output=True, text=True, check=True,
                ).stdout.strip()

            git("init", "-q")
            for name in ("tofu/customers", "tofu/modules", "customers"):
                (checkout / name).mkdir(parents=True)
                (checkout / name / "input").write_text("approved")
            git("add", ".")
            git("commit", "-qm", "Review the plan")
            approved = git("rev-parse", "HEAD")
            (checkout / "tofu/customers/input").write_text("later")
            git("add", ".")
            git("commit", "-qm", "Advance main")
            runtime = git("rev-parse", "HEAD")
            self.assertEqual((unpack_workspace(checkout, private, approved, runtime) / "input").read_text(), "approved")
            with self.assertRaises(Refused):
                unpack_workspace(checkout, private, approved, "a" * 40)


if __name__ == "__main__":
    unittest.main()
