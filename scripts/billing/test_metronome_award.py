"""Synthetic contract only. No credentials, provider calls or spend."""
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
import sqlite3
import unittest
from unittest.mock import Mock
from uuid import UUID

from approved_credit import Award, Awards, Pending
from metronome_award import ContractCredits, HOUR, Terms, iso


def key(n):
    return str(UUID(int=n))


class Fixture(ContractCredits):
    def __init__(self):
        self.now_ms = lambda: 2 * HOUR + 1
        self.terms = Terms(key(3), key(4), key(5), key(6), 2 * HOUR, 100 * HOUR)
        self.verified_terms = lambda award: self.terms
        self.read_contract = Mock(return_value=dict(data=dict(
            id=key(2), customer_id=key(1), rate_card_id=key(6), starting_at=iso(HOUR),
            scheduled_charges=[], transitions=[], commits=[], credits=[],
            has_more=dict(credits=False, commits=False))))
        self.edit_once = Mock()
        for check in ("exclusive_owner", "samuel_approved", "approval_still_valid",
                      "no_collection", "schedule_supported", "unbilled_window_clear", "issuance_current"):
            setattr(self, check, Mock(return_value=True))


class TestAward(unittest.TestCase):
    def setUp(self):
        db = sqlite3.connect(":memory:", isolation_level=None)
        self.addCleanup(db.close)
        self.f = Fixture()
        self.store = Awards(db, self.f)
        self.a = Award("award_" + "f"*32, "c00001", key(1), key(2), 5000, "staff")
        self.data = self.f.read_contract.return_value["data"]
        self.credit = dict(id=key(7), name=self.a.purchase, type="CREDIT", contract=dict(id=key(2)),
                           product=dict(id=key(3)), applicable_product_ids=[key(4)], balance=Decimal("49.994"),
                           access_schedule=dict(access_type="SPEND", credit_type=dict(id=key(5)),
                                schedule_items=[dict(id=key(8), starting_at=iso(2*HOUR),
                                                     ending_before=iso(100*HOUR), amount=50)]))

    def test_unknown_response_readback(self):
        self.f.edit_once.side_effect = TimeoutError
        self.assertRaises(Pending, self.store.send, self.a, "approved")
        path, payload = self.f.edit_once.call_args.args
        self.assertEqual(path, "/v2/contracts/edit")
        self.assertEqual(set(payload), {"customer_id", "contract_id", "uniqueness_key", "add_credits"})
        self.assertEqual(payload["uniqueness_key"], self.a.purchase)
        credit, = payload["add_credits"]
        self.assertEqual(credit["applicable_product_ids"], [key(4)])
        self.assertEqual(credit["access_schedule"]["schedule_items"][0]["amount"], 50)
        self.data["credits"] = [self.credit]
        self.assertEqual(self.store.read(self.a.purchase), (self.a, key(7)))
        self.assertRaises(Pending, self.store.send, self.a, "approved")
        self.f.edit_once.assert_called_once()

    def test_no_collection_and_complete_scope(self):
        clean = deepcopy(self.data)
        for field, value in (("customer_billing_provider_configuration", {}),
                             ("prepaid_balance_threshold_configuration", {}),
                             ("scheduled_charges", [{}]), ("customer_id", key(9)),
                             ("has_more", dict(credits=True, commits=False)), ("commits", [{}])):
            self.data[field] = value
            self.assertRaises(Pending, self.f.add_credit_once, self.a)
            self.data.clear()
            self.data.update(clean)
        self.f.unbilled_window_clear.return_value = False
        self.assertRaises(Pending, self.f.add_credit_once, self.a)
        self.f.edit_once.assert_not_called()

    def test_inconsistent_readback(self):
        for change in (dict(type="PREPAID"), dict(name="other"), dict(balance=True),
                       dict(balance=51), dict(applicable_product_ids=[]), dict(contract=dict(id=key(9)))):
            self.data["credits"] = [dict(self.credit, **change)]
            self.assertRaises(Pending, self.f.verified_credit_id, self.a, self.f.now_ms())
        self.data["credits"] = [self.credit, self.credit]
        self.assertRaises(Pending, self.f.verified_credit_id, self.a, self.f.now_ms())

    def test_expired_approval_after_preflight(self):
        def expire(*args):
            self.f.issuance_current.return_value = False
            return True
        self.f.unbilled_window_clear.side_effect = expire
        self.assertRaises(Pending, self.store.send, self.a, "approved")
        self.f.issuance_current.assert_called_once_with(self.a)
        self.f.edit_once.assert_not_called()

    def test_extend_without_new_money(self):
        self.data["credits"] = [self.credit]
        args = (self.f.now_ms(), self.f.read_contract.return_value)
        terms = self.f.terms
        options = dict(expected_ids=(key(7), key(8)), new_end=200*HOUR)
        edit = terms.extend(self.a, *args, **options)
        self.assertNotIn("add_credits", edit)
        self.assertEqual(edit["update_credits"], [dict(credit_id=key(7), access_schedule=dict(
            update_schedule_items=[dict(id=key(8), ending_before=iso(200*HOUR))]))])
        self.assertRaises(Pending, terms.extend, replace(self.a, expires=terms.end), *args, **options)
        self.assertRaises(Pending, terms.extend, self.a, *args, **dict(options, expected_ids=(key(7), key(9))))
        self.assertRaises(Pending, terms.extend, self.a, terms.end, args[1], **options)
