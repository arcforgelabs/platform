"""Synthetic release reads only. Never invokes a Cloud Run transport."""
from dataclasses import replace
from importlib import import_module
from types import SimpleNamespace
import time
import unittest
from unittest.mock import Mock, patch

import cloud_release as worker
import github_writer_dispatch as gh
import hosted_removal
import release_snapshot as rs
from supervised_install import digest
import writer_release as pins


class Worker(unittest.TestCase):
    def setUp(self):
        self.fixture = import_module("test-release-snapshot").Sequence()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.enterContext(patch.multiple(pins, DELEGATION_SHA256=digest(self.fixture.installed),
                                         ISSUER_QUALIFICATION=self.fixture.installed["qualification"]))
        self.enterContext(patch.multiple(worker, READ=lambda lane: self.approval, GET=self.fixture.api.get))
        self.prepare("create", "inspector")

    def prepare(self, operation, lane):
        self.fixture.begin(operation)
        source, installed, terms, deploy, *rest = self.fixture.args
        scope = digest(dict(source=source, delegation=digest(installed), inputs=vars(terms)))
        review = rs.Review(scope, deploy, *rest, self.fixture.data["database"])
        self.approval = worker.Approval(lane, source, installed, terms, review)
        job = gh.Dispatch(300, source, terms, gh.ProtectedEnvironment(1, "2026-01-01T00:00:00Z"))
        start = self.fixture.data["start"]
        self.service = SimpleNamespace(dispatch=job, installed=installed, get=Mock(),
            receipt={"window": dict(deploy=deploy, start=start, end=start + 300)})

    def test_lanes(self):
        for op in ("create", "remove"):
            for lane in worker.SERVICES:
                self.prepare(op, lane)
                job = self.service.dispatch
                with worker.bind(worker.preflight(lane), self.service):
                    bound = pins.current(job.source, dispatch=job)
                    self.assertEqual(bound.release.operation, op)
                    if op == "remove":
                        result = hosted_removal.current(job.inputs.plan_sha256, int(time.time()) + 60,
                                                        dispatch=job)
                        self.assertIs(result, bound)
                        self.assertEqual(result.REMOVAL_DATABASE_SHA256, self.fixture.database)
                    with self.assertRaises(ValueError):
                        pins.current(job.source, dispatch=replace(job))
                self.assertIs(pins.current(job.source), pins)
                self.assertFalse(bound.open)
                self.service.get.assert_not_called()

    def test_untrusted_release(self):
        with self.assertRaises(RuntimeError):
            worker.preflight("requester")
        with patch.object(worker, "GET", None), self.assertRaises(RuntimeError):
            worker.preflight("inspector")
        with patch.object(pins, "RELEASES", ((),)), self.assertRaises(RuntimeError):
            worker.preflight("inspector")
        self.fixture.responses["actions/runs/2"]["conclusion"] = "failure"
        with self.assertRaises(RuntimeError):
            worker.preflight("inspector")

    def test_recheck(self):
        prepared = worker.preflight("inspector")
        with patch.object(worker.time, "time", return_value=self.fixture.data["end"]), \
                self.assertRaises(ValueError), worker.bind(prepared, self.service):
            self.fail("expired")
        self.assertIsNone(pins._active.get())
        with worker.bind(prepared, self.service):
            job = self.service.dispatch
            bound = pins.current(job.source, dispatch=job)
            self.approval = replace(self.approval, review=replace(self.approval.review, pull=4))
            with self.assertRaises(RuntimeError):
                bound.check(pins.PILOT, job.inputs.plan_sha256, "create", "github", time.time())
        self.assertIsNone(pins._active.get())

    def test_changed_scope(self):
        self.approval = replace(self.approval, review=replace(self.approval.review, scope="0" * 64))
        with self.assertRaises(RuntimeError):
            worker.preflight("inspector")

    def test_changed_deploy(self):
        self.service.receipt["window"]["deploy"] += 1
        with self.assertRaises(RuntimeError), worker.bind(worker.preflight("inspector"), self.service):
            self.fail("wrong deploy")
        self.assertIsNone(pins._active.get())


if __name__ == "__main__":
    unittest.main()
