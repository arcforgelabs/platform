"""Private observations of the shared wallet. No delivery or policy actions."""
import json

import payer_mapping as mapping
from router_runtime import require

LOW_E8 = 5 * 100_000_000


def install(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS credit_snapshots(
            grant_id TEXT PRIMARY KEY, account TEXT NOT NULL, expires INTEGER NOT NULL,
            checked INTEGER, usable INTEGER
        ) STRICT;
        CREATE TABLE IF NOT EXISTS credit_events(
            seq INTEGER PRIMARY KEY, account TEXT NOT NULL, grant_id TEXT NOT NULL,
            checked INTEGER NOT NULL, observed INTEGER NOT NULL, evidence TEXT NOT NULL,
            usable INTEGER NOT NULL, kind TEXT NOT NULL
                CHECK(kind IN ('available','depleted','restored'))
        ) STRICT;
        CREATE INDEX IF NOT EXISTS credit_history ON credit_events(account,grant_id,seq);
        CREATE TABLE IF NOT EXISTS low_credit_events(
            seq INTEGER PRIMARY KEY, account TEXT NOT NULL, grant_id TEXT NOT NULL,
            checked INTEGER NOT NULL, observed INTEGER NOT NULL, evidence TEXT NOT NULL,
            usable INTEGER NOT NULL, low INTEGER NOT NULL CHECK(low IN (0,1))
        ) STRICT;
        CREATE INDEX IF NOT EXISTS low_credit_history ON low_credit_events(account,grant_id,seq);
        CREATE TABLE IF NOT EXISTS credit_dirty(grant_id TEXT PRIMARY KEY) STRICT;
        CREATE TRIGGER IF NOT EXISTS credit_reserved AFTER INSERT ON holds BEGIN
            INSERT OR IGNORE INTO credit_dirty VALUES(NEW.grant_id);
        END;
        CREATE TRIGGER IF NOT EXISTS credit_adjusted AFTER UPDATE OF outstanding,reflected ON holds BEGIN
            INSERT OR IGNORE INTO credit_dirty VALUES(NEW.grant_id);
        END;
    """)


def checkpoint(db, proof):
    # The wallet has already matched the owner and cumulative reflected IDs.
    db.execute("""INSERT INTO credit_snapshots(grant_id,account,expires) VALUES(?,?,?)
        ON CONFLICT(grant_id) DO UPDATE SET expires=excluded.expires""",
               (proof.grant_id, proof.account, proof.expires))
    db.execute("INSERT OR IGNORE INTO credit_dirty VALUES(?)", (proof.grant_id,))


def clock(readers):
    now = readers.now_ms()
    require(type(now) is int and now > 0 and readers.authoritative_time(now) is True)
    return now


def flush(db, readers):
    # Read only the final state. Splitting a pool or replacing calls with a
    # single daily debit can move several holds within one transaction.
    rows = db.execute("""SELECT * FROM credit_dirty JOIN credit_snapshots USING(grant_id)
                         JOIN balances USING(grant_id)""").fetchall()
    if not rows:
        return
    try:
        now = clock(readers)
    except Exception:
        # A missing clock must not block settlement or manufacture a transition.
        return
    for row in rows:
        grant, account = row["grant_id"], row["account"]
        if now >= row["expires"]:
            db.execute("DELETE FROM credit_dirty WHERE grant_id=?", (grant,))
            continue
        held = db.execute("""SELECT coalesce(sum(outstanding),0) FROM holds
            WHERE grant_id=? AND reflected=0""", (grant,)).fetchone()[0]
        free = row["remaining"] - held
        if (free < 0 or now < row["observed"]
                or (row["checked"] is not None and now < row["checked"])):
            continue
        # Independent of the zero crossing. Upgrades can already have a zero
        # snapshot but no threshold history. Seed on the first fresh observation.
        low = free <= LOW_E8
        last = db.execute("""SELECT low FROM low_credit_events
            WHERE account=? AND grant_id=? ORDER BY seq DESC LIMIT 1""", (account, grant)).fetchone()
        if low != bool(last and last[0]):
            db.execute("""INSERT INTO low_credit_events(account,grant_id,checked,observed,evidence,usable,low)
                VALUES(?,?,?,?,?,?,?)""", (account, grant, now, row["observed"], row["evidence"], free, low))
        prior = row["usable"]
        if prior is None or bool(prior) != bool(free):
            kind = "depleted" if not free else "available" if prior is None else "restored"
            db.execute("""INSERT INTO credit_events(account,grant_id,checked,observed,evidence,usable,kind)
                VALUES(?,?,?,?,?,?,?)""", (account, grant, now, row["observed"], row["evidence"], free, kind))
        db.execute("UPDATE credit_snapshots SET checked=?,usable=? WHERE grant_id=?", (now, free, grant))
        db.execute("DELETE FROM credit_dirty WHERE grant_id=?", (grant,))


def signals(wallet):
    """Internal only. Return both flags per current payer, or None when unknown."""
    now = clock(wallet.readers)
    return _signals(wallet.db, wallet.readers.inventory(now), now)


def _signals(db, inv, now):
    span = mapping.Period(now // 1000, now // 1000 + 1)
    require(type(inv) is mapping.Inventory and inv.complete and inv.coverage.covers(span)
            and inv.coverage.end == span.end)
    result = {p.account: None for p in inv.payers if p.period.overlaps(span)}
    for row in db.execute("""SELECT * FROM credit_snapshots JOIN balances USING(grant_id)
            WHERE checked<=? AND expires>? AND usable>=0
            AND grant_id NOT IN (SELECT grant_id FROM credit_dirty)""", (now, now)):
        account = row["account"]
        p = mapping._sole((x for x in inv.payers if x.account == account), span)
        if not p or [account, p.customer, p.contract] != json.loads(row["owner"])[:3] or p.grant_id != row["grant_id"]:
            continue
        # Match payer_mapping.resolve: even retired identities cannot cross accounts.
        if any(x.account != account and (x.customer == p.customer or x.contract == p.contract
               or x.grant_id == p.grant_id) for x in inv.payers):
            continue
        result[account] = dict(low=row["usable"] <= LOW_E8, depleted=row["usable"] == 0)
    return result


def statuses(wallet):
    """Preserve the original availability-only interface."""
    return {account: "unknown" if state is None else "depleted" if state["depleted"] else "available"
            for account, state in signals(wallet).items()}
