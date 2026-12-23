"""Offline lost-response test. No bearer or provider access."""
import os
import tempfile
import time
import unittest
from unittest.mock import Mock

import stage_ledger as ledger


class LostReply(unittest.TestCase):
    def test_uncertain_issue_cuts_off_and_stays_held(self):
        now = int(time.time())
        window = ledger.custody.Window("a"*40, "b"*64, os.getuid(), now-1, now+1199)
        owner = ledger.custody.owner
        attempt = owner.Attempt(window.source, window.digest, owner.delivery.HOST,
                                owner.delivery.PREFIX + window.digest + ".json", "d"*64)
        parent, pin = "e"*32, window.check(attempt)
        expiry, observer = Mock(), Mock()
        expiry.arm.return_value = expiry.armed.return_value = expiry.retire.return_value = True
        observer.denied.return_value = True
        with tempfile.TemporaryDirectory() as root:
            directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                service = ledger.Cutoff(directory, window, parent, expiry, observer)
                self.assertTrue(service.arm(attempt, window.end))
                request = ledger.canonical(dict(bucket="arcforge-platform-tfstate-writer-restore",
                    objects=["boot/" + window.digest + ".json"],
                    actions=["GetObject","PutObject","DeleteObject"], parentAccessKeyId=parent,
                    ttlSeconds=1140))
                self.assertTrue(service.begin(pin, parent, request))
                with self.assertRaises(RuntimeError):
                    service.retire(attempt)
                expiry.retire.assert_called_once_with(pin, parent, window.end)
                observer.denied.assert_called_once_with(pin, parent, ())
                self.assertFalse(service.verified(attempt))
                with self.assertRaises(RuntimeError):
                    service.issued(pin, parent, request, "f"*64, now+1141)
                with self.assertRaises(RuntimeError):
                    service.begin(pin, parent, request)
                self.assertEqual(set(os.listdir(directory)), {"intent","armed","begin-0","closing","cutoff"})
            finally:
                os.close(directory)
            directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                with self.assertRaises(RuntimeError):
                    ledger.Cutoff(directory, window, parent, expiry, observer)
            finally:
                os.close(directory)

    def test_cleanup_errors_still_check_denial_and_hold(self):
        # Inject each retirement failure after both receipts. No listener or UID change.
        for fault in ("closing", "expiry", "cutoff", "negative", "observer", "retired", "lost-custody"):
            with self.subTest(fault=fault):
                service = object.__new__(ledger.Cutoff)
                service.lock = ledger.threading.Lock()
                service.window = Mock(end=1234)
                service.attempt = object()
                service.pin, service.parent = "d"*64, "e"*32
                service.active, service.closed, service.certified = fault != "lost-custody", False, False
                service.step = 4
                service.receipts = [("a"*64, 1200), ("b"*64, 1100)]
                calls = []

                def action(name):
                    calls.append(name)
                    if name == fault:
                        raise OSError("lost reply")
                    return not (name == "observer" and fault == "negative")

                service._record = lambda name, **fields: action(name)
                service.expiry, service.observer = Mock(), Mock()
                service.expiry.retire.side_effect = lambda *args: action("expiry")
                service.observer.denied.side_effect = lambda *args: action("observer")
                with self.assertRaises((OSError, RuntimeError)):
                    service.retire(service.attempt)
                with self.assertRaises(RuntimeError):
                    service.retire(service.attempt)
                self.assertFalse(service.verified(service.attempt))
                if fault == "lost-custody":
                    self.assertEqual(calls, ["closing", "expiry", "cutoff", "observer"])
                self.assertLess(calls.index("expiry"), calls.index("observer"))
                service.expiry.retire.assert_called_once_with(service.pin, service.parent, 1234)
                service.observer.denied.assert_called_once_with(
                    service.pin, service.parent, tuple(service.receipts))
