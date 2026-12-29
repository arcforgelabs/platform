"""Read existing production customer credits without writing awards or checkout rows.

Use one snapshot per organisation. Refresh outside the wallet transaction.
The private reader must pin the original terms and validate the live catalogue,
account ownership, absence of collection and exclusive sender. Never derive
the expected terms from an untrusted request or the incoming balance itself.
"""
from dataclasses import asdict, dataclass
from hashlib import sha256
from uuid import UUID

from approved_credit import Award, need
from customer_credit import read_credit, Scope
from router_runtime import canonical


@dataclass(frozen=True)
class Pin:
    scope: Scope
    item_id: str
    cents: int
    start: int
    end: int
    reason: str
    project: str


class ManualFunding:
    """Implements purchases, award readback and credit snapshots for one payer."""

    def __init__(self, authority, pin):
        self.auth, self.pin = authority, pin
        self.current = None

    @property
    def awards(self):
        return self

    def _owner_receipt(self):
        # The existing manual grant is the owner's decision. The protected
        # inventory must attest its exact terms from a verified operator
        # record, never from a caller, a customer name or the token balance.
        receipt = self.auth.owner_grant_receipt(self.pin)
        need(type(receipt) is str and len(receipt) == 64
             and all(c in "0123456789abcdef" for c in receipt))
        return receipt

    def _credit(self, now):
        scope = self.pin.scope
        return read_credit(self.auth.read, scope, now), "award_" + UUID(scope.grant_id).hex

    def refresh(self):
        self.current = None
        p, a = self.pin, self.auth
        s = p.scope
        now = a.now_ms()
        need(a.authoritative_time(now) is True and a.production_scope(p) is True)
        owner = self._owner_receipt()
        credit, purchase = self._credit(now)
        need(type(p.cents) is int and p.cents * 1_000_000 == credit.original_e8)
        need((p.item_id, p.start, p.end) == (credit.item_id, credit.start, credit.end))
        award = Award(purchase, s.account, s.customer,
                      s.contract, p.cents, p.reason, expires=p.end)
        award.validate()
        # Reflections are cumulative receipts for this exact observation.
        # Neither HTTP acceptance nor a lower balance identifies a debit.
        reflected = a.confirmed_ids(p, credit, now)
        need(type(reflected) is tuple and len(reflected) == len(set(reflected)))
        proof = dict(pin=asdict(p), credit=asdict(credit), observed=now, reflected=sorted(reflected), owner=owner)
        digest = sha256(canonical(proof).encode()).hexdigest()
        expires = min(credit.valid_until, now + 60_000)
        need(a.production_scope(p) is True and self._owner_receipt() == owner)
        need(now <= a.now_ms() < expires)
        self.current = award, credit, dict(account=s.account, customer=s.customer, contract=s.contract,
            grantId=s.grant_id, purchase=award.purchase, verified=True, mode="production", currency="AUD",
            evidence=digest, observedAt=now, expires=expires), reflected, owner

    def _check(self):
        need(self.current is not None)
        award, credit, row, reflected, owner = self.current
        need(self.auth.production_scope(self.pin) is True and self._owner_receipt() == owner)
        now = self.auth.now_ms()
        need(self.auth.authoritative_time(now) is True and row["observedAt"] <= now < row["expires"])
        return award, credit, row, reflected

    def read(self, purchase):
        award, credit, _, _ = self._check()
        need(award.purchase == purchase)
        return award, credit.grant_id

    def purchase(self, account, purchase):
        award, _, row, _ = self._check()
        need((account, purchase) == (award.account, award.purchase))
        return dict(row, source="credit", creditCents=award.cents)

    def first_paid(self, account):
        award, credit, row, _ = self._check()
        need(credit.remaining_e8 > 0 and account == award.account)
        return dict(row, source="credit", creditCents=award.cents, project=self.pin.project, cents=award.cents,
                    environment="prod", eligible=True, grantConfirmed=True)

    def metronome(self, customer, contract, grant_id, at, *, service):
        need(service == "ai")
        return self._projection(customer, contract, grant_id, at, service)

    def _projection(self, customer, contract, grant_id, at, service):
        award, credit, row, reflected = self._check()
        need((customer, contract, grant_id) == (award.customer, award.contract, credit.grant_id))
        need(row["observedAt"] <= at < row["expires"])
        need(self.auth.shared_product_verified(self.pin, at) is True)
        need(self._check()[2] == row)
        return dict(row, type="CREDIT", accessType="SPEND", active=True, voided=False, archived=False,
                    exclusive=True, alias=award.account, metric="shared_aud_usage", service=service,
                    aggregation="SUM", property="amount_aud_1e8", group="service", rounding=None,
                    operation="divide", divisor=100_000_000, unitRate=1, eligible=True,
                    original=credit.original_e8, remaining=credit.remaining_e8, reflectedIds=reflected)
