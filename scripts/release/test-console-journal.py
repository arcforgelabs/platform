"""Exercise the real dispatch database, Console policy and signed retirement together."""
from dataclasses import replace
from pathlib import Path
import hashlib
import runpy
import sqlite3
import sys
import tempfile
import time
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "runner-canary")]
import console_journal as journal
import dispatch_fence as fence

fixture = runpy.run_path(str(HERE / "test-console-route.py"))
route = fixture["r"]


class Delivery(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.key = Ed25519PrivateKey.generate()
        self.args = (Path(root.name), "a"*64, "b"*64,
                     self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))
        fence.provision(*self.args, targets=(route.TARGET,))
        self.auth = fence.Authority(*self.args)
        journal.install(self.auth)
        sample = fixture["ConsoleTests"]()
        sample.setUp()
        self.engine = sample.engine
        self.reserve(sample.order)

    def delivery(self, run=101, job=201, challenge="d"*64):
        expires = int(time.time()) + 55
        proof = dict(scope_sha256=self.order.scope, workflow_sha="e"*40, run_id=str(run),
                     challenge_sha256=challenge, expires_at=str(expires))
        return journal.Delivery(run, job, proof["workflow_sha"], challenge, expires,
                                hashlib.sha256(journal.encoded(proof)).hexdigest())

    def reserve(self, candidate):
        lease = self.enterContext(self.auth.exclusive(self.args[2], journal.reservation(candidate),
                                                      target=route.TARGET))
        self.order = replace(candidate, generation=lease.generation, pause_id=lease.pause_id)
        self.attempt = lease.attempt
        self.key_id = route.attempt(self.order)
        self.grant = journal.Admission(self.order.scope, self.attempt.identity, self.order.state,
                                       "5"*64, int(time.time()), self.attempt.deadline, self.delivery())
        self.engine.independent_readback.return_value = replace(self.engine.independent_readback.return_value,
                                                               key=self.key_id)
        self.reopen(lease)

    def reopen(self, lease=None):
        self.auth = fence.Authority(*self.args)
        self.store = journal.Journal(self.auth, self.attempt, lambda *_: self.grant, self.sign, lease=lease)
        self.engine.journal = self.store
        self.engine.consume_and_start.side_effect = self.store.consume_and_start

    def sign(self, challenge):
        raw = fence.canonical(dict(challenge, cumulative=True, complete=True, signed_out=True,
                                   credentials_retired=True, executor_stopped=True, pending=[], uncertain=[]))
        return raw, self.key.sign(b"writer-2059/fence-release\0" + raw)

    def test_closed_lease_cannot_start_or_be_reconstructed(self):
        route.prepare(self.engine, self.order)
        def close_during_verification(*_):
            self.store.lease.open = False
            return self.grant
        self.store.verify_start = close_during_verification
        with self.assertRaisesRegex(ValueError, "journal refused"):
            route.apply(self.engine, self.order)
        self.reopen()
        with self.assertRaisesRegex(ValueError, "journal refused"):
            route.apply(self.engine, self.order)
        self.engine.apply_saved.assert_not_called()
        self.assertFalse(self.store.started(self.key_id))

    def test_restart_after_start_and_missing_exit(self):
        route.prepare(self.engine, self.order)
        self.assertTrue(self.store.consume_and_start(self.order, self.key_id))
        self.reopen()
        with self.assertRaisesRegex(route.Refused, "already consumed"):
            route.apply(self.engine, self.order)
        self.engine.apply_saved.assert_not_called()
        self.engine.proof_verified.return_value = False
        self.assertEqual("held", route.reconcile(self.engine, self.order))
        with self.assertRaisesRegex(sqlite3.IntegrityError, "observation required"):
            self.auth.release(self.attempt, "7"*64, self.sign)
        with self.assertRaises(RuntimeError):
            with self.auth.exclusive(self.args[2], "3"*64, target=route.TARGET):
                self.fail("second Console reservation")
        self.engine.proof_verified.return_value = True
        self.assertEqual("verified", route.reconcile(self.engine, self.order))
        self.engine.apply_saved.assert_not_called()
        with self.auth.transaction() as (db, _):
            self.assertEqual(db.execute("SELECT outcome FROM console_reads ORDER BY rowid").fetchall(),
                             [("held",), ("verified",)])
            self.assertIsNotNone(db.execute("SELECT verified FROM console_orders").fetchone()[0])

    def test_fresh_exact_permit_and_unique_order(self):
        route.prepare(self.engine, self.order)
        grant = self.grant
        for change in (dict(scope="4"*64), dict(state="4"*64), dict(fence="4"*64), dict(expires=grant.issued)):
            self.grant = replace(grant, **change)
            with self.assertRaisesRegex(ValueError, "journal refused"):
                route.apply(self.engine, self.order)
        self.engine.apply_saved.assert_not_called()
        self.grant = grant
        self.assertEqual("verified", route.apply(self.engine, self.order))
        self.engine.apply_saved.assert_called_once()
        original = self.order
        for changes in (dict(plan="9"*64, run=43), dict(plan="9"*64, deploy="next"), dict(run=43, deploy="next")):
            self.reserve(replace(original, **changes))
            self.assertFalse(self.store.prepare_once(self.order))
            self.auth.release(self.attempt, "8"*64, self.sign)

    def test_job_proof_must_match_this_order_before_start(self):
        route.prepare(self.engine, self.order)
        grant = self.grant
        for change in (dict(run=True), dict(job=0), dict(run=102), dict(workflow_sha="9"*40),
                       dict(challenge="1"*64), dict(expires=0), dict(digest="0"*64)):
            self.grant = replace(grant, delivery=replace(grant.delivery, **change))
            with self.assertRaisesRegex(ValueError, "journal refused"):
                self.store.consume_and_start(self.order, self.key_id)
        self.grant = replace(grant, delivery=self.delivery(run=self.order.run))
        with self.assertRaisesRegex(ValueError, "journal refused"):
            self.store.consume_and_start(self.order, self.key_id)
        self.assertFalse(self.store.started(self.key_id))

    def test_signed_failure_only_allows_a_fresh_linked_repair(self):
        route.prepare(self.engine, self.order)
        self.engine.apply_saved.return_value = 1
        original = self.order
        probe = self.engine.independent_readback.return_value
        failed = replace(probe, state_after=original.state, artifacts=original.prior,
                         version=original.baseline_version, traffic={original.baseline_version: 100})
        self.engine.independent_readback.return_value = failed
        self.assertEqual("held", route.apply(self.engine, original))
        with self.assertRaisesRegex(route.Refused, "unverified failure"):
            route.handoff_failure(self.engine, original)
        self.engine.independent_readback.return_value = replace(
            failed, evidence=dict(failed.evidence, failure="6"*64))
        self.reopen()
        self.engine.verify_completion.side_effect = lambda _, state: state == "verified"
        with self.assertRaisesRegex(route.Refused, "unconfirmed failure"):
            route.handoff_failure(self.engine, original)
        self.engine.verify_completion.side_effect = lambda _, state: state == "reconciled"
        self.assertEqual("repair-required", route.handoff_failure(self.engine, original))
        self.engine.verify_completion.side_effect = None
        self.engine.apply_saved.assert_called_once()
        with self.auth.transaction() as (db, _):
            self.assertEqual(db.execute("SELECT verified, length(failed) FROM console_orders").fetchone(),
                             (None, 64))
        with self.assertRaisesRegex(sqlite3.IntegrityError, "repair pending"):
            with self.auth.exclusive(self.args[1]):
                self.fail("restore bypassed repair")
        fresh = replace(original, deploy="repair", run=77, confirmation="7"*64, plan="8"*64,
                        desired=replace(original.desired, source="9"*40), recovery_of=original.scope)
        for change in (dict(recovery_of=None), dict(recovery_of="3"*64), dict(desired=original.desired),
                       dict(state="e"*64), dict(baseline_version=probe.version)):
            self.reserve(replace(fresh, **change))
            with self.assertRaisesRegex(ValueError, "journal refused"):
                self.store.prepare_once(self.order)
            self.auth.release(self.attempt, "8"*64, self.sign)
        self.reserve(fresh)
        self.assertTrue(self.store.prepare_once(self.order))
        self.grant = replace(self.grant, delivery=self.delivery(102, 202, "c"*64))
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.consume_and_start(self.order, self.key_id)
        self.assertFalse(self.store.started(self.key_id))
        # A fresh Staff receipt and digest cannot reuse any job, run or challenge.
        for run, job, challenge in ((101, 202, "c"*64), (102, 201, "c"*64), (102, 202, "d"*64)):
            self.grant = replace(self.grant, receipt="f"*64, delivery=self.delivery(run, job, challenge))
            with self.assertRaises(sqlite3.IntegrityError):
                self.store.consume_and_start(self.order, self.key_id)
            self.assertFalse(self.store.started(self.key_id))
        self.grant = replace(self.grant, delivery=self.delivery(102, 202, "c"*64))
        self.assertTrue(self.store.consume_and_start(self.order, self.key_id))

    def test_failure_signature_cannot_override_a_later_hold(self):
        route.prepare(self.engine, self.order)
        self.assertTrue(self.store.consume_and_start(self.order, self.key_id))
        self.store.observe(self.key_id, "held", "0"*64)
        probe = self.engine.independent_readback.return_value
        self.engine.independent_readback.return_value = replace(
            probe, artifacts=self.order.prior, evidence=dict(probe.evidence, failure="6"*64))
        def race(challenge):
            self.store.observe(self.key_id, "held", "9"*64)
            return self.sign(challenge)
        self.store.auditor = race
        with self.assertRaisesRegex(sqlite3.IntegrityError, "observation required"):
            route.handoff_failure(self.engine, self.order)
        self.reopen()
        self.assertTrue(self.store.started(self.key_id))
        self.engine.apply_saved.assert_not_called()

    def test_later_hold_blocks_in_flight_release(self):
        route.prepare(self.engine, self.order)
        def race(challenge):
            self.store.observe(self.key_id, "held", "9"*64)
            return self.sign(challenge)
        self.store.auditor = race
        with self.assertRaisesRegex(sqlite3.IntegrityError, "observation required"):
            route.apply(self.engine, self.order)
        self.reopen()
        self.assertTrue(self.store.started(self.key_id))
        self.assertFalse(self.store.record_exit(self.key_id, "applied"))


if __name__ == "__main__":
    unittest.main()
