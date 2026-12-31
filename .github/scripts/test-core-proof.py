"""Offline tests for the public receipt and fallback boundary."""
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

    def test_api_failure_keeps_private_checks(self):
        for get in (lambda _: {}, Mock(side_effect=TimeoutError)):
            self.assertFalse(proof["check"]("plugins", get))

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
            run.side_effect = subprocess.TimeoutExpired([], 20)
            self.assertFalse(scope["shelf_proven"]())


if __name__ == "__main__":
    unittest.main()
