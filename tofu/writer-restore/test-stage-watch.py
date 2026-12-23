"""Isolated synthetic watcher tests. No real credentials or provider calls."""
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock

import stage_watch as watch

fixture = import_module("test-stage-provider").Provider


class Death(unittest.TestCase):
    request = fixture.request
    observe = fixture.observe
    serve = fixture.serve

    def setUp(self):
        fixture.setUp(self)
        directory = os.open(self.enterContext(tempfile.TemporaryDirectory()), os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, directory)
        object.__setattr__(self.local.window, "uid", os.getuid())
        pool = self.enterContext(ThreadPoolExecutor(1))
        child = subprocess.Popen([sys.executable, "-I", "-B", "-c", "import sys; sys.stdin.read()"],
                                 stdin=subprocess.PIPE)
        self.addCleanup(child.wait)
        self.addCleanup(child.stdin.close)
        self.owner = child
        self.broker = Mock()
        self.broker.created.return_value = self.parent
        for name in ("arm","current","drain"):
            getattr(self.broker, name).return_value = True
        def revoke(binding, parent):
            self.request(None, "DELETE", watch.provider.BASE + "/" + parent)
            return True
        self.broker.revoke.side_effect = revoke
        inventory = Mock()
        inventory.request.side_effect = lambda *args: self.request(None, *args)
        self.evidence = Mock()
        self.evidence.read.side_effect = self.report
        self.trusted = self.denial = True
        self.monitor = watch.Watch(directory, self.local.window, self.local.attempt, child.pid,
                                   inventory, self.evidence, self.broker)
        self.local.ledger = self.monitor.ledger
        self.local.observer = self.monitor
        self.result = pool.submit(self.monitor.supervise)
        self.assertTrue(self.monitor.ready.wait(2))

    def report(self, binding, phase, nonce):
        result = dict(binding=binding, phase=phase, nonce=nonce, principal=self.principal,
                      end=self.local.window.end)
        if phase == "armed":
            self.assertIn("watch-intent", self.local.ledger.records)
            self.assertEqual(self.posts, [])
            return dict(result, exclusive=True, external_cutoff=True, no_reissue=True)
        if phase == "created":
            return dict(result, parent=self.parent, request_verified=self.trusted, exclusive=True)
        if phase == "drained":
            return dict(result, drained=True, no_reissue=True)
        self.assertEqual(phase, "denied")
        return dict(result, parent=self.parent, drained=True, explicitly_denied=self.denial,
                    control_succeeded=True, no_reissue=True)

    def lost(self):
        self.owner.stdin.close()
        self.owner.wait(timeout=2)
        return self.result.result(timeout=3)

    def test_normal(self):
        self.assertTrue(watch.provider.provision())
        self.assertTrue(self.result.result(timeout=2))
        self.assertEqual(len(self.deletes), 1)
        self.broker.revoke.assert_not_called()

    def test_death(self):
        watch.provider._Expiry(self.local).issue()
        self.assertFalse(self.lost())
        self.assertIn("closed", self.local.ledger.records)
        self.assertEqual(len(self.deletes), 1)

    def test_lost_response_untrusted_name(self):
        self.fault, self.trusted = "lost", False
        with self.assertRaises(TimeoutError):
            watch.provider._Expiry(self.local).issue()
        with self.assertRaises(RuntimeError):
            self.lost()
        self.assertEqual(self.deletes, [])

    def test_uncertain_delete_never_replayed(self):
        self.fault = "uncertain"
        with self.assertRaises(RuntimeError):
            watch.provider.provision()
        with self.assertRaises(RuntimeError):
            self.lost()
        self.assertNotIn("closed", self.local.ledger.records)
        self.assertEqual(len(self.deletes), 1)
        self.broker.revoke.assert_not_called()

    def test_scope_drift(self):
        self.fault = "scope"
        with self.assertRaises(ValueError):
            watch.provider._Expiry(self.local).issue()
        with self.assertRaises(ValueError):
            self.lost()
        self.assertEqual(self.deletes, [])
        self.assertNotIn("watch-active", self.local.ledger.records)

    def test_lost_post_with_independent_receipt(self):
        self.fault = "lost"
        with self.assertRaises(TimeoutError):
            watch.provider._Expiry(self.local).issue()
        self.assertFalse(self.lost())
        self.assertEqual(len(self.posts), 1)
        self.assertEqual(len(self.deletes), 1)

    def test_absence_is_not_denial(self):
        watch.provider._Expiry(self.local).issue()
        self.denial = False
        with self.assertRaises(RuntimeError):
            self.lost()
        self.assertNotIn("closed", self.local.ledger.records)
