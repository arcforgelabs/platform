"""Offline dev-credit boundary, using the shared wallet and approved credit fixtures."""
from dataclasses import replace
import hmac
import unittest
from unittest.mock import Mock
from uuid import uuid4

import test_prepaid_wallet as wallets
import test_approved_credit as credits
from dev_credit import ACCOUNT, DevCredit, Pin, ROOT
from router_runtime import Held

AT = wallets.AT


class Pilot(unittest.TestCase):
    def setUp(self):
        self.setup_offer(None)

    def setup_offer(self, expires):
        w = wallets.Admission("test_exact_replay_after_restart_and_shared_pool")
        a = credits.Approval("test_approval_binds_terms_and_collection_policy")
        for case in (w, a):
            self.addCleanup(case.doCleanups)
            case.setUp()
        self.w, self.a = w, a
        a.award = replace(a.award, account=ACCOUNT, expires=expires)
        a.auth.now_ms.return_value = AT
        a.store.send(a.award, a.approval)
        w.r.awards = a.store
        for key in ("session", "paid", "disputed", "refunded"):
            del w.b.payment[key]
        w.b.payment.update(source="credit", account=ACCOUNT, purchase=a.award.purchase)
        w.g.update(type="CREDIT", account=ACCOUNT, alias=ACCOUNT, purchase=a.award.purchase)
        inv = w.r.inventory.return_value
        self.inv = replace(inv, ownership=(), payers=(replace(inv.payers[0], account=ACCOUNT),))
        w.r.inventory.return_value = self.inv
        self.pin = Pin(ACCOUNT, str(uuid4()), "b12345", str(uuid4()), 101, 30, "Small",
                       "customer", "contract", "grant", a.award.purchase, 1)
        self.auth = Mock()
        self.auth.sign.side_effect = lambda body: hmac.digest(b"fixture", body, "sha256").hex()
        for op in ("approved", "arm", "armed"):
            getattr(self.auth, op).return_value = True
        self.api = Mock(base="https://console.invalid", headers={})
        self.api.call.side_effect = self.server
        self.intent = None
        self.runner = self.new()
        self.assertEqual(self.runner.offer(), "offered")

    def new(self, **changes):
        return DevCredit(self.w.w, self.api, self.auth, replace(self.pin, **changes))

    def server(self, method, url, headers, body=None):
        self.assertEqual(headers, {})
        base = self.api.base + ROOT
        if method == "GET":
            self.assertEqual(url, base + "intent?order_id=" + self.pin.order_id)
            return dict(intent=self.intent)
        self.assertEqual(method, "POST")
        if url == base + "quote":
            self.q = body
            return dict(order_id=body["order_id"], quote_id=body["quote_id"], state="offered")
        self.assertEqual(url, base + "claim")
        self.assertEqual(self.holds(), [(51,)])
        self.assertEqual(body, dict(order_id=self.q["order_id"], quote_id=self.q["quote_id"]))
        return dict(body, state="claimed")

    def request(self, **changes):
        self.intent = dict(self.q, state="requested", agent_name="Dev 1", backups=False, requested_ms=AT)
        self.intent.update(changes)

    def holds(self):
        return [tuple(r) for r in self.w.w.db.execute("SELECT outstanding FROM holds")]

    def test_one_handoff_and_shared_balance(self):
        self.assertIsNone(self.runner.claim())
        self.request()
        ticket = self.runner.claim()
        self.assertEqual(ticket["deadline"], AT + 1800000)
        self.assertEqual(ticket["state"], "claimed")
        self.assertRaises(Held, self.new().claim)
        self.intent["state"] = "claimed"
        self.assertIsNone(self.new().claim())
        self.auth.arm.assert_called_once()
        self.assertRaises(Held, self.new(order_id=str(uuid4()), box_id="b23456").offer)
        self.assertEqual(self.holds(), [(51,)])
        self.w.r.resource_active.assert_not_called()

    def test_timeout_after_hold(self):
        self.request()
        self.api.call.side_effect = [dict(intent=self.intent), TimeoutError()]
        self.assertRaises(TimeoutError, self.runner.claim)
        self.api.call.side_effect = self.server
        self.assertRaises(Held, self.new().claim)
        self.assertEqual(self.holds(), [(51,)])

    def test_mismatch(self):
        for key, val in (("buyer_uid", str(uuid4())), ("requested_ms", AT-1), ("requested_ms", AT+1),
                         ("backups", True), ("backups", 0), ("agent_name", "name "), ("agent_name", "a/b"),
                         ("quote_id", "0"*64), ("available_e8", 101), ("hourly_e8", 101.0)):
            self.request(**{key: val})
            self.assertRaises(Held, self.runner.claim)
        self.request()
        self.assertRaises(Held, self.new(revision=2).claim)
        self.assertEqual(self.holds(), [])

    def test_credit_and_authority_rechecked(self):
        self.request()
        self.auth.approved.return_value = False
        self.assertRaises(Held, self.runner.claim)
        self.auth.approved.return_value = True
        self.w.r.inventory.return_value = replace(self.inv, complete=False)
        self.assertRaises(Held, self.runner.claim)
        self.w.r.inventory.return_value = self.inv
        self.w.g["eligible"] = False
        self.assertRaises(Held, self.runner.claim)
        self.w.g["eligible"] = True
        self.a.auth.approval_still_valid.return_value = False
        self.assertRaises(Held, self.runner.claim)
        self.assertEqual(self.holds(), [])

    def test_acceptance_before_expiry_may_be_collected_later(self):
        end = self.q["expires_ms"]
        self.w.r.now_ms.return_value = end
        self.w.b.payment.update(expires=end+1000)
        self.w.g.update(expires=end+1000, observedAt=end)
        self.w.r.inventory.return_value = replace(self.inv, coverage=replace(self.inv.coverage, end=end//1000+1),
            payers=(replace(self.inv.payers[0], period=replace(self.inv.coverage, end=end//1000+1)),))
        self.request(requested_ms=end)
        self.assertRaises(Held, self.runner.claim)
        self.request(requested_ms=end-1)
        self.assertEqual(self.runner.claim()["deadline"], end + 1800000)

    def test_award_must_cover_full_run_at_claim(self):
        self.setup_offer(AT + 1800000)
        self.request()
        self.w.r.now_ms.return_value = AT + 1
        self.assertRaises(Held, self.runner.claim)
        self.assertEqual(self.holds(), [])
        self.auth.arm.assert_not_called()

    def test_no_expiry_no_handoff(self):
        self.request()
        self.auth.armed.return_value = False
        self.assertRaises(Held, self.runner.claim)
        self.assertEqual(self.holds(), [(51,)])
        self.assertRaises(Held, self.new().claim)

    def test_other_scope_denied(self):
        for change in (dict(account_id="cmanat"), dict(duration_minutes=True), dict(duration_minutes=61),
                       dict(box_id="c12345"), dict(purchase="stripe"), dict(hourly_e8=0)):
            self.assertRaises(Held, self.new, **change)
