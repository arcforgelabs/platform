"""Offline dispatch integration with real wallet transactions and synthetic receipts."""
import unittest
from unittest.mock import Mock

import test_prepaid_wallet as fixture
from openai_provisioning import Held
from prepaid_wallet import Insufficient, Wallet
from router_dispatch import Dispatch


class Boundary(unittest.TestCase):
    def setUp(self):
        self.a = fixture.Admission("test_exhaustion")
        self.addCleanup(self.a.doCleanups)
        self.a.setUp()
        self.edge = Mock()
        self.d = Dispatch(self.a.w, self.edge)
        self.args = self.a.job, 1, self.a.quote()
        self.usage = fixture.router.sign(self.a.f.event(self.a.job))
        self.receipt = dict(reservationId="hold1", requestId="request1", evidence="nocharge")
        self.proof = dict(usage=self.usage, cost=self.a.cost)

    def test_denied_never_calls_edge(self):
        self.a.g["remaining"] = 0
        self.assertRaises(Insufficient, self.d.reserve, *self.args)
        self.assertRaises(Held, self.d.send, *self.args)
        self.edge.send_once.assert_not_called()

    def test_funding_change_after_reserve_blocks_send(self):
        self.d.reserve(*self.args)
        for row, key, value in ((self.a.b.payment, "refunded", True),
                                (self.a.b.payment, "disputed", True),
                                (self.a.g, "eligible", False),
                                (self.a.g, "remaining", 0),
                                (self.a.g, "customer", "different")):
            with self.subTest(key=key):
                original = row[key]
                row[key] = value
                self.assertRaises(Held, self.d.send, *self.args)
                row[key] = original
        self.a.r.active_version.return_value = False
        self.assertRaises(Held, self.d.send, *self.args)
        self.edge.send_once.assert_not_called()
        self.assertTrue(self.d.cancel(*self.args))

    def test_exact_hold_uses_shorter_current_expiry(self):
        self.d.reserve(*self.args)
        self.a.r.now_ms.return_value = fixture.AT + 10
        self.a.g["expires"] = fixture.AT + 20
        self.edge.send_once.return_value = self.proof
        self.assertEqual(self.d.send(*self.args), "settled")
        self.assertEqual(self.edge.send_once.call_args.args[0]["expires"], fixture.AT + 20)

    def test_claim_cannot_cross_reporting_day(self):
        end = fixture.AT * 2
        self.a.g["expires"] = self.a.b.payment["expires"] = end + 100
        self.args[2]["expires"] = end + 100
        self.d.reserve(*self.args)
        self.a.r.now_ms.return_value = end
        self.assertRaises(Held, self.d.send, *self.args)
        self.edge.send_once.assert_not_called()
        self.a.r.now_ms.return_value = fixture.AT
        self.edge.send_once.return_value = self.proof
        self.assertEqual(self.d.send(*self.args), "settled")
        self.assertEqual(self.edge.send_once.call_args.args[0]["expires"], end)

    def test_cancel_before_claim(self):
        self.d.reserve(*self.args)
        self.assertTrue(self.d.cancel(*self.args))
        self.assertFalse(self.d.cancel(*self.args))
        self.assertRaises(Held, self.d.send, *self.args)
        self.edge.send_once.assert_not_called()
        self.a.reserve(2)

    def test_success_and_duplicate(self):
        self.d.reserve(*self.args)
        self.edge.send_once.return_value = self.proof
        self.assertEqual(self.d.send(*self.args), "settled")
        self.a.r.authenticate.assert_called_once()
        self.assertEqual(self.d.reconcile(*self.args, dict(usage=self.usage)), "settled")
        self.assertRaises(Held, self.d.send, *self.args)
        self.assertEqual(self.d.reconcile(*self.args, self.proof), "settled")
        self.edge.send_once.assert_called_once()
        claim = self.edge.send_once.call_args.args[0]
        self.assertNotIn("secretRef", claim)
        self.assertEqual(claim["freezeId"], self.a.f.edge.epoch)
        self.assertRaises(Insufficient, self.a.reserve, 2, "ai", 41)
        self.a.reserve(2, "ai", 40)

    def test_lost_response_survives_restart(self):
        self.d.reserve(*self.args)
        self.edge.send_once.side_effect = TimeoutError("private detail")
        with self.assertRaises(Held) as caught:
            self.d.send(*self.args)
        self.assertNotIn("private", str(caught.exception))
        self.a.f.restart()
        self.a.w = Wallet(self.a.f.runtime, self.a.r)
        d = Dispatch(self.a.w, self.edge)
        self.assertRaises(Held, d.send, *self.args)
        self.assertRaises(Held, d.cancel, *self.args)
        self.assertRaises(Insufficient, self.a.reserve, 2)
        self.edge.send_once.assert_called_once()
        self.assertEqual(d.reconcile(*self.args, self.proof), "settled")

    def test_release_requires_proof(self):
        self.d.reserve(*self.args)
        result = dict(noCharge=self.receipt)
        self.edge.send_once.return_value = result
        self.a.r.no_charge_verified.return_value = False
        self.assertRaises(Held, self.d.send, *self.args)
        self.assertRaises(Insufficient, self.a.reserve, 2)
        self.a.r.no_charge_verified.return_value = True
        self.assertEqual(self.d.reconcile(*self.args, result), "released")
        self.a.reserve(2)
        self.assertRaises(Held, self.d.send, *self.args)
        self.edge.send_once.assert_called_once()

    def test_observed_usage_requires_final_cost_even_when_free(self):
        self.d.reserve(*self.args)
        self.edge.send_once.return_value = dict(usage=self.usage)
        self.assertEqual(self.d.send(*self.args), "awaiting-cost")
        self.assertRaises(Insufficient, self.a.reserve, 2)
        self.a.r.no_charge_verified.return_value = True
        self.assertRaises(Held, self.d.reconcile, *self.args, dict(noCharge=self.receipt))
        zero = dict(self.a.cost, amountE8=0, micros=0)
        self.assertEqual(self.d.reconcile(*self.args, dict(usage=self.usage, cost=zero)), "settled")
        self.a.reserve(2)

    def test_unrelated_receipt_cannot_settle_another_reservation(self):
        self.d.reserve(*self.args)
        self.edge.send_once.return_value = dict(self.proof, cost=dict(self.a.cost, reservationId="other"))
        self.assertRaises(Held, self.d.send, *self.args)
        self.assertRaises(Insufficient, self.a.reserve, 2)
        self.assertRaises(Held, self.d.reconcile, self.a.job, 1, self.a.quote(2), self.proof)

    def test_cancel_cannot_win_after_claim_even_before_reply(self):
        self.d.reserve(*self.args)

        def during_send(claim):
            self.assertRaises(Held, self.d.cancel, *self.args)
            self.assertRaises(Held, self.d.send, *self.args)
            return self.proof

        self.edge.send_once.side_effect = during_send
        self.assertEqual(self.d.send(*self.args), "settled")
        self.edge.send_once.assert_called_once()

    def test_changed_request_and_payer_are_denied(self):
        self.d.reserve(*self.args)
        other = dict(self.a.job, account="c00002", secretRef="prod/openai/c00002/v1")
        self.assertRaises(Held, self.d.send, other, 1, self.a.quote())
        self.assertRaises(Held, self.d.send, self.a.job, 1, dict(self.a.quote(), model="other"))
        self.edge.send_once.assert_not_called()
        self.assertTrue(self.d.cancel(*self.args))
