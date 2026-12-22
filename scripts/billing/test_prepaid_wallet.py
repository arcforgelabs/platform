"""Disposable integration tests. No remote reader, secret or provider."""
from concurrent.futures import ThreadPoolExecutor
import unittest

import payer_mapping as m
import test_router_runtime as router
import test_openai_reconciliation as billing
from openai_provisioning import Held
from prepaid_wallet import Wallet, Insufficient

AT = 86400000


class Admission(unittest.TestCase):
    def setUp(self):
        self.f = router.Integration("test_enroll_usage_rotation_and_history")
        self.b = billing.Evidence("test_grant_and_replay")
        for case in (self.f, self.b):
            self.addCleanup(case.doCleanups)
            case.setUp()
        self.job = self.f.enroll()
        self.b.payment.update(expires=AT+1000)
        self.g = self.b.grant
        self.g.update(remaining=100, reflectedIds=[], expires=AT+1000)
        self.r = self.b.s
        span = m.Period(0, 86401)
        resource = m.Resource("openai", self.job["project"], "api_key", "key1")
        ownership = m.Ownership(self.f.a, resource, span, "installed", True)
        self.r.inventory.return_value = m.Inventory(span, (ownership,), self.b.inventory(86401).payers, True)
        self.r.now_ms.return_value = AT
        self.r.claim_verified.return_value = self.r.quote_verified.return_value = self.r.final_verified.return_value = True
        self.r.authenticate.side_effect = lambda e: e
        self.w = Wallet(self.f.runtime, self.r)
        self.cost = dict(reservationId="hold1", sourceId="generation1", evidence="final",
                         amountE8=60, micros=200)

    def quote(self, i=1, service="ai", maximum=100):
        return dict(service=service, requestId=f"request{i}", reservationId=f"hold{i}",
                    resource="box1", policy="box_one", priceId="price", maximumE8=maximum,
                    reservedAt=AT, expires=AT+500, ceilingMicros=247 if service == "ai" else 0,
                    model="model.1")

    def reserve(self, *args, **changes):
        return self.w.reserve(self.job, 1, dict(self.quote(*args), **changes))

    def test_exact_replay_after_restart_and_shared_pool(self):
        for i, service in enumerate(("ai", "access", "storage", "compute"), 1):
            self.assertEqual(self.reserve(i, service, 25), f"hold{i}")
        self.f.restart()
        self.w = Wallet(self.f.runtime, self.r)
        self.assertRaises(Held, self.reserve, 1, "ai", 25)
        self.assertRaises(Held, self.reserve, 1, "storage", 1)
        self.assertRaises(Insufficient, self.reserve, 5, "compute", 1)
        self.assertEqual(self.w.db.execute("SELECT count(*) FROM calls").fetchone()[0], 1)

    def test_no_spend_on_uncertainty_or_rollback(self):
        self.f.allowed = False
        self.assertRaises(Held, self.reserve)
        self.f.allowed = True
        self.r.now_ms.return_value = AT+500
        self.assertRaises(Held, self.reserve)
        self.r.now_ms.return_value = AT
        self.g["grantId"] = "other"
        self.assertRaises(Held, self.reserve)
        self.g["grantId"] = "grant"
        self.f.edge.fallback = True
        self.assertRaises(Held, self.reserve)
        self.f.edge.fallback = False
        self.assertEqual(self.w.db.execute("SELECT count(*) FROM holds").fetchone()[0], 0)
        self.assertEqual(self.w.db.execute("SELECT count(*) FROM calls").fetchone()[0], 0)
        self.reserve()

    def test_cap_includes_open_holds(self):
        self.reserve(1, "ai", 50, ceilingMicros=100000)
        self.assertRaises(Insufficient, self.reserve, 2, "ai", 1, policy="different")
        self.reserve(3, "access", 50)

    def test_evidence_and_exact_ack(self):
        self.reserve()
        self.assertRaises(Held, self.w.settle, self.cost)
        self.assertRaises(Held, self.f.runtime.record_usage, router.sign(self.f.event(self.job)))
        self.assertRaises(Held, self.f.runtime.usage_day, self.job["project"], "key1", AT)
        self.w.claim_ai(self.job, 1, self.quote())
        self.f.runtime.record_usage(router.sign(self.f.event(self.job)))
        self.assertRaises(Held, self.w.settle, dict(self.cost, sourceId="another"))
        self.assertRaises(Held, self.w.settle, dict(self.cost, amountE8=101))
        self.assertTrue(self.w.settle(self.cost))
        self.assertFalse(self.w.settle(self.cost))
        self.assertRaises(Held, self.w.settle, dict(self.cost, amountE8=20))
        self.assertRaises(Insufficient, self.reserve, 2, "compute", 41)
        self.g.update(remaining=40, observedAt=1001, evidence="next")
        self.assertRaises(Held, self.reserve, 2, "compute", 40)
        self.g["reflectedIds"] = ["unknown"]
        self.assertRaises(Held, self.reserve, 2, "compute", 40)
        self.g["reflectedIds"] = ["hold1"]
        self.reserve(2, "compute", 40)
        self.g["reflectedIds"] = []
        self.assertRaises(Held, self.reserve, 3)
        self.g["reflectedIds"] = ["hold1"]
        self.assertRaises(Insufficient, self.reserve, 3, "storage", 1)

    def test_exhaustion(self):
        self.g.update(remaining=0)
        self.assertRaises(Insufficient, self.reserve)

    def test_racing_writers(self):
        def run(i):
            rt = router.Runtime(self.f.path, self.f.edge, router.verify, None, None, None)
            try:
                return Wallet(rt, self.r).reserve(self.job, 1, self.quote(i, "compute", 60))
            except Insufficient:
                return None
            finally:
                rt.close()
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(bool(v) for v in pool.map(run, (1, 2))), 1)

    def test_one_claim_only_for_the_original_job(self):
        self.reserve()
        self.assertRaises(Held, self.w.claim_ai, self.job, 1, self.quote(1, "ai", 99))
        self.assertRaises(Held, self.w.claim_ai, self.job, 2, self.quote())
        self.f.edge.fallback = True
        self.assertRaises(Held, self.w.claim_ai, self.job, 1, self.quote())
        self.f.edge.fallback = False
        fence = self.w.claim_ai(self.job, 1, self.quote())
        self.assertEqual(fence["freezeId"], self.f.edge.epoch)
        self.assertNotIn("secretRef", fence)
        self.f.restart()
        wallet = Wallet(self.f.runtime, self.r)
        self.assertRaises(Held, wallet.claim_ai, self.job, 1, self.quote())
