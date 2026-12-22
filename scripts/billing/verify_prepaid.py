"""Read-only proof that a reservation belongs to a funded Metronome payer.

Server-side adapters supply authenticated snapshots, never client claims.
No checkout, credit creation, wallet change, event ingestion or inference.
Balances use integer 1e-8 AUD only after verifying the provider pricing unit.
"""
from dataclasses import dataclass
from copy import deepcopy
import re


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


def verify_grant(mapping, inventory, binding, at, readers):
    """Call under the wallet writer lock, with UTC ms. Any exception denies admission.

    Readers pin issuer and production tenant, reject redirects and verify
    immutable source revisions. Each exposes a strict, normalized projection.
    Preserve this proof with the reservation, not as authority for another hold.
    """
    def need(test):
        if not test:
            raise ValueError("prepaid grant not verified")

    def identifier(value):
        return type(value) is str and re.fullmatch(r"(?!sk-)[a-zA-Z0-9_-]{1,180}", value)

    need(type(at) is int and at > 0 and readers.authoritative_time(at) is True)
    account, project, key = (binding[k] for k in ("account", "project", "keyRef"))
    need(account != "c8g5zq" and binding["provider"] == "openai")
    need(type(project) is str and re.fullmatch(r"proj_[a-zA-Z0-9_-]{1,175}", project))
    need(readers.project_allowed(project) is True)
    owner = mapping.resolve_reservation(account, project, key, at // 1000, inventory)
    need(owner is not None and (owner.account,owner.project,owner.key_ref) == (account,project,key))
    payer = owner.payer
    need((payer.customer, payer.contract, payer.grant_id) ==
         (binding["customer"], binding["contract"], binding["grantId"]))
    need(all(identifier(binding[k]) for k in ("account","project","keyRef","customer","contract",
                                              "grantId","serviceAccountId","purchase")))
    need(all(type(binding[k]) is int and 0 < binding[k] <= 2**53 - 1 for k in ("version","revision")))
    # Authenticate runtime owner, revision, identity and enforcement of the
    # current non-frozen, exclusive grant under the same reservation lock.
    need(readers.active_version(dict(binding), at) is True)
    payment = deepcopy(readers.purchase(account, binding["purchase"]))
    grant = deepcopy(readers.metronome(payer.customer, payer.contract, payer.grant_id, at))
    for row in (payment, grant):
        need(row["verified"] is True and row["mode"] == "production" and row["currency"] == "AUD")
        need(all(row[k] == binding[k] for k in ("account","customer","contract","grantId","purchase")))
        need(identifier(row["evidence"]))
        need(type(row["observedAt"]) is int and type(row["expires"]) is int
             and 0 < row["observedAt"] <= at < row["expires"] <= 2**53 - 1)
    need(payment["paid"] is True and payment["disputed"] is False and payment["refunded"] is False)
    need(re.fullmatch(r"cs_live_[a-zA-Z0-9]+", payment["session"]))
    need(type(payment["creditCents"]) is int and payment["creditCents"] > 0)
    need(grant["type"] == "PREPAID" and grant["accessType"] == "SPEND"
         and grant["active"] is True and grant["voided"] is False and grant["archived"] is False)
    need(grant["exclusive"] is True and grant["alias"] == account)
    need(grant["metric"] == "shared_aud_usage" and grant["service"] == "ai"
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
    # The wallet checks remaining minus all other holds and unacknowledged
    # deductions at commit. No free balance is inferred from this proof.
    return GrantProof(account, project, key, binding["serviceAccountId"], payer.customer, payer.contract, payer.grant_id,
                      binding["purchase"], binding["version"], binding["revision"], at,
                      min(payment["expires"], grant["expires"]),
                      (payer.ownership_evidence, payer.payer_evidence, payment["evidence"], grant["evidence"]),
                      grant["remaining"], grant["observedAt"], grant["evidence"], tuple(sorted(reflected)))
