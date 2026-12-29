"""Real manual funding projections, private SQLite writer and fixture APIs."""
from dataclasses import replace
import hmac
import unittest
from unittest.mock import Mock
from uuid import UUID, uuid4

from approved_credit import Award, Awards, Pending
from metronome_award import Terms
import test_metronome_award as contracts
import test_staff_decision as decisions
from dev_credit import ACCOUNT, Pin
from dev_credit_host import DevHost
from prepaid_wallet import Wallet
from router_runtime import Held
import test_manual_funding as funding


class Host(unittest.TestCase):
    def setUp(self):
        f = funding.Manual("test_existing_credit_with_prior_usage_and_live_hold")
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.provider = f.p
        self.a = f.a
        self.w = Wallet(f.f.runtime, f.a)
        s = replace(f.pin.scope, account=ACCOUNT)
        self.credit = replace(f.pin, scope=s)
        f.p.customer.update(ingest_aliases=[ACCOUNT])
        inv = self.a.inventory.return_value
        self.a.inventory.return_value = replace(inv, ownership=(), payers=(replace(inv.payers[0], account=ACCOUNT),))
        self.order = Pin(ACCOUNT, str(uuid4()), "b12345", str(uuid4()), 101, 30, "Small",
                         s.customer, s.contract, s.grant_id, "award_" + UUID(s.grant_id).hex,
                         1, build="a"*40)
        self.a.sign.side_effect = lambda body: hmac.digest(b"fixture", body, "sha256").hex()
        for op in ("approved", "arm", "armed", "writer_verified", "compute_product_verified"):
            getattr(self.a, op).return_value = True
        self.a.launch_once.return_value = "started"
        self.api = Mock(base="https://console.invalid", headers={})
        self.api.call.side_effect = self.server
        self.selected = False

    def host(self, rate=None):
        return DevHost(self.w, self.api, self.a, self.credit, replace(self.order, backup_hourly_e8=rate))

    def server(self, method, url, headers, body=None):
        if url.endswith("/wallet"):
            self.snapshot = body
            return dict(asOf=body["asOf"])
        if method == "GET":
            return dict(intent=dict(self.quote, agent_name="Dev", backups=self.selected,
                                    requested_ms=funding.NOW, state="requested"))
        if url.endswith("/quote"):
            self.quote = body
            return dict(order_id=body["order_id"], quote_id=body["quote_id"], state="offered")
        return dict(body, state="claimed")

    def staff(self):
        self.credit = replace(self.credit, cents=1000)
        self.order = replace(self.order, purchase="award_" + "f"*32)
        s = self.credit.scope
        self.journal = Mock()
        self.award = Award(self.order.purchase, ACCOUNT, s.customer, s.contract, 1000,
                           "staff", expires=self.credit.end)
        self.journal.read.return_value = self.award, s.grant_id
        self.provider.item.update(amount=10)
        self.provider.credit.update(name=self.order.purchase, contract=dict(id=s.contract), balance=10)
        self.provider.contract.update(credits=[self.provider.credit], has_more=dict(credits=False, commits=False))
        self.provider.pages["/v2/contracts/get"] = dict(data=self.provider.contract)
        return DevHost(self.w, self.api, self.a, self.credit, self.order, staff_journal=self.journal)

    def test_customer_wallet_before_and_after_hold(self):
        self.credit = replace(self.credit, cents=1000)
        self.provider.item.update(amount=10)
        self.provider.credit.update(balance=10)
        h = self.host()
        self.assertEqual(h.publish_wallet(), funding.NOW)
        self.assertEqual(self.snapshot["prepaidE8"], 1000000000)
        self.assertEqual(self.snapshot["heldE8"], 0)
        self.assertNotIn("grant_id", self.snapshot)
        self.assertIsNone(h.runner._row())
        h.offer()
        h.poll()
        self.a.now_ms.return_value += 1
        h.publish_wallet()
        self.assertEqual(self.snapshot["heldE8"], 51)
        self.assertEqual(self.snapshot["usage"], [])

    def test_prior_unexplained_spend_does_not_publish_empty_usage(self):
        with self.assertRaises(Held):
            self.host().publish_wallet()
        self.api.call.assert_not_called()

    def test_staff_award_to_wallet(self):
        host = self.staff()
        self.assertEqual(host.offer(), "offered")
        self.assertEqual(self.quote["available_e8"], 1000000000)
        self.assertEqual(host.poll(), "started")
        self.assertIsNone(host.poll())
        self.a.launch_once.assert_called_once()
        self.journal.read.assert_called_with(self.order.purchase)
        self.journal.send.assert_not_called()
        self.a.now_ms.return_value += 1
        host.publish_wallet()
        self.assertEqual(self.snapshot["heldE8"], 51)

    def test_staff_recheck_before_launch(self):
        host = self.staff()
        host.offer()
        self.journal.read.side_effect = [self.journal.read.return_value, Pending()]
        self.assertRaises(Pending, host.poll)
        self.a.launch_once.assert_not_called()
        self.assertIsNone(host.poll())

    def test_staff_wrong_amount_or_grant(self):
        host = self.staff()
        for award, grant in ((replace(self.award, cents=100), self.order.grant_id),
                             (self.award, str(uuid4())), (replace(self.award, account="c00002"), self.order.grant_id)):
            self.journal.read.return_value = award, grant
            self.assertRaises(Pending, host.offer)
        self.api.call.assert_not_called()

    def test_staff_journal_recovers_once_then_rejects_revocation(self):
        self.staff()
        d = decisions.Decision("test_bound_once_then_read_only")
        self.addCleanup(d.doCleanups)
        d.setUp()
        d.award = self.award
        approval = d.approve()
        auth = contracts.Fixture()
        auth.now_ms = lambda: self.credit.start + 1
        s = self.credit.scope
        auth.terms = Terms(s.credit_product, s.usage_product, s.aud_unit, s.rate_card,
                           self.credit.start, self.credit.end)
        auth.read_contract.return_value = dict(data=dict(self.provider.contract, credits=[]))
        auth.samuel_approved = d.decisions.samuel_approved
        auth.issuance_current = d.decisions.issuance_current
        auth.approval_still_valid = d.decisions.approval_still_valid
        journal = Awards(d.db, auth)
        auth.edit_once.side_effect = TimeoutError
        self.assertRaises(Pending, journal.send, self.award, approval)
        auth.read_contract.return_value = dict(data=self.provider.contract)
        host = DevHost(self.w, self.api, self.a, self.credit, self.order, staff_journal=journal)
        self.assertEqual(host.offer(), "offered")
        self.assertEqual(d.db.execute("SELECT grant_id FROM awards").fetchone()[0], s.grant_id)
        d.db.execute("UPDATE staff_decisions SET revoked=1")
        self.assertRaises(Pending, host.poll)
        self.a.launch_once.assert_not_called()
        auth.edit_once.assert_called_once()

    def test_staff_wrong_schedule(self):
        host = self.staff()
        self.provider.item.update(id=str(uuid4()))
        self.assertRaises(Pending, host.offer)
        self.api.call.assert_not_called()

    def test_staff_extra_balance(self):
        host = self.staff()
        self.provider.pages["/v1/contracts/customerBalances/list"]["data"].append(self.provider.credit)
        self.assertRaises(Pending, host.offer)
        self.api.call.assert_not_called()

    def test_host_and_combined_rounding(self):
        self.a.backup_ready.return_value = True
        self.selected = True
        h = self.host(3)
        self.assertEqual(h.offer(), "offered")
        self.assertEqual(self.quote["available_e8"], 3772250091)
        self.assertEqual(h.poll(), "started")
        self.assertIsNone(self.host(3).poll())
        self.a.launch_once.assert_called_once()
        self.assertEqual(self.w.db.execute("SELECT outstanding FROM holds").fetchone()[0], 52)
        self.assertEqual(self.a.backup_ready.call_count, 3)

    def test_selected_capability_lost_at_dispatch(self):
        self.a.backup_ready.side_effect = [True, True, False]
        self.selected = True
        h = self.host(3)
        h.offer()
        self.assertRaises(Held, h.poll)
        self.a.launch_once.assert_not_called()
        self.assertIsNone(h.poll())

    def test_optional_price_not_selected(self):
        self.a.backup_ready.return_value = True
        h = self.host(3)
        h.offer()
        self.assertEqual(h.poll(), "started")
        self.assertEqual(self.w.db.execute("SELECT outstanding FROM holds").fetchone()[0], 51)

    def test_default_off(self):
        self.assertRaises(Held, self.host(3).offer)
        self.api.call.assert_not_called()
        self.host().offer()
        self.assertIsNone(self.quote["backup_hourly_e8"])
        self.selected = True
        self.assertRaises(Held, self.host().poll)
        self.a.launch_once.assert_not_called()

    def test_wrong_writer_or_product(self):
        self.a.writer_verified.return_value = False
        self.assertRaises(Held, self.host)
        self.a.writer_verified.return_value = True
        self.a.compute_product_verified.return_value = False
        self.assertRaises(Held, self.host().offer)
        self.api.call.assert_not_called()

    def test_lost_provider_reply_is_never_replayed(self):
        self.a.launch_once.side_effect = TimeoutError()
        h = self.host()
        h.offer()
        self.assertRaises(TimeoutError, h.poll)
        self.assertIsNone(self.host().poll())
        self.a.launch_once.assert_called_once()
        self.assertEqual(self.w.db.execute("SELECT outstanding FROM holds").fetchone()[0], 51)
