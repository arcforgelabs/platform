"""Two executions on one installation. No network."""
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import cloud_invoke as launch
from supervised_install import digest


class Pair(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.fixture = import_module("test-cloud-jobs").Packaging()
        self.fixture.setUp()
        self.lane = "requester"
        self.jobs = {k: k + "-uid" for k in launch.cloud_jobs.LANES}
        trust = SimpleNamespace(inventory="i", delegation="d")
        self.enterContext(patch.object(launch.cloud_jobs, "identity", return_value=trust))
        self.enterContext(patch.object(launch, "REGISTRY", digest(["i", self.fixture.pins, self.jobs, "d"])))
        self.row = self.fixture.job(self.lane) | dict(uid=self.jobs[self.lane], etag="etag")
        self.owner = SimpleNamespace(directory=self.root, jobs=self.jobs, pins=self.fixture.pins,
            current=Mock(return_value=True), retired=Mock(return_value=True),
            read_token=lambda: "read", run_token=lambda lane: "run")
        self.get = self.enterContext(patch.object(launch.cloud_peer, "_get"))
        self.post = self.enterContext(patch.object(launch, "_invoke"))
        self.ended = self.enterContext(patch.object(launch.cloud_peer, "execution"))
        self.prepare("create", 1)

    def prepare(self, op, number):
        gh = launch.gh
        self.owner.dispatch = gh.Dispatch(number, "a"*40,
            gh.WriterInputs(launch.PILOT, "b"*64, op, "github"), gh.ProtectedEnvironment(1, "now"))
        parent = self.row["name"]
        self.ref = dict(name=parent + "/executions/writer-requester-" + op, uid=op)
        self.post.return_value = dict(name=launch.cloud_jobs.PARENT + "/operations/" + op,
            metadata={"@type": "type.googleapis.com/google.cloud.run.v2.Execution", **self.ref})
        self.get.side_effect = [self.row, dict(self.ref, job=parent, generation="1",
            template=self.row["template"]["template"])]

    def run_lane(self):
        return launch.launch(self.owner, self.lane)

    def next_job(self):
        self.run_lane()
        self.row.update(executionCount=1, latestCreatedExecution=dict(name=self.ref["name"],
            completionStatus="EXECUTION_SUCCEEDED", completionTime="2026-12-22T23:43:11Z"))
        self.prepare("remove", 2)

    def test_same_installation(self):
        self.next_job()
        self.run_lane()
        self.assertEqual(self.post.call_count, 2)
        self.ended.assert_called_once()
        self.owner.retired.assert_called_once()

    def test_prior_execution_uid_mismatch(self):
        self.next_job()
        self.ended.side_effect = RuntimeError()
        with self.assertRaises(RuntimeError):
            self.run_lane()
        self.assertEqual(self.ended.call_args.args[1], "create")
        self.post.assert_called_once()

    def test_prior_failed(self):
        self.next_job()
        self.row["latestCreatedExecution"]["completionStatus"] = "EXECUTION_FAILED"
        with self.assertRaises(RuntimeError):
            self.run_lane()
        self.post.assert_called_once()

    def test_retirement_required(self):
        self.next_job()
        self.owner.retired.return_value = False
        with self.assertRaises(RuntimeError):
            self.run_lane()
        self.post.assert_called_once()

    def test_lost_reply(self):
        self.post.side_effect = TimeoutError()
        for _ in range(2):
            self.prepare("create", 1)
            with self.assertRaises(RuntimeError):
                self.run_lane()
        self.post.assert_called_once()

    def test_uid_drift(self):
        self.row["uid"] = "unknown"
        with self.assertRaises(RuntimeError):
            self.run_lane()
        self.post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
