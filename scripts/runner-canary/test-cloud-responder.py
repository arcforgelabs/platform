"""Offline end-to-end proof readers. Synthetic journals, keys and provider GET replies."""
from dataclasses import asdict, replace
from importlib import import_module
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import cloud_jobs
import cloud_proof
import cloud_release
import cloud_responder as responder
import dispatch_evidence
from install_service import record
from supervised_install import canonical, digest


class Readers(unittest.TestCase):
    def begin(self, operation):
        fixture = import_module("test-cloud-proof").Evidence()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        worker = fixture.fixture
        worker.prepare(operation, "inspector")
        self.worker = worker
        review = worker.approval.review
        job = worker.service.dispatch
        self.journal = self.directory()
        key = dict(scope=review.scope, fence="d"*64, generation=1)
        order = dict(source=job.source, inputs=asdict(job.inputs), delegation=digest(worker.service.installed))
        record(self.journal, "intent-" + operation, dict(order=order, key=key))
        record(self.journal, "dispatch-" + operation, dict(order=order, key=key, run=str(job.run),
               environment=asdict(job.environment), review=digest(asdict(review))))
        record(self.journal, "release-" + operation, dict(order=order, release=review.reviewed_sha256))
        self.live = True
        journal = SimpleNamespace(journal=self.journal, current_attempt=lambda k: self.live and k == key)
        reviewer = SimpleNamespace(reviewed_release=lambda s: review)
        first, second = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
        self.enterContext(patch.multiple(responder, OWNER_KEY=cloud_proof.OWNER_KEY,
            GITHUB_KEY=cloud_proof.GITHUB_KEY, ORIGINAL_KEY=first.public_key().public_bytes_raw(),
            REVIEW_KEY=second.public_key().public_bytes_raw()))
        pins = {k: "sha256:" + str(i)*64 for i, k in enumerate(cloud_jobs.LANES, 1)}
        self.enterContext(patch.object(responder, "REGISTRY", digest([cloud_jobs.identity().inventory, pins])))
        name = os.environ["CLOUD_RUN_EXECUTION"]
        self.assignment = responder.Assignment("inspector", name, "uid", pins, worker.service.installed,
                                               job, digest(asdict(review)))
        template = cloud_jobs.requests(pins)["inspector"][1]["template"]["template"]
        ident = template["serviceAccount"]
        self.enterContext(patch.object(cloud_proof.cloud_signer, "_identity", return_value=ident))
        parent = cloud_jobs.PARENT + "/jobs/writer-inspector"
        self.execution = dict(name=parent + "/executions/" + name, uid="uid", job=parent, generation="1",
            observedGeneration="1", startTime="now", template=template, taskCount=1, parallelism=1, runningCount=1)
        self.google = self.enterContext(patch.object(responder.cloud_peer, "_get", return_value=self.execution))
        def local(i):
            return SimpleNamespace(directory=self.directory(), assignment=lambda: self.assignment,
                sign=Mock(side_effect=fixture.keys[i].sign), google_token=lambda: "synthetic-" + str(i),
                original=lambda n: dispatch_evidence.original(journal, operation, n, first.sign),
                review=lambda s, n: dispatch_evidence.owner(reviewer, s, n, second.sign))
        self.a, self.b = local(0), local(1)
        self.calls = []
        def fetch(token, path):
            self.assertEqual(token, "synthetic-get")
            self.calls.append(path)
            value = worker.fixture.api.get(path)
            if type(value) is dict:
                value["ignored"] = "never forward"
            return value
        self.enterContext(patch.object(responder.github_evidence, "_read", side_effect=fetch))
        self.owner = responder.owner(self.a)
        self.github = responder.github(self.b, lambda: "synthetic-get")
        def send(raw):
            self.last = raw
            return self.owner(raw)
        self.enterContext(patch.multiple(cloud_proof, OWNER=send, GITHUB=self.github))

    def directory(self):
        return Path(self.enterContext(TemporaryDirectory()))

    def test_read_and_revoke(self):
        for operation in ("create", "remove"):
            self.begin(operation)
            prepared = cloud_release.preflight("inspector")
            self.assertEqual(self.calls, [p for p, _ in cloud_proof.routes(self.assignment.dispatch.source, 1, 2)])
            with cloud_release.bind(prepared, self.worker.service):
                self.assertEqual(self.a.sign.call_count, 2)
                self.assertEqual(self.b.sign.call_count, 8)
                self.assertEqual(self.google.call_count, 18)
                self.live = False
                with self.assertRaises(RuntimeError):
                    self.owner(canonical(dict(json.loads(self.last), nonce="f"*64)))
                self.assertEqual(self.a.sign.call_count, 2)

    def test_revoked_during_provider_read(self):
        self.begin("create")
        def revoke(*args):
            self.live = False
            return self.execution
        self.google.side_effect = revoke
        with self.assertRaises(RuntimeError):
            cloud_release.preflight("inspector")
        self.a.sign.assert_not_called()

    def test_unreviewed_image_refused(self):
        self.begin("create")
        self.assignment.pins["inspector"] = "sha256:" + "f" * 64
        with self.assertRaises(RuntimeError):
            responder.owner(self.a)
        self.a.sign.assert_not_called()

    def test_execution_ends_during_github_read(self):
        self.begin("remove")
        def observe(*args):
            return dict(self.execution, runningCount=0) if self.calls else self.execution
        self.google.side_effect = observe
        with self.assertRaises(RuntimeError):
            cloud_release.preflight("inspector")
        self.assertEqual(self.calls, ["branches/main"])
        self.b.sign.assert_not_called()

    def test_wrong_execution_holds(self):
        self.begin("create")
        self.execution["uid"] = "wrong"
        with self.assertRaises(RuntimeError):
            cloud_release.preflight("inspector")
        self.execution["uid"] = "uid"
        for endpoint in (self.owner, responder.owner(self.a)):
            with self.assertRaises(RuntimeError):
                endpoint(self.last)
        self.a.sign.assert_not_called()

    def test_wrong_path_and_payload(self):
        self.begin("create")
        reader = cloud_proof.Reader("inspector")
        reader.read("inspector")
        request = dict(json.loads(self.last), kind="github", order=reader.order, path="environments")
        with self.assertRaises(RuntimeError):
            self.github(canonical(request))
        with self.assertRaises(RuntimeError):
            self.owner(canonical(dict(request, path=None, kind="owner", value="chosen")))
        self.b.sign.assert_not_called()
        self.assertEqual(self.a.sign.call_count, 1)
        self.assertFalse(self.calls)

    def test_assignment_change(self):
        self.begin("create")
        self.assignment = replace(self.assignment, review="c"*64)
        with self.assertRaises(RuntimeError):
            cloud_release.preflight("inspector")
        self.a.sign.assert_not_called()

    def test_bad_projection(self):
        self.begin("remove")
        self.worker.fixture.responses["branches/main"]["protected"] = 1
        with self.assertRaises(RuntimeError):
            cloud_release.preflight("inspector")
        self.b.sign.assert_not_called()


if __name__ == "__main__":
    unittest.main()
