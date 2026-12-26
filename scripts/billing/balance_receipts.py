"""Identify which daily OpenAI debits a verified credit balance already includes.

Implements authority.confirmed_ids for manual_funding.ManualFunding. Read only.
Call outside the wallet transaction, after reading the credit. The caller
supplies the pinned scope. The read callback is the authenticated production
reader described in customer_credit.py, where None means GET.

A lower balance never identifies a debit. Accept only when the balance change,
the contract's whole invoice history, the credit applied from this one grant
and each exact provider event agree. Anything else stays held.

https://docs.metronome.com/api-reference/invoices/list-invoices
https://docs.metronome.com/api-reference/usage/search-events
"""
from decimal import Decimal

from customer_credit import _unit
from metronome_award import aud_e8
from router_runtime import require


def _invoiced(read, scope):
    """Total usage paid by this grant. Refuse other charges, credits or voids."""
    page = read(f"/v1/customers/{scope.customer}/invoices?contract_id={scope.contract}&limit=100", None)
    require(page["next_page"] is None and type(page["data"]) is list)
    seen, total = set(), 0
    for invoice in page["data"]:
        used = applied = 0
        require(invoice["id"] and invoice["id"] not in seen)
        seen.add(invoice["id"])
        require(invoice["customer_id"] == scope.customer and invoice["contract_id"] == scope.contract
                and invoice["type"] == "USAGE" and invoice["status"] in ("DRAFT", "FINALIZED"))
        _unit(invoice, scope)
        require(aud_e8(invoice["total"]) == 0)
        for line in invoice["line_items"]:
            require(line["product_id"] == scope.usage_product)
            _unit(line, scope)
            if line["type"] == "usage":
                amount = aud_e8(line["total"])
                require(aud_e8(line["quantity"]) == amount)
                used += amount
            else:
                require(line["type"] == "applied_commit_or_credit" and line["commit_id"] == scope.grant_id)
                value = line["total"]
                require(type(value) in (int, Decimal))
                # Unary minus rounds Decimal values to the current context.
                applied += aud_e8(Decimal(value).copy_negate())
        # A credit on another invoice cannot settle this invoice.
        require(used == applied)
        total += used
    return total


class BalanceReceipts:
    """One wallet and its Delivery. Only the daily OpenAI sender may use the grant."""

    def __init__(self, delivery, read):
        self.delivery, self.wallet, self.read = delivery, delivery.wallet, read

    def _journal(self, grant):
        db = self.wallet.db
        prior = db.execute("SELECT remaining FROM balances WHERE grant_id=?", (grant,)).fetchone()
        rows = db.execute("""SELECT h.reservation, h.outstanding, h.reflected, h.policy, o.state
            FROM holds h LEFT JOIN prepaid_outbox o ON o.transaction_id=h.reservation
            WHERE h.grant_id=? AND (h.reflected=1 OR o.transaction_id IS NOT NULL)
            ORDER BY h.reservation""", (grant,)).fetchall()
        return prior and prior[0], [tuple(row) for row in rows]

    def confirmed_ids(self, pin, credit, now):
        require(not self.wallet.db.in_transaction)
        scope = pin.scope
        require(credit.grant_id == scope.grant_id and type(now) is int)
        journal = prior, rows = self._journal(scope.grant_id)
        require(all(policy == "key_day" and state in (("accepted",) if reflected else
                    ("claimed", "accepted", "queued")) for _, _, reflected, policy, state in rows))
        # Holds for this grant require a checkpoint, so a debit without one is corrupt.
        require(prior is not None or not rows)
        spent = credit.original_e8 - credit.remaining_e8
        require(_invoiced(self.read, scope) == spent)
        done = [tx for tx, _, reflected, _, _ in rows if reflected]
        require(sum(cost for _, cost, reflected, _, _ in rows if reflected) <= spent)
        drop = 0 if prior is None else prior - credit.remaining_e8
        require(drop >= 0)
        if drop:
            # A claimed event may have posted after a lost reply. Daily readback
            # must accept it first. Never guess which part of a batch has posted.
            require(not any(state == "claimed" for _, _, _, _, state in rows))
            fresh = [(tx, cost) for tx, cost, reflected, _, state in rows
                     if not reflected and state == "accepted"]
            require(sum(cost for _, cost in fresh) == drop)
            token = self.delivery._token("reader")
            for tx, _ in fresh:
                require(self.delivery._matched(self.delivery._event(tx), token))
                done.append(tx)
        require(self._journal(scope.grant_id) == journal)
        return tuple(sorted(done))
