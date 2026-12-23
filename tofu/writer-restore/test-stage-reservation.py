"""Use the actual owner protocol with a private disposable reservation."""
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import Mock

import stage_reservation as reservation

fixture = runpy.run_path(str(Path(__file__).with_name("test-stage-provider.py")))["Provider"]


class Protocol(unittest.TestCase):
    def setUp(self):
        fixture.setUp(self)
        self.temp = self.enterContext(tempfile.TemporaryDirectory())
        self.directory = os.open(self.temp, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.directory)
        self.watch = Mock()
        for method in ("reserve", "current", "owned_and_drained", "denied"):
            getattr(self.watch, method).return_value = True
        uid = os.getuid()
        object.__setattr__(self.local.window, "uid", uid)
        self.local.ledger = self.make()
        fixture.connect(self)
        self.watch.reserve.side_effect = lambda b,r: (self.watch.reserve.return_value is True
                                                       and self.local.broker.arm(b, r))
        def observe(binding, phase, nonce):
            if phase == "reserved":
                self.local.ledger._record("watch-reserved", b"fixture")
            if phase == "active":
                self.local.ledger._record("watch-active", b"fixture")
            return self.observe(binding, phase, nonce)
        self.local.observer.read.side_effect = observe

    request = fixture.request
    serve = fixture.serve
    observe = fixture.observe

    def make(self):
        return reservation.Reservation(self.directory, self.local.window, self.local.attempt, self.watch)

    def test_one_only(self):
        fixture.test_owner_limited_to_one_window(self)
        self.assertEqual(set(os.listdir(self.temp)), {"request","watch-reserved","post-submit","received","watch-active","stop",
                                                     "revoke","delete-submit","deleted","closed"})
        with self.assertRaises(RuntimeError):
            self.make()
        ledger = self.local.ledger
        with self.assertRaises(RuntimeError):
            ledger.revoke_once(ledger.binding, self.parent)

    def test_lost_reply_reconciles_only_with_independent_ownership(self):
        self.fault = "lost"
        self.watch.owned_and_drained.return_value = False
        with self.assertRaises(RuntimeError):
            reservation.provider.provision()
        self.assertEqual(self.deletes, [])
        ledger = self.local.ledger
        self.watch.owned_and_drained.return_value = True
        with self.assertRaises(RuntimeError):
            ledger.revoke_once(ledger.binding, self.principal)
        self.assertTrue(ledger.revoke_once(ledger.binding, self.parent))
        self.assertNotIn("closed", os.listdir(self.temp))

    def check_refusal(self):
        ledger = self.local.ledger
        with self.assertRaises(RuntimeError):
            reservation.provider.provision()
        self.assertEqual(self.posts, [])
        self.watch.current.return_value = True
        self.watch.reserve.return_value = True
        with self.assertRaises(RuntimeError):
            ledger.current(ledger.binding)
        with self.assertRaises(RuntimeError):
            ledger.received(ledger.binding, self.parent)
        self.assertTrue(ledger.stop(ledger.binding))

    def test_unconfirmed_reservation(self):
        self.watch.reserve.return_value = False
        self.check_refusal()

    def test_initial_liveness_loss(self):
        self.watch.current.return_value = False
        self.check_refusal()

    def test_stop_during_disk_drift(self):
        provider = reservation.provider
        expiry = provider._Expiry(self.local)
        expiry.issue()
        ledger = self.local.ledger
        bad = Path(self.temp, "unexpected")
        bad.touch()
        with self.assertRaises(RuntimeError):
            ledger.stop(ledger.binding)
        bad.unlink()
        with self.assertRaises(RuntimeError):
            ledger.current(ledger.binding)
        expiry.close()
        self.assertEqual(len(self.deletes), 1)

    def test_hold_on_loss(self):
        self.watch.current.side_effect = [True, False, True]
        with self.assertRaises(RuntimeError):
            reservation.provider.provision()
        self.assertEqual(self.posts, [])
        with self.assertRaises(RuntimeError):
            self.local.ledger.current(self.local.ledger.binding)


if __name__ == "__main__":
    unittest.main()
