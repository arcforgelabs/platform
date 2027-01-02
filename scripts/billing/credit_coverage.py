"""Read-only aggregate over one existing shared wallet. No scheduler or credentials."""
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json

from credit_signals import _signals, clock
from openai_provisioning import ACCOUNT, Held, require
from openai_reconciliation import IDS
from router_runtime import canonical


def roster(authority, now):
    snapshot = authority.eligible_accounts(now)
    accounts = snapshot["accounts"]
    require(snapshot["complete"] is True and type(accounts) is tuple
            and all(type(a) is str and ACCOUNT.fullmatch(a) for a in accounts)
            and len(set(accounts)) == len(accounts)
            and type(snapshot["observed"]) is int and type(snapshot["expires"]) is int
            and 0 < snapshot["observed"] <= now < snapshot["expires"])
    return snapshot


def coverage(db, readers, authority):
    """Trusted callers only. Eligibility must come from outside the wallet."""
    require(not db.in_transaction)
    try:
        now = clock(readers)
        snapshot = roster(authority, now)
        accounts = snapshot["accounts"]
        inventory = readers.inventory(now)
        db.execute("BEGIN")
        try:
            states = _signals(db, inventory, now)
            eligible = set(accounts)
            known = [states[a] for a in eligible if states.get(a) is not None]
            result = dict(eligible=len(eligible), unknown=len(eligible) - len(known),
                          low=sum(s["low"] for s in known), depleted=sum(s["depleted"] for s in known),
                          other_payers=len(states.keys() - eligible),
                          ai_days=_days(db, eligible))
        finally:
            db.execute("ROLLBACK")
        # Return the as-of snapshot only while both external inventories still cover it.
        end = clock(readers)
        require(now <= end < snapshot["expires"] and end // 1000 == now // 1000)
        return result
    except Exception:
        raise Held("wallet coverage unavailable") from None


def _days(db, eligible):
    # Count the whole AI journal, including orphan records in either direction.
    # These are local stages. An accepted send alone is not a rated deduction.
    counts = Counter(queued=0, claimed=0, accepted=0, reflected=0, unmatched=0)
    for row in db.execute("""SELECT o.transaction_id,o.body,o.state,h.source,h.grant_id,
            h.proof,h.receipt,h.quote,h.outstanding,h.reflected,b.owner
        FROM prepaid_outbox o FULL OUTER JOIN
            (SELECT * FROM holds WHERE policy='key_day' AND service='ai') h
            ON h.reservation=o.transaction_id
        LEFT JOIN balances b ON b.grant_id=h.grant_id"""):
        try:
            account, customer, contract, purchase = json.loads(row["owner"])
            receipt = json.loads(row["receipt"])
            proof = {key: receipt[key] for key in IDS}
            require(canonical(proof) == row["proof"])
            start = receipt["start"]
            require(type(start) is int and start >= 0 and start % 86_400_000 == 0)
            source = sha256(canonical(["openai", receipt["project"], receipt["keyRef"], start]).encode()).hexdigest()
            require(source == receipt["sourceId"] and row["source"] == "openai_day_" + source)
            event = json.loads(row["body"])
            require(account in eligible and canonical(event) == row["body"] == row["quote"])
            require([proof[k] for k in ("account", "customer", "contract", "purchase", "grantId")]
                    == [account, customer, contract, purchase, row["grant_id"]])
            require(event["customer_id"] == customer and event["event_type"] == "shared_aud_usage"
                    and event["transaction_id"] == row["transaction_id"] == row["source"]
                    and event["timestamp"] == datetime.fromtimestamp(start // 1000, timezone.utc).strftime(
                        "%Y-%m-%dT00:00:00Z")
                    and type(receipt["amountE8"]) is int and receipt["amountE8"] == row["outstanding"] > 0
                    and event["properties"] == dict(service="ai", amount_aud_1e8=str(row["outstanding"]))
                    and (row["reflected"] == 0 or (row["reflected"] == 1 and row["state"] == "accepted")))
            counts["reflected" if row["reflected"] else row["state"]] += 1
        except (Held, KeyError, TypeError, ValueError, OSError, OverflowError):
            counts["unmatched"] += 1
    return dict(counts)
