"""Never contact GitHub or ClawHub from these tests."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import watch


class Publication(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(tmp) / "records.json"
        self.r = dict(name="@arcforgelabs/openclaw-xero", version="2026.12.11", run="123", attempt="a",
                      state="pending", deployment=456, job="https://example.test/job", plugin="xero",
                      sha="abc", commit="def")
        self.records = {"123": self.r}
        self.api = self.enterContext(patch.object(watch, "api"))
        self.confirm = self.enterContext(patch.object(watch, "confirm"))
        self.gh = self.enterContext(patch.object(watch, "gh", return_value="[]"))
        self.post = self.enterContext(patch("subprocess.check_output", return_value="https://example.test/issue"))
        self.urlopen = self.enterContext(patch("urllib.request.urlopen"))
        self.status = dict(log_url=self.r["job"], state="pending", description="xero 2026.12.11 · Waiting for ClawHub checks")
        self.writes = []

        def github(path, *args):
            if args:
                self.writes.append(args)
                self.status.update(dict(a.split("=", 1) for a in args if "=" in a))
            return [self.status]
        self.api.side_effect = github

    def check(self, state, attempt="a"):
        data = dict(name=self.r["name"], version=self.r["version"], state=state, attemptId=attempt)
        response = io.StringIO(json.dumps(data))
        response.geturl = lambda: self.urlopen.call_args.args[0]
        self.urlopen.return_value = response
        watch.update(self.r, self.path, self.records)

    def test_pending_and_network_errors_are_not_failures(self):
        self.check("pending")
        self.urlopen.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.check("pending")
        self.post.assert_not_called()
        self.assertFalse(self.writes)

    def test_success_requires_verified_source_and_artifact(self):
        self.confirm.side_effect = ValueError("mismatch")
        with self.assertRaises(ValueError):
            self.check("published")
        self.assertFalse(self.writes)
        self.confirm.side_effect = None
        self.check("published")
        self.assertEqual(self.status["state"], "success")
        self.post.assert_not_called()

    def test_first_error_replaces_initial_green_with_pending(self):
        self.r["state"] = "new"
        self.status.update(state="success", description="")
        self.urlopen.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.check("pending")
        self.assertEqual(self.status["state"], "pending")

    def test_discovery_uses_original_attempt_after_rerun(self):
        job = {"id": 22, "name": "Approve xero 2026.12.11 · " + "a"*64,
               "steps": [{"name": "Submit this ClawPack once", "conclusion": "success"}]}
        run = dict(id=123, event="workflow_dispatch", head_branch="main", head_sha="b"*40,
                   path=".github/workflows/clawhub.yml", run_attempt=2, status="completed")
        self.gh.return_value = 'job\tSubmit this ClawPack once\t2026-12-31T00:00:00Z   "attemptId": "receipt"'
        self.api.side_effect = [{"jobs": [job]}, [{"id": 1234}], [{"log_url": watch.WEB + "123/job/22"}]]
        self.assertEqual(watch.submission(run)["attempt"], "receipt")
        self.assertEqual(self.api.call_args_list[0].args[0], "actions/runs/123/attempts/1/jobs")
        self.assertIn("--attempt", self.gh.call_args.args)

    def test_only_matching_failure_opens_one_issue(self):
        with self.assertRaises(ValueError):
            self.check("failed", "different")
        self.post.assert_not_called()
        self.check("failed")
        self.check("failed")
        self.post.assert_called_once()
        self.assertEqual(self.status["state"], "failure")
        self.assertEqual(len(self.writes), 1)

    def test_uncertain_issue_is_not_replayed(self):
        self.post.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.check("failed")
        self.assertEqual(self.status["state"], "failure")
        with self.assertRaises(ValueError):
            self.check("failed")
        self.post.assert_called_once()
