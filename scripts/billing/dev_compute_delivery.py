"""One prepaid compute event per armed dev order, via the private wallet writer."""
import json

import metronome_delivery
from router_runtime import canonical, require

DAY = 86_400_000


def _now(cycle):
    now = cycle.now_ms()
    require(type(now) is int and cycle.authoritative_time(now) is True)
    return now


def _verified(cycle, event):
    order = cycle.receipts.dev_order
    db = cycle.wallet.db
    now = _now(cycle)
    require(cycle.receipts._compute(cycle.pin.scope, now) == event)
    row = db.execute("""SELECT h.receipt,h.reflected,l.absent,r.instance,r.disk,r.firewall
        FROM holds h JOIN dev_lifetime l USING(reservation)
        JOIN dev_resources r ON r.reservation=l.reservation AND r.instance=l.instance
        WHERE h.reservation=?""", (event["transaction_id"],)).fetchone()
    require(row and not row["reflected"] and now < row["absent"] + 34 * DAY)
    receipt = json.loads(row["receipt"])
    require(receipt["amountE8"] <= (order.hourly_e8 * order.duration_minutes + 59) // 60)
    require(cycle.writer_verified(cycle.wallet.runtime, cycle.pin, order) is True)
    require(cycle.compute_product_verified(cycle.pin, order, now) is True)
    _, credit, _, _ = cycle.funding._check()
    pending = db.execute("""SELECT SUM(outstanding) FROM holds
        WHERE grant_id=? AND reflected=0""", (order.grant_id,)).fetchone()[0]
    require(receipt["amountE8"] <= pending <= credit.remaining_e8)
    # The protected owner must recheck provider finality, price, resources,
    # grant, metric, exact destination, open invoice window and live approval.
    require(cycle.auth.compute_delivery_verified(
        order, tuple(row)[3:], receipt, dict(event, properties=dict(event["properties"])),
        cycle.metric, now) is True)


def report(cycle):
    """Return status only. After any claim, the only recovery is readback."""
    cycle._exclusive()
    p, reader = cycle.receipts.dev_order, cycle.receipts
    require(p is not None)
    event = reader._compute(cycle.pin.scope, _now(cycle))
    if not event:
        return "no_charge_ready"
    delivery, wallet = reader.delivery, cycle.wallet
    tx, body = event["transaction_id"], canonical(event)
    row = wallet.db.execute("SELECT body FROM dev_compute_outbox WHERE reservation=?", (tx,)).fetchone()
    require(row and row["body"] in (None, body))
    token = delivery._token("reader")
    if row["body"] is not None:
        return "observed" if delivery._matched(event, token) else "awaiting_event"
    require(not delivery._matched(event, token))
    # Token lookup refreshes the verified grant outside the database lock.
    ingest = delivery._token("ingest")
    require(token != ingest)
    _verified(cycle, event)
    with wallet.runtime._write():
        require(reader._compute(cycle.pin.scope, _now(cycle)) == event)
        require(wallet.db.execute("""UPDATE dev_compute_outbox SET body=?
            WHERE reservation=? AND body IS NULL""", (body, tx)).rowcount == 1)
    # A crash or a refusal here leaves a durable claim. Never reset it.
    cycle._exclusive()
    _verified(cycle, event)
    require(metronome_delivery._post(ingest, "/v1/ingest", [event]) is True)
    return "submitted"
