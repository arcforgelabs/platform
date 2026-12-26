"""Synthetic balance, invoice and event evidence against the real SQLite wallet."""
from copy import deepcopy
from decimal import Decimal
from types import SimpleNamespace
import unittest

import test_daily_reconciliation as daily
from balance_receipts import BalanceReceipts
from customer_credit import Credit, Scope
from metronome_delivery import Delivery
from openai_provisioning import Held
from prepaid_wallet import Wallet

E8 = Decimal(100000000)


class Receipts(unittest.TestCase):
    def setUp(self):
        d = self.d = daily.Scheduled("test_one_actual_and_one_checkpoint")
        self.addCleanup(d.doCleanups)
        d.setUp()
        job = d.d.a.job
        self.pin = SimpleNamespace(scope=Scope(job["customer"], job["contract"], job["grantId"],
                                               "credit", "usage", "aud", "card", job["account"]))
        self.remaining, self.reads = 100000, []
        self.unit = dict(id="aud", name="AUD")
        self.invoices = []
        self.d.authority.refresh_grant.side_effect = self.refresh

    def post(self, amount, status="DRAFT", id="invoice"):
        """Metronome rates usage and applies it to the credit."""
        self.remaining -= amount
        line = dict(product_id="usage", credit_type=self.unit)
        self.invoices.append(dict(id=id, status=status, type="USAGE", customer_id=self.pin.scope.customer,
            contract_id=self.pin.scope.contract, credit_type=self.unit, total=0, line_items=[
                dict(line, type="usage", quantity=amount / E8, total=amount / E8),
                dict(line, type="applied_commit_or_credit", commit_id=self.pin.scope.grant_id,
                     total=-amount / E8)]))

    def read(self, path, payload):
        self.reads.append((path, payload))
        return dict(data=deepcopy(self.invoices), next_page=None)

    def confirmed(self):
        w = self.d.wallet
        credit = Credit(self.pin.scope.grant_id, "item", 100000, self.remaining, 0, 10**12, 10**12)
        return BalanceReceipts(Delivery(w, self.d.authority, "metric"), self.read).confirmed_ids(
            self.pin, credit, self.d.r.now_ms())

    def refresh(self, account, grant):
        ids = self.confirmed()
        now = self.d.r.now_ms.return_value = self.d.r.now_ms.return_value + 1
        self.d.d.a.g.update(remaining=self.remaining, reflectedIds=list(ids),
                            observedAt=now, evidence=f"observed{now}")
        return True

    def sent(self):
        """Deliver the day's event, before the provider balance changes."""
        self.assertEqual(self.d.tick()["awaiting_balance"], 1)
        return self.d.sent[0]["transaction_id"]

    def test_settles_only_after_the_balance_includes_the_debit(self):
        tx = self.sent()
        self.assertEqual(self.confirmed(), ())
        self.assertEqual(self.d.outstanding(), 15000)
        self.post(15000)
        self.assertEqual(self.confirmed(), (tx,))
        self.assertEqual(self.d.tick()["reconciled"], 1)
        self.assertEqual(self.d.outstanding(), 0)
        # Confirmed IDs are cumulative, survive a restart and an invoice close.
        self.invoices[0]["status"] = "FINALIZED"
        self.d.d.a.f.restart()
        self.d.wallet = Wallet(self.d.d.a.f.runtime, self.d.r)
        self.assertEqual(self.confirmed(), (tx,))
        self.assertEqual(self.d.wallet.available_e8(self.d.d.a.job, 1, "ai"), 85000)
        self.assertEqual(len(self.d.sent), 1)
        self.assertEqual(set(self.reads), {("/v1/customers/customer/invoices?contract_id=contract&limit=100", None)})

    def test_unexplained_spend_is_never_attributed(self):
        self.sent()
        for amount in (14999, 15001):
            with self.subTest(amount):
                self.post(amount)
                self.assertRaises(Held, self.confirmed)
                self.assertEqual(self.d.tick()["held"], 1)
                self.assertEqual(self.d.outstanding(), 15000)
                self.invoices.clear()
                self.remaining = 100000

    def test_balance_and_invoice_must_agree(self):
        self.sent()
        self.remaining -= 15000
        self.assertRaises(Held, self.confirmed)
        self.remaining += 15000
        self.post(15000)
        self.remaining += 15000
        self.assertRaises(Held, self.confirmed)

    def test_event_must_match_at_the_provider(self):
        self.sent()
        self.post(15000)
        self.d.visible = False
        self.assertRaises(Held, self.confirmed)
        self.d.visible = True
        self.d.sent[0] = dict(self.d.sent[0], customer_id="other")
        self.assertRaises(Held, self.confirmed)

    def test_lost_reply_waits_for_daily_readback(self):
        self.d.timeout = True
        self.assertEqual(self.d.tick()["held"], 1)
        self.post(15000)
        self.assertRaises(Held, self.confirmed)
        self.assertEqual(self.d.tick()["reconciled"], 1)
        self.assertEqual(len(self.d.sent), 1)

    def test_equal_claim_with_lost_reply_cannot_clear_an_accepted_event(self):
        tx = self.sent()
        db = self.d.wallet.db
        db.execute("""INSERT INTO holds SELECT 'lost', 'lost', grant_id, service, policy,
            month, proof, quote, outstanding, micros, receipt, 'lost', 0
            FROM holds WHERE reservation=?""", (tx,))
        db.execute("INSERT INTO prepaid_outbox VALUES ('lost', '{}', 'claimed')")
        self.post(15000)
        self.assertRaises(Held, self.confirmed)

    def test_credit_on_another_invoice_cannot_hide_an_unpaid_invoice(self):
        self.sent()
        self.post(10000, status="FINALIZED")
        self.post(5000, id="next")
        self.invoices[1]["line_items"].append(self.invoices[0]["line_items"].pop())
        self.assertRaises(Held, self.confirmed)

    def test_applied_amount_must_be_exact_before_negation(self):
        self.sent()
        self.post(15000)
        self.invoices[0]["line_items"][1]["total"] = Decimal("-0.000150000000000000000000000000000001")
        self.assertRaises(Exception, self.confirmed)

    def test_other_invoice_content_is_refused(self):
        tx = self.sent()
        self.post(15000)
        good = deepcopy(self.invoices)
        usage, applied = (lambda i: i["line_items"][0]), (lambda i: i["line_items"][1])
        for name, change in dict(
                void=lambda i: i.update(status="VOID"),
                scheduled=lambda i: i.update(type="SCHEDULED"),
                still_due=lambda i: i.update(total=1),
                unit=lambda i: i.update(credit_type=dict(id="other", name="USD")),
                customer=lambda i: i.update(customer_id="other"),
                contract=lambda i: i.update(contract_id="other"),
                product=lambda i: usage(i).update(product_id="other"),
                quantity=lambda i: usage(i).update(quantity=Decimal(1)),
                cents=lambda i: usage(i).update(credit_type=dict(id="aud", name="AUD (cents)")),
                float_total=lambda i: usage(i).update(total=0.00015),
                other_grant=lambda i: applied(i).update(commit_id="other"),
                unpaid=lambda i: i["line_items"].pop(),
                purchase=lambda i: applied(i).update(type="commit_purchase")).items():
            with self.subTest(name):
                self.invoices = deepcopy(good)
                change(self.invoices[0])
                self.assertRaises(Exception, self.confirmed)
        self.invoices = good * 2
        self.assertRaises(Held, self.confirmed)
        self.invoices = good
        self.assertEqual(self.confirmed(), (tx,))

    def test_partial_pages_and_journal_races_are_refused(self):
        self.sent()
        self.post(15000)
        whole = self.read
        self.read = lambda *a: dict(whole(*a), next_page="more")
        self.assertRaises(Held, self.confirmed)

        def racing(*a):
            self.d.wallet.db.execute("UPDATE balances SET remaining=remaining-1")
            return whole(*a)
        self.read = racing
        self.assertRaises(Held, self.confirmed)

    def test_spend_before_the_first_checkpoint_is_history(self):
        db = self.d.wallet.db
        for table in ("prepaid_outbox", "holds", "balances"):
            db.execute("DELETE FROM " + table)
        self.post(20000)
        self.assertEqual(self.confirmed(), ())
        self.remaining += 1
        self.assertRaises(Held, self.confirmed)

    def test_repeated_invoice_cannot_stand_in_for_a_missing_one(self):
        db = self.d.wallet.db
        for table in ("prepaid_outbox", "holds", "balances"):
            db.execute("DELETE FROM " + table)
        self.post(10000)
        self.post(10000, id="second")
        self.assertEqual(self.confirmed(), ())
        self.invoices[1]["id"] = "invoice"
        self.assertRaises(Held, self.confirmed)
