"""Closed-day evidence for one isolated Target 2 grant. No sender or removal rights."""
import hashlib
import json
import re
import time

import daily_fx
from target2_pair import MODEL, PROJECT, LIMIT, identifier, require

# The single operation holds the entire existing per-grant AI allowance.
# This is never the price charged. Only the matched supplier report sets it.
MAX_NANOS = 100_000 * 1000
DAY = daily_fx.DAY


def scope(runtime):
    p = runtime.pin
    require(p["account_id"] == "cmanat" and p["ai_project"] == PROJECT
            and re.fullmatch("(?!sk-)[a-zA-Z0-9_-]{6,128}", p["ai_key_id"])
            and re.fullmatch("[a-f0-9]{64}", runtime.digest))
    day = p["start"] * 1000 // DAY * DAY
    require(day <= p["start"] * 1000 < p["expires"] * 1000 <= day + DAY)
    return day


def quote(runtime, grant, rid, model, size, limit):
    day = scope(runtime)
    p = runtime.pin
    now = time.time_ns() // 1_000_000
    require(day <= p["start"] * 1000 <= now < p["expires"] * 1000 <= day + DAY
            and now + 120000 < day + DAY and model == MODEL and 0 < size <= 32768
            and limit == LIMIT and identifier(rid) != identifier(grant))
    encoded, box, stop, settled = runtime.wallet._row()
    require(box == "cmanat" and stop is None and settled is None and json.loads(encoded)[-1] == grant)
    return daily_fx.aud_e8(MAX_NANOS, daily_fx.lookup(runtime.db, now // 1000 * 1000), ceiling=True)


def prepare(runtime):
    # Run before checkout, once the reviewed window opens. No backfill.
    day = scope(runtime)
    now = time.time_ns() // 1_000_000
    require(day <= now < runtime.pin["expires"] * 1000 <= day + DAY)
    rate = daily_fx.pin(runtime.db)
    require(daily_fx.aud_e8(MAX_NANOS, rate, ceiling=True)
            <= runtime.pin["hold_e8"] - runtime.pin["hourly_e8"])
    with runtime.db:
        runtime.db.execute("""CREATE TABLE IF NOT EXISTS target2_day(
            slot INTEGER PRIMARY KEY CHECK(slot=1), scope TEXT NOT NULL,
            source TEXT NOT NULL, evidence TEXT NOT NULL, nanos INTEGER NOT NULL,
            amount_e8 INTEGER NOT NULL)""")


def digest(value):
    return hashlib.sha256(json.dumps(value, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def closed_day(runtime, authority):
    """Match one completed request. Uncertain or absent dispatch is never priced as zero."""
    import openai_reconciliation
    import supplier_reader
    p, db = runtime.pin, runtime.db
    day = scope(runtime)
    encoded, box, stop, settled = runtime.wallet._row()
    require(box == "cmanat" and identifier(stop) and settled is None)
    grant = identifier(json.loads(encoded)[-1])
    row, = db.execute("""SELECT scope,grant_id,request_id,reservation,allocated_e8,submitted,project,key_id,
                 model,provider_request,generation,input_tokens,output_tokens,cached FROM target2_call""")
    binding, paid, rid, reservation, held, at, project, key, model, request, generation, incoming, outgoing, cached = row
    require(binding == runtime.digest and grant == paid and identifier(rid) != identifier(reservation)
            and p["start"] <= at < p["expires"] and project == PROJECT and key == p["ai_key_id"]
            and model == MODEL and request and generation and 0 < outgoing <= LIMIT)
    rate = daily_fx.lookup(db, at * 1000)
    require(held == daily_fx.aud_e8(MAX_NANOS, rate, ceiling=True)
            and held <= p["hold_e8"] - p["hourly_e8"])
    call = dict(project=project, keyRef=key, supplier="openai", at=at*1000, model=model,
                input=incoming, output=outgoing, cached=cached)
    reports = supplier_reader.Reports(authority)
    require(reports.complete_key_day(project, key, day, [call]) is True)
    lines = openai_reconciliation.supplier(reports.read_costs, project, key, day)
    nanos = sum(lines.values())
    require(0 < nanos <= MAX_NANOS)
    amount = daily_fx.aud_e8(nanos, rate, ceiling=False)
    source = digest(["openai", project, key, day])
    proof = digest([list(row), stop, lines, str(rate)])
    expected = (binding, source, proof, nanos, amount)
    require(not db.in_transaction)
    with db:
        db.execute("BEGIN IMMEDIATE")
        require(runtime.wallet._row() == (encoded, box, stop, settled))
        db.execute("INSERT INTO target2_day VALUES(1,?,?,?,?,?) ON CONFLICT(slot) DO NOTHING", expected)
        require(tuple(db.execute("SELECT scope,source,evidence,nanos,amount_e8 FROM target2_day WHERE slot=1")
                      .fetchone()) == expected)
    return dict(source=source, at=at, final_aud_e8=amount, requests=1, project=project, key_id=key,
                grant=grant, box=box, removal=stop, currency="AUD", policy="box_cmanat")
