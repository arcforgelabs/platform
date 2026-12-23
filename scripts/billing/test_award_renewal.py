"""Durable synthetic journal with no external authority."""
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock

from approved_credit import Award, Awards, Pending
from award_renewal import Renewals
from metronome_award import HOUR, iso
from test_metronome_award import Fixture, key


class TestRenewal(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "journal.sqlite"
        self.f = Fixture()
        self.f.frozen_and_drained = Mock(return_value=True)
        self.f.renewal_approved = Mock(return_value=True)
        self.f.renewal_still_valid = Mock(return_value=True)
        self.f.original_schedule = Mock(return_value=(self.f.terms, (key(7), key(8))))
        self.a = Award("award_" + "a"*32, "c00001", key(1), key(2), 5000, "staff")
        self.ref = self.a.purchase
        self.item = dict(id=key(8), amount=50, starting_at=iso(2*HOUR), ending_before=iso(100*HOUR))
        self.credit = dict(id=key(7), product=dict(id=key(3)), contract=dict(id=key(2)),
                           name=self.ref, type="CREDIT", applicable_product_ids=[key(4)],
                           balance=Decimal("39.09"), access_schedule=dict(
                               credit_type=dict(id=key(5)), access_type="SPEND", schedule_items=[self.item]))
        self.open()
        self.f.edit_once.side_effect = lambda *_: self.f.read_contract.return_value["data"].update(
            credits=[self.credit])
        self.store.send(self.a, "issuance")
        self.f.edit_once = Mock(side_effect=self.apply)
        self.f.verified_terms = self.r.current_terms

    def open(self):
        self.db = sqlite3.connect(self.path, isolation_level=None)
        self.addCleanup(self.db.close)
        self.store = Awards(self.db, self.f)
        self.r = Renewals(self.store)

    def apply(self, path, payload):
        self.assertEqual(path, "/v2/contracts/edit")
        self.assertEqual(set(payload), {"customer_id", "contract_id", "uniqueness_key", "update_credits"})
        edit, = payload["update_credits"]
        self.assertEqual(edit["credit_id"], key(7))
        self.assertEqual(set(edit["access_schedule"]), {"update_schedule_items"})
        update, = edit["access_schedule"]["update_schedule_items"]
        self.assertEqual(set(update), {"id", "ending_before"})
        self.assertEqual(update["id"], self.item["id"])
        self.item.update(update)

    def test_revoked_or_unavailable_earlier_award_does_not_mask_due(self):
        first = "award_" + "0"*32
        raw, = self.db.execute("SELECT terms FROM awards WHERE purchase=?", (self.ref,)).fetchone()
        self.db.execute("INSERT INTO awards VALUES(?,?,?,?)",
                        (first, json.dumps(dict(json.loads(raw), purchase=first, account="c00002")),
                         "other", key(10)))
        self.f.approval_still_valid.side_effect = lambda ref, award: ref != "other"
        expected = [(first, None, True), (self.ref, 100*HOUR, False)]
        self.assertEqual(self.r.due(100*HOUR), expected)
        self.f.approval_still_valid.side_effect = None
        self.f.original_schedule.side_effect = [TimeoutError("private"), (self.f.terms, (key(7), key(8)))]
        self.assertEqual(self.r.due(100*HOUR), expected)
        self.f.edit_once.assert_not_called()

    def test_repeated_extensions_never_refill(self):
        self.assertEqual(self.r.due(100*HOUR), [(self.ref, 100*HOUR, False)])
        self.r.renew(self.ref, "decision1", 200*HOUR)
        self.assertEqual(self.r.due(100*HOUR), [])
        self.assertRaises(Pending, self.r.renew, self.ref, "decision1", 300*HOUR)
        self.r.renew(self.ref, "decision2", 300*HOUR)
        self.assertEqual(self.f.edit_once.call_count, 2)
        self.assertEqual(self.credit["balance"], Decimal("39.09"))
        self.assertEqual(self.r.current_terms(self.a).end, 300*HOUR)
        self.assertEqual(self.store.read(self.ref), (self.a, key(7)))

    def test_crash_after_provider_effect(self):
        def lost(*args):
            self.apply(*args)
            raise SystemExit()
        self.f.edit_once.side_effect = lost
        self.assertRaises(SystemExit, self.r.renew, self.ref, "decision1", 200*HOUR)
        self.db.close()
        self.open()
        self.assertEqual(self.r.due(5*HOUR), [(self.ref, 100*HOUR, True)])
        self.assertRaises(Pending, self.store.read, self.ref)
        self.assertRaises(Pending, self.r.renew, self.ref, "decision2", 300*HOUR)
        self.assertEqual(self.r.recover(self.ref).end, 200*HOUR)
        self.assertEqual(self.r.recover(self.ref).end, 200*HOUR)
        self.f.edit_once.assert_called_once()

    def test_ambiguous_or_changed_readback(self):
        self.f.edit_once.side_effect = TimeoutError
        self.assertRaises(Pending, self.r.renew, self.ref, "decision1", 200*HOUR)
        self.db.close()
        self.open()
        self.assertRaises(Pending, self.r.recover, self.ref)
        self.item.update(ending_before=iso(200*HOUR))
        self.credit.update(balance=50)
        self.assertRaises(Pending, self.r.recover, self.ref)
        self.credit.update(balance=Decimal("39.09"))
        self.item.update(id=key(9))
        self.assertRaises(Pending, self.r.recover, self.ref)
        self.assertRaises(Pending, self.r.renew, self.ref, "decision1", 200*HOUR)
        self.f.edit_once.assert_called_once()

    def test_stale_approval_after_claim(self):
        self.f.renewal_approved.side_effect = [True, False]
        self.assertRaises(Pending, self.r.renew, self.ref, "decision1", 200*HOUR)
        self.assertRaises(Pending, self.r.renew, self.ref, "decision2", 200*HOUR)
        self.assertRaises(Pending, self.r.recover, self.ref)
        self.f.edit_once.assert_not_called()

    def test_requires_freeze_and_active_access(self):
        self.f.frozen_and_drained.return_value = False
        self.assertRaises(Pending, self.r.renew, self.ref, "decision1", 200*HOUR)
        self.f.frozen_and_drained.return_value = True
        self.f.now_ms = lambda: 100*HOUR
        self.assertRaises(Pending, self.r.renew, self.ref, "decision1", 200*HOUR)
        self.f.edit_once.assert_not_called()
