"""Synthetic records and disposable keys. No network calls."""
from dataclasses import asdict, replace
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import dispatch_evidence as proof
import github_release as gate
from install_service import record
from supervised_install import digest
import writer_release as pins


class Evidence(unittest.TestCase):
    def setUp(self):
        self.fixture = import_module("test-github-release").GitHub()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.first, self.second = (Ed25519PrivateKey.generate() for _ in range(2))
        self.keys = [key.public_key().public_bytes_raw() for key in (self.first, self.second)]
        self.local = SimpleNamespace(journal=Path(self.enterContext(TemporaryDirectory())),
                                     current_attempt=lambda key: key == self.key)
        self.owner = SimpleNamespace(reviewed_release=lambda scope: self.review)

    def begin(self, op):
        self.fixture.begin(op)
        job = self.fixture.job
        self.review = self.fixture.approval.review
        self.key = dict(scope=self.review.scope, generation=1, fence="c"*64)
        order = dict(source=job.source, delegation=pins.DELEGATION_SHA256, inputs=asdict(job.inputs))
        record(self.local.journal, "release-" + op, dict(order=order, release=self.review.reviewed_sha256))
        record(self.local.journal, "intent-" + op, dict(order=order, key=self.key))
        record(self.local.journal, "dispatch-" + op, dict(order=order, key=self.key, run=str(job.run),
               environment=asdict(job.environment), review=digest(asdict(self.review))))
        self.dispatch = lambda nonce: proof.original(self.local, op, nonce, self.first.sign)
        self.fetch = lambda scope, nonce: proof.owner(self.owner, scope, nonce, self.second.sign)
        self.args = job.run, job.source
        return proof.reader(*self.keys, self.dispatch, self.fetch)

    def test_reader_at_both_boundaries(self):
        for operation in ("create", "remove"):
            with patch.object(gate, "READ", self.begin(operation)):
                for job in ("release", "writer"):
                    self.assertEqual(gate.preflight(self.fixture.env | dict(GITHUB_JOB=job)),
                                     pins.ISSUER_QUALIFICATION)

    def test_replay_wrong_key_and_untrusted_claims(self):
        read = self.begin("create")
        run, sha = self.args
        stale = self.dispatch("1"*64)
        with self.assertRaises(RuntimeError):
            proof.reader(self.keys[0], self.keys[0], self.dispatch, self.fetch)
        for attempt in (lambda: read(run+1, sha), lambda: read(run, "f"*40),
                        lambda: proof.reader(*self.keys, lambda nonce: stale, self.fetch)(run, sha),
                        lambda: proof.reader(*reversed(self.keys), self.dispatch, self.fetch)(run, sha),
                        lambda: proof.reader(*self.keys, lambda nonce: self.fixture.approval, self.fetch)(run, sha)):
            with self.assertRaisesRegex(RuntimeError, "^Independent writer approval unavailable$"):
                attempt()

    def test_changed_owner_expired_signer_or_missing_intent(self):
        read = self.begin("create")
        with patch.object(self.local, "current_attempt", side_effect=[True, False]), self.assertRaises(RuntimeError):
            read(*self.args)
        self.review = replace(self.review, pull=self.review.pull + 1)
        with self.assertRaises(RuntimeError):
            read(*self.args)
        self.review = self.fixture.approval.review
        with patch.object(self.local, "current_attempt", return_value=False), self.assertRaises(RuntimeError):
            read(*self.args)
        (self.local.journal / "intent-create").unlink()
        with self.assertRaises(RuntimeError):
            read(*self.args)


if __name__ == "__main__":
    unittest.main()
