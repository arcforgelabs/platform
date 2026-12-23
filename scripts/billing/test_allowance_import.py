"""Synthetic local edge through real funding, usage, freeze and day settlement."""
from copy import deepcopy
import unittest

import edge_allowance
from allowance_import import import_call, Held
from prepaid_wallet import Wallet
import test_prepaid_ticket as fixtures
from test_router_runtime import sign


class Imports(unittest.TestCase):
    def setUp(self):
        f = self.f = fixtures.TicketProof("test_durable_binding_and_one_signature")
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.auth, self.w = f.authority, f.a.w
        self.auth.allowance_verified.return_value = True
        self.auth.terminal_verified.return_value = True
        self.auth.slot_verified.return_value = True
        self.auth.authenticate_close.side_effect = deepcopy
        self.auth.authenticate_import.side_effect = deepcopy
        self.auth.authenticated_observation.side_effect = lambda p: sign(dict(p["event"], nonce="usage"))
        self.terms = {k: f.q[k] for k in ("policy", "resource", "model", "priceId", "expires",
                                           "ceilingMicros", "maximumE8")}
        self.terms.update(generation="one", credentialId="box_b00001_key",
                          policy="box_b00001", resource="b00001", maxInputBytes=1024, maxOutputTokens=20, calls=2)
        self.pool = edge_allowance.issue(self.w, f.a.job, 1, self.terms, self.auth)["allowance"]["allowanceId"]

    def slot(self, i=1, held=False):
        rid = f"allow_{self.pool}_{i}"
        event = self.f.a.f.event(self.f.a.job)
        del event["nonce"]
        event.update(policy="box_b00001", resource="b00001", requestId=f"request{i}", reservationId=rid, generationId=f"generation{i}")
        receipt = dict(status="observed", event=event, sha256="f"*64, providerRequest=f"req_{i}")
        return dict(allowanceId=self.pool, slot=i, reservationId=rid, requestId=event["requestId"],
                    at=event["at"], sha256=receipt["sha256"], receipt={"status": "held"} if held else receipt)

    def take(self, slot):
        return import_call(self.w, self.auth, slot)

    def close(self, count):
        return edge_allowance.close(self.w, self.auth, dict(allowanceId=self.pool, closed=True, consumed=count))

    def totals(self):
        return tuple(self.w.db.execute("SELECT sum(outstanding),sum(micros),count(*) FROM holds").fetchone())

    def test_held_slot_cannot_skip_importer(self):
        self.take(self.slot(held=True))
        direct = sign(dict(self.slot()["receipt"]["event"], nonce="usage"))
        self.assertRaises(Held, self.w.runtime.record_usage, direct)
        self.assertTrue(self.take(self.slot()))

    def test_import_then_daily_actual(self):
        self.assertTrue(self.take(self.slot()))
        self.assertEqual(self.totals(), (74100, 494, 2))
        self.assertEqual(self.w.available_e8(self.f.a.job, 1, "ai"), 25900)
        self.assertRaises(Held, self.w.runtime.usage_day, self.f.case.project, self.f.case.key, 86400000)
        self.assertTrue(self.close(1))
        self.assertEqual(self.totals(), (37050, 247, 2))
        self.assertTrue(self.f.case.close())
        self.assertFalse(self.take(self.slot()))
        self.assertFalse(self.f.case.close())
        self.assertEqual(self.totals(), (15000, 100, 3))
        self.assertEqual(self.w.db.execute("SELECT count(*) FROM prepaid_outbox").fetchone()[0], 1)

    def test_held_persists_through_restart_then_late_observation(self):
        self.assertTrue(self.take(self.slot(held=True)))
        self.assertFalse(self.take(self.slot(held=True)))
        self.assertTrue(self.close(1))
        self.f.a.f.restart()
        self.w = Wallet(self.f.a.f.runtime, self.f.a.r)
        self.w.readers.now_ms.return_value += 60000
        self.assertRaises(Held, self.w.runtime.usage_day, self.f.case.project, self.f.case.key, 86400000)
        self.assertRaises(Held, self.take, self.slot(2))
        self.assertEqual(self.totals(), (37050, 247, 2))
        self.assertTrue(self.take(self.slot()))
        self.assertFalse(self.take(self.slot()))
        self.assertRaises(Held, self.take, self.slot(held=True))
        self.assertEqual(self.totals(), (37050, 247, 2))

    def test_rollback_on_mutation_or_conflicting_receipt(self):
        for change in (dict(customer="other"), dict(version=True), dict(cached=999), dict(output=21)):
            slot = self.slot()
            slot["receipt"]["event"].update(change)
            self.assertRaises(Held, self.take, slot)
            self.assertEqual(self.totals(), (74100, 494, 1))
        self.assertTrue(self.take(self.slot()))
        second = self.slot(2)
        second["receipt"]["providerRequest"] = "req_1"
        self.assertRaises(Held, self.take, second)
        self.assertEqual(self.totals(), (74100, 494, 2))
        self.assertTrue(self.take(self.slot(2)))
        self.assertTrue(self.close(2))
        self.assertEqual(self.totals(), (74100, 494, 3))

    def test_frozen_import_requires_original_terms(self):
        self.w.db.execute("UPDATE tenants SET frozen=1")
        self.w.readers.now_ms.return_value += 60000
        for change in (dict(slot=True), dict(slot=3), dict(at=self.terms["expires"]),
                       dict(at=5), dict(sha256="altered"), dict(reservationId="other")):
            self.assertRaises(Held, self.take, dict(self.slot(), **change))
        self.assertTrue(self.take(self.slot(2)))
        self.assertRaises(Held, self.close, 1)
        self.assertTrue(self.take(self.slot(1)))
        self.assertTrue(self.close(2))

    def test_same_external_request_cannot_be_claimed_again(self):
        self.take(self.slot())
        self.close(1)
        self.assertRaises(Held, self.f.t.reserve, *self.f.args)
        self.assertRaises(Held, self.w.settle, dict(self.f.a.cost, reservationId=self.slot()["reservationId"]))

    def test_held_upgrade_must_match_operation(self):
        self.take(self.slot(held=True))
        altered = self.slot()
        altered["sha256"] = altered["receipt"]["sha256"] = "e"*64
        self.assertRaises(Held, self.take, altered)
        self.auth.authenticated_observation.side_effect = lambda p: sign(dict(p["event"], output=5, nonce="usage"))
        self.assertRaises(Held, self.take, self.slot())
        self.assertIsNone(self.w.db.execute("SELECT usage FROM calls").fetchone()[0])
        self.assertEqual(self.totals(), (74100, 494, 2))

    def test_provider_id_already_owned_by_bridge_rolls_back_whole_import(self):
        self.w.db.execute("INSERT INTO bridge_observations VALUES('direct','req_1','prior')")
        self.assertRaises(Held, self.take, self.slot())
        self.assertEqual(self.totals(), (74100, 494, 1))
        for table in ("claims", "calls", "edge_imports", "prepaid_operations"):
            self.assertEqual(self.w.db.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 0)
        self.assertRaises(Held, self.close, 1)
