"""Inactive server-side OpenAI dispatch. No credentials or HTTP client.

The authenticated edge must load the immutable operation by request ID,
atomically consume the reservation only once against the current revision,
expiry and freeze epoch, and prohibit fallback, transport retries and redirects.
No direct provider path is allowed. Receipt readers must be deterministic,
side-effect-free authenticators. Never return raw transport errors to callers.
"""
from openai_provisioning import Held, require
from router_runtime import canonical, validate


class Dispatch:
    def __init__(self, wallet, edge):
        self.wallet, self.edge = wallet, edge

    def reserve(self, job, revision, quote):
        """A successful reservation alone never authorizes inference."""
        require(quote["service"] == "ai")
        return self.wallet.reserve(job, revision, quote)

    def cancel(self, job, revision, quote):
        return self.wallet.cancel_ai(job, revision, quote)

    def send(self, job, revision, quote):
        """Use an existing reservation. Only a newly committed claim reaches the edge."""
        job, quote = dict(job), dict(quote)
        claim = self.wallet.claim_ai(job, revision, quote)
        try:
            result = self.edge.send_once(dict(claim))
            return self.reconcile(job, revision, quote, result)
        except Exception:
            # The supplier may have served the request even after a lost response.
            # Never re-send, release on error or guess a price from the quote.
            raise Held("check existing reservation before proceeding") from None

    def reconcile(self, job, revision, quote, result):
        """Process delayed proof without dispatch. Return accounting status only."""
        validate(job)
        require(type(result) is dict and quote["service"] == "ai")
        if set(result) == {"noCharge"}:
            self.wallet.release_ai(job, revision, quote, result["noCharge"])
            return "released"
        require(set(result) in ({"usage"}, {"usage", "cost"}))
        rt = self.wallet.runtime
        key = quote["reservationId"]
        saved = rt.db.execute("""SELECT quote, account, revision FROM holds
            JOIN chargeable_calls USING(reservation) WHERE reservation=?""", (key,)).fetchone()
        require(saved and saved["quote"] == canonical(quote))
        require(saved["account"] == job["account"] and saved["revision"] == revision)
        require(type(revision) is int and canonical(rt._binding(job["account"], revision)) == canonical(job))
        # Authenticate once inside each write transaction, bound to this reservation.
        rt.record_usage(result["usage"], expected_reservation=key)
        if "cost" not in result:
            receipt = rt.db.execute("SELECT receipt FROM holds WHERE reservation=?", (key,)).fetchone()
            require(receipt is not None)
            return "awaiting-cost" if receipt["receipt"] is None else "settled"
        self.wallet.settle(result["cost"], expected_reservation=key)
        return "settled"
