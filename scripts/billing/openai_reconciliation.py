"""Operator-side comparison only. No sender or charge authority.

Require an authenticated reader for each provider. Never reconstruct per-call
costs from a daily total. All local timestamps are UTC milliseconds.
"""
from decimal import Decimal
import hashlib
import json
import re
from urllib.parse import urlencode

DAY = 86_400_000
IDS = "account customer contract grantId purchase project serviceAccountId keyRef".split()
CALL = "supplier requestId generationId reservationId policy resource model".split()
NUM = "version revision at input output cached ceilingMicros".split()


def require(condition):
    if not condition:
        raise ValueError("unverified daily observation")


def supplier(read, project, key, start):
    args = {"start_time": start//1000, "end_time": (start+DAY)//1000,
            "bucket_width": "1d", "group_by": ["project_id", "api_key_id", "line_item"],
            "api_key_ids": key, "project_ids": project}
    def distinct(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs))
        return result

    # The transport pins the OpenAI origin and returns unmodified JSON text.
    page = json.loads(read("/v1/organization/costs?" + urlencode(args, doseq=True)),
                      parse_float=Decimal, object_pairs_hook=distinct)
    require(page["object"] == "page" and page["has_more"] is False and page.get("next_page") is None)
    day, = page["data"]
    require(type(day["start_time"]) is int and type(day["end_time"]) is int)
    require(day["object"] == "bucket" and day["start_time"] == args["start_time"]
            and day["end_time"] == args["end_time"] and day["results"])
    seen = {}
    for line in day["results"]:
        item = line["line_item"]
        require(line["object"] == "organization.costs.result" and type(item) is str
                and item and item not in seen and line["project_id"] == project
                and line["api_key_id"] == key and line["amount"]["currency"] == "usd")
        amount = line["amount"]["value"]
        require(type(amount) in (Decimal, int) and 0 <= amount < 10**9)
        require(type(amount) is int or -30 <= amount.as_tuple().exponent <= 9)
        num, den = amount.as_integer_ratio()
        nanos, remainder = divmod(num * 10**9, den)
        require(not remainder)
        seen[item] = nanos
    return seen


def compare(db, mapping, inventory, runtime, trusted, project, key, start, now, *, before_record=None):
    require(type(start) is int and start >= 0 and start % DAY == 0
            and type(now) is int and start + DAY <= now)
    require(type(project) is str and re.fullmatch(r'proj_[a-zA-Z0-9_-]{1,175}', project))
    require(trusted.project_allowed(project) is True)
    attribution = runtime.attributed_day(project, key, start, now, mapping, inventory)
    calls = attribution["rows"]
    require(type(calls) is list and calls and calls[0]['account'] != 'c8g5zq')
    resource = mapping.Resource("openai", project, "api_key", key)
    seen = {k: set() for k in ("requestId", "generationId", "reservationId")}
    evidence = []
    period = mapping.Period(start // 1000, (start + DAY) // 1000)
    for row in calls:
        require(set(row) == set(IDS + CALL + NUM) and row["supplier"] == "openai")
        require(all(type(row[k]) is str and re.fullmatch(r"(?!sk-)[a-zA-Z0-9_.:-]{1,180}", row[k])
                    for k in IDS + CALL))
        require(all(type(row[k]) is int and row[k] >= 0 for k in NUM))
        require(row["project"] == project and row["keyRef"] == key
                and row["version"] > 0 and row["revision"] > 0 and 0 < row["ceilingMicros"] <= 100000
                and row["cached"] <= row["input"] and start <= row["at"] < start + DAY)
        require(all(row[k] == calls[0][k] for k in IDS + ["version", "revision"]))
        for k, values in seen.items():
            require(row[k] not in values)
            values.add(row[k])
        payer = mapping.resolve(row["account"], resource, period, inventory)
        require(payer and (payer.customer, payer.contract, payer.grant_id) ==
                (row["customer"], row["contract"], row["grantId"]))
        require(payer.ownership_evidence == attribution["ownershipEvidence"]
                and payer.payer_evidence == attribution["payerEvidence"])
        require(trusted.verified_reservation(dict(row)) is True)
        evidence.append((row["requestId"], payer.ownership_evidence, payer.payer_evidence))
    require(trusted.complete_key_day(project, key, start, [dict(r) for r in calls]) is True)
    lines = supplier(trusted.read_costs, project, key, start)
    amount = sum(lines.values())
    require(0 < amount <= 2**53 - 1 and amount <= sum(r["ceilingMicros"] for r in calls) * 1000)
    def digest(value):
        return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    source = digest(["openai", project, key, start])
    proof = digest([sorted(calls, key=lambda r: r["requestId"]), sorted(evidence), lines])
    if before_record is not None:
        require(before_record(dict(calls[0]), source, amount, len(calls), min(r["at"] for r in calls)) is True)
    # An amended total, a second claimant or a reused request stops comparison.
    db.execute("BEGIN IMMEDIATE")
    try:
        db.execute("CREATE TABLE IF NOT EXISTS daily(source TEXT PRIMARY KEY, proof TEXT NOT NULL)")
        db.execute("""CREATE TABLE IF NOT EXISTS observations(
            request TEXT PRIMARY KEY, generation TEXT UNIQUE NOT NULL,
            reservation TEXT UNIQUE NOT NULL, source TEXT NOT NULL)""")
        prior = db.execute("SELECT proof FROM daily WHERE source=?", (source,)).fetchone()
        if prior:
            require(prior[0] == proof)
        else:
            db.execute("INSERT INTO daily VALUES (?,?)", (source, proof))
            for r in calls:
                db.execute("INSERT INTO observations VALUES (?,?,?,?)",
                           (r["requestId"],r["generationId"],r["reservationId"],source))
        db.commit()
    except BaseException:
        db.rollback()
        raise
    return dict(sourceId=source, basis="openai-key-day", account=calls[0]["account"],
                currency="USD", actualNanos=amount, callCount=len(calls),
                replay=bool(prior), readyToDebit=False)
