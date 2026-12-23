"""Local ticket proof using real wallet and synthetic authority only."""
from hashlib import sha256
import unittest
from unittest.mock import Mock

from prepaid_ticket import Held, Tickets, admission_bytes, operation_digest
from prepaid_wallet import Wallet
import test_key_day as day


class TicketProof(unittest.TestCase):
    def setUp(self):
        self.case = day.Daily("test_two_holds_one_actual_one_delivery")
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.a = self.case.a
        self.authority = Mock()
        self.authority.operation_verified.return_value = True
        self.authority.sign_ed25519_once.return_value = bytes(64)
        self.t = Tickets(self.a.w, self.authority)
        self.q = self.a.quote(maximum=37050)
        self.args = (self.a.job, 1, self.q, "hello", 32)

    def test_worker_vector(self):
        digest = operation_digest("model.1", "hello", 32)
        claim = dict(account="c00001", customer="customer", contract="contract",
                     grantId="grant", purchase="purchase", project="proj_fixture",
                     serviceAccountId="svc", keyRef="key", version=1, revision=2,
                     policy="policy", resource="box", freezeId="a"*64, supplier="openai",
                     requestId="r1", reservationId="hold1", model="model.1",
                     at=1000, expires=2000, ceilingMicros=247)
        payload = admission_bytes(claim, dict(priceId="daily", maximumE8=37050), digest)
        self.assertEqual(sha256(payload).hexdigest(),
                         "5792acabb22c96a2b45fffc8c9461046eb363e85333f546d5b5c6dee328bdce5")

    def test_durable_binding_and_one_signature(self):
        self.assertEqual(self.t.reserve(*self.args), "hold1")
        self.a.f.restart()
        tickets = Tickets(Wallet(self.a.f.runtime, self.a.r), self.authority)
        self.assertRaises(Held, tickets.claim, *self.args[:3], "different", 32)
        self.assertRaises(Held, tickets.claim, *self.args[:3], "hello", 33)
        self.assertRaises(Held, tickets.claim, *self.args[:2], dict(self.q, priceId="other"), "hello", 32)
        self.authority.sign_ed25519_once.assert_not_called()
        ticket = tickets.claim(*self.args)
        self.assertNotIn("secretRef", ticket["claim"])
        self.assertEqual(ticket["sha256"], operation_digest("model.1", "hello", 32))
        self.assertRaises(Held, tickets.claim, *self.args)
        self.authority.sign_ed25519_once.assert_called_once_with(
            admission_bytes(ticket["claim"], self.q, ticket["sha256"]))

    def test_unsealed_and_wrong_quote(self):
        self.authority.operation_verified.return_value = False
        self.assertRaises(Held, self.t.reserve, *self.args)
        self.authority.operation_verified.return_value = True
        self.assertRaises(Held, self.t.reserve, *self.args[:2], dict(self.q, maximumE8=1), "hello", 32)
        self.a.w.reserve(*self.args[:3])
        self.assertRaises(Held, self.t.claim, *self.args)
        self.authority.sign_ed25519_once.assert_not_called()

    def test_lost_signer_response(self):
        self.t.reserve(*self.args)
        self.authority.sign_ed25519_once.side_effect = TimeoutError
        for _ in range(2):
            self.assertRaises(Held, self.t.claim, *self.args)
        self.authority.sign_ed25519_once.assert_called_once()
        self.assertEqual(self.a.w.available_e8(self.a.job, 1, "ai"), 62950)
