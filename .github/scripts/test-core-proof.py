"""Public results are required before accepting shared code."""
import contextlib
import io
import os
from pathlib import Path
import runpy
import subprocess
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).parent
proof = runpy.run_path(str(HERE / "core-proof.py"))
scope = runpy.run_path(str(HERE / "ci-scope.py"))


class ProofTests(unittest.TestCase):
    def setUp(self):
        wid, name, blob, runner, names, steps = proof["CHECKS"]["shelf"]
        repo = dict(id=proof["REPO_ID"], full_name=proof["REPO"], private=False)
        self.run = dict(id=42, head_sha="b" * 40, repository=repo, head_repository=repo.copy(),
                        head_branch="main", workflow_id=wid, path=f".github/workflows/{name}.yml",
                        event="push", run_attempt=1, status="completed", conclusion="success")
        self.tree = dict(truncated=False, tree=[dict(path=self.run["path"], mode="100644", sha=blob)])
        self.jobs = [dict(name=n, head_sha=self.run["head_sha"], run_id=42, run_attempt=1,
                          conclusion="success", runner_group_name="GitHub Actions", labels=[runner],
                          steps=[dict(name=s, conclusion="success") for s in steps]) for n in names]

    def result(self):
        data = iter([{"workflow_runs": [self.run]}, self.tree, {"jobs": self.jobs}])
        return proof["verified"]("shelf", lambda _: next(data))

    def test_requires_all_reviewed_jobs(self):
        self.assertEqual(self.result()[0], 42)
        self.jobs.pop()
        self.assertIsNone(self.result())

    def test_plugin_receipt_requires_current_matrix(self):
        wid, name, blob, runner, names, _ = proof["CHECKS"]["plugins"]
        self.run.update(workflow_id=wid, path=f".github/workflows/{name}.yml")
        self.tree["tree"][0].update(path=self.run["path"], sha=blob)
        jobs = [dict(self.jobs[0], name=n, labels=[runner], steps=[
            dict(name=s, conclusion="success") for s in proof["required_steps"](n)]) for n in names]

        def result():
            data = iter([{"workflow_runs": [self.run]}, self.tree, {"jobs": jobs}])
            return proof["verified"]("plugins", lambda _: next(data))

        self.assertEqual(result()[0], 42)
        self.tree["tree"][0]["sha"] = proof["CLAWPACK_WORKFLOW"]
        self.assertIsNone(result())
        for job in jobs:
            if job["name"].startswith("Test and build ("):
                job["steps"].append(dict(name="Verify public ClawPacks without publishing", conclusion="success"))
        self.assertEqual(result()[0], 42)
        review = next(j for j in jobs if j["name"] == "Test and build (review and Fergus)")
        review["name"] = "Test and build (Fergus and Xero)"
        self.assertIsNone(result())
        review["name"] = "Test and build (review and Fergus)"
        self.tree["tree"][0]["sha"] = proof["ACTIVE_PLUGIN_WORKFLOW"]
        self.assertIsNone(result())
        review["name"] = "Test and build (Fergus and Xero)"
        self.assertEqual(result()[0], 42)
        review["steps"][-1]["conclusion"] = "skipped"
        self.assertIsNone(result())

    def test_bad_source_or_step_is_a_miss(self):
        for obj, change in [
            (self.run, dict(event="pull_request")), (self.run, dict(run_attempt=2)),
            (self.run, dict(head_branch="topic")), (self.run, dict(conclusion="failure")),
            (self.run["head_repository"], dict(id=1)), (self.tree, dict(truncated=True)),
            (self.tree["tree"][0], dict(sha="a" * 40)),
            (self.jobs[0], dict(labels=["self-hosted"])), (self.jobs[0], dict(head_sha="c" * 40)),
            (self.jobs[0]["steps"][0], dict(conclusion="skipped")),
        ]:
            with self.subTest(change=change), patch.dict(obj, change):
                self.assertIsNone(self.result())

    def test_private_copy_cannot_override_core_test(self):
        path = "ui/worker/checkout.test.ts"
        with patch.dict(proof["import_proof"].__globals__, local_tree=lambda *a, **kw: {path: ("100644", "a" * 40)},
                        matcher=lambda name: {"matches": lambda *a: True}), self.assertRaisesRegex(SystemExit, "duplicate Core"):
            proof["import_proof"]((), "b" * 40, [], {path: ("100644", "b" * 40)})

    def test_platform_packages_have_independent_tests_and_no_core_imports(self):
        check = proof["check_test_ownership"]
        for name in ("fergus", "hubspot", "local-browser", "maintenance", "model-instructions", "xero"):
            path = f"extensions/{name}/src/release.test.ts"
            check([], {path: "new"}, {path: "old"})
            with self.assertRaisesRegex(SystemExit, "cannot be imported"):
                check([f"extensions/{name}/package.json"], {}, {})

    def test_transition_requires_exact_plugin_test_sources(self):
        check = proof["check_test_ownership"]
        for name in ("fergus-extra/src/client.test.ts", "connector/src/client.test.ts",
                     "chatwoot/staff.test.mjs", "flow/test/books.test.ts",
                     "flow/test.mjs", "deputy/vitest.config.ts", "bitwarden/e2e/run.sh"):
            path = "extensions/" + name
            original = {path: ("100644", "a" * 40)}
            check([], original, original)
            for changed in ({}, {path: ("100644", "b" * 40)}, {path: ("100755", "a" * 40)}):
                with self.subTest(path=path, changed=changed), self.assertRaisesRegex(SystemExit, "Core plugin"):
                    check([], changed, original)

    def test_wrong_revision_cannot_pass(self):
        result = proof["verified"]("shelf", lambda _: {"workflow_runs": [self.run]},
                                   "f" * 40, {})
        self.assertIsNone(result)

    def test_required_run_failure_stops_import(self):
        for get in (Mock(side_effect=TimeoutError), Mock(return_value={"workflow_runs": []}),
                    Mock(return_value={"workflow_runs": [{**self.run, "conclusion": "failure"}]})):
            with patch.dict(proof["import_proof"].__globals__, local_tree=lambda *a, **kw: {},
                            matcher=lambda name: {"matches": lambda *a: True}), \
                    patch("subprocess.check_output", return_value="b" * 40), self.assertRaises(SystemExit):
                proof["import_proof"]((), "b" * 40, [], {}, get)

    def test_imports_pushes_and_recovery_cannot_skip_required_checks(self):
        for event, quiet, live in (("pull_request", True, False), ("pull_request", False, True),
                                   ("push", True, True), ("workflow_dispatch", True, True)):
            with self.subTest(event=event, quiet=quiet), patch.dict(os.environ, EVENT=event,
                    BASE="b" * 40, REUSE="off", GH_TOKEN="unused", GITHUB_TOKEN="unused"), \
                    patch.dict(scope["core_preflight"].__globals__, git_ok=lambda *a: quiet), \
                    patch("subprocess.run") as run, contextlib.redirect_stdout(io.StringIO()) as out:
                run.return_value.stdout = "flow"
                scope["core_preflight"]()
                command = run.call_args_list[0]
                self.assertEqual("--ci" in command.args[0], live)
                self.assertFalse({"GH_TOKEN", "GITHUB_TOKEN"} & command.kwargs["env"].keys())
                self.assertEqual(out.getvalue(), "")

    def test_no_output_on_rejected_proof(self):
        with patch.dict(os.environ, EVENT="push"), contextlib.redirect_stdout(io.StringIO()) as out, \
                patch("subprocess.run", side_effect=subprocess.CalledProcessError(1, [])), \
                self.assertRaises(subprocess.CalledProcessError):
            scope["core_preflight"]()
        self.assertEqual(out.getvalue(), "")

    def test_selector_boundaries(self):
        allowed = scope["core_allowed"]
        repo = "arcforgelabs/platform"
        with patch.dict(os.environ, HEAD_REPO=repo, REF="refs/heads/main"), patch("subprocess.run") as run:
            os.environ.pop("CORE_PROOF_VERSION", None)
            self.assertFalse(allowed("push", repo, ""))
            self.assertFalse(allowed("pull_request", repo, "a" * 40))
            os.environ["CORE_PROOF_VERSION"] = "1"
            self.assertTrue(allowed("push", repo, ""))
            os.environ["REF"] = "refs/heads/release/demo"
            self.assertFalse(allowed("push", repo, ""))
            run.return_value.returncode = 0
            self.assertTrue(allowed("pull_request", repo, "a" * 40))
            run.return_value.returncode = 1
            self.assertFalse(allowed("pull_request", repo, "a" * 40))
            os.environ["HEAD_REPO"] = "fork/platform"
            run.return_value.returncode = 0
            self.assertFalse(allowed("pull_request", repo, "a" * 40))


if __name__ == "__main__":
    unittest.main()
