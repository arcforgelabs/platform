"""Read-only proof that a reservation belongs to a funded Metronome payer.

Server-side adapters supply authenticated snapshots, never client claims.
No checkout, credit creation, wallet change, event ingestion or inference.
Balances use integer 1e-8 AUD only after verifying the provider pricing unit.
"""
from dataclasses import dataclass
from copy import deepcopy
import re
import approved_credit


@dataclass(frozen=True, repr=False)
class GrantProof:
    account: str
    project: str
    key_ref: str
    service_account_id: str
    customer: str
    contract: str
    grant_id: str
    purchase: str
    version: int
    revision: int
    at: int
    expires: int
    evidence: tuple[str, ...]
    remaining_e8: int
    observed_at: int
    balance_evidence: str
    reflected_ids: tuple[str, ...]


@dataclass(frozen=True, repr=False)
class ResourceProof:
    account: str
    customer: str
    contract: str
    grant_id: str
    purchase: str
    service: str
    provider: str
    tenant: str
    resource: str
    revision: int
    at: int
    expires: int
    evidence: tuple[str, ...]
    remaining_e8: int
    observed_at: int
    balance_evidence: str
    reflected_ids: tuple[str, ...]


RESOURCE_TYPES = {"compute": ("vultr", "instance"), "storage": ("cloudflare", "r2_bucket"),
                  "access": ("cloudflare", "access_seat")}


def verify_grant(mapping, inventory, binding, at, readers, *, service="ai", resource=None):
    """Call under the wallet writer lock, with UTC ms. Any exception denies admission.

    Readers pin issuer and production tenant, reject redirects and verify
    immutable source revisions. Each exposes a strict, normalized projection.
    Preserve this proof with the reservation, not as authority for another hold.
    """
    need(type(at) is int and at > 0 and readers.authoritative_time(at) is True)
    account = binding["account"]
    need(account != "c8g5zq")
    common = {"account", "customer", "contract", "grantId", "purchase"}
    need(all(identifier(binding[k]) for k in common))
    need(type(binding["revision"]) is int and 0 < binding["revision"] <= 2**53 - 1)
    if service == "ai":
        project, key = binding["project"], binding["keyRef"]
        need(binding["provider"] == "openai" and resource is None)
        need(type(project) is str and re.fullmatch(r"proj_[a-zA-Z0-9_-]{1,175}", project))
        need(identifier(key) and identifier(binding["serviceAccountId"]))
        need(type(binding["version"]) is int and 0 < binding["version"] <= 2**53 - 1)
        need(readers.project_allowed(project) is True)
        owner = mapping.resolve_reservation(account, project, key, at // 1000, inventory)
        need(owner is not None and (owner.account,owner.project,owner.key_ref) == (account,project,key))
        payer = owner.payer
        need(readers.active_version(dict(binding), at) is True)
    else:
        need(service in RESOURCE_TYPES and set(binding) == common | {"tenant", "revision"})
        provider, kind = RESOURCE_TYPES[service]
        target = mapping.Resource(provider, binding["tenant"], kind, resource)
        second = at // 1000
        need(inventory.coverage.end == second + 1)
        payer = mapping.resolve(account, target, mapping.Period(second, second + 1), inventory)
        need(payer is not None and readers.resource_active(dict(binding), target, at) is True)
    need((payer.customer, payer.contract, payer.grant_id) ==
         (binding["customer"], binding["contract"], binding["grantId"]))
    payment, grant, expires, reflected, _ = _purchase_balance(binding, payer, at, readers, service)
    # The wallet checks remaining minus all other holds and unacknowledged
    # deductions at commit. No free balance is inferred from this proof.
    if service != "ai":
        return ResourceProof(account, payer.customer, payer.contract, payer.grant_id, binding["purchase"],
                             service, provider, target.tenant, target.resource_id, binding["revision"], at,
                             expires,
                             (payer.ownership_evidence, payer.payer_evidence, payment["evidence"], grant["evidence"]),
                             grant["remaining"], grant["observedAt"], grant["evidence"], tuple(sorted(reflected)))
    return GrantProof(account, project, key, binding["serviceAccountId"], payer.customer, payer.contract, payer.grant_id,
                      binding["purchase"], binding["version"], binding["revision"], at,
                      expires,
                      (payer.ownership_evidence, payer.payer_evidence, payment["evidence"], grant["evidence"]),
                      grant["remaining"], grant["observedAt"], grant["evidence"], tuple(sorted(reflected)))


def need(test):
    if not test:
        raise ValueError("prepaid grant not verified")

def identifier(value):
    return type(value) is str and re.fullmatch(r"(?!sk-)[a-zA-Z0-9_-]{1,180}", value)


def _purchase_balance(binding, payer, at, readers, service):
    account = binding["account"]
    payment = deepcopy(readers.purchase(account, binding["purchase"]))
    grant = deepcopy(readers.metronome(payer.customer, payer.contract, payer.grant_id, at, service=service))
    for row in (payment, grant):
        need(row["verified"] is True and row["mode"] == "production" and row["currency"] == "AUD")
        need(all(row[k] == binding[k] for k in ("account","customer","contract","grantId","purchase")))
        need(identifier(row["evidence"]))
        need(type(row["observedAt"]) is int and type(row["expires"]) is int
             and 0 < row["observedAt"] <= at < row["expires"] <= 2**53 - 1)
    need(type(payment["creditCents"]) is int and payment["creditCents"] > 0)
    expires = min(payment["expires"], grant["expires"])
    award_end = None
    if binding["purchase"].startswith("award_"):
        need(payment.get("source") == "credit" and "session" not in payment and "paid" not in payment)
        need(grant["type"] == "CREDIT")
        award = approved_credit.verified_award(readers.awards, payment, payment["creditCents"])
        award_end = award.expires
        if award.expires is not None:
            expires = min(expires, award.expires)
            need(at < expires)
    else:
        need(payment.get("source", "stripe") == "stripe" and grant["type"] == "PREPAID")
        need(payment["paid"] is True and payment["disputed"] is False and payment["refunded"] is False)
        need(re.fullmatch(r"cs_live_[a-zA-Z0-9]+", payment["session"]))
    need(grant["accessType"] == "SPEND"
         and grant["active"] is True and grant["voided"] is False and grant["archived"] is False)
    need(grant["exclusive"] is True and grant["alias"] == account)
    need(grant["metric"] == "shared_aud_usage" and grant["service"] == service
         and grant["aggregation"] == "SUM" and grant["property"] == "amount_aud_1e8"
         and grant["group"] == "service" and grant["rounding"] is None)
    need(grant["operation"] in ("divide","DIVIDE") and type(grant["divisor"]) is int
         and grant["divisor"] == 100_000_000 and type(grant["unitRate"]) is int
         and grant["unitRate"] == 1 and grant["eligible"] is True)
    need(readers.rate_and_unit_verified(deepcopy(grant), at) is True)
    need(type(grant["original"]) is int and grant["original"] == payment["creditCents"] * 1_000_000)
    need(type(grant["remaining"]) is int and 0 <= grant["remaining"] <= grant["original"] <= 2**53 - 1)
    # Only confirmed deductions in this exact balance observation can
    # release locally reserved spend. No matching by time or amount.
    reflected = grant["reflectedIds"]
    need(type(reflected) in (tuple, list) and all(identifier(item) for item in reflected))
    need(len(set(reflected)) == len(reflected))
    need(readers.snapshot_verified(deepcopy(grant), dict(binding), at) is True)
    return payment, grant, expires, reflected, award_end
