"""Offline projection checks. No provider, credential, payment or wallet writes."""
from copy import deepcopy
from decimal import Decimal
import unittest
from uuid import UUID

from approved_credit import Pending
from customer_credit import Scope, read_credit


def key(i):
    return str(UUID(int=i))


class CustomerCredit(unittest.TestCase):
    def setUp(self):
        self.scope = Scope(*(key(i) for i in range(1, 8)), account="c00001")
        unit = dict(id=key(6), name="AUD")
        start = "1970-01-01T01:00:00.000Z"
        end = "1970-01-01T03:00:00Z"
        self.customer = dict(id=key(1), ingest_aliases=["c00001"])
        self.contract = dict(customer_id=key(1), id=key(2), starting_at=start, rate_card_id=key(7),
                             usage_statement_schedule=dict(frequency="MONTHLY", billing_anchor_date=start),
                             commits=[], usage_filter=[], scheduled_charges=[], transitions=[])
        self.rate = dict(product_id=key(5), rate_card_id=key(7), starting_at=start,
                         entitled=True, list_rate=dict(rate_type="FLAT", price=2, credit_type=unit),
                         override_rate=dict(rate_type="FLAT", price=1, credit_type=unit))
        self.item = dict(id=key(8), starting_at=start, ending_before=end, amount=50)
        self.credit = dict(id=key(3), type="CREDIT", product=dict(id=key(4)),
                           applicable_contract_ids=[key(2)], applicable_product_ids=[key(5)],
                           access_schedule=dict(credit_type=unit, access_type="SPEND",
                                                schedule_items=[self.item]),
                           balance=Decimal("37.72250091"))
        self.pages = {
            "/v1/customers/" + key(1): dict(data=self.customer),
            "/v2/contracts/list": dict(data=[self.contract]),
            "/v1/contracts/getContractRateSchedule": dict(data=[self.rate], next_page=None),
            "/v1/contracts/customerBalances/list": dict(data=[self.credit], next_page=None),
        }
        self.calls = {}

    def read(self, path, payload):
        self.calls[path] = payload
        return self.pages[path]

    def check(self, at=7200001):
        return read_credit(self.read, self.scope, at)

    def test_offsets_and_fractional_boundaries(self):
        self.contract["starting_at"] = "1970-01-01T12:30:00.000000000+10:30"
        self.rate["starting_at"] = "1969-12-31T21:00:00-05:00"
        self.item.update(starting_at="1970-01-01T01:00:00.000000001Z",
                         ending_before="1970-01-01T03:00:00.123999999+00:00")
        self.contract["billing_provider_configuration_schedule"] = [
            dict(effective_at="1970-01-01T02:00:00+00:00", billing_provider_configuration=None)]
        result = self.check(7200000)
        self.assertEqual((result.start, result.end), (3600001, 10800123))
        self.assertRaises(Pending, self.check, 7199999)
        self.assertRaises(Pending, self.check, 10800123)
        self.assertEqual(self.check(10800122).valid_until, 10800123)
        del self.contract["billing_provider_configuration_schedule"]
        self.contract["starting_at"] = "1970-01-01T02:00:00.000000001Z"
        self.assertRaises(Pending, self.check, 7200000)
        self.check(7200001)

    def test_invalid_times(self):
        for suffix in ("", "-00:00", "+00:60", "+24:00", ".1234567890Z", "Z ", "+0000"):
            self.contract["starting_at"] = "1970-01-01T01:00:00" + suffix
            self.assertRaises(Pending, self.check)

    def test_normalized_exact_balance_and_override(self):
        receipt = self.check()
        self.assertEqual((receipt.grant_id, receipt.item_id), (key(3), key(8)))
        self.assertEqual((receipt.original_e8, receipt.remaining_e8), (5000000000, 3772250091))
        self.assertEqual((receipt.start, receipt.end), (3600000, 10800000))
        self.assertEqual(receipt.valid_until, receipt.end)
        self.assertEqual(self.calls["/v1/contracts/customerBalances/list"],
                         dict(customer_id=key(1), access_type="SPEND", include_contract_balances=True,
                              include_archived=False, exclude_zero_balances=False,
                              include_balance=True, covering_date="1970-01-01T02:00:00Z"))
        self.assertEqual(self.calls["/v1/contracts/getContractRateSchedule"]["selectors"],
                         [dict(product_id=key(5))])
        self.assertEqual(self.calls.keys(), self.pages.keys())
        self.credit.update(applicable_contract_ids=[], applicable_product_ids=[], balance=0)
        self.rate["list_rate"] = self.rate.pop("override_rate")
        self.assertEqual(self.check(3600000).remaining_e8, 0)
        for t in (3599999, 10800000):
            self.assertRaises(Pending, self.check, t)

    def test_cache_ends_at_first_boundary_without_changing_pinned_item(self):
        self.contract["ending_before"] = "1970-01-01T02:00:30Z"
        self.assertEqual(self.check().valid_until, 7230000)
        self.rate["ending_before"] = "1970-01-01T02:00:15Z"
        receipt = self.check()
        self.assertEqual((receipt.valid_until, receipt.end), (7215000, 10800000))
        self.assertRaises(Pending, self.check, 7215000)
        self.assertRaises(Pending, self.check, 7230000)

    def test_contract_enables_base_product_without_repricing(self):
        self.contract["overrides"] = [dict(product=dict(id=key(5)), entitled=True)]
        self.rate["list_rate"] = self.rate.pop("override_rate")
        self.assertEqual(self.check().remaining_e8, 3772250091)
        self.rate["entitled"] = False
        self.assertRaises(Pending, self.check)
        self.pages["/v1/contracts/getContractRateSchedule"]["data"] = []
        self.assertRaises(Pending, self.check)

    def test_scope_and_eligibility(self):
        for row, changes in [
            (self.customer, dict(ingest_aliases=["c00002"], id=key(12))),
            (self.contract, dict(customer_id=key(9), id=key(9), commits=[{}], credits=[{}],
                                 scheduled_charges=[{}], customer_billing_provider_configuration={},
                                 prepaid_balance_threshold_configuration={}, usage_filter={}, minimum_config={})),
            (self.contract["usage_statement_schedule"], dict(frequency="ANNUAL", minimum_config={})),
            (self.rate, dict(entitled=False, product_id=key(9), rate_card_id=key(9),
                             billing_frequency="WEEKLY", minimum_config={})),
            (self.rate["override_rate"], dict(price=2, rate_type="PERCENTAGE",
                                              credit_type=dict(id=key(6), name="AUD (cents)"))),
            (self.credit, dict(type="PREPAID", id=key(9), contract=dict(id=key(2)), invoice_schedule={},
                               product=dict(id=key(9)), applicable_contract_ids=[key(9)],
                               applicable_product_ids=[key(9)], specifiers=[{}], archived_at="past")),
            (self.credit["access_schedule"], dict(access_type="QUANTITY", schedule_items=[self.item]*2)),
        ]:
            for field, value in changes.items():
                with self.subTest(field=field):
                    before = dict(row)
                    row[field] = value
                    self.assertRaises(Pending, self.check)
                    row.clear()
                    row.update(before)

    def test_ambiguous_or_missing(self):
        contracts = self.pages["/v2/contracts/list"]
        for cursor in ("more", "", False):
            contracts.update(cursor=cursor)
            self.assertRaises(Pending, self.check)
        contracts.update(cursor=None)
        self.assertEqual(self.check().original_e8, 5000000000)
        for page in list(self.pages.values())[1:]:
            page.update(next_page="more")
            self.assertRaises(Pending, self.check)
            page.update(next_page=None)
            page["data"].append(deepcopy(page["data"][0]))
            self.assertRaises(Pending, self.check)
            page["data"].pop()
        for value in (True, 50.0, -1, 51, Decimal("0.000000001"), None):
            self.credit["balance"] = value
            self.assertRaises(Pending, self.check)
        del self.credit["balance"]
        self.assertRaises(Pending, self.check)

    def test_redacted_errors(self):
        def fail(*args):
            raise ValueError("private")
        with self.assertRaises(Pending) as exc:
            read_credit(fail, self.scope, 7200001)
        self.assertIsNone(exc.exception.__context__)
        self.assertNotIn("private", str(exc.exception))
