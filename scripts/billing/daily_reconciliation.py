"""Inactive scheduled job over the same durable database as Router admission.

Invoke run from the protected scheduler after UTC midnight and periodically
during the billing grace period. One writer owns each database. The job
accepts no customer inputs. Its output contains counts only. The journal
retains immutable supplier proofs, hold receipts, outbox and checkpoints.
"""
from collections import Counter
from hashlib import sha256
import json

import key_day
from metronome_delivery import Delivery
from openai_reconciliation import DAY
from prepaid_wallet import amount
from router_runtime import canonical, require, validate


def _now(wallet):
    now = amount(wallet.readers.now_ms())
    require(wallet.readers.authoritative_time(now) is True)
    return now


def _pending(db, today):
    # A crash after supplier comparison can leave the original holds open.
    # After close those are replaced by exactly one key-day outbox row.
    for row in db.execute("""SELECT DISTINCT c.account, c.revision, c.at / ? AS day
        FROM chargeable_calls c LEFT JOIN holds h USING(reservation)
        WHERE c.at < ? AND h.receipt IS NULL ORDER BY day, c.account, c.revision""",
                          (DAY, today)).fetchall():
        yield row, None
    for row in db.execute("""SELECT o.transaction_id, h.receipt FROM prepaid_outbox o
        LEFT JOIN holds h ON h.reservation=o.transaction_id
        WHERE h.reflected IS NOT 1 ORDER BY o.transaction_id""").fetchall():
        yield None, row


def _scope(wallet, call, outbox):
    if call is not None:
        binding = wallet.runtime._binding(call["account"], call["revision"])
        validate(binding)
        start = call["day"] * DAY
    else:
        binding = json.loads(outbox["receipt"])
        start = binding["start"]
    project, key = binding["project"], binding["keyRef"]
    require(type(start) is int and start >= 0 and start % DAY == 0)
    source = sha256(canonical(["openai", project, key, start]).encode()).hexdigest()
    tx = "openai_day_" + source
    require(outbox is None or outbox["transaction_id"] == tx)
    return project, key, start, tx


def _match(wallet, authority, delivery, scope):
    project, key, start, tx = scope
    require(start + DAY <= _now(wallet) < start + 34 * DAY)
    inventory = authority.closed_inventory(project, key, start)
    # Re-read final cost and ownership even for a queued or ambiguous delivery.
    # key_day.close rejects a changed report or a changed set of calls.
    key_day.close(wallet, inventory, project, key, start)
    row = wallet.db.execute("""SELECT state,receipt FROM prepaid_outbox JOIN holds
        ON reservation=transaction_id WHERE transaction_id=? AND reflected=0""", (tx,)).fetchone()
    require(row is not None)
    if row["state"] == "queued":
        delivery.send(tx)
    if not delivery.readback(tx):
        return None
    return json.loads(row["receipt"])


def _checkpoint(wallet, authority, owner, matched):
    # The protected adapter refreshes authenticated wallet projections outside
    # the DB lock. The active key may have rotated since the reported day.
    account, grant = owner["account"], owner["grantId"]
    require(authority.refresh_grant(account, grant) is True)
    with wallet.runtime._write():
        now = _now(wallet)
        tenant = wallet.runtime._row(account)
        require(tenant and not tenant["frozen"] and tenant["pending"] is None)
        revision = tenant["revision"]
        job = wallet.runtime._binding(account, revision)
        require(all(job[k] == owner[k] for k in (
            "account", "customer", "contract", "grantId", "purchase", "project", "serviceAccountId")))
        require(all(all(receipt[k] == owner[k] for k in ("account", "customer", "contract", "purchase"))
                    for receipt in matched.values()))
        _, proof = wallet._funding(job, revision, "ai", None, now)
        for tx in proof.reflected_ids:
            row = wallet.db.execute("SELECT reflected, policy FROM holds WHERE reservation=? AND grant_id=?",
                                    (tx, grant)).fetchone()
            require(row is not None)
            if not row["reflected"] and row["policy"] == "key_day":
                require(tx in matched)
        # The verified reflected IDs and exact balance delta must agree.
        amount(wallet._checkpoint(proof, matched_days=frozenset(matched)))
        require(now <= _now(wallet) < proof.expires)
        return set(proof.reflected_ids)


def run(wallet, authority, metric_id, *, console=None):
    """Process closed days independently. Escalate any held or expired counts.

    authority.closed_inventory returns complete historical ownership.
    authority.refresh_grant refreshes the same wallet readers and returns True.
    authority.production_token supplies distinct scoped tokens to Delivery.
    A missing match only permits a later readback, never a second ingest.
    """
    require(not wallet.db.in_transaction)
    delivery = Delivery(wallet, authority, metric_id)
    today = _now(wallet) // DAY * DAY
    pending = list(_pending(wallet.db, today))
    counts = Counter(held=0, expired=0, awaiting_event=0, awaiting_balance=0, reconciled=0)
    groups = {}
    for call, outbox in pending:
        try:
            scope = _scope(wallet, call, outbox)
            if scope[2] + 34 * DAY <= today:
                counts["expired"] += 1
                continue
            owner = _match(wallet, authority, delivery, scope)
            if owner is None:
                counts["awaiting_event"] += 1
                continue
            groups.setdefault(owner["grantId"], {})[scope[3]] = owner
        except Exception:
            # Provider errors and identifiers must not enter scheduled logs.
            counts["held"] += 1
    for matched in groups.values():
        try:
            owner = next(iter(matched.values()))
            confirmed = _checkpoint(wallet, authority, owner, matched)
            counts["reconciled"] += len(confirmed.intersection(matched))
            counts["awaiting_balance"] += len(matched.keys() - confirmed)
        except Exception:
            counts["held"] += len(matched)
    if console is not None:
        # Publish after settlement, including when another payer is unresolved.
        # Publication failures cannot roll back settlement or enable spending.
        import shared_wallet
        try:
            counts["console"] = shared_wallet.publish(wallet, authority, console)
        except Exception:
            counts["console"] = None
    return dict(counts)
