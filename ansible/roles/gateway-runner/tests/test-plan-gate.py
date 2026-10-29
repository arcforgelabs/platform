#!/usr/bin/env python3
"""Offline tests for job reads in platform-plan-gate."""
from contextlib import redirect_stderr
import importlib.machinery
import importlib.util
import io
from pathlib import Path
import unittest
from unittest import mock

FILES = Path(__file__).resolve().parent.parent / "files"
Loader = importlib.machinery.SourceFileLoader
loader = Loader("plan_gate", str(FILES / "platform-plan-gate"))
gate = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
# Load the unchanged token helper from the checkout, not its installed path.
with mock.patch.object(importlib.machinery, "SourceFileLoader",
                       side_effect=lambda name, path: Loader(name, str(FILES / Path(path).name))):
    loader.exec_module(gate)

REPO = "example/platform"
MAIN_SHA = "a" * 40
BLOB = "b" * 40


class JobReadTests(unittest.TestCase):
    def setUp(self):
        self.claims = {"workflow_sha": "c" * 40, "run_id": "101", "run_attempt": "2"}
        self.live = {"id": 1001, "run_id": 101, "run_attempt": 2,
                     "name": "plan", "status": "in_progress", "runner_id": 77}

    def check(self, replies, *, allow_wait=False):
        replies = iter(replies)

        def github(method, path, token):
            if path == f"/repos/{REPO}/branches/main":
                return {"name": "main", "commit": {"sha": MAIN_SHA}}
            if path.startswith(f"/repos/{REPO}/contents/{gate.WORKFLOW}?ref="):
                return {"type": "file", "sha": BLOB}
            if path.startswith(f"/repos/{REPO}/actions/"):
                jobs = next(replies)
                return jobs[0] if self.claims.get("check_run_id") else {"jobs": jobs}
            raise AssertionError(f"unexpected API path: {path}")

        with mock.patch.object(gate.token_tool, "installation_token", return_value="offline"), \
                mock.patch.object(gate.token_tool, "github", side_effect=github), \
                mock.patch.object(gate, "root_file", return_value="77\n"), \
                mock.patch.object(gate.time, "sleep", side_effect=None if allow_wait else AssertionError("unexpected wait")), \
                redirect_stderr(io.StringIO()):
            return gate.check_github(self.claims, REPO, "plan", need_head=False)

    def test_fallback_refuses_an_earlier_attempt(self):
        with self.assertRaisesRegex(gate.Refused, "not from the plan job"):
            self.check([[dict(self.live, run_attempt=1)]])

    def test_fallback_refuses_two_live_matches(self):
        with self.assertRaisesRegex(gate.Refused, "not from the plan job"):
            self.check([[self.live, dict(self.live, id=1002)]])

    def test_retry_rechecks_identity_and_stops_at_completion(self):
        self.claims["check_run_id"] = "1001"
        queued = dict(self.live, status="queued", runner_id=None)
        for changed in ({"run_id": 102}, {"run_attempt": 1}, {"name": "apply"}, {"status": "completed"}):
            with self.subTest(changed=changed), self.assertRaisesRegex(gate.Refused, "not from the plan job"):
                # A terminal result must not poll until a different or
                # finished job later appears to be ours again.
                self.check([[queued], [dict(self.live, **changed)], [self.live]], allow_wait=True)

    def test_retry_allows_the_job_after_a_stale_nonempty_runner_id(self):
        self.claims["check_run_id"] = "1001"
        stale = dict(self.live, runner_id=76)
        self.assertEqual(self.check([[stale], [self.live]], allow_wait=True), MAIN_SHA)


if __name__ == "__main__":
    unittest.main()
