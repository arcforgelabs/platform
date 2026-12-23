"""Synthetic issuer and real session adapter. No network."""
from dataclasses import replace
from importlib import import_module
from unittest.mock import Mock, patch
import unittest

from stage_ledger import IssuerPort
from stage_vault import OwnerPort


class PrivateIssuer(unittest.TestCase):
    def setUp(self):
        self.parent_probe = self.enterContext(patch("stage_vault.ParentProbe")).return_value
        self.parent_probe.before.return_value = self.parent_probe.denied.return_value = True
        import_module("test-stage-sessions").Sessions.setUp(self)
        self.control = Mock()
        self.control.current.return_value = self.control.claim_seal.return_value = True
        self.binding, self.parent = "d"*64, self.issuer.parent_id
        self.window = replace(self.issuer.window, end=self.issuer.window.end - 1)
        self.pin = self.window.check(self.attempt)
        self.vault = OwnerPort(self.window, self.attempt, self.control)
        self.ledger.begin.return_value = True
        self.issuer.window = self.window
        self.issuer.ledger = IssuerPort(self.ledger, self.vault)

    def seal(self):
        self.assertTrue(self.vault.seal_once(self.binding, self.pin, self.parent, self.window.end, "t"*40))

    def test_refused_before_never_releases(self):
        self.parent_probe.before.return_value = False
        with self.assertRaises(RuntimeError):
            self.seal()
        self.assertIsNone(self.vault._vault._value)
        with self.assertRaises(RuntimeError):
            self.vault.denied(self.pin, self.parent, "e"*64)
        self.parent_probe.denied.assert_not_called()

    def test_single_parent_challenge(self):
        self.seal()
        self.assertTrue(self.vault.drain(self.binding))
        self.assertTrue(self.vault.denied(self.pin, self.parent, "e"*64))
        with self.assertRaises(RuntimeError):
            self.vault.denied(self.pin, self.parent, "f"*64)
        self.parent_probe.before.assert_called_once_with()
        self.parent_probe.denied.assert_called_once_with()

    def test_both_requests_then_drain(self):
        self.seal()
        with self.issuer.credentials(self.attempt):
            self.assertTrue(self.vault.current(self.binding))
            self.assertEqual(self.conn.request.call_count, 2)
            self.assertIsNone(self.vault._vault._value)
        self.assertTrue(self.vault.drain(self.binding))
        with self.assertRaises(RuntimeError):
            self.seal()

    def test_owner_lost(self):
        self.control.claim_seal.return_value = False
        with self.assertRaises(RuntimeError):
            self.seal()
        self.control.claim_seal.return_value = True
        with self.assertRaises(RuntimeError):
            self.seal()
        self.assertTrue(self.vault.drain(self.binding))

    def test_cutoff_during_post(self):
        self.seal()
        self.conn.request.side_effect = lambda *args: self.assertFalse(self.vault.drain(self.binding))
        with self.assertRaises(RuntimeError), self.issuer.credentials(self.attempt):
            self.fail("issued after drain")
        self.assertEqual(self.conn.request.call_count, 1)
        self.assertTrue(self.vault.drain(self.binding))

    def test_lost_initial_reply(self):
        self.assertTrue(self.vault.drain(self.binding))
        with self.assertRaises(RuntimeError):
            self.seal()
        self.control.claim_seal.assert_not_called()

    def test_wrong_body(self):
        self.seal()
        with self.assertRaises(RuntimeError), self.vault.open_once(self.pin, self.parent, b"{}"):
            self.fail("unexpected body")
        self.assertIsNone(self.vault._vault._value)


if __name__ == "__main__":
    unittest.main()
