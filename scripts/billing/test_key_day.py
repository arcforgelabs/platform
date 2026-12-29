"""Focused synthetic cross-boundary checks. No credential access."""
from fractions import Fraction
import json
import unittest
from types import SimpleNamespace
from wallet_usage import summarize
from unittest.mock import Mock

import daily_fx
import key_day
import payer_mapping as mapping
import test_prepaid_wallet as admission
import test_router_runtime as router
from openai_provisioning import Held

DAY = daily_fx.DAY


class Daily(unittest.TestCase):
    def setUp(self):
        self.a = a = admission.Admission("test_exhaustion")
        self.addCleanup(a.doCleanups)
        a.setUp()
        self.w = a.w
        self.r = a.r
        self.r.final_day_verified.return_value = True
        self.r.delivery_verified.return_value = True
        self.raw = b'{"base":"USD","quote":"AUD","date":"1970-01-02","rate":1.5}'
        a.g.update(remaining=100000)
        self.rate = daily_fx.pin(self.w.db, lambda: self.raw, lambda: DAY)
        self.project = a.job["project"]
        self.key = a.job["keyRef"]
        self.line = dict(object="organization.costs.result", project_id=self.project,
                         api_key_id=self.key, line_item="input", amount=dict(currency="usd", value=0.0001))

    def call(self, i):
        a = self.a
        q = a.quote(i, maximum=37050)
        key_day.reserve_openai(self.w, a.job, 1, q)
        self.w.claim_ai(a.job, 1, q)
        a.f.runtime.record_usage(router.sign(dict(a.f.event(a.job), requestId=q["requestId"],
            reservationId=q["reservationId"], generationId=f"generation{i}")))

    def close(self):
        self.r.now_ms.return_value = DAY * 2
        day = dict(object="bucket", start_time=86400, end_time=172800, results=[self.line])
        self.r.read_costs.return_value = json.dumps(dict(object="page", has_more=False, data=[day]))
        window = mapping.Period(0, 172800)
        resource = mapping.Resource("openai", self.project, "api_key", self.key)
        owner = mapping.Ownership(self.a.f.a, resource, window, "installed", True)
        inventory = mapping.Inventory(window, (owner,), self.a.b.inventory(172800).payers, True)
        return key_day.close(self.w, inventory, self.project, self.key, DAY)

    def test_console_shared_day(self):
        self.call(1)
        self.call(2)
        a = self.a
        pin = SimpleNamespace(account_id=a.job["account"], customer=a.job["customer"],
                              contract=a.job["contract"], purchase=a.job["purchase"],
                              grant_id=a.job["grantId"], order_id="separate")
        a.reserve(3, "compute", 1000)
        a.reserve(4, "storage", 2000)
        a.reserve(5, "access", 3000)
        with self.w.runtime._write():
            self.assertEqual(summarize(self.w.db, pin, DAY)["heldE8"], 80100)
        for i in (4, 5):
            self.w.settle(dict(a.cost, reservationId=f"hold{i}", sourceId=f"resource{i}",
                               amountE8=i, micros=0))
        self.assertTrue(self.close())
        with self.w.runtime._write():
            self.assertEqual(summarize(self.w.db, pin, DAY * 2),
                             dict(heldE8=1000, settledNotPostedE8=15009, postedE8=0,
                                  usage=[[1, "access", 5, 0], [1, "ai", 15000, 0], [1, "storage", 4, 0]]))
            pin.account_id = "other"
            self.assertRaises(Held, summarize, self.w.db, pin, DAY * 2)

    def test_two_holds_one_actual_one_delivery(self):
        self.call(1)
        self.call(2)
        self.assertEqual(self.w.available_e8(self.a.job, 1, "ai"), 25900)
        self.r.usage_ceiling_micros.return_value = 120
        self.assertEqual(key_day.update_pending(self.w, "hold1"), 18000)
        self.assertEqual(self.w.available_e8(self.a.job, 1, "ai"), 44950)
        self.r.usage_ceiling_micros.return_value = 130
        self.assertRaises(Held, key_day.update_pending, self.w, "hold1")
        self.assertTrue(self.close())
        self.assertFalse(self.close())
        event_id, body = self.w.db.execute("SELECT transaction_id,body FROM prepaid_outbox").fetchone()
        event = json.loads(body)
        self.assertEqual(event["properties"], dict(service="ai", amount_aud_1e8="15000"))
        self.assertEqual(self.w.db.execute("SELECT sum(outstanding) FROM holds").fetchone()[0], 15000)
        transport = Mock(return_value=True)
        key_day.deliver(self.w, event_id, transport)
        self.assertRaises(Held, key_day.deliver, self.w, event_id, transport)
        transport.assert_called_once_with([event])
        self.assertEqual(self.w.db.execute("SELECT sum(reflected) FROM holds").fetchone()[0], 0)
        self.line["amount"]["value"] = 0.00011
        self.assertRaises(ValueError, self.close)
        self.assertEqual(self.w.db.execute("SELECT count(*) FROM prepaid_outbox").fetchone()[0], 1)
        span = mapping.Period(0, 172801)
        target = mapping.Resource("vultr", "tenant", "instance", "box1")
        owner = mapping.Ownership(self.a.f.a, target, span, "installed", True)
        self.r.inventory.return_value = mapping.Inventory(span, (owner,), self.a.b.inventory(172801).payers, True)
        self.a.b.payment["expires"] = 2*DAY + 1000
        self.a.g.update(expires=2*DAY + 1000, observedAt=2*DAY, remaining=85000,
                        reflectedIds=[event_id], evidence="after")
        self.assertRaises(Held, self.w.available_e8, self.a.infra, 1, "compute", "box1")
        self.assertEqual(self.w.db.execute("SELECT sum(reflected) FROM holds").fetchone()[0], 0)

    def test_unknown_delivery_remains_claimed(self):
        self.call(1)
        self.r.final_day_verified.return_value = False
        self.assertRaises(Held, self.close)
        self.assertEqual(self.w.db.execute("SELECT outstanding FROM holds").fetchone()[0], 37050)
        self.r.final_day_verified.return_value = True
        self.line["amount"]["value"] = 0.00011  # the earlier report was provisional
        self.close()
        key = self.w.db.execute("SELECT transaction_id FROM prepaid_outbox").fetchone()[0]
        send = Mock(side_effect=TimeoutError)
        self.assertRaises(TimeoutError, key_day.deliver, self.w, key, send)
        self.assertRaises(Held, key_day.deliver, self.w, key, send)
        send.assert_called_once()

    def test_cost_above_tightened_bound_preserves_hold(self):
        self.call(1)
        self.r.usage_ceiling_micros.return_value = 50
        key_day.update_pending(self.w, "hold1")
        self.assertRaises(Held, self.close)
        self.assertEqual(self.w.db.execute("SELECT outstanding FROM holds").fetchone()[0], 7500)
        self.assertEqual(self.w.db.execute("SELECT count(*) FROM prepaid_outbox").fetchone()[0], 0)

    def test_rate_pinned_and_rounding(self):
        self.assertEqual(self.rate, Fraction(3, 2))
        self.assertEqual(daily_fx.pin(self.w.db, None, lambda: DAY+1), self.rate)
        self.assertEqual(daily_fx.aud_e8(1, self.rate, ceiling=True), 1)
        self.assertEqual(daily_fx.aud_e8(1, self.rate, ceiling=False), 0)
        self.assertRaises(ValueError, daily_fx.lookup, self.w.db, 2*DAY)
        for bad in (self.raw.replace(b'USD', b'AUD'), self.raw.replace(b'1.5', b'0'),
                    self.raw.replace(b'1.5', b'1,"rate":2')):
            self.assertRaises(ValueError, daily_fx.parse, bad, DAY)
        self.assertRaises(ValueError, daily_fx.parse, self.raw, 6*DAY)
        self.assertRaises(Held, key_day.reserve_openai, self.w, self.a.job, 1, self.a.quote())
