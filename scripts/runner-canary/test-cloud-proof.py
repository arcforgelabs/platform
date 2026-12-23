"""Offline signed evidence through the production preflight and operation checks."""
from dataclasses import asdict
from hashlib import sha256
from importlib import import_module
import json
import os
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

import cloud_jobs
import cloud_proof as proof
import cloud_release as release
from supervised_install import canonical, digest
import writer_release as pins


class Evidence(unittest.TestCase):
    def setUp(self):
        self.fixture = import_module("test-cloud-release").Worker()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.enterContext(patch.multiple(release, READ=None, GET=None))
        self.keys = [Ed25519PrivateKey.generate() for _ in range(2)]
        owner, github = [key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw) for key in self.keys]
        identity = cloud_jobs.Identity("a"*64, "b"*64, "c"*64, b"d"*32, b"e"*32, pins.DELEGATION_SHA256)
        self.enterContext(patch.object(cloud_jobs, "IDENTITY", identity))
        self.enterContext(patch.multiple(proof, OWNER=self.respond, GITHUB=lambda wire: self.respond(wire),
                                         OWNER_KEY=owner, GITHUB_KEY=github))
        self.enterContext(patch.object(proof.cloud_signer, "_identity", side_effect=lambda x: "writer-" + x))
        self.enterContext(patch.dict(os.environ, CLOUD_RUN_EXECUTION="writer-inspector-abc"))
        self.seen = []
        self.fault = None
        self.run = 300

    def respond(self, challenge):
        req = json.loads(challenge)
        self.seen.append(req)
        owner = req["kind"] == "owner"
        if owner:
            value = dict(run=self.run, approval=asdict(self.fixture.approval))
        else:
            value = self.fixture.fixture.responses[req["path"]]
            if self.fault == "extra":
                value = dict(value, surplus="refused")
        statement = dict(challenge=sha256(challenge).hexdigest(), observed=int(time.time()), value=value)
        if self.fault == "stale":
            statement["observed"] -= 15
        if self.fault == "other":
            statement["challenge"] = "0"*64
        raw = canonical(statement)
        prefix = b"worker-owner" if owner else b"worker-github"
        key = self.keys[int(not owner) ^ int(self.fault == "wrong-key")]
        return raw, key.sign(b"writer-2059/" + prefix + b"\0" + raw)

    def test_valid(self):
        for lane in cloud_jobs.LANES:
            for op in ("create", "remove"):
                self.seen.clear()
                self.fixture.prepare(op, lane)
                os.environ["CLOUD_RUN_EXECUTION"] = "writer-" + lane + "-test"
                ready = release.preflight(lane)
                self.assertEqual(len(self.seen), 9)
                with release.bind(ready, self.fixture.service):
                    job = self.fixture.service.dispatch
                    bound = pins.current(job.source, dispatch=job)
                    bound.check(pins.PILOT, job.inputs.plan_sha256, op, "github", time.time())
                    self.assertEqual([row["kind"] for row in self.seen], ["owner"] + ["github"]*8 + ["owner"]*2)
                    self.assertEqual(len({row["nonce"] for row in self.seen}), 11)
                    self.assertTrue(all(row["order"]["source"] == job.source for row in self.seen[1:]))
                    self.assertTrue(all(row["execution"] == os.environ["CLOUD_RUN_EXECUTION"] for row in self.seen))
                    self.fixture.service.get.assert_not_called()

    def test_bad_evidence(self):
        from cryptography.exceptions import InvalidSignature
        for self.fault in ("stale", "other", "extra", "wrong-key"):
            with self.assertRaises((RuntimeError, InvalidSignature)):
                release.preflight("inspector")

    def test_revocation_and_cross_run(self):
        ready = release.preflight("inspector")
        with release.bind(ready, self.fixture.service):
            job = self.fixture.service.dispatch
            bound = pins.current(job.source, dispatch=job)
            self.run += 1
            with self.assertRaises(RuntimeError):
                bound.check(pins.PILOT, job.inputs.plan_sha256, "create", "github", time.time())
            self.run -= 1
            with self.assertRaises(RuntimeError):
                bound.check(pins.PILOT, job.inputs.plan_sha256, "create", "github", time.time())
        self.run += 1
        with self.assertRaises(RuntimeError), release.bind(release.preflight("inspector"), self.fixture.service):
            self.fail()

    def test_wrong_path_and_execution(self):
        reader = proof.Reader("inspector")
        reader.read("inspector")
        with self.assertRaises(RuntimeError):
            reader.get("secrets")
        self.assertEqual(len(self.seen), 1)
        ready = release.preflight("inspector")
        os.environ["CLOUD_RUN_EXECUTION"] = "writer-inspector-different"
        with self.assertRaises(RuntimeError), release.bind(ready, self.fixture.service):
            self.fail()

    def test_key_overlap(self):
        with patch.object(proof, "GITHUB_KEY", proof.OWNER_KEY), self.assertRaises(RuntimeError):
            release.preflight("inspector")
        self.assertFalse(self.seen)


if __name__ == "__main__":
    unittest.main()
