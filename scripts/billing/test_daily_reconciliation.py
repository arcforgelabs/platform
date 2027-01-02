"""Local full-path proofs. No operator key, real customer or remote endpoint."""
import json
import unittest
from unittest.mock import Mock, patch

import credit_coverage
from openai_provisioning import Held
import daily_reconciliation as job
import payer_mapping as mapping
import test_key_day as fixture
from openai_reconciliation import DAY
from prepaid_wallet import Wallet


class Scheduled(unittest.TestCase):
    def setUp(self):
        d = self.d = fixture.Daily("test_two_holds_one_actual_one_delivery")
        self.addCleanup(d.doCleanups)
        d.setUp()
        d.call(1)
        d.call(2)
        self.wallet, self.r = d.w, d.r
        self.authority = Mock()
        self.authority.production_token.side_effect = lambda role, metric: role * 4
        self.authority.refresh_grant.return_value = True
        self.r.now_ms.return_value = 2 * DAY
        self.r.read_costs.side_effect = self.report
        self.authority.closed_inventory.return_value = self.inventory(172800)
        self.r.inventory.return_value = self.inventory(172801)
        self.sent = []
        self.visible, self.timeout = True, False
        self.balance(85000)
        boundary = patch("metronome_delivery._post", self.provider)
        boundary.start()
        self.addCleanup(boundary.stop)

    def inventory(self, end):
        span = mapping.Period(0, end)
        resource = mapping.Resource("openai", self.d.project, "api_key", self.d.key)
        owner = mapping.Ownership(self.d.a.f.a, resource, span, "installed", True)
        return mapping.Inventory(span, (owner,), self.d.a.b.inventory(end).payers, True)

    def report(self, path):
        self.assertIn("api_key_ids=", path)
        day = dict(object="bucket", start_time=86400, end_time=172800, results=[self.d.line])
        return json.dumps(dict(object="page", has_more=False, data=[day]))

    def balance(self, remaining):
        self.d.a.b.payment["expires"] = 2 * DAY + 1000
        self.d.a.g.update(expires=2 * DAY + 1000, observedAt=self.r.now_ms(),
                          remaining=remaining, evidence="after", reflectedIds=[])

    def provider(self, token, path, payload):
        if path == "/v1/ingest":
            event, = payload
            self.sent.append(event)
            self.d.a.g["reflectedIds"] = [event["transaction_id"]]
            if self.timeout:
                raise TimeoutError("private")
            return True
        self.assertEqual(path, "/v1/events/search")
        if not self.sent or not self.visible:
            return []
        event, = self.sent
        self.assertEqual(payload["transactionIds"], [event["transaction_id"]])
        return [dict(event, id="record", is_duplicate=False,
                     matched_customer={"id": event["customer_id"]}, matched_billable_metrics=[{"id": "metric"}],
                     processed_at="1970-01-03T00:00:00Z")]

    def tick(self):
        return job.run(self.wallet, self.authority, "metric")

    def outstanding(self):
        return self.wallet.db.execute("SELECT SUM(outstanding) FROM holds WHERE reflected=0").fetchone()[0] or 0

    def coverage(self):
        now = self.r.now_ms()
        self.authority.eligible_accounts.return_value = dict(
            accounts=(self.d.a.f.a, "c00002"), complete=True, observed=now, expires=now+500)
        db = self.wallet.db
        changes = db.total_changes
        db.execute("PRAGMA query_only=ON")
        try:
            result = credit_coverage.coverage(db, self.r, self.authority)
        finally:
            db.execute("PRAGMA query_only=OFF")
        self.assertFalse(db.in_transaction)
        self.assertEqual(db.total_changes, changes)
        return result

    def test_console_runs_after_reconciliation_only_when_configured(self):
        api = Mock()
        with patch("shared_wallet.publish", side_effect=RuntimeError) as publish:
            self.assertNotIn("console", self.tick())
            publish.assert_not_called()
            result = job.run(self.wallet, self.authority, "metric", console=api)
            publish.assert_called_once_with(self.wallet, self.authority, api)
            self.assertIsNone(result["console"])
            self.assertFalse(self.wallet.db.in_transaction)

    def test_coverage_includes_missing_accounts_and_no_identifiers(self):
        self.assertEqual(self.tick()["reconciled"], 1)
        self.assertEqual(self.coverage(), dict(eligible=2, unknown=1, low=1, depleted=0, other_payers=0,
            ai_days=dict(queued=0, claimed=0, accepted=0, reflected=1, unmatched=0)))
        self.wallet.db.execute("UPDATE prepaid_outbox SET body='{}'")
        self.assertEqual(self.coverage()["ai_days"]["unmatched"], 1)
        self.assertEqual(len(self.sent), 1)

    def test_coverage_counts_orphans_in_both_directions(self):
        self.assertEqual(self.tick()["reconciled"], 1)
        self.wallet.db.execute("UPDATE prepaid_outbox SET transaction_id='other'")
        self.assertEqual(self.coverage()["ai_days"], dict(
            queued=0, claimed=0, accepted=0, reflected=0, unmatched=2))

    def test_invalid_rosters_never_report_zero(self):
        now = self.r.now_ms()
        roster = dict(accounts=(self.d.a.f.a,), observed=now, expires=now+500, complete=True)
        for changes in (dict(complete=False), dict(expires=now), dict(accounts=roster["accounts"]*2)):
            self.authority.eligible_accounts.return_value = dict(roster, **changes)
            self.assertRaises(Held, credit_coverage.coverage, self.wallet.db, self.r, self.authority)
        self.assertEqual(self.sent, [])

    def test_one_actual_and_one_checkpoint(self):
        self.assertEqual(self.tick()["reconciled"], 1)
        self.assertEqual(self.sent[0]["properties"]["amount_aud_1e8"], "15000")
        self.assertEqual(self.outstanding(), 0)
        self.assertEqual(sum(self.tick().values()), 0)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.wallet.available_e8(self.d.a.job, 1, "ai"), 85000)

    def test_restart_after_uncertain_post(self):
        self.timeout = True
        self.assertEqual(self.tick()["held"], 1)
        self.assertEqual(self.outstanding(), 15000)
        self.assertEqual(self.coverage()["ai_days"]["claimed"], 1)
        self.d.a.f.restart()
        self.wallet = Wallet(self.d.a.f.runtime, self.r)
        self.visible = False
        self.assertEqual(self.tick()["awaiting_event"], 1)
        self.authority.refresh_grant.assert_not_called()
        self.visible = True
        self.assertEqual(self.tick()["reconciled"], 1)
        self.assertEqual(len(self.sent), 1)

    def test_no_early_or_unverified_final_day(self):
        self.r.now_ms.return_value = 2 * DAY - 1
        self.assertEqual(sum(self.tick().values()), 0)
        self.r.now_ms.return_value = 2 * DAY
        self.r.final_day_verified.return_value = False
        self.assertEqual(self.tick()["held"], 1)
        self.assertEqual(self.outstanding(), 74100)
        self.r.now_ms.return_value = 35 * DAY
        self.assertEqual(self.tick()["expired"], 1)
        self.assertEqual(self.sent, [])

    def test_balance_must_reflect_exact_final_cost(self):
        self.balance(84999)
        self.assertEqual(self.tick()["held"], 1)
        self.assertEqual(self.outstanding(), 15000)
        self.balance(100000)
        self.assertEqual(self.tick()["awaiting_balance"], 1)
        self.assertEqual(self.coverage()["ai_days"]["accepted"], 1)
        self.assertEqual(self.outstanding(), 15000)
        self.r.now_ms.return_value += 1
        self.balance(85000)
        self.d.a.g.update(reflectedIds=[self.sent[0]["transaction_id"]], evidence="settled")
        self.assertEqual(self.tick()["reconciled"], 1)
        self.assertEqual(len(self.sent), 1)

    def test_changed_report_stays_held(self):
        self.visible = False
        self.assertEqual(self.tick()["awaiting_event"], 1)
        self.visible = True
        self.d.line["amount"]["value"] = 0.00011
        self.assertEqual(self.tick()["held"], 1)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.outstanding(), 15000)

    def test_ambiguous_row_does_not_mask_other_days(self):
        self.wallet.db.execute("INSERT INTO prepaid_outbox VALUES('missing','{}','claimed')")
        counts = self.tick()
        self.assertEqual((counts["held"], counts["reconciled"]), (1, 1))

    def test_queued_after_preflight_failure_and_frozen_at_readback(self):
        self.r.delivery_verified.return_value = False
        self.assertEqual(self.tick()["held"], 1)
        self.assertEqual(self.wallet.db.execute("SELECT state FROM prepaid_outbox").fetchone()[0], "queued")
        self.assertEqual(self.sent, [])
        self.r.delivery_verified.return_value = True
        self.visible = False
        self.assertEqual(self.tick()["awaiting_event"], 1)
        self.visible = True
        self.wallet.db.execute("UPDATE tenants SET frozen=1")
        self.assertEqual(self.tick()["held"], 1)
        self.assertEqual(self.outstanding(), 15000)
        self.wallet.db.execute("UPDATE tenants SET frozen=0")
        self.assertEqual(self.tick()["reconciled"], 1)
        self.assertEqual(len(self.sent), 1)
