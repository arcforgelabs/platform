"""Offline reader boundaries for real payer_mapping and synthetic receipts."""
import json
import sqlite3
import unittest
from unittest.mock import Mock

import payer_mapping as m
from openai_reconciliation import DAY, compare
from verify_prepaid import verify_grant


class Evidence(unittest.TestCase):
    account = "c00001"

    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.s = Mock()
        for check in ("project_allowed", "authoritative_time", "active_version",
                      "verified_reservation", "complete_key_day", "rate_and_unit_verified", "snapshot_verified"):
            getattr(self.s, check).return_value = True
        self.owner = dict(account=self.account, customer="customer", contract="contract",
                          purchase="purchase", grantId="grant")
        self.binding = dict(self.owner, project="proj_fixture", serviceAccountId="svc",
                            keyRef="key", version=1, revision=1)
        self.call = dict(self.binding, supplier="openai", resource="box", at=1001,
                         requestId="request", generationId="generation", reservationId="hold",
                         model="model", policy="policy", input=3, output=1, cached=1, ceilingMicros=100)
        self.runtime = Mock()
        self.runtime.attributed_day.return_value = dict(rows=[self.call],
                                                        ownershipEvidence="installed", payerEvidence="payer")
        self.line = dict(object="organization.costs.result", project_id="proj_fixture",
                         api_key_id="key", line_item="input", amount=dict(currency="usd", value=0.0000072))
        row = dict(self.owner, currency="AUD", verified=True, mode="production", observedAt=1000, expires=1500)
        self.payment = dict(row, paid=True, disputed=False, refunded=False, evidence="paid",
                            session="cs_live_fixture", creditCents=5000)
        self.grant = dict(row, evidence="ledger", type="PREPAID", accessType="SPEND", active=True,
                          voided=False, archived=False, exclusive=True, alias=self.account,
                          metric="shared_aud_usage", service="ai", aggregation="SUM",
                          property="amount_aud_1e8", group="service", rounding=None,
                          operation="divide", divisor=100000000, unitRate=1, eligible=True,
                          original=5000000000, remaining=4000000000, reflectedIds=["settlement_1"])
        self.s.purchase.return_value = self.payment
        self.s.metronome.return_value = self.grant

    def inventory(self, end):
        window = m.Period(0, end)
        key = m.Resource("openai", "proj_fixture", "api_key", "key")
        return m.Inventory(window, (m.Ownership(self.account, key, window, "installed", True),),
                           (m.Payer(self.account, "customer", "contract", "grant", window, "payer", True),), True)

    def reserve(self):
        return verify_grant(m, self.inventory(2), dict(self.binding, provider="openai"), 1001, self.s)

    def observe(self):
        day = dict(object="bucket", start_time=0, end_time=86400, results=[self.line])
        self.s.read_costs.return_value = json.dumps(dict(object="page", has_more=False, data=[day]))
        return compare(self.db, m, self.inventory(86400), self.runtime, self.s, "proj_fixture", "key", 0, DAY)

    def test_grant_and_replay(self):
        self.assertEqual(self.reserve().service_account_id, "svc")
        first = self.observe()
        self.assertEqual(first["actualNanos"], 7200)
        self.assertFalse(first["readyToDebit"])
        self.assertFalse(first["replay"])
        self.assertEqual(self.observe(), dict(first, replay=True))
        self.line["amount"]["value"] = 0.000008
        self.assertRaises(ValueError, self.observe)

    def test_wrong_grant_or_expired_payment(self):
        for record, key, bad in ((self.payment, "refunded", True), (self.payment, "expires", 1001),
                                 (self.grant, "remaining", -1), (self.grant, "grantId", "other"),
                                 (self.grant, "operation", "multiply"), (self.grant, "mode", "sandbox")):
            old = record[key]
            record[key] = bad
            self.assertRaises(ValueError, self.reserve)
            record[key] = old

    def test_snapshot_is_fixed_and_requires_authenticated_receipts(self):
        proof = self.reserve()
        self.grant["reflectedIds"].append("settlement_1")
        self.assertEqual(proof.reflected_ids, ("settlement_1",))
        self.assertEqual((proof.remaining_e8, proof.observed_at, proof.expires, proof.balance_evidence),
                         (4000000000, 1000, 1500, "ledger"))
        self.assertRaises(ValueError, self.reserve)
        self.grant["reflectedIds"] = []
        self.s.snapshot_verified.return_value = False
        self.assertRaises(ValueError, self.reserve)
        self.s.snapshot_verified.return_value = True
        self.assertEqual(self.reserve().reflected_ids, ())

    def test_exhausted_is_verified_but_cannot_fund_a_new_hold(self):
        self.grant["remaining"] = 0
        self.assertEqual(self.reserve().remaining_e8, 0)

    def test_mismatched_dispatch_or_missing_remote_coverage(self):
        self.call["grantId"] = "other"
        self.assertRaises(ValueError, self.observe)
        self.call["grantId"] = "grant"
        self.s.complete_key_day.return_value = False
        self.assertRaises(ValueError, self.observe)
        self.s.read_costs.assert_not_called()

    def test_unattributed_or_inexact_amount(self):
        self.line["api_key_id"] = None
        self.assertRaises(ValueError, self.observe)
        self.line["api_key_id"] = "key"
        self.line["amount"]["value"] = 0.0000000009
        self.assertRaises(ValueError, self.observe)

    def test_malformed_reporting_page(self):
        for transform in (
            lambda s: s.replace('"has_more": false', '"has_more": true, "has_more": false'),
            lambda s: s.replace('"has_more": false', '"has_more": false, "next_page": false'),
            lambda s: s.replace('"start_time": 0', '"start_time": false'),
        ):
            self.s.read_costs.side_effect = lambda path: transform(self.s.read_costs.return_value)
            self.assertRaises(ValueError, self.observe)
        self.s.read_costs.side_effect = None


if __name__ == "__main__":
    unittest.main()
