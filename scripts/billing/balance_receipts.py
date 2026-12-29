"""Identify which verified debits a verified credit balance already includes.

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
from dataclasses import asdict
from datetime import datetime, timezone
from decimal import Decimal
import json

from customer_credit import _unit
from metronome_award import aud_e8
from router_runtime import canonical, require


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
    """One wallet and its Delivery. Optional dedicated dev order, no other senders."""

    def __init__(self, delivery, read, *, dev_order=None):
        self.dev_order = dev_order
        self.delivery, self.wallet, self.read = delivery, delivery.wallet, read

    def _journal(self, grant):
        db = self.wallet.db
        prior = db.execute("SELECT remaining FROM balances WHERE grant_id=?", (grant,)).fetchone()
        rows = db.execute("""SELECT h.reservation, h.outstanding, h.reflected, h.policy, o.state
            FROM holds h LEFT JOIN prepaid_outbox o ON o.transaction_id=h.reservation
            WHERE h.grant_id=? AND (h.reflected=1 OR o.transaction_id IS NOT NULL)
            ORDER BY h.reservation""", (grant,)).fetchall()
        return prior and prior[0], [tuple(row) for row in rows]

    def _compute(self, scope, now):
        """Rebuild the exact expected event. A local settlement is not proof of posting."""
        p = self.dev_order
        if p is None:
            return None
        p.validate()
        require(p.build and p.backup_hourly_e8 is None and
                (p.account_id, p.customer, p.contract, p.grant_id) ==
                (scope.account, scope.customer, scope.contract, scope.grant_id))
        db = self.wallet.db
        tx = "dev_" + p.order_id
        rows = db.execute("""SELECT * FROM holds WHERE grant_id=? AND service<>'ai'""",
                          (scope.grant_id,)).fetchall()
        if not rows:
            return None
        require(len(rows) == 1)
        row = rows[0]
        require(row["policy"] == "dev_credit" and row["service"] == "compute"
                and row["request"] == p.order_id and row["reservation"] == tx)
        if row["receipt"] is None or not row["outstanding"]:
            require(not row["reflected"])
            return None
        life = db.execute("SELECT * FROM dev_lifetime WHERE reservation=?", (tx,)).fetchone()
        require(life and life["binding"] == canonical(asdict(p)) and life["box"] == p.box_id
                and life["instance"] and 0 < life["creation"] <= life["removal"] <= life["absent"] <= now)
        proof = json.loads(row["proof"])
        require((proof["account"], proof["customer"], proof["contract"], proof["grant_id"], proof["purchase"])
                == (p.account_id, p.customer, p.contract, p.grant_id, p.purchase))
        receipt = json.loads(row["receipt"])
        require(receipt["reservationId"] == tx and receipt["sourceId"] == row["source"]
                and type(receipt["amountE8"]) is int and 0 < receipt["amountE8"] == row["outstanding"])
        stamp = datetime.fromtimestamp(life["absent"] // 1000, timezone.utc)
        return dict(transaction_id=tx, customer_id=p.customer, event_type="shared_aud_usage",
                    timestamp=stamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    properties=dict(service="compute", amount_aud_1e8=str(row["outstanding"])))

    def _reported_compute(self, scope, now):
        event = self._compute(scope, now)
        if event is None:
            return None
        # A settled server can still be waiting for its first send. Do not
        # include that debit in the sum of already submitted AI usage.
        claim = self.wallet.db.execute("SELECT body FROM dev_compute_outbox WHERE reservation=?",
                                       (event["transaction_id"],)).fetchone()
        require(claim and claim["body"] in (None, canonical(event)))
        return event if claim["body"] is not None else None

    def confirmed_ids(self, pin, credit, now):
        require(not self.wallet.db.in_transaction)
        scope = pin.scope
        require(credit.grant_id == scope.grant_id and type(now) is int)
        journal = prior, rows = self._journal(scope.grant_id)
        compute = self._reported_compute(scope, now)
        if compute:
            tx = compute["transaction_id"]
            # A compute receipt has no AI outbox entry. Only an already
            # reflected one may be present in the cumulative journal.
            require(all(reflected and policy == "dev_credit" and state is None
                        for key, _, reflected, policy, state in rows if key == tx))
            ai = [row for row in rows if row[0] != tx]
        else:
            ai = rows
        require(all(policy == "key_day" and state in (("accepted",) if reflected else
                    ("claimed", "accepted", "queued")) for _, _, reflected, policy, state in ai))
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
            if compute and compute["transaction_id"] not in done:
                fresh.append((compute["transaction_id"], int(compute["properties"]["amount_aud_1e8"])))
            require(prior is not None and sum(cost for _, cost in fresh) == drop)
            token = self.delivery._token("reader")
            for tx, _ in fresh:
                event = compute if compute and tx == compute["transaction_id"] else self.delivery._event(tx)
                require(self.delivery._matched(event, token))
                done.append(tx)
        require(self._reported_compute(scope, now) == compute and self._journal(scope.grant_id) == journal)
        return tuple(sorted(done))
