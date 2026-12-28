"""Exercise the real dispatch database, Console policy and signed retirement together."""
from dataclasses import replace
from pathlib import Path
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

    def reserve(self, candidate):
        lease = self.enterContext(self.auth.exclusive(self.args[2], journal.reservation(candidate),
                                                      target=route.TARGET))
        self.order = replace(candidate, generation=lease.generation, pause_id=lease.pause_id)
        self.attempt = lease.attempt
        self.key_id = route.attempt(self.order)
        self.grant = journal.Admission(self.order.scope, self.attempt.identity, self.order.state,
                                       "5"*64, int(time.time()), self.attempt.deadline)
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
