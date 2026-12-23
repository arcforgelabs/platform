"""Real bridge with disposable journals, synthetic signatures and provider replies."""
from dataclasses import asdict, replace
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import cloud_assignment as bridge
import cloud_jobs
import cloud_responder
import dispatch_evidence
from install_service import record
from supervised_install import digest


class Bridge(unittest.TestCase):
    def setUp(self):
        worker = self.worker = import_module("test-cloud-release").Worker()
        self.addCleanup(worker.doCleanups)
        worker.setUp()
        self.pause = str(uuid4())
        self.first, self.second = (Ed25519PrivateKey.generate() for _ in range(2))
        self.enterContext(patch.multiple(cloud_responder, ORIGINAL_KEY=self.first.public_key().public_bytes_raw(),
                                         REVIEW_KEY=self.second.public_key().public_bytes_raw()))
        pins = {k: "sha256:" + str(i)*64 for i, k in enumerate(cloud_jobs.LANES, 1)}
        jobs = {k: k + "-uid" for k in pins}
        installed = worker.service.installed
        trust = cloud_jobs.Identity("a"*64, "b"*64, "c"*64, b"d"*32, b"e"*32, digest(installed))
        self.enterContext(patch.object(cloud_jobs, "IDENTITY", trust))
        self.enterContext(patch.object(cloud_responder, "REGISTRY", digest([trust.inventory, pins])))
        self.enterContext(patch.object(bridge.cloud_invoke, "REGISTRY",
            digest([trust.inventory, pins, jobs, trust.delegation])))
        self.local = SimpleNamespace(directory=self.directory(), journal=self.directory(),
            installed=installed, pins=pins, jobs=jobs, current_attempt=lambda k: k == self.key,
            current=Mock(return_value=True), previous_verified=Mock(return_value=True),
            retired=Mock(return_value=True), reviewed_release=lambda scope: self.review,
            sign_original=self.first.sign, read_token=lambda: "read", run_token=lambda lane: "run")
        self.enterContext(patch.object(bridge, "AUTHORITY", self.local))
        self.post = self.enterContext(patch.object(bridge.cloud_invoke, "_invoke"))
        self.get = self.enterContext(patch.object(bridge.cloud_peer, "_get"))
        self.prepare("create")

    def directory(self):
        return Path(self.enterContext(TemporaryDirectory()))

    def prepare(self, op):
        self.worker.prepare(op, "inspector")
        create = op == "create"
        job = self.local.dispatch = replace(self.worker.service.dispatch, run=300 if create else 301)
        self.review = self.worker.approval.review
        self.key = dict(scope=self.review.scope, pause_id=self.pause, fence=("a" if create else "b")*64,
                        generation=1 if create else 2)
        order = dict(source=job.source, delegation=digest(self.local.installed), inputs=asdict(job.inputs))
        root = self.local.journal
        record(root, "intent-" + op, dict(order=order, key=self.key))
        record(root, "dispatch-" + op, dict(order=order, key=self.key, review=digest(asdict(self.review)),
                                           environment=asdict(job.environment), run=str(job.run)))
        record(root, "release-" + op, dict(order=order, release=self.review.reviewed_sha256))
        if create:
            self.completed = dict(self.key, run=str(job.run), order=order, plan=job.inputs.plan_sha256,
                                  effect="pilot", created="8"*64, credentials="9"*64, provider_id=10)

    def finish(self, fault=None):
        root = self.local.journal
        row = self.completed
        receipt = dict(run=row["run"], operation="create", source=row["order"]["source"])
        for prefix in ("reserved-", "watching-", "staged-", "retired-"):
            record(root, prefix + row["run"], receipt)
        proof = dict(key=self.key, run=row["run"], receipt=digest(receipt), order=row["order"],
                     provider_id=row["provider_id"], credentials=row["credentials"], created=row["created"],
                     channels=sorted(["github", "issuer", *cloud_jobs.LANES]), gateway_used=False,
                     independent_cleanup=True, all_signed_out=True, cumulative_audit=True,
                     provider_credentials_revoked=True, pending=[], uncertain=[], provider_present=True,
                     state_verified=True, success=True, effect=row["effect"])
        row["proof"] = digest(proof) if fault != "proof" else "a"*64
        record(root, "observed-create", row)
        if fault == "observed":
            row["provider_id"] += 1
        record(root, "complete-create", row)
        if fault in ("uncertain", "reconcile"):
            record(root, fault + "-" + row["run"], {})
        self.prepare("remove")

    def task(self, lane, op):
        parent = cloud_jobs.PARENT + "/jobs/writer-" + lane
        template = cloud_jobs.requests(self.local.pins)[lane][1]["template"]["template"]
        return dict(name=parent + "/executions/writer-" + lane + "-" + op, uid=lane + "-" + op, job=parent,
                    generation="1", observedGeneration="1", startTime="now", template=template,
                    taskCount=1, parallelism=1, runningCount=1)

    def launch(self, lane="inspector"):
        op = self.local.dispatch.inputs.operation
        task = self.task(lane, op)
        row = dict(uid=self.local.jobs[lane], etag="etag", name=task["job"], generation="1",
                   observedGeneration="1", terminalCondition=dict(state="CONDITION_SUCCEEDED"),
                   template=cloud_jobs.requests(self.local.pins)[lane][1]["template"])
        reads = [row]
        if op == "remove":
            prior = self.task(lane, "create")
            prior.update(runningCount=0, succeededCount=1, completionTime="then",
                         conditions=[dict(type="Completed", state="CONDITION_SUCCEEDED")])
            row.update(executionCount=1, latestCreatedExecution=dict(name=prior["name"],
                         completionTime="then", completionStatus="EXECUTION_SUCCEEDED"))
            reads.append(prior)
        self.get.side_effect = reads + [task]
        self.post.return_value = dict(name=cloud_jobs.PARENT + "/operations/" + lane + op,
            metadata={"@type": "type.googleapis.com/google.cloud.run.v2.Execution", **task})
        return bridge.launch(lane)

    def reader(self, mismatch=False):
        op = self.local.dispatch.inputs.operation
        self.get.side_effect = None
        self.get.return_value = self.task("inspector", op)
        if mismatch:
            self.get.return_value["uid"] = "wrong"
        client = SimpleNamespace(lane="inspector", pins=self.local.pins, jobs=self.local.jobs,
            installed=self.local.installed, google_token=lambda: "separate",
            original=lambda n: dispatch_evidence.original(self.local, op, n, self.first.sign),
            review=lambda scope, n: dispatch_evidence.owner(self.local, scope, n, self.second.sign),
            accepted=bridge.evidence("inspector"))
        self.client = client
        with patch.multiple(bridge, AUTHORITY=None, READER=client):
            return bridge.reader()

    def test_both_orders(self):
        for lane in cloud_jobs.LANES:
            self.launch(lane)
        self.assertEqual(self.reader()().uid, "inspector-create")
        self.finish()
        self.launch()
        self.assertEqual(self.reader()().uid, "inspector-remove")
        self.assertEqual(self.post.call_count, 6)

    def test_revoked_sibling_stops_removal(self):
        for lane in cloud_jobs.LANES:
            self.launch(lane)
        self.finish()
        self.local.retired.side_effect = [True, True, True, True, False]
        with self.assertRaises(RuntimeError):
            self.launch()
        self.assertEqual(self.post.call_count, 5)

    def test_missing_sibling_blocks_removal(self):
        self.launch()
        self.finish()
        with self.assertRaises(FileNotFoundError):
            self.launch()
        self.post.assert_called_once()

    def test_uncertain_run_stops_assignment(self):
        self.launch()
        reader = self.reader()
        record(self.local.journal, "uncertain-300", {})
        with self.assertRaises(RuntimeError):
            reader()

    def test_wrong_provider_uid_holds(self):
        self.launch()
        reader = self.reader(True)
        with self.assertRaises(RuntimeError):
            reader()
        self.get.return_value = self.task("inspector", "create")
        with self.assertRaises(RuntimeError):
            reader()

    def test_lost_fence(self):
        self.launch()
        reader = self.reader()
        reader()
        self.key = dict(self.key, generation=2)
        with self.assertRaises(RuntimeError):
            reader()

    def test_bad_review_before_launch(self):
        self.review = replace(self.review, deploy=500)
        with self.assertRaises(RuntimeError):
            self.launch()
        self.post.assert_not_called()

    def test_different_signed_fence(self):
        self.launch()
        reader = self.reader()
        original = self.client.original
        def alternate(nonce):
            import json
            data = json.loads(original(nonce)[0])["data"]
            data["fence"] = "6"*64
            return dispatch_evidence._reply(dispatch_evidence._DISPATCH, nonce, data, self.first.sign)
        self.client.original = alternate
        with self.assertRaises(RuntimeError):
            reader()

    def deny_prior(self, fault):
        self.finish(fault)
        with self.assertRaises(RuntimeError):
            self.launch()
        self.local.previous_verified.assert_not_called()
        self.post.assert_not_called()

    def test_prior_reconciliation(self):
        self.deny_prior("reconcile")

    def test_prior_uncertain(self):
        self.deny_prior("uncertain")

    def test_prior_observation_mismatch(self):
        self.deny_prior("observed")

    def test_prior_proof_mismatch(self):
        self.deny_prior("proof")

    def test_missing_acceptance(self):
        self.post.side_effect = TimeoutError()
        with self.assertRaises(RuntimeError):
            self.launch()
        with self.assertRaises(FileNotFoundError):
            self.reader()()
        with self.assertRaises(FileExistsError):
            self.launch()
        self.post.assert_called_once()


if __name__ == "__main__":
    unittest.main()
