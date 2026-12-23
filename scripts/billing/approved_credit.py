"""Private, inactive Send credits journal. Use one durable writer per environment.

Trusted adapters provide Staff approval and Metronome readback. A submitted
operation is never sent again, including after loss of the provider reply.
No card, checkout, payment, invoice, refund or provisioning operation here.
"""
from dataclasses import asdict, dataclass
import json
import re


class Pending(Exception):
    """Do not spend against this grant or retry the provider mutation."""


def need(ok):
    if not ok:
        raise Pending("credit requires reconciliation")


@dataclass(frozen=True)
class Award:
    purchase: str
    account: str
    customer: str
    contract: str
    cents: int
    reason: str
    currency: str = "AUD"
    expires: int | None = None

    def validate(self):
        need(re.fullmatch("award_[a-f0-9]{32}", self.purchase))
        need(re.fullmatch("c[0-9a-hjkmnp-tv-z]{5}", self.account) and self.account != "c8g5zq")
        need(all(re.fullmatch("(?!sk-)[a-zA-Z0-9_-]{1,180}", k)
                 for k in (self.customer, self.contract)))
        need(self.reason in ("staff", "gift", "promotion") and self.currency == "AUD")
        need(type(self.cents) is int and 0 < self.cents <= (2**53-1)//1000000)
        need(self.expires is None or type(self.expires) is int and 0 < self.expires < 2**53)


class Awards:
    def __init__(self, db, authority):
        # Dedicated SQLite connection in autocommit mode. The claim must
        # commit before crossing the provider boundary.
        need(db.isolation_level is None and not db.in_transaction)
        self.db, self.authority = db, authority
        db.execute("""CREATE TABLE IF NOT EXISTS awards(
            purchase TEXT PRIMARY KEY, terms TEXT NOT NULL, approval TEXT UNIQUE NOT NULL,
            grant_id TEXT UNIQUE, CHECK(grant_id IS NULL OR length(grant_id)>0)
        ) STRICT""")

    def send(self, award, approval):
        """Only an authenticated Samuel decision bound to this exact instruction."""
        try:
            need(type(award) is Award)
            award.validate()
            need(re.fullmatch("[a-zA-Z0-9_-]{1,180}", approval))
            terms = json.dumps(asdict(award), sort_keys=True, separators=(",", ":"))
            auth = self.authority
            need(auth.samuel_approved(approval, award) is True)
            need(auth.exclusive_owner(award) is True)
            need(auth.no_collection(award) is True)
            need(auth.schedule_supported(award) is True)
            now = auth.now_ms()
            need(type(now) is int and 0 < now < 2**53)
            need(award.expires is None or now < award.expires)
            need(not self.db.in_transaction)
            self.db.execute("INSERT INTO awards(purchase,terms,approval) VALUES(?,?,?)",
                            (award.purchase, terms, approval))
            need(not self.db.in_transaction)
            # Eligibility reads may outlive the short Staff approval.
            # Never reuse a consumed decision after an uncertain boundary.
            need(auth.samuel_approved(approval, award) is True)
            auth.add_credit_once(award)
            return self.read(award.purchase)
        except Exception:
            pass
        raise Pending("check credit status before proceeding")

    def read(self, purchase):
        """Recover by exact lookup only. Never add or renew money on read."""
        try:
            need(not self.db.in_transaction)
            terms, approval, saved = self.db.execute(
                "SELECT terms,approval,grant_id FROM awards WHERE purchase=?", (purchase,)).fetchone()
            award = Award(**json.loads(terms))
            award.validate()
            need(award.purchase == purchase)
            auth = self.authority
            need(auth.approval_still_valid(approval, award) is True)
            need(auth.exclusive_owner(award) is True and auth.no_collection(award) is True
                 and auth.schedule_supported(award) is True)
            now = auth.now_ms()
            need(type(now) is int and 0 < now < 2**53)
            need(award.expires is None or now < award.expires)
            # Must verify exactly one matching CREDIT, AUD SPEND, product,
            # original amount, schedule, access and ownership at the provider.
            grant = auth.verified_credit_id(award, now)
            need(type(grant) is str and re.fullmatch("(?!sk-)[a-zA-Z0-9_-]{1,180}", grant))
            need(saved is None or grant == saved)
            self.db.execute("UPDATE awards SET grant_id=? WHERE purchase=? AND grant_id IS NULL",
                            (grant, purchase))
            need(not self.db.in_transaction and self.db.execute(
                "SELECT grant_id FROM awards WHERE purchase=?", (purchase,)).fetchone()[0] == grant)
            return award, grant
        except Exception:
            pass
        raise Pending("approved credit unavailable")


def verified_award(awards, row, cents):
    award, grant = awards.read(row["purchase"])
    need((row["account"], row["customer"], row["contract"], row["grantId"], cents) == (
        award.account, award.customer, award.contract, grant, award.cents))
    return award
