"""Real SQLite journal and synthetic Staff and Metronome readers."""
from dataclasses import replace
import sqlite3
import unittest
from unittest.mock import Mock, patch

import approved_credit as credit
import openai_provisioning as provisioning
import test_openai_provisioning as setup
import test_openai_reconciliation as billing
import test_prepaid_wallet as wallet


class Approval(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:", isolation_level=None)
        self.addCleanup(self.db.close)
        self.auth = Mock()
        self.award = credit.Award("award_" + "a"*32, "c00001", "customer", "contract", 5000, "staff")
        self.approval = "decision1"
        self.auth.samuel_approved.side_effect = lambda ref, award: (
            ref == self.approval and award == self.award)
        self.auth.now_ms.return_value = 1001
        for method in ("approval_still_valid", "exclusive_owner", "no_collection", "schedule_supported"):
            getattr(self.auth, method).return_value = True
        self.auth.verified_credit_id.return_value = "grant"
        self.store = credit.Awards(self.db, self.auth)

    def test_approval_binds_terms_and_collection_policy(self):
        for change in (dict(account="c00002"), dict(cents=5001), dict(reason="gift"),
                       dict(currency="USD"), dict(expires=2000), dict(contract="other")):
            self.assertRaises(credit.Pending, self.store.send, replace(self.award, **change), self.approval)
        self.assertRaises(credit.Pending, self.store.send, self.award, "wrong")
        self.auth.no_collection.return_value = False
        self.assertRaises(credit.Pending, self.store.send, self.award, self.approval)
        self.auth.no_collection.return_value = True
        self.auth.schedule_supported.return_value = False
        self.assertRaises(credit.Pending, self.store.send, self.award, self.approval)
        self.auth.add_credit_once.assert_not_called()

    def test_lost_reply_recovers_only_by_read(self):
        self.auth.add_credit_once.side_effect = TimeoutError
        self.assertRaises(credit.Pending, self.store.send, self.award, self.approval)
        store = credit.Awards(self.db, self.auth)
        self.assertRaises(credit.Pending, store.send, self.award, self.approval)
        self.assertEqual(store.read(self.award.purchase), (self.award, "grant"))
        self.auth.verified_credit_id.return_value = "replacement"
        self.assertRaises(credit.Pending, store.read, self.award.purchase)
        self.auth.add_credit_once.assert_called_once_with(self.award)

    def test_earlier_award_expiry_caps_shared_proofs_and_dispatch(self):
        end = wallet.AT + 20
        self.award = replace(self.award, expires=end)
        self.auth.now_ms.return_value = wallet.AT
        self.store.send(self.award, self.approval)

        def funded(row):
            for field in ("paid", "session", "refunded", "disputed"):
                del row[field]
            row.update(source="credit", purchase=self.award.purchase)

        original = wallet.router.Integration.enroll

        def enroll(f):
            f.s.awards = self.store
            funded(f.s.first_paid.return_value)
            f.s.first_paid.return_value["cents"] = self.award.cents
            return original(f)

        a = wallet.Admission("test_exhaustion")
        self.addCleanup(a.doCleanups)
        with patch.object(wallet.router.Integration, "enroll", enroll):
            a.setUp()
        a.r.awards = self.store
        funded(a.b.payment)
        a.g.update(type="CREDIT", purchase=self.award.purchase)
        _, proof = a.w._funding(a.infra, 1, "compute", "box1", wallet.AT)
        self.assertEqual(proof.expires, end)
        a.reserve()
        self.assertEqual(a.w.claim_ai(a.job, 1, a.quote())["expires"], end)
        a.r.now_ms.return_value = self.auth.now_ms.return_value = end
        self.assertRaises(provisioning.Held, a.w.available_e8, a.job, 1, "ai")

    def test_no_stripe_required_and_approval_rechecked(self):
        self.store.send(self.award, self.approval)
        fixture = setup.Provisioning("test_rotate_and_replay")
        b = billing.Evidence("test_grant_and_replay")
        for case in (fixture, b):
            self.addCleanup(case.doCleanups)
            case.setUp()
            case.s.awards = self.store
        row = fixture.s.first_paid.return_value
        for d in (row, b.payment):
            for field in ("paid", "session", "refunded", "disputed"):
                del d[field]
            d.update(source="credit", purchase=self.award.purchase)
        row.update(cents=5000)
        b.grant.update(type="CREDIT", purchase=self.award.purchase)
        b.binding.update(purchase=self.award.purchase)
        self.assertEqual(provisioning.first_credit(fixture.s, fixture.account)["grantId"], "grant")
        self.assertEqual(b.reserve().purchase, self.award.purchase)
        b.payment["creditCents"] = 5001
        self.assertRaises(credit.Pending, b.reserve)
        b.payment["creditCents"] = 5000
        b.grant["type"] = "PREPAID"
        self.assertRaises(ValueError, b.reserve)
        b.grant["type"] = "CREDIT"
        self.auth.approval_still_valid.return_value = False
        self.assertRaises(credit.Pending, b.reserve)
        self.assertRaises(provisioning.Held, provisioning.first_credit, fixture.s, fixture.account)
        fixture.s.create_without_key.assert_called_once()
