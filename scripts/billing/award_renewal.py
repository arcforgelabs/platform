"""Inactive same-item renewal for a dedicated non-expiring credit.

Use the private Awards journal and the same exclusive account lock as spend
admission. Keep the account frozen until any pending edit has been reconciled.
The operator supplies a pinned issuance receipt, independent renewal approval
and a scheduler. No credential access, timer, or transport is installed here.
"""
from dataclasses import asdict, replace
import json
import re

from approved_credit import Award, Pending, need
from metronome_award import Terms, aud_e8, iso, uuid


def encoded(terms):
    return json.dumps(asdict(terms), sort_keys=True, separators=(",", ":"))


class Renewals:
    def __init__(self, awards):
        self.db, self.auth = awards.db, awards.authority
        need(self.db.isolation_level is None and not self.db.in_transaction)
        self.db.execute("""CREATE TABLE IF NOT EXISTS award_renewals(
            purchase TEXT NOT NULL REFERENCES awards(purchase),
            prior_end INTEGER NOT NULL, next_end INTEGER NOT NULL CHECK(next_end>prior_end),
            decision TEXT NOT NULL UNIQUE, prior_terms TEXT NOT NULL,
            credit_id TEXT NOT NULL, item_id TEXT NOT NULL,
            balance_e8 INTEGER NOT NULL CHECK(balance_e8>=0),
            confirmed INTEGER NOT NULL DEFAULT 0 CHECK(confirmed IN (0,1)),
            PRIMARY KEY(purchase, prior_end)
        ) STRICT""")

    def _state(self, purchase):
        raw, approval, grant = self.db.execute(
            "SELECT terms,approval,grant_id FROM awards WHERE purchase=?", (purchase,)).fetchone()
        award = Award(**json.loads(raw))
        award.validate()
        need(award.purchase == purchase and award.expires is None)
        need(self.auth.approval_still_valid(approval, award) is True)
        # Immutable original terms and IDs. Never adopt a provider date as
        # the starting point of a new edit after an uncertain response.
        terms, ids = self.auth.original_schedule(award)
        need(type(terms) is Terms and ids == (uuid(grant), uuid(ids[1])))
        pending = None
        for old, end, ref, prior, credit, item, amount, done in self.db.execute(
                """SELECT prior_end,next_end,decision,prior_terms,credit_id,item_id,
                balance_e8,confirmed FROM award_renewals WHERE purchase=? ORDER BY prior_end""",
                (purchase,)):
            need(pending is None and old == terms.end and end > old
                 and prior == encoded(terms) and ids == (credit, item))
            iso(end)
            if done:
                terms = replace(terms, end=end)
            else:
                pending = (ref, end, amount)
        return award, terms, ids, pending

    def current_terms(self, award):
        """Serve verified_terms after issuance. No spend on unresolved renewal."""
        saved, terms, _, pending = self._state(award.purchase)
        need(saved == award and pending is None)
        terms.check(award, self.auth.now_ms())
        return terms

    def due(self, through_ms):
        """Return (purchase, end, held) for pending, overdue and approaching awards.

        A missing end means the award could not be verified. Escalate it
        separately and never automatically edit a held or overdue award.
        """
        need(type(through_ms) is int and through_ms >= self.auth.now_ms())
        result = []
        for purchase, raw in self.db.execute(
                "SELECT purchase,terms FROM awards WHERE grant_id IS NOT NULL ORDER BY purchase"):
            try:
                if json.loads(raw)["expires"] is not None:
                    continue
                _, terms, _, pending = self._state(purchase)
                if pending or terms.end <= through_ms:
                    result.append((purchase, terms.end, bool(pending)))
            except Exception:
                # Keep provider and approval details private. A failure to
                # enumerate the journal itself still fails the entire scan.
                result.append((purchase, None, True))
        return result

    def _guard(self, award):
        need(self.auth.exclusive_owner(award) is True and self.auth.no_collection(award) is True
             and self.auth.frozen_and_drained(award) is True
             and self.auth.schedule_supported(award) is True)

    def _snapshot(self, award, terms, ids):
        self._guard(award)
        response = self.auth.read_contract("/v2/contracts/get", dict(
            customer_id=award.customer, contract_id=award.contract, include_balance=True))
        need(terms.receipt(award, self.auth.now_ms(), response) == ids)
        return response, aud_e8(response["data"]["credits"][0]["balance"])

    def renew(self, purchase, decision, end):
        """One irreversible local claim. Failure thereafter permits only readback."""
        try:
            need(not self.db.in_transaction and re.fullmatch("[a-zA-Z0-9_-]{1,180}", decision))
            award, prior, ids, pending = self._state(purchase)
            need(pending is None)
            response, amount = self._snapshot(award, prior, ids)
            payload = prior.extend(award, self.auth.now_ms(), response, expected_ids=ids, new_end=end)
            need(self.auth.renewal_approved(decision, award, prior, ids, end) is True)
            need(not self.db.in_transaction)
            self.db.execute("""INSERT INTO award_renewals(purchase,prior_end,next_end,decision,
                prior_terms,credit_id,item_id,balance_e8) VALUES(?,?,?,?,?,?,?,?)""",
                (purchase, prior.end, end, decision, encoded(prior), *ids, amount))
            need(not self.db.in_transaction)
            self._guard(award)
            need(self._state(purchase) == (award, prior, ids, (decision, end, amount)))
            need(self.auth.renewal_approved(decision, award, prior, ids, end) is True)
            prior.check(award, self.auth.now_ms())
            self.auth.edit_once("/v2/contracts/edit", payload)
            return self.recover(purchase)
        except Exception:
            pass
        raise Pending("check existing renewal before proceeding")

    def recover(self, purchase):
        """No mutation at Metronome. Advance only on exact unchanged funds and IDs."""
        try:
            need(not self.db.in_transaction)
            award, prior, ids, pending = self._state(purchase)
            if pending is None:
                return self.current_terms(award)
            decision, end, amount = pending
            updated = replace(prior, end=end)
            need(self.auth.renewal_still_valid(decision, award, prior, ids, end) is True)
            _, remaining = self._snapshot(award, updated, ids)
            need(amount == remaining)
            self._guard(award)
            prior.check(award, self.auth.now_ms())
            need(not self.db.in_transaction)
            changed = self.db.execute("""UPDATE award_renewals SET confirmed=1 WHERE purchase=?
                AND prior_end=? AND decision=? AND confirmed=0""", (purchase, prior.end, decision))
            need(changed.rowcount == 1 and not self.db.in_transaction)
            return self.current_terms(award)
        except Exception:
            pass
        raise Pending("renewal confirmation unavailable")
