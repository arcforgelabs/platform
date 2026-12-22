"""USD to AUD at the first observed reference rate of a UTC day. No secrets."""
from datetime import date, datetime, timezone
from decimal import Decimal
from fractions import Fraction
import http.client
import json
import re
import time

DAY = 86_400_000


def check(condition):
    if not condition:
        raise ValueError("invalid USD/AUD reference")


def fetch():
    conn = http.client.HTTPSConnection("api.frankfurter.dev", timeout=5)
    try:
        conn.request("GET", "/v2/rate/USD/AUD", headers={"Accept": "application/json"})
        response = conn.getresponse()
        check(response.status == 200 and response.headers.get_content_type() == "application/json")
        return response.read(4097)
    finally:
        conn.close()


def parse(raw, day):
    def distinct(pairs):
        check(len(dict(pairs)) == len(pairs))
        return dict(pairs)
    check(type(raw) is bytes and 0 < len(raw) <= 4096)
    item = json.loads(raw.decode("utf-8"), parse_float=Decimal, object_pairs_hook=distinct)
    check(item["base"] == "USD" and item["quote"] == "AUD")
    published = date.fromisoformat(item["date"])
    check(published.isoformat() == item["date"])
    today = datetime.fromtimestamp(day // 1000, timezone.utc).date()
    check(0 <= (today - published).days <= 4)
    rate = item["rate"]
    check(type(rate) in (Decimal, int) and Decimal(rate).is_finite())
    check(re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,16})?", str(rate)) and rate > 0)
    return published.isoformat(), str(rate)


def pin(db, fetch_rate=fetch, clock=lambda: time.time_ns() // 1_000_000):
    """Refresh outside the wallet transaction. Never backfill a rate for an earlier day."""
    check(not db.in_transaction)
    now = clock()
    day = now - now % DAY
    db.execute("""CREATE TABLE IF NOT EXISTS daily_fx(
        day INTEGER PRIMARY KEY, published TEXT NOT NULL, rate TEXT NOT NULL, observed INTEGER NOT NULL
    ) STRICT""")
    if db.execute("SELECT 1 FROM daily_fx WHERE day=?", (day,)).fetchone() is None:
        published, rate = parse(fetch_rate(), day)
        observed = clock()
        check(now <= observed < day + DAY)
        db.execute("INSERT INTO daily_fx VALUES(?,?,?,?) ON CONFLICT(day) DO NOTHING",
                   (day, published, rate, observed))
        db.commit()
    return lookup(db, clock())


def lookup(db, at):
    check(type(at) is int and at > 0)
    day = at - at % DAY
    row = db.execute("SELECT rate, observed FROM daily_fx WHERE day=?", (day,)).fetchone()
    check(row is not None and day <= row[1] <= at)
    return Fraction(row[0])


def aud_e8(usd_nanos, rate, *, ceiling):
    """Round the maximum up. Round a final total once to the nearest unit, ties to even."""
    check(type(usd_nanos) is int and 0 <= usd_nanos <= 2**53 - 1)
    check(type(rate) is Fraction and rate > 0 and type(ceiling) is bool)
    units = rate * usd_nanos / 10
    result = -(-units.numerator // units.denominator) if ceiling else round(units)
    check(0 <= result <= 2**53 - 1)
    return result
