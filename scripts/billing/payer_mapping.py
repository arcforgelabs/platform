"""Private, offline attribution for usage and reservation snapshots. No charge authority.

A trusted adapter supplies a complete cross-account snapshot for one production
billing registry, including retired payer identities. Never prefilter by account.
Use public provider IDs only. Evidence references are opaque record IDs, never
credentials. All periods are UTC Unix seconds [start, end), capped at the
verified observation boundary. Do not extrapolate current ownership backwards.
"""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Period:
    start: int
    end: int

    def __post_init__(self):
        if not (type(self.start) is int and type(self.end) is int
                and 0 <= self.start < self.end):
            raise ValueError("invalid service period")

    def covers(self, other):
        return self.start <= other.start and self.end >= other.end

    def overlaps(self, other):
        return self.start < other.end and other.start < self.end


def _ids(*values):
    if any(type(v) is not str or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,180}", v)
           or v.startswith("sk-") for v in values):
        raise ValueError("invalid mapping identifier")


@dataclass(frozen=True, repr=False)
class Resource:
    provider: str
    tenant: str
    kind: str
    resource_id: str

    def __post_init__(self):
        _ids(self.provider, self.tenant, self.kind, self.resource_id)
        if (self.provider, self.kind) not in {
            ("openai", "api_key"), ("cloudflare", "r2_bucket"),
            ("cloudflare", "access_seat"), ("vultr", "instance"),
        }:
            raise ValueError("unsupported resource")


def _check_assignment(row):
    if (type(row.account) is not str or not re.fullmatch(r"c[0-9a-hjkmnp-tv-z]{5}", row.account)
            or type(row.period) is not Period or type(row.verified) is not bool):
        raise ValueError("invalid assignment")
    _ids(row.evidence)


@dataclass(frozen=True, repr=False)
class Ownership:
    """Verified means exclusive, including dated membership for an Access seat."""
    account: str
    resource: Resource
    period: Period
    evidence: str
    verified: bool = False

    def __post_init__(self):
        _check_assignment(self)
        if type(self.resource) is not Resource:
            raise ValueError("invalid resource")


@dataclass(frozen=True, repr=False)
class Payer:
    """Metronome customer and contract from the authoritative payer registry."""
    account: str
    customer: str
    contract: str
    grant_id: str
    period: Period
    evidence: str
    verified: bool = False

    def __post_init__(self):
        _check_assignment(self)
        _ids(self.customer, self.contract, self.grant_id)


@dataclass(frozen=True, repr=False)
class Inventory:
    coverage: Period
    ownership: tuple[Ownership, ...]
    payers: tuple[Payer, ...]
    complete: bool = False

    def __post_init__(self):
        if type(self.coverage) is not Period or type(self.complete) is not bool:
            raise ValueError("invalid inventory coverage")
        for rows, expected in ((self.ownership, Ownership), (self.payers, Payer)):
            if type(rows) is not tuple or any(type(row) is not expected for row in rows):
                raise ValueError("invalid inventory rows")


@dataclass(frozen=True, repr=False)
class Attribution:
    customer: str
    contract: str
    grant_id: str
    ownership_evidence: str
    payer_evidence: str


def _sole(rows, period):
    matches = [row for row in rows if row.period.overlaps(period)]
    if len(matches) == 1 and matches[0].verified and matches[0].period.covers(period):
        return matches[0]
    return None


def resolve(account: str, resource: Resource, period: Period,
            inventory: Inventory) -> Attribution | None:
    """Hold the whole observation on any gap, conflict or transition. Never prorate."""
    if (type(account) is not str or type(resource) is not Resource
            or type(period) is not Period or type(inventory) is not Inventory
            or not inventory.complete or not inventory.coverage.covers(period)):
        return None

    # Filtering by account first would conceal a shared bucket or seat.
    owner = _sole((r for r in inventory.ownership if r.resource == resource), period)
    if owner is None or owner.account != account:
        return None
    payer = _sole((p for p in inventory.payers if p.account == account), period)
    if payer is None:
        return None
    # A retired key must never be reassigned, even under another project.
    if resource.provider == "openai":
        for row in inventory.ownership:
            if row.resource.provider != "openai" or row.resource.resource_id != resource.resource_id:
                continue
            if row.account != account or row.resource != resource or not row.verified:
                return None
            historical = _sole((p for p in inventory.payers if p.account == account), row.period)
            if historical is None or (historical.customer, historical.contract, historical.grant_id) != (
                    payer.customer, payer.contract, payer.grant_id):
                return None
    # Retiring a customer, contract or grant does not permit cross-account reuse.
    if any(p.account != account and (p.customer == payer.customer or p.contract == payer.contract
                                     or p.grant_id == payer.grant_id)
           for p in inventory.payers):
        return None
    return Attribution(payer.customer, payer.contract, payer.grant_id, owner.evidence, payer.evidence)


@dataclass(frozen=True, repr=False)
class Reservation:
    account: str
    project: str
    key_ref: str
    payer: Attribution


def resolve_reservation(account: str, project: str, key_ref: str, at: int,
                        inventory: Inventory) -> Reservation | None:
    """Bind a server-resolved account to the single installed dedicated key.

    The trusted adapter must read the registry under its reservation lock, with
    coverage ending immediately after the observed second. Persist this binding
    atomically with the hold. Never repeat the lookup to settle an old hold.
    This does not check funds or authorize dispatch.
    """
    if (type(at) is not int or at < 0 or type(inventory) is not Inventory
            or inventory.coverage.end != at + 1):
        return None
    key = Resource("openai", project, "api_key", key_ref)
    instant = Period(at, at + 1)
    payer = resolve(account, key, instant, inventory)
    if payer is None:
        return None
    installed = _sole((row for row in inventory.ownership
                       if row.account == account and row.resource.provider == "openai"), instant)
    if installed is None or installed.resource != key:
        return None
    return Reservation(account, project, key_ref, payer)
