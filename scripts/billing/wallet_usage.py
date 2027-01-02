"""Read the existing wallet inside its checkpoint transaction. No second ledger."""
import json

from prepaid_wallet import amount
from router_runtime import require

DAY = 86_400_000


def summarize(db, pin, observed, *, allow_summary=False):
    """Return only AUD totals, grouped by UTC service day. Never estimate tokens."""
    require(db.in_transaction)
    held = pending = posted = 0
    days = {}
    for row in db.execute("SELECT * FROM holds WHERE grant_id=?", (pin.grant_id,)):
        service = row["service"]
        require(service in ("ai", "compute", "storage", "access"))
        proof = json.loads(row["proof"])
        require((proof["account"], proof["customer"], proof["contract"], proof["purchase"],
                 proof.get("grant_id", proof.get("grantId"))) ==
                (pin.account_id, pin.customer, pin.contract, pin.purchase, pin.grant_id))
        value = amount(row["outstanding"])
        if row["receipt"] is None:
            require(not row["reflected"])
            held += value
            continue
        if not value:
            # Includes calls rolled into a single supplier day and released holds.
            require(not row["reflected"])
            continue
        receipt = json.loads(row["receipt"])
        require(amount(receipt["amountE8"]) == value)
        if row["reservation"].startswith("openai_day_"):
            require(service == "ai" and row["policy"] == "key_day"
                    and row["reservation"] == "openai_day_" + receipt["sourceId"])
            at = amount(receipt["start"])
            require(at % DAY == 0 and at + DAY <= observed)
        else:
            require(receipt["reservationId"] == row["reservation"])
            if row["policy"] == "dev_credit" or (pin.order_id is not None
                                                 and row["reservation"] == "dev_" + pin.order_id):
                order = row["reservation"][4:] if pin.order_id is None else pin.order_id
                require(service == "compute" and row["policy"] == "dev_credit" and row["reservation"] == "dev_" + order
                        and row["request"] == order and pin.backup_hourly_e8 is None)
                life = db.execute("SELECT absent FROM dev_lifetime WHERE reservation=?",
                                  (row["reservation"],)).fetchone()
                require(life and life[0])
                at = amount(life[0])
            else:
                # The wallet verified the immutable service quote on admission.
                quote = json.loads(row["quote"])
                require(quote["service"] == service and quote["reservationId"] == row["reservation"])
                at = amount(quote["reservedAt"])
        require(at <= observed)
        line = days.setdefault((at // DAY, service), [0, 0])
        if row["reflected"]:
            posted += value
            line[1] += value
        else:
            pending += value
            line[0] += value
    result = dict(heldE8=amount(held), settledNotPostedE8=amount(pending), postedE8=amount(posted))
    if len(days) > 512:
        require(allow_summary)
        first = observed // DAY - 127
        old = [costs for (day, _), costs in days.items() if day < first]
        result["older"] = [first, sum(v[0] for v in old), sum(v[1] for v in old)]
        days = {k: v for k, v in days.items() if k[0] >= first}
    result["usage"] = [[day, service, *costs] for (day, service), costs in sorted(days.items())]
    return result
