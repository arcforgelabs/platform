"""Close verified OpenAI days and queue one prepaid event per dedicated key.

The comparison alone is insufficient. The authenticated final-day reader
must also verify billing window, exclusive meter, grant and finality.
"""
from datetime import datetime, timezone
import json

import daily_fx
import openai_reconciliation as reports
import payer_mapping
from router_runtime import canonical, require


def reserve_openai(wallet, job, revision, quote):
    """Server-created operation only. Never request a network quote inside the lock."""
    q = dict(quote)
    at = q["reservedAt"]
    rate = daily_fx.lookup(wallet.db, at)
    require(q["service"] == "ai" and type(q["ceilingMicros"]) is int)
    require(q["expires"] <= (at // reports.DAY + 1) * reports.DAY)
    require(q["maximumE8"] == daily_fx.aud_e8(q["ceilingMicros"] * 1000, rate, ceiling=True))
    return wallet.reserve(job, revision, q)


def update_pending(wallet, reservation):
    """Reduce a hold only when signed usage has a verified all-in upper bound."""
    with wallet.runtime._write():
        row = wallet.db.execute("""SELECT h.*, c.usage, c.generation FROM holds h
            JOIN chargeable_calls c USING(reservation) JOIN claims USING(reservation)
            WHERE reservation=? AND h.service='ai' AND receipt IS NULL AND c.usage IS NOT NULL""",
            (reservation,)).fetchone()
        require(row is not None)
        quote = json.loads(row["quote"])
        maximum = wallet.readers.usage_ceiling_micros(json.loads(row["proof"]), dict(quote),
                                                       json.loads(row["usage"]), row["generation"])
        require(type(maximum) is int and 0 < maximum <= row["micros"])
        rate = daily_fx.lookup(wallet.db, quote["reservedAt"])
        amount = daily_fx.aud_e8(maximum * 1000, rate, ceiling=True)
        require(amount <= row["outstanding"])
        wallet.db.execute("UPDATE holds SET outstanding=?, micros=? WHERE reservation=?",
                          (amount, maximum, reservation))
        return amount


def close(wallet, inventory, project, key, start):
    rt, db, readers = wallet.runtime, wallet.db, wallet.readers
    now = readers.now_ms()
    require(readers.authoritative_time(now) is True)
    final = {}

    def confirmed(first, source, nanos, count, earliest):
        rate = daily_fx.lookup(db, earliest)
        debit = daily_fx.aud_e8(nanos, rate, ceiling=False)
        require(debit > 0)
        final.update({k: first[k] for k in reports.IDS}, sourceId=source, amountE8=debit,
                     usdNanos=nanos, rate=[rate.numerator, rate.denominator], start=start, calls=count)
        require(readers.final_day_verified(json.loads(canonical(final)), now) is True)
        return True

    result = reports.compare(db, payer_mapping, inventory, rt, readers, project, key, start, now,
                             before_record=confirmed)
    source = result["sourceId"]
    event_id = "openai_day_" + source
    rows = rt.usage_day(project, key, start)
    require(len(rows) == result["callCount"])
    first = rows[0]
    owner = {k: first[k] for k in reports.IDS}
    rate = daily_fx.lookup(db, min(r["at"] for r in rows))
    debit = daily_fx.aud_e8(result["actualNanos"], rate, ceiling=False)
    require(debit > 0)
    # Keep sub-cent precision. Never allocate the supplier total to individual calls.
    require(all(final[k] == v for k, v in owner.items()) and debit == final["amountE8"])
    at = datetime.fromtimestamp(start // 1000, timezone.utc)
    event = dict(transaction_id=event_id, timestamp=at.strftime("%Y-%m-%dT00:00:00Z"),
                 event_type="shared_aud_usage", customer_id=owner["customer"],
                 properties=dict(service="ai", amount_aud_1e8=str(debit)))
    with rt._write():
        prior = db.execute("SELECT receipt FROM holds WHERE reservation=?", (event_id,)).fetchone()
        if prior:
            require(prior["receipt"] == canonical(final))
            return False
        actual = {tuple(r) for r in db.execute("""SELECT request,generation,reservation FROM chargeable_calls
            WHERE account=? AND revision=? AND at>=? AND at<?""",
            (owner["account"], first["revision"], start, start + reports.DAY))}
        expected = {tuple(r) for r in db.execute("""SELECT request,generation,reservation FROM observations
            WHERE source=?""", (source,))}
        require(actual == expected == {(r["requestId"], r["generationId"], r["reservationId"]) for r in rows})
        held = ceilings = 0
        for row in rows:
            hold = db.execute("""SELECT * FROM holds WHERE reservation=? AND request=? AND service='ai'
                AND grant_id=? AND receipt IS NULL AND reflected=0""",
                (row["reservationId"], row["requestId"], owner["grantId"])).fetchone()
            require(hold and 0 < hold["micros"] <= row["ceilingMicros"])
            require(hold["outstanding"] == daily_fx.aud_e8(hold["micros"] * 1000, rate, ceiling=True))
            held += hold["outstanding"]
            ceilings += hold["micros"]
            db.execute("""UPDATE holds SET outstanding=0,micros=0,receipt=?,source=? WHERE reservation=?""",
                       (canonical(dict(includedIn=event_id)), row["generationId"], row["reservationId"]))
        require(debit <= held and result["actualNanos"] <= ceilings * 1000)
        # A single outstanding debit replaces every maximum, until the matching
        # transaction is reflected in the verified balance checkpoint.
        db.execute("""INSERT INTO holds(request,reservation,grant_id,service,policy,month,proof,quote,
            outstanding,micros,receipt,source) VALUES(?,?,?,'ai','key_day',?,?,?,?,?,?,?)""",
            (event_id, event_id, owner["grantId"], at.strftime("%Y-%m"), canonical(owner),
             canonical(event), debit, (result["actualNanos"] + 999)//1000, canonical(final), event_id))
        db.execute("""INSERT INTO prepaid_outbox(transaction_id,body) VALUES(?,?)""",
                   (event_id, canonical(event)))
    return True


def deliver(wallet, event_id, transport):
    """Retain a durable claim across lost responses. Never mark a grant reflected on HTTP acceptance."""
    db = wallet.db
    with wallet.runtime._write():
        row = db.execute("""SELECT body,receipt,state,reflected FROM prepaid_outbox JOIN holds
            ON reservation=transaction_id WHERE transaction_id=?""", (event_id,)).fetchone()
        require(row and row["state"] == "queued" and not row["reflected"])
        event = json.loads(row["body"])
        receipt = json.loads(row["receipt"])
        now = wallet.readers.now_ms()
        require(wallet.readers.authoritative_time(now) is True)
        require(receipt["start"] + reports.DAY <= now < receipt["start"] + 34 * reports.DAY)
        require(wallet.readers.delivery_verified(receipt, json.loads(row["body"]), now) is True)
        db.execute("UPDATE prepaid_outbox SET state='claimed' WHERE transaction_id=?", (event_id,))
    require(transport([event]) is True)
    with wallet.runtime._write():
        db.execute("UPDATE prepaid_outbox SET state='accepted' WHERE transaction_id=?", (event_id,))
