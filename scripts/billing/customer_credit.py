"""Read-only discovery of one customer-level free SPEND credit.

The caller supplies a trusted production reader and server-pinned scope.
Use uncached, bounded JSON, Decimal fractions, unique keys, no redirects,
and authenticated responses from api.metronome.com. None means GET, otherwise
POST. Verify the whole-AUD ID against /v1/credit-types/list and the shared
usage catalogue before constructing Scope. Recheck external no-collection,
owner, approval and observation freshness separately before wallet admission.
No user or provider payload may be passed as the scope.

https://docs.metronome.com/api-reference/credits-and-commits/list-balances
https://docs.metronome.com/api-reference/contracts/list-customer-contracts-v2
https://docs.metronome.com/api-reference/contracts/get-the-rate-schedule-for-a-contract
https://docs.metronome.com/guides/pricing-packaging/apply-credits-and-commits/create-a-pre-paid-commit
"""
from dataclasses import astuple, dataclass
from datetime import datetime, timezone
import re

from approved_credit import Pending, need
from metronome_award import aud_e8, uuid


@dataclass(frozen=True, repr=False)
class Scope:
    customer: str
    contract: str
    grant_id: str
    credit_product: str
    usage_product: str
    aud_unit: str
    rate_card: str
    account: str


@dataclass(frozen=True, repr=False)
class Credit:
    grant_id: str
    item_id: str
    original_e8: int
    remaining_e8: int
    start: int
    end: int
    valid_until: int


def _one(page, *, cursor=True):
    # No merging pages or choosing a winner among overlapping balances.
    need(page.get("cursor") is None and page.get("next_page") is None
         and (not cursor or "next_page" in page))
    rows = page["data"]
    need(type(rows) is list and len(rows) == 1)
    return rows[0]


def _instant(value):
    """Integer UTC nanoseconds. Reject ambiguous offsets and invalid dates."""
    need(type(value) is str)
    match = re.fullmatch(
        r"([0-9]{4}-[0-9]{2}-[0-9]{2})[Tt]([0-9]{2}:[0-9]{2}:[0-9]{2})"
        r"(?:\.([0-9]{1,9}))?([Zz]|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", value)
    need(match and match[4] != "-00:00")
    zone = "+00:00" if match[4] in ("Z", "z") else match[4]
    stamp = datetime.fromisoformat(match[1] + "T" + match[2] + zone)
    delta = stamp.astimezone(timezone.utc) - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (delta.days * 86400 + delta.seconds) * 10**9 + int((match[3] or "").ljust(9, "0"))


def _active(row, now, stage, prefix, *, finite=False):
    stage(prefix + "_MISSING")
    need(row.get("starting_at") is not None and (not finite or row.get("ending_before") is not None))
    stage(prefix + "_PARSE")
    start = _instant(row["starting_at"])
    end = row.get("ending_before")
    end = None if end is None else _instant(end)
    stage(prefix + "_START")
    need(start <= now * 10**6)
    stage(prefix + "_END")
    # Only accept a full millisecond before expiry. Round stored limits inward.
    need(end is None or now < end // 10**6)
    stage(prefix)
    return start


def _unit(row, scope):
    # Metronome uses cents for USD, whole units for AUD.
    unit = row["credit_type"]
    need(unit["id"] == scope.aud_unit and unit["name"] in ("AUD", "AUD (dollars)"))


def _contract(row, scope, now, stage):
    stage("CONTRACT_ID")
    need(row["id"] == scope.contract and row["customer_id"] == scope.customer
         and row["rate_card_id"] == scope.rate_card)
    stage("CONTRACT_WINDOW")
    start = _active(row, now, stage, "CONTRACT")
    stage("CONTRACT_FREQUENCY")
    need(row["usage_statement_schedule"]["frequency"] == "MONTHLY")
    stage("CONTRACT_COLLECTION")
    need(row["usage_statement_schedule"].get("minimum_config") is None)
    for key in ("archived_at", "customer_billing_provider_configuration", "hierarchy_configuration", "minimum_config",
                "prepaid_balance_threshold_configuration", "spend_threshold_configuration"):
        need(row.get(key) is None)
    # A v2 schedule may explicitly record no billing provider. Require a
    # single open interval and explicit null, never infer it from missing data.
    schedule = row.get("billing_provider_configuration_schedule")
    if schedule not in (None, []):
        need(type(schedule) is list and len(schedule) == 1)
        entry = schedule[0]
        need(type(entry) is dict and set(entry) <= {
            "billing_provider_configuration", "effective_at", "effective_until"})
        need(entry["billing_provider_configuration"] is None and entry.get("effective_until") is None)
        need(start <= _instant(entry["effective_at"]) <= now * 10**6)
    stage("CONTRACT_CHARGES")
    for key in ("commits", "usage_filter", "scheduled_charges", "transitions"):
        need(row[key] == [])
    for key in ("credits", "discounts", "subscriptions", "recurring_commits", "recurring_credits", "professional_services",
                "credit_type_conversion_schedules"):
        need(row.get(key) in (None, []))
    stage("CONTRACT_MORE")
    need(all(v is False for v in row.get("has_more", {}).values()))


def _rate(row, scope, now, stage):
    # Effective entitlement matters even if the base card disables the product.
    need(row["product_id"] == scope.usage_product and row["rate_card_id"] == scope.rate_card
         and row["entitled"] is True and row.get("pricing_group_values") in (None, {}))
    _active(row, now, stage, "RATE")
    rate = row["list_rate"] if row.get("override_rate") is None else row["override_rate"]
    need(row.get("billing_frequency", "MONTHLY") == "MONTHLY")
    need(row.get("minimum_config") is None and rate.get("minimum_config") is None)
    _unit(rate, scope)
    need(rate["rate_type"] == "FLAT" and rate.get("tiers") in (None, [])
         and rate.get("pricing_group_values") in (None, {}) and aud_e8(rate["price"]) == 100000000)


def _credit(row, scope, now, contract, rate, stage):
    need(row["type"] == "CREDIT" and row["id"] == scope.grant_id and row.get("rate_type", "LIST_RATE") == "LIST_RATE"
         and row["product"]["id"] == scope.credit_product
         and row.get("customer_id", scope.customer) == scope.customer)
    for key in ("contract", "contract_id", "archived_at", "voided_at", "invoice_schedule",
                "recurring_credit_id", "rolled_over_from", "hierarchy_configuration",
                "subscription_config"):
        need(row.get(key) is None)
    need(row.get("applicable_contract_ids") in (None, [], [scope.contract])
         and row.get("applicable_product_ids") in (None, [], [scope.usage_product])
         and row.get("applicable_product_tags") in (None, []) and row.get("specifiers") in (None, []))
    schedule = row["access_schedule"]
    # The request filters SPEND explicitly. Some responses omit access_type.
    need(schedule.get("access_type", "SPEND") == "SPEND" and row.get("access_type", "SPEND") == "SPEND")
    _unit(schedule, scope)
    items = schedule["schedule_items"]
    need(type(items) is list and len(items) == 1)
    item = items[0]
    start = (_active(item, now, stage, "BALANCE", finite=True) + 999999) // 10**6
    end = _instant(item["ending_before"]) // 10**6
    original, remaining = aud_e8(item["amount"]), aud_e8(row["balance"])
    need(original > 0 and original % 1000000 == 0 and remaining <= original)
    # Preserve the original credit schedule for the issuance pin. Never keep
    # a cached observation past the first contract or rate boundary.
    limits = [_instant(r["ending_before"]) // 10**6 for r in (contract, rate) if r.get("ending_before") is not None]
    return Credit(scope.grant_id, uuid(item["id"]), original, remaining, start, end, min([end, *limits]))


def read_credit(read, scope, now_ms, *, stage=lambda _: None):
    """UTC milliseconds. Any failure is unavailable, never an inferred zero."""
    try:
        need(type(scope) is Scope and type(now_ms) is int and now_ms > 0)
        need(re.fullmatch("c[0-9a-hjkmnp-tv-z]{5}", scope.account) and scope.account != "c8g5zq")
        ids = astuple(scope)[:-1]
        need(len(set(ids)) == len(ids) and all(uuid(value) for value in ids))
        at = datetime.fromtimestamp(now_ms // 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        customer = read("/v1/customers/" + scope.customer, None)["data"]
        need(customer["id"] == scope.customer and customer["ingest_aliases"] == [scope.account]
             and customer.get("archived_at") is None)
        page = read("/v2/contracts/list", dict(customer_id=scope.customer,
                                                covering_date=at, include_archived=False))
        stage("CONTRACT_ENVELOPE")
        contract = _one(page, cursor=False)
        _contract(contract, scope, now_ms, stage)
        rate = _one(read("/v1/contracts/getContractRateSchedule", dict(customer_id=scope.customer,
                    contract_id=scope.contract, at=at, selectors=[dict(product_id=scope.usage_product)])), cursor=False)
        _rate(rate, scope, now_ms, stage)
        balance = _one(read("/v1/contracts/customerBalances/list", dict(customer_id=scope.customer,
                       covering_date=at, access_type="SPEND", include_contract_balances=True,
                       include_archived=False, exclude_zero_balances=False, include_balance=True)))
        return _credit(balance, scope, now_ms, contract, rate, stage)
    except Exception:
        pass
    raise Pending("customer credit unavailable")
