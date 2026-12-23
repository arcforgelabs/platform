"""Import authenticated, consumed edge slots. Never dispatch, grant or release.

The private authority verifies the tenant-bound RPC result, including the
immutable operation digest. A held slot remains chargeable but unresolved.
A later signed observation can complete it, even after pool closure.
"""
from hashlib import sha256
import json
import re

import daily_fx
from edge_allowance import message
from openai_provisioning import Held
from router_runtime import OWNER, canonical, identifier, require, validate
from wallet_bridge import OBSERVED


def _slot(record):
    require(type(record) is dict and set(record) == {
        "allowanceId", "slot", "requestId", "reservationId", "at", "sha256", "receipt"})
    pool, slot = record["allowanceId"], record["slot"]
    require(identifier(pool) and pool.startswith("edge_pool_"))
    require(type(slot) is int and slot > 0 and type(record["at"]) is int)
    request, reservation = record["requestId"], record["reservationId"]
    require(identifier(request) and not request.startswith(("openai_day_", "edge_pool_", "allow_")))
    require(identifier(reservation) and reservation == f"allow_{pool}_{slot}")
    require(re.fullmatch("[0-9a-f]{64}", record["sha256"]))
    receipt = record["receipt"]
    require(type(receipt) is dict)
    if receipt != {"status": "held"}:
        require(set(receipt) == {"status", "event", "sha256", "providerRequest"})
        require(receipt["status"] == "observed" and receipt["sha256"] == record["sha256"])
        require(re.fullmatch("req_[A-Za-z0-9_-]{1,180}", receipt["providerRequest"]))
        event = receipt["event"]
        require(type(event) is dict and set(event) == OBSERVED)
        require(event["requestId"] == request and event["reservationId"] == reservation)
    return pool, request, reservation


def _consume(wallet, parent, grant, record):
    db = wallet.db
    request, rid, pool = record["requestId"], record["reservationId"], record["allowanceId"]
    # The edge already consumed the slot. Validate the historical version,
    # not today's enabled route. Never re-authorise or create a new ticket.
    account, revision = parent["account"], parent["revision"]
    job = wallet.runtime._binding(account, revision)
    validate(job)
    require(all(job[k] == grant[k] for k in (*OWNER, "keyRef", "version")))
    require(grant["revision"] == revision and job["grantId"] == parent["grant_id"])
    require(parent["closed"] is None and parent["receipt"] is None and not parent["reflected"])
    maximum, micros = grant["maximumE8"], grant["ceilingMicros"]
    require(type(micros) is int and 0 < micros <= 100_000 and type(maximum) is int and maximum > 0)
    rate = daily_fx.lookup(db, record["at"])
    require(daily_fx.aud_e8(micros * 1000, rate, ceiling=True) == maximum)
    # A prior day comparison is immutable. Late unseen imports require
    # operator reconciliation before any unused portion can be released.
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='daily'").fetchone():
        day = record["at"] // daily_fx.DAY * daily_fx.DAY
        source = sha256(canonical(["openai", job["project"], job["keyRef"], day]).encode()).hexdigest()
        require(not db.execute("SELECT 1 FROM daily WHERE source=?", (source,)).fetchone())
    require(not db.execute("SELECT 1 FROM holds WHERE request IN (?,?) OR reservation IN (?,?)",
                           (request, rid, request, rid)).fetchone())
    changed = db.execute("""UPDATE holds SET outstanding=outstanding-?,micros=micros-?
        WHERE reservation=? AND request=? AND service='ai' AND outstanding>=? AND micros>=?""",
                         (maximum, micros, pool, pool, maximum, micros))
    require(changed.rowcount == 1)
    q = {k: grant[k] for k in ("policy", "resource", "model", "priceId", "expires", "maximumE8", "ceilingMicros")}
    q.update(service="ai", requestId=request, reservationId=rid, reservedAt=record["at"])
    quote = canonical(q)
    db.execute("""INSERT INTO holds(request,reservation,grant_id,service,policy,month,proof,quote,outstanding,micros)
        VALUES(?,?,?,'ai',?,?,?,?,?,?)""", (request, rid, job["grantId"], grant["policy"],
                                            parent["month"], parent["proof"], quote, maximum, micros))
    db.execute("""INSERT INTO calls(account,request,revision,reservation,at,policy,resource,model,ceiling)
        VALUES(?,?,?,?,?,?,?,?,?)""", (account, request, revision, rid, record["at"], grant["policy"],
                                        grant["resource"], grant["model"], micros))
    db.execute("INSERT INTO claims VALUES(?,?)", (rid, grant["freezeId"]))
    db.execute("INSERT INTO prepaid_operations VALUES(?,?,?,?)", (request, rid, record["sha256"], quote))
    db.execute("INSERT INTO edge_imports VALUES(?,?,?,?)", (pool, request, rid, canonical(record)))


def _observe(wallet, authority, receipt, rid):
    envelope = authority.authenticated_observation(json.loads(canonical(receipt)))
    runtime, db = wallet.runtime, wallet.db
    verified = runtime.verify_usage(envelope)
    require(canonical({k: verified[k] for k in OBSERVED}) == canonical(receipt["event"]))
    digest = sha256(canonical(receipt).encode()).hexdigest()
    # Same uniqueness index and receipt identity as direct Bridge.observe.
    db.execute("INSERT INTO bridge_observations VALUES(?,?,?) ON CONFLICT(reservation) DO NOTHING",
               (rid, receipt["providerRequest"], digest))
    require(db.execute("SELECT digest FROM bridge_observations WHERE reservation=?", (rid,)).fetchone()[0] == digest)
    runtime._record_usage_locked(envelope, rid, imported=True)


def import_call(wallet, authority, envelope):
    """Return True on first import or verified upgrade, False on exact replay."""
    try:
        record = json.loads(canonical(authority.authenticate_import(envelope)))
        pool, request, rid = _slot(record)
    except Exception:
        raise Held("unverified allowance import") from None
    with wallet.runtime._write():
        db = wallet.db
        parent = db.execute("""SELECT a.*,h.grant_id,h.receipt,h.reflected,h.proof,h.month,h.quote
            FROM edge_allowances a JOIN holds h ON h.reservation=a.id WHERE a.id=?""", (pool,)).fetchone()
        require(parent)
        grant = json.loads(parent["quote"])
        message(grant)
        require(authority.slot_verified(dict(grant), json.loads(canonical(record)), envelope) is True)
        require(grant["allowanceId"] == pool and record["slot"] <= grant["calls"])
        now = wallet.readers.now_ms()
        require(type(now) is int and wallet.readers.authoritative_time(now) is True)
        require(parent["issued"] == grant["at"] <= record["at"] < grant["expires"] == parent["expires"])
        require(record["at"] <= now)
        prior = db.execute("SELECT receipt FROM edge_imports WHERE pool=? AND request=? AND reservation=?",
                           (pool, request, rid)).fetchone()
        if prior:
            if prior["receipt"] == canonical(record):
                return False
            require(prior["receipt"] == canonical(dict(record, receipt={"status": "held"})))
            db.execute("UPDATE edge_imports SET receipt=? WHERE reservation=?", (canonical(record), rid))
        else:
            _consume(wallet, parent, grant, record)
        receipt = record["receipt"]
        if receipt["status"] == "observed":
            require(type(receipt["event"]["output"]) is int and receipt["event"]["output"] <= grant["maxOutputTokens"])
            _observe(wallet, authority, receipt, rid)
        return True
