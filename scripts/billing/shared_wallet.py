"""Publish read-only projections from the existing serial writer after reconciliation."""
from dataclasses import dataclass
import json
from uuid import UUID

import payer_mapping as mapping
from credit_coverage import roster
from credit_signals import _signals, clock
from openai_provisioning import require
from wallet_usage import summarize


@dataclass(frozen=True)
class Assignment:
    account_id: str
    wallet_id: str
    customer: str
    contract: str
    grant_id: str
    purchase: str
    # A general publication never selects or requires a dev order.
    order_id = backup_hourly_e8 = None


def _snapshot(db, readers, pin, revision, now, deadline):
    require(type(pin) is Assignment and type(revision) is int and 0 < revision < 2**53
            and str(UUID(pin.wallet_id, version=4)) == pin.wallet_id)
    inventory = readers.inventory(now)
    db.execute("BEGIN")
    try:
        require(_signals(db, inventory, now).get(pin.account_id) is not None)
        span = mapping.Period(now // 1000, now // 1000 + 1)
        payer = mapping._sole((p for p in inventory.payers if p.account == pin.account_id), span)
        require(payer and (payer.customer, payer.contract, payer.grant_id) ==
                (pin.customer, pin.contract, pin.grant_id))
        row = db.execute("""SELECT * FROM balances JOIN credit_snapshots USING(grant_id)
            WHERE grant_id=? AND account=? AND checked<=? AND expires>?
            AND grant_id NOT IN (SELECT grant_id FROM credit_dirty)""",
                         (pin.grant_id, pin.account_id, now, now)).fetchone()
        require(row and json.loads(row["owner"]) ==
                [pin.account_id, pin.customer, pin.contract, pin.purchase])
        expires = min(deadline, row["expires"], row["observed"] + 30000,
                      payer.period.end * 1000)
        require(row["observed"] <= row["checked"] <= now < expires)
        totals = summarize(db, pin, now, allow_summary=True)
        free = row["remaining"] - totals["heldE8"] - totals["settledNotPostedE8"]
        require(free == row["usable"] and free >= 0)
        return dict(accountId=pin.account_id, walletId=pin.wallet_id, revision=revision,
                    currency="AUD", asOf=now, expiresAt=expires, prepaidE8=row["remaining"], **totals)
    finally:
        db.execute("ROLLBACK")


def publish(wallet, authority, api):
    """One sweep. Authority supplies current verified assignments independently of Console."""
    db, readers = wallet.db, wallet.readers
    require(not db.in_transaction and api.base == "https://platform.arcforge.au")
    start = clock(readers)
    eligible = roster(authority, start)
    published = unknown = failed = 0
    for account in eligible["accounts"]:
        try:
            now = clock(readers)
            require(start <= now < eligible["expires"])
            pin = authority.wallet_assignment(account, now)
            require(type(pin) is Assignment and pin.account_id == account
                    and str(UUID(pin.wallet_id, version=4)) == pin.wallet_id)
        except Exception:
            unknown += 1
            continue
        try:
            current = api.call("POST", api.base + "/api/runner/wallet/revision", api.headers,
                               dict(accountId=account, walletId=pin.wallet_id))
            revision = current["revision"]
            require(set(current) == {"revision"} and type(revision) is int and 0 < revision < 2**53)
        except Exception:
            failed += 1
            continue
        try:
            observed = clock(readers)
            require(now <= observed < eligible["expires"])
            now = observed
            data = _snapshot(db, readers, pin, revision, now, eligible["expires"])
            require(now <= clock(readers) < data["expiresAt"])
        except Exception:
            unknown += 1
            continue
        try:
            result = api.call("POST", api.base + "/api/runner/wallet/snapshot", api.headers, data)
            require(result == dict(asOf=now, revision=revision)
                    and now <= clock(readers) < data["expiresAt"])
            published += 1
        except Exception:
            failed += 1
    return dict(eligible=len(eligible["accounts"]), published=published, unknown=unknown, failed=failed)


def serve(wallet, authority, api, stop, report):
    """Private host entry. Use a separate query-only connection to the same journal.

    The writer owns checkpoint refresh and settlement. Never run either here.
    Report only aggregate results. None means the sweep itself was unavailable.
    """
    from time import monotonic

    require(wallet.db.execute("PRAGMA query_only").fetchone()[0] == 1)
    while not stop.is_set():
        started = monotonic()
        try:
            counts = publish(wallet, authority, api)
        except Exception:
            counts = None
        report(counts)
        stop.wait(max(1, 10 - (monotonic() - started)))
