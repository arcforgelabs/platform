"""Real manual funding projections, private SQLite writer and fixture APIs."""
from dataclasses import replace
import hmac
import unittest
from unittest.mock import Mock
from uuid import UUID, uuid4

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
        if method == "GET":
            return dict(intent=dict(self.quote, agent_name="Dev", backups=self.selected,
                                    requested_ms=funding.NOW, state="requested"))
        if url.endswith("/quote"):
            self.quote = body
            return dict(order_id=body["order_id"], quote_id=body["quote_id"], state="offered")
        return dict(body, state="claimed")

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
