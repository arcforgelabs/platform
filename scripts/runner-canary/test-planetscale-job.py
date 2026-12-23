"""Synthetic issuer, independent signer and local psql boundary. No network."""
import json
from hashlib import sha256
import os
from pathlib import Path
import tempfile
import time
from unittest import TestCase, main
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

import planetscale_job as p
from github_writer_dispatch import ProtectedEnvironment


class Custody(TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(folder)
        self.key = Ed25519PrivateKey.generate()
        self.denied = ""
        self.op = "create"
        self.run = 45
        self.start = int(time.time())
        self.acquire = Mock(side_effect=self.bundle)
        self.cfg = p.Installation(self.root, "example.psdb.cloud", "branch123456", "pscale_api_a",
                                  "pscale_api_b", "pscale_api_writer", "pscale_api_admit",
                                  self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw),
                                  self.load, Mock(), self.acquire, self.observe)
        self.enterContext(patch.object(p, "INSTALLATION", self.cfg))
        self.enterContext(patch.object(p, "proposal_for", return_value={}))
        self.enterContext(patch.object(p, "verify_window"))
        self.psql = self.enterContext(patch.object(p.subprocess, "run", side_effect=self.probe))
        if os.getuid() == 0:
            # In root CI, mock only the private directory account check.
            self.enterContext(patch.object(p, "_config", return_value=self.cfg))

    def load(self):
        terms = p.WriterInputs(p.PILOT, "e"*64, self.op, "github")
        job = p.Dispatch(self.run, "a"*40, terms, ProtectedEnvironment(2, "test"))
        window = dict(start=self.start, end=self.start+300)
        receipt = dict(run=str(self.run), operation=self.op, source=job.source, window=window,
                       approval=p.digest([{}, window, {}]), **window)
        return job, {}, receipt, "b"*64

    def bundle(self, run):
        def login(role):
            return dict(host=self.cfg.host, user=role+"."+self.cfg.branch, password="test-only-"+role+run)
        writer = login(self.cfg.writer)
        if self.op == "create":
            return dict(runner_db=login(self.cfg.runner_a), writer_db=writer)
        return dict(database=writer)

    def observe(self, phase, run, nonce):
        order = json.loads((self.root / ("planet-run-" + run)).read_bytes())
        bundle = self.bundle(run) if phase == "finite-fresh-credentials" else None
        msg = p.canonical(dict(phase=phase, order=p.digest(order), nonce=nonce, bundle=p.digest(bundle)))
        return self.key.sign(p._DOMAIN + (b"wrong" if phase == self.denied else msg))

    def probe(self, argv, *, env, **kwargs):
        self.assertEqual(argv[:2], ["/usr/bin/psql", "-XAtw"])
        self.assertEqual(env["PGGSSENCMODE"], "disable")
        self.assertIn("default_transaction_read_only=on", env["PGOPTIONS"])
        service = Path(env["PGSERVICEFILE"]).read_text()
        self.assertIn("sslmode=verify-full", service)
        self.assertIn("sslrootcert=/etc/ssl/certs/ca-certificates.crt", service)
        self.assertNotIn("test-only-", str((argv, env)))
        user = service.split("user=")[1].split(".")[0]
        self.assertIn("runner_canary.reserve_removal(uuid,uuid,text)", argv[-1])
        self.assertIn("runner_canary_owner", argv[-1])
        body = Path(__file__).with_name("removal.sql").read_bytes().split(b"$$")[1]
        self.assertIn(sha256(body).hexdigest(), argv[-1])
        self.assertNotIn("FROM runner_canary.", argv[-1])
        return Mock(stdout=f"{user}|{user}|runner_canary|on|t\n".encode())

    def retire(self):
        with patch.object(p.time, "time", return_value=self.start+310):
            return p.retirement(str(self.run))

    def test_separate_jobs_and_prior_retirement(self):
        first = p.issue()
        self.op, self.run = "remove", 46
        with self.assertRaises(RuntimeError):
            p.issue()
        self.op, self.run = "create", 45
        self.retire()
        self.op, self.run = "remove", 46
        last = p.issue()
        self.assertEqual(last["database"]["user"], first["writer_db"]["user"])
        self.assertNotEqual(last["database"]["password"], first["writer_db"]["password"])
        self.assertEqual(self.psql.call_count, 3)
        for file in self.root.iterdir():
            self.assertNotIn(b"test-only-", file.read_bytes())

    def test_no_cleanup_no_acquisition(self):
        self.denied = "admitted-cleanup-armed"
        with self.assertRaises(RuntimeError):
            p.issue()
        self.acquire.assert_not_called()

    def test_lost_issuance_never_retry(self):
        self.acquire.side_effect = OSError("test-only-sensitive")
        for _ in range(2):
            with self.assertRaises(RuntimeError) as caught:
                p.issue()
            self.assertIsNone(caught.exception.__context__)
        self.acquire.assert_called_once()
        with self.assertRaises(RuntimeError):
            self.retire()
        self.assertTrue((self.root / "planet-retired-45").exists())
        self.assertFalse((self.root / "planet-retired-create").exists())

    def test_unproven_retirement(self):
        p.issue()
        self.denied = "all-logins-denied-no-sessions"
        with self.assertRaises(RuntimeError):
            self.retire()
        self.assertFalse((self.root / "planet-retired-45").exists())

    def test_wrong_role_or_branch_stops_before_login(self):
        for user in ("pscale_api_b.branch123456", "pscale_api_a.branch123457"):
            with self.assertRaises(RuntimeError):
                p._probe(dict(host=self.cfg.host, user=user), self.cfg.runner_a,
                         self.cfg.branch, self.cfg.host, p._CLAIM)
        self.psql.assert_not_called()

    def test_database_scope_denied(self):
        self.psql.side_effect = None
        self.psql.return_value.stdout = b"pscale_api_a|pscale_api_a|runner_canary|on|f\n"
        with self.assertRaises(RuntimeError):
            p.issue()
        self.assertFalse((self.root / "planet-issued-45").exists())

    def test_substituted_credential_refused_before_login(self):
        self.acquire.side_effect = lambda run: self.bundle("777")
        with self.assertRaises(RuntimeError):
            p.issue()
        self.psql.assert_not_called()


if __name__ == "__main__":
    main()
