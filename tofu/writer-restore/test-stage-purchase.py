"""Offline only. Same encrypted synthetic FD through approval, second review and claim."""
from importlib import import_module
import json
import os
import runpy
import time
import unittest
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.exceptions import InvalidSignature
import stage_link as link
from stage_link import native, owner

base = import_module("test-stage-link")


class Purchase(unittest.TestCase):
    def setUp(self):
        key = Ed25519PrivateKey.generate()
        from stage_execute import Executor
        self.pricing, self.approval = Mock(), Mock()
        self.executor = object.__new__(Executor)
        self.executor.prepare_once = native.Reader.prepare
        self.executor.execute_once = Mock()
        def synthetic(pin, message, signature):
            self.assertEqual(pin, link.purchase_key.KEY)
            key.public_key().verify(signature, message)
            return True
        self.enterContext(patch.object(link.purchase_key, "verify", side_effect=synthetic))
        self.policy = link.Spend("c"*64, link.purchase_key.KEY,
                                 self.pricing, self.approval, self.executor)
        self.enterContext(patch.object(link, "SPEND", self.policy))
        base.Tests.setUp(self)
        self.a = self.j.attempt
        self.j.reader_end = int(time.time()) + 950
        owner.AUTHORITY.window.end = int(time.time()) + 1160
        owner.AUTHORITY.limit = time.monotonic() + 1160
        owner.AUTHORITY.boot_verified.return_value = True
        self.custody.post_verified.return_value = True
        self.quote = dict(account=self.policy.account, currency="USD", hourly=1, monthly_cap=600,
                          one_time=0, hourly_tax=0, monthly_tax=0, one_time_tax=0,
                          valid_until=int(time.time())+360)
        self.pricing.quote.return_value = self.quote
        self.approval.sign_exact.side_effect = key.sign
        self.fixture = runpy.run_path(str(self.verifier.with_name("test-stage-plan.py")))["Plan"]()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.fixture.doc["variables"]["boot_ticket"]["value"] = self.ticket
        self.operations = []
        self.during_review = lambda: None

        def check(reader):
            self.assertIs(reader.owner.current(reader.source, reader.bundle, reader.binding, reader.plan), True)

        def run(reader, args, *, plan=False, show=False):
            self.operations.append(args[0])
            check(reader)
            if plan:
                self.identity = os.fstat(reader.fd)
                self.bound_fd = reader.fd
                os.write(reader.fd, self.blob)
            if show:
                if self.operations.count("show") == 2:
                    self.during_review()
                return native.canonical(self.fixture.doc)

        def once(fd, receipt, proof, end):
            message, signature = proof
            key.public_key().verify(signature, message)
            approval = native.digest(message + signature)
            self.assertEqual(json.loads(message)["deadline"], end)
            self.assertEqual(json.loads(message)["quote_usd_micros"], self.quote)
            self.assertEqual(self.operations, ["init", "plan", "show", "show"])
            self.assertEqual(fd, self.bound_fd)
            self.assertTrue(os.path.samestat(self.identity, os.fstat(fd)))
            self.assertEqual(native.sealed(fd), self.blob)
            self.assertEqual(receipt, self.custody.present.call_args.args[0])
            self.assertEqual(json.loads((self.root/"spend-claimed").read_bytes())["approval"], approval)
            self.custody.empty.return_value = False
            return True

        self.executor.execute_once.side_effect = once
        self.enterContext(patch.object(native, "profile", return_value={}))
        self.enterContext(patch.multiple(native.Reader, check=check, _run=run))
        self.enterContext(patch.object(native.subprocess, "run", side_effect=AssertionError))
        self.j.qualified(self.a.nonce, self.etag)

    def test_final_verification_exhausts_budget(self):
        verify = link.purchase_key.verify
        calls = []
        def slow(*args):
            calls.append(1)
            result = verify(*args)
            if len(calls) == 3:
                self.j.reader_end = int(time.time()) + 900
            return result
        with patch.object(link.purchase_key, "verify", side_effect=slow):
            with self.assertRaises(RuntimeError):
                self.j.consume(self.ticket)
        self.assertEqual(len(calls), 3)
        self.executor.execute_once.assert_not_called()

    def test_exact(self):
        self.assertIs(self.j.consume(self.ticket), True)
        try:
            current = os.fstat(self.bound_fd)
        except OSError:
            pass
        else:
            self.assertFalse(os.path.samestat(current, self.identity))
        self.assertEqual(self.pricing.quote.call_count, 3)
        self.assertEqual(self.executor.execute_once.call_count, 1)
        self.assertTrue(owner.PURCHASE <= self.j.records.keys())
        with self.assertRaises(RuntimeError):
            self.j.consume(self.ticket)
        self.executor.execute_once.assert_called_once()

    def test_wrong_signature(self):
        self.approval.sign_exact.side_effect = lambda message: bytes(64)
        with self.assertRaises(InvalidSignature):
            self.j.consume(self.ticket)
        self.executor.execute_once.assert_not_called()

    def test_legacy_disabled(self):
        legacy = Mock(return_value=True)
        with patch.multiple(owner, PLAN_LINK=None, PRIVATE_PLAN=legacy):
            with self.assertRaises(RuntimeError):
                owner.route()
            self.denied()
            with self.assertRaises(RuntimeError):
                owner.deliver()
            owner.AUTHORITY.credentials.assert_not_called()
        legacy.assert_not_called()

    def test_service_aliases(self):
        from dataclasses import replace
        for alias in (owner.AUTHORITY.issuer, owner.AUTHORITY.fence, self.j, self.bridge):
            with patch.object(self.bridge, "policy", replace(self.policy, executor=alias)):
                with self.assertRaises(RuntimeError):
                    self.bridge.separate(owner.AUTHORITY, owner.RETIREMENT, self.j)

    def test_replace_price_and_quote(self):
        def replace():
            self.quote["monthly_cap"] += 1
            self.bridge.quote = dict(self.quote)
        self.during_review = replace
        self.denied()

    def test_replace_signature_and_digest(self):
        def replace():
            message, _ = self.bridge.proof
            self.bridge.proof = (message, bytes(64))
            self.bridge.approved = native.digest(message + bytes(64))
        self.during_review = replace
        self.denied()

    def test_drift(self):
        self.pricing.quote.side_effect = [self.quote, dict(self.quote, monthly_tax=1)]
        self.denied()

    def test_changed_after_claim(self):
        self.pricing.quote.side_effect = [self.quote, self.quote, dict(self.quote, monthly_tax=1)]
        with self.assertRaises(RuntimeError):
            self.j.consume(self.ticket)
        self.assertTrue((self.root/"spend-claimed").exists())
        self.executor.execute_once.assert_not_called()

    def test_expired(self):
        self.quote["valid_until"] = int(time.time())-1
        self.denied()

    def test_budget(self):
        self.j.reader_end = int(time.time())+910
        self.denied()

    def test_descriptor_substitution(self):
        import fcntl
        fcntl.fcntl(self.fd, fcntl.F_ADD_SEALS, native.SEALS)
        sign = self.approval.sign_exact.side_effect

        def replace(message):
            os.dup2(self.fd, self.bound_fd, inheritable=False)
            return sign(message)
        self.approval.sign_exact.side_effect = replace
        self.denied()

    def test_lock_loss(self):
        def lose(message):
            native.locked.side_effect = RuntimeError
            return sign(message)
        sign = self.approval.sign_exact.side_effect
        self.approval.sign_exact.side_effect = lose
        self.denied()

    def denied(self):
        with self.assertRaises(RuntimeError):
            self.j.consume(self.ticket)
        self.executor.execute_once.assert_not_called()
        self.assertFalse((self.root/"spend-claimed").exists())

    def test_ambiguous(self):
        self.executor.execute_once.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.j.consume(self.ticket)
        self.held()

    def test_unverified_state(self):
        self.custody.post_verified.return_value = False
        with self.assertRaises(RuntimeError):
            self.j.consume(self.ticket)
        self.held()

    def held(self):
        self.assertTrue((self.root/"spend-claimed").exists())
        self.assertFalse((self.root/"boot-verified").exists())
        with self.assertRaises(RuntimeError):
            self.j.consume(self.ticket)
        self.executor.execute_once.assert_called_once()


if __name__ == "__main__":
    unittest.main()
