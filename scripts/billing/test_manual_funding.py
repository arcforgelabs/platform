"""Exercise manual credit through provisioning, mapping and the real SQLite wallet."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock

from approved_credit import Pending
from manual_funding import ManualFunding, Pin
import payer_mapping as m
from prepaid_wallet import Wallet, Insufficient
import test_customer_credit as provider
import test_router_runtime as router
import test_prepaid_wallet as wallet

NOW = 7200001


class Manual(TestCase):
    def setUp(self):
        self.f = router.Integration("test_enroll_usage_rotation_and_history")
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.p = provider.CustomerCredit()
        self.p.setUp()
        self.a = Mock()
        self.a.read = self.p.read
        self.a.now_ms.return_value = NOW
        self.a.confirmed_ids.return_value = ()
        self.a.owner_grant_receipt.return_value = "a"*64
        for k in ("production_scope", "authoritative_time", "shared_product_verified",
                  "snapshot_verified", "rate_and_unit_verified", "active_version",
                  "project_allowed", "quote_verified"):
            getattr(self.a, k).return_value = True
        s = self.p.scope
        self.pin = Pin(s, provider.key(8), 5000, 3600000, 10800000, "staff", self.f.s.project)
        self.src = ManualFunding(self.a, self.pin)
        self.f.s.first_paid = self.src.first_paid
        self.f.s.awards = self.src
        self.a.awards = self.src
        self.a.metronome = self.src.metronome
        self.a.purchase = self.src.purchase
        span = m.Period(0, NOW // 1000 + 1)
        key = m.Resource("openai", self.f.s.project, "api_key", "key1")
        self.a.inventory.return_value = m.Inventory(span,
            (m.Ownership(s.account, key, span, "installed", True),),
            (m.Payer(s.account, s.customer, s.contract, s.grant_id, span, "payer", True),), True)

    def test_existing_credit_with_prior_usage_and_live_hold(self):
        self.src.refresh()
        job = self.f.enroll()
        w = Wallet(self.f.runtime, self.a)
        self.assertEqual(w.available_e8(job, 1, "ai"), 3772250091)
        q = dict(wallet.Admission.quote(self), reservedAt=NOW, expires=NOW+500)
        w.reserve(job, 1, q)
        self.assertEqual(w.available_e8(job, 1, "ai"), 3772249991)
        with self.assertRaises(router.p.Held):
            w.reserve(job, 1, q)
        with self.assertRaises(Insufficient):
            w.reserve(job, 1, dict(q, requestId="r2", reservationId="h2", maximumE8=3772249992))
        self.a.production_scope.return_value = False
        with self.assertRaises(router.p.Held):
            w.available_e8(job, 1, "ai")

    def test_zero_or_stale_never_provisions(self):
        self.p.credit["balance"] = 0
        self.src.refresh()
        with self.assertRaises(Pending):
            self.src.first_paid(self.f.a)
        self.a.now_ms.return_value += 60000
        with self.assertRaises(Pending):
            self.src.read("missing")

    def test_authority_and_effective_end(self):
        self.p.rate["ending_before"] = "1970-01-01T02:00:05Z"
        self.src.refresh()
        self.assertEqual(self.src.first_paid(self.f.a)["expires"], 7205000)
        self.a.owner_grant_receipt.return_value = "b"*64
        with self.assertRaises(Pending):
            self.src.first_paid(self.f.a)
        self.a.owner_grant_receipt.return_value = None
        with self.assertRaises(Pending):
            self.src.refresh()

    def test_fail_closed_refresh(self):
        self.src.refresh()
        self.p.item["amount"] = 51
        with self.assertRaises(Pending):
            self.src.refresh()
        with self.assertRaises(Pending):
            self.src.first_paid(self.f.a)
        self.p.item["amount"] = 50
        for change in (dict(end=self.pin.end+1), dict(item_id=provider.key(9))):
            with self.assertRaises(Pending):
                ManualFunding(self.a, replace(self.pin, **change)).refresh()
