"""Real wallet and persistent holds, synthetic authority, no provider calls."""
import unittest
from unittest.mock import Mock

import edge_allowance as edge
from prepaid_wallet import Wallet, Insufficient
from router_runtime import Held
import test_key_day as day


class Pool(unittest.TestCase):
    def setUp(self):
        self.d = d = day.Daily("test_two_holds_one_actual_one_delivery")
        self.addCleanup(d.doCleanups)
        d.setUp()
        self.a = d.a
        self.w, self.job = self.a.w, self.a.job
        self.auth = Mock()
        self.auth.sign_ed25519_once.return_value = bytes(64)
        self.auth.allowance_verified.return_value = True
        self.auth.authenticate_close.side_effect = lambda payload: payload
        self.auth.terminal_verified.return_value = True
        self.t = dict(policy="box_b00001", resource="b00001", generation="gen1", credentialId="box_b00001_key",
                      model="model.1", priceId="price", expires=day.DAY+500, maxInputBytes=100,
                      maxOutputTokens=16, ceilingMicros=247, maximumE8=37050, calls=2)

    def issue(self, **changes):
        return edge.issue(self.w, self.job, 1, dict(self.t, **changes), self.auth)

    def balance(self):
        return self.w.available_e8(self.job, 1, "ai")

    def test_unobserved_ticket_blocks_local_mode(self):
        q = self.a.quote(maximum=37050)
        self.w.reserve(self.job, 1, q)
        self.w.claim_ai(self.job, 1, q)
        self.assertRaises(Held, self.issue, calls=1)

    def test_shared_limit_and_replay(self):
        envelope = self.issue()
        a = envelope["allowance"]
        self.auth.sign_ed25519_once.assert_called_once_with(edge.message(a))
        self.assertNotIn("secretRef", a)
        self.assertEqual(self.balance(), 25900)
        self.assertRaises(Insufficient, self.a.reserve, 1, "compute", 25901)
        self.assertRaises(Held, self.a.reserve)
        self.assertRaises(Held, self.issue)
        self.assertRaises(Held, self.w.runtime.usage_day, self.job["project"], self.job["keyRef"], day.DAY)
        end = dict(allowanceId=a["allowanceId"], closed=True, consumed=0)
        self.assertRaises(Held, edge.close, self.w, self.auth, dict(end, consumed=1))
        self.auth.terminal_verified.return_value = False
        self.assertRaises(Held, edge.close, self.w, self.auth, end)
        self.auth.terminal_verified.return_value = True
        self.assertTrue(edge.close(self.w, self.auth, end))
        self.assertFalse(edge.close(self.w, self.auth, end))
        self.assertRaises(Held, edge.close, self.w, self.auth, dict(end, consumed=1))
        self.assertEqual(self.balance(), 100000)

    def test_lost_signature_and_expiry(self):
        self.auth.sign_ed25519_once.side_effect = TimeoutError
        self.assertRaises(TimeoutError, self.issue)
        self.a.f.restart()
        self.w = Wallet(self.a.f.runtime, self.a.r)
        self.a.r.now_ms.return_value = day.DAY + 501
        self.assertEqual(self.balance(), 25900)
        self.assertRaises(Held, self.issue, expires=day.DAY+600)
        self.assertRaises(Held, self.w.runtime.freeze_and_drain, self.job["account"])

    def test_invalid_quote_and_limits(self):
        for changes in (dict(calls=True), dict(maximumE8=37049), dict(expires=day.DAY+1001),
                        dict(calls=405), dict(ceilingMicros=0), dict(credentialId="")):
            self.assertRaises(Held, self.issue, **changes)
        self.assertRaises(Insufficient, self.issue, calls=3)
        self.auth.allowance_verified.return_value = False
        self.assertRaises(Held, self.issue)
        self.auth.sign_ed25519_once.assert_not_called()
        self.assertEqual(self.balance(), 100000)
