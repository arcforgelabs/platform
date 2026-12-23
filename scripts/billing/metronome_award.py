"""Inactive Metronome contract credit adapter. No credential or network client."""
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from approved_credit import Award, need


HOUR = 3600000


def uuid(value):
    need(type(value) is str and str(UUID(value)) == value and UUID(value).int != 0)
    return value


def iso(ms):
    need(type(ms) is int and ms > 0 and ms % HOUR == 0)
    return datetime.fromtimestamp(ms // 1000, timezone.utc).strftime("%Y-%m-%dT%H:00:00Z")


def instant(value):
    time = datetime.fromisoformat(value.replace("Z", "+00:00"))
    need(time.tzinfo is not None and time.microsecond == 0)
    return int(time.timestamp()) * 1000


def aud_e8(value):
    # Require the authenticated decoder to preserve every decimal place.
    need(type(value) in (int, Decimal))
    n, d = Decimal(value).as_integer_ratio()
    need(0 <= n * 100000000 <= (2**53 - 1) * d and n * 100000000 % d == 0)
    return n * 100000000 // d


@dataclass(frozen=True)
class Terms:
    """From immutable gateway state for one approved award, in UTC ms."""
    credit_product: str
    usage_product: str
    aud_unit: str
    rate_card: str
    start: int
    end: int

    def check(self, award, now):
        need(type(award) is Award)
        award.validate()
        for value in (award.customer, award.contract, self.credit_product, self.usage_product,
                      self.aud_unit, self.rate_card):
            uuid(value)
        need(self.credit_product != self.usage_product)
        iso(self.start)
        iso(self.end)
        need(type(now) is int and self.start <= now < self.end)
        need(award.expires is None or self.end == award.expires)

    def add(self, award, now):
        self.check(award, now)
        # Same whole-AUD pricing unit as the Console, never AUD cents as dollars.
        amount = award.cents / 100
        need(aud_e8(Decimal(str(amount))) == award.cents * 1000000)
        return dict(customer_id=award.customer, contract_id=award.contract,
                    uniqueness_key=award.purchase, add_credits=[dict(
                        product_id=self.credit_product, name=award.purchase,
                        applicable_product_ids=[self.usage_product],
                        access_schedule=dict(access_type="SPEND", credit_type_id=self.aud_unit,
                            schedule_items=[dict(amount=amount, starting_at=iso(self.start),
                                                 ending_before=iso(self.end))]))])

    def contract(self, award, now, response):
        self.check(award, now)
        row = response["data"]
        need(row["customer_id"] == award.customer and row["id"] == award.contract
             and row["rate_card_id"] == self.rate_card and instant(row["starting_at"]) <= self.start)
        need(row.get("archived_at") is None and row.get("ending_before") is None)
        for field in ("customer_billing_provider_configuration", "prepaid_balance_threshold_configuration",
                      "spend_threshold_configuration"):
            need(row.get(field) is None)
        for field in ("billing_provider_configuration_schedule", "subscriptions", "recurring_commits",
                      "recurring_credits", "professional_services", "credit_type_conversion_schedules"):
            need(row.get(field, []) == [])
        need(row["scheduled_charges"] == [] and row["transitions"] == [] and row["commits"] == [])
        need(row["has_more"] == {"credits": False, "commits": False}
             and all(v is False for v in row["has_more"].values()))
        need(type(row["credits"]) is list)
        return row["credits"]

    def receipt(self, award, now, response):
        rows = self.contract(award, now, response)
        # A second balance needs explicit consumption-order reconciliation.
        need(len(rows) == 1)
        credit = rows[0]
        need(credit["type"] == "CREDIT" and credit["name"] == award.purchase
             and credit["contract"]["id"] == award.contract
             and credit["product"]["id"] == self.credit_product
             and credit["applicable_product_ids"] == [self.usage_product])
        for field in ("archived_at", "recurring_credit_id", "subscription_config",
                      "rolled_over_from", "hierarchy_configuration", "invoice_schedule"):
            need(credit.get(field) is None)
        need(credit.get("specifiers", []) == [] and credit.get("applicable_product_tags", []) == [])
        need(credit.get("applicable_contract_ids", []) in ([], [award.contract]))
        schedule = credit["access_schedule"]
        need(schedule["access_type"] == "SPEND" and schedule["credit_type"]["id"] == self.aud_unit)
        item, = schedule["schedule_items"]
        need(instant(item["starting_at"]) == self.start and instant(item["ending_before"]) == self.end)
        need(aud_e8(credit["balance"]) <= aud_e8(item["amount"]) == award.cents * 1000000)
        return uuid(credit["id"]), uuid(item["id"])

    def extend(self, award, now, response, *, expected_ids, new_end):
        """Plan only. Pin both IDs and prior terms. Never add a schedule item."""
        ids = self.receipt(award, now, response)
        need(ids == expected_ids and award.expires is None and new_end > self.end)
        return dict(customer_id=award.customer, contract_id=award.contract,
                    uniqueness_key=f"{award.purchase}_extend_{self.end}",
                    update_credits=[dict(credit_id=ids[0], access_schedule=dict(
                        update_schedule_items=[dict(id=ids[1], ending_before=iso(new_end))]))])


class ContractCredits:
    """Mixin for the approved_credit.Awards authority. Only Awards.send may call add_credit_once."""
    def _checked(self, award, now):
        terms = self.verified_terms(award)
        need(type(terms) is Terms)
        terms.check(award, now)
        need(self.exclusive_owner(award) is True and self.no_collection(award) is True
             and self.schedule_supported(award) is True)
        response = self.read_contract("/v2/contracts/get", dict(
            customer_id=award.customer, contract_id=award.contract, include_balance=True))
        return terms, response

    def add_credit_once(self, award):
        terms, response = self._checked(award, self.now_ms())
        now = self.now_ms()
        need(terms.contract(award, now, response) == [])
        need(now - terms.start < HOUR and self.unbilled_window_clear(award, terms.start) is True)
        payload = terms.add(award, self.now_ms())
        need(self.issuance_current(award) is True)
        self.edit_once("/v2/contracts/edit", payload)

    def verified_credit_id(self, award, now):
        terms, response = self._checked(award, now)
        return terms.receipt(award, self.now_ms(), response)[0]
