"""Private adapter to the gateway's native Staff control-group flow.

No entry point. The operator supplies a pinned native module, root-owned
configuration and private delivery. No login token, link or email is persisted.
"""
from dataclasses import asdict
from hashlib import sha256
import json
import secrets
import time
from uuid import UUID

from approved_credit import Award, Pending, need

PREFIX = "billing-credits/data/decisions"
SCOPE = ("openbao-billing-credits", "auth/oidc-billing-credits/oidc",
         "billing-credit-approver", "billing-credit-approver")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return sha256(canonical(value).encode()).hexdigest()


class StaffDecisions:
    def __init__(self, db, samuel_entity, *, clock=time.time):
        need(str(UUID(samuel_entity)) == samuel_entity and UUID(samuel_entity).int != 0)
        need(db.isolation_level is None and not db.in_transaction)
        self.db, self.entity, self.clock = db, samuel_entity, clock
        db.execute("""CREATE TABLE IF NOT EXISTS staff_decisions(
            decision TEXT PRIMARY KEY, terms TEXT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0
            CHECK(revoked IN (0,1))) STRICT""")

    def approve(self, award, native, address, requester, deliver):
        try:
            need(type(award) is Award and not self.db.in_transaction)
            award.validate()
            need(native["ACCESSOR"].fullmatch(requester))
            start = int(self.clock())
            need(award.expires is None or award.expires > start * 1000)
            terms = dict(operation="send-credits", environment="production",
                         staff_entity_id=self.entity, award=asdict(award),
                         issued_at=start, expires_at=start + 240, nonce=secrets.token_hex(32))
            decision = digest(terms)
            saved = canonical(terms)
            request = terms | {"request_sha256": decision}
            scope = native["ApprovalScope"](*SCOPE)
            api = native["make_api"](address, scope=scope)

            def authorize(payload, accessor):
                need(canonical(payload) == canonical(json.loads(saved) | {"request_sha256": decision}))
                native["authorize_staff"](api, address, self.entity, payload, accessor,
                                          deliver, now=self.clock, sleep=time.sleep, scope=scope)

            proof = native["wait_for_approval"](api, requester, self.entity, request, authorize,
                                                now=self.clock, path_prefix=PREFIX)
            need(canonical(proof) == canonical(json.loads(saved) | {"request_sha256": decision}))
            need(start <= self.clock() < start + 240 and not self.db.in_transaction)
            self.db.execute("INSERT INTO staff_decisions(decision,terms) VALUES (?,?)", (decision, saved))
            need(not self.db.in_transaction)
            return decision
        except Exception:
            pass
        raise Pending("Staff credit approval unavailable")

    def _terms(self, decision, award):
        row = self.db.execute("SELECT terms FROM staff_decisions WHERE decision=? AND revoked=0",
                              (decision,)).fetchone()
        need(row and type(award) is Award)
        award.validate()
        terms = json.loads(row[0])
        need(digest(terms) == decision and terms["staff_entity_id"] == self.entity)
        need(terms["operation"] == "send-credits" and terms["environment"] == "production")
        need(canonical(terms["award"]) == canonical(asdict(award)))
        need(terms["issued_at"] <= self.clock())
        return terms

    def samuel_approved(self, decision, award):
        terms = self._terms(decision, award)
        return self.clock() < terms["expires_at"]

    def approval_still_valid(self, decision, award):
        # OIDC freshness limits issuance. Existing credit retains its own expiry.
        self._terms(decision, award)
        return True

    def issuance_current(self, award):
        """Last check after provider preflight. Share the Awards journal connection."""
        row = self.db.execute(
            "SELECT approval FROM awards WHERE purchase=? AND grant_id IS NULL",
            (award.purchase,)).fetchone()
        return bool(row and self.samuel_approved(row[0], award))
