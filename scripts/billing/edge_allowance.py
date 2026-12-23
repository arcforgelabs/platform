"""Reserve a bounded portion of real prepaid funds before delegating dispatch.

One open allowance per organisation. Neither elapsed time nor lack of replies
from the tenant releases a hold. A remote terminal fence and all used slots
must be authenticated and imported first.
"""
from dataclasses import asdict
from datetime import datetime, timezone
import json
import re
import secrets

import daily_fx
from prepaid_wallet import Insufficient, amount
from router_runtime import OWNER, canonical, identifier, require, validate

IDENTITY = (*OWNER, "keyRef", "version")
TERMS = ("policy resource generation credentialId model priceId expires maxInputBytes "
         "maxOutputTokens ceilingMicros maximumE8 calls").split()
FIELDS = ("allowanceId account customer contract grantId purchase project serviceAccountId keyRef "
          "version revision policy resource freezeId generation credentialId model priceId at expires "
          "maxInputBytes maxOutputTokens ceilingMicros maximumE8 calls").split()


def message(a):
    require(set(a) == set(FIELDS))
    values = [a[k] for k in FIELDS]
    for k in (*IDENTITY[:-1], "policy", "resource", "generation", "credentialId", "priceId"):
        require(identifier(a[k]))
    require(re.fullmatch("[bc][0-9a-hjkmnp-tv-z]{5}", a["resource"]))
    require(a["policy"] == "box_" + a["resource"] and a["credentialId"] == a["policy"] + "_key")
    require(re.fullmatch("proj_[A-Za-z0-9_-]{1,175}", a["project"]))
    require(re.fullmatch("edge_pool_[a-f0-9]{32}", a["allowanceId"]))
    require(re.fullmatch("[a-f0-9]{64}", a["freezeId"]))
    require(re.fullmatch("[a-zA-Z0-9_.-]{1,180}", a["model"]))
    for k in ("version", "revision", "at", *TERMS[6:]):
        require(amount(a[k]) > 0)
    require(a["calls"] <= 1000 and a["calls"] * a["ceilingMicros"] <= 100000)
    require(a["at"] < a["expires"] <= min(a["at"] + 60000, (a["at"] // daily_fx.DAY + 1) * daily_fx.DAY))
    return canonical(["arcforge-allowance-v1", "production", "openai", *values]).encode("ascii")


def issue(wallet, job, revision, terms, authority):
    """All limits must be checked against the current policy and a verified price ceiling."""
    rt, db = wallet.runtime, wallet.db
    j, t = dict(job), dict(terms)
    validate(j)
    require(set(t) == set(TERMS))
    account = j["account"]
    with rt._write():
        now = amount(wallet.readers.now_ms())
        require(wallet.readers.authoritative_time(now) is True)
        state = rt._row(account)
        require(state and not state["frozen"] and state["pending"] is None)
        require(state["revision"] == revision and rt.attested_revision(account, j) == revision)
        require(rt.ready(dict(j), revision) is True)
        require(not db.execute("SELECT 1 FROM edge_allowances WHERE account=? AND closed IS NULL",
                               (account,)).fetchone())
        require(not db.execute("""SELECT 1 FROM chargeable_calls c LEFT JOIN claims d USING(reservation)
            WHERE c.account=? AND (d.reservation IS NULL OR c.usage IS NULL)""", (account,)).fetchone())
        binding, proof = wallet._funding(j, revision, "ai", None, now)
        pool = "edge_pool_" + secrets.token_hex(16)
        a = dict(t, **{k: j[k] for k in IDENTITY}, allowanceId=pool, at=now,
                 revision=revision, freezeId=state["epoch"])
        data = message(a)
        require(a["expires"] <= proof.expires)
        rate = daily_fx.lookup(db, now)
        require(a["maximumE8"] == daily_fx.aud_e8(a["ceilingMicros"] * 1000, rate, ceiling=True))
        require(authority.allowance_verified(binding, dict(a), proof) is True)
        total = amount(a["maximumE8"] * a["calls"])
        micros = a["ceilingMicros"] * a["calls"]
        month = datetime.fromtimestamp(now // 1000, timezone.utc).strftime("%Y-%m")
        spent = db.execute("""SELECT coalesce(sum(micros),0) FROM holds
            WHERE grant_id=? AND service='ai' AND month=?""", (proof.grant_id, month)).fetchone()[0]
        denied = wallet._checkpoint(proof) < total or spent + micros > 100000
        if not denied:
            db.execute("INSERT INTO edge_allowances VALUES(?,?,?,?,?,NULL)",
                       (pool, account, revision, now, a["expires"]))
            db.execute("""INSERT INTO holds(request,reservation,grant_id,service,policy,month,
                proof,quote,outstanding,micros) VALUES(?,?,?,'ai',?,?,?,?,?,?)""",
                       (pool, pool, proof.grant_id, a["policy"], month, canonical(asdict(proof)),
                        canonical(a), total, micros))
        require(now <= amount(wallet.readers.now_ms()) < a["expires"])
    if denied:
        raise Insufficient()
    # Sign only committed holds. Lost responses require explicit close at the
    # assigned tenant object, even if it never received the installation.
    signature = authority.sign_ed25519_once(data)
    require(type(signature) is bytes and len(signature) == 64)
    require(now <= amount(wallet.readers.now_ms()) < a["expires"])
    return dict(allowance=a, signature=signature.hex())


def close(wallet, authority, envelope):
    """Release only the unused portion after an irreversible remote close."""
    with wallet.runtime._write():
        db = wallet.db
        end = authority.authenticate_close(envelope)
        require(set(end) == {"allowanceId", "closed", "consumed"} and end["closed"] is True)
        pool, used = end["allowanceId"], amount(end["consumed"])
        row = db.execute("""SELECT e.closed,h.quote,h.outstanding,h.micros FROM edge_allowances e
            JOIN holds h ON e.id=h.reservation WHERE e.id=? AND h.receipt IS NULL""", (pool,)).fetchone()
        require(row)
        if row["closed"] is not None:
            require(canonical(end) == row["closed"])
            return False
        a = json.loads(row["quote"])
        message(a)
        require(a["allowanceId"] == pool and used <= a["calls"])
        require(authority.terminal_verified(dict(a), dict(end), envelope) is True)
        slots = {r[0] for r in db.execute("SELECT reservation FROM edge_imports WHERE pool=?", (pool,))}
        require(slots == {f"allow_{pool}_{i}" for i in range(1, used + 1)})
        left = a["calls"] - used
        require(row["outstanding"] == left * a["maximumE8"] and row["micros"] == left * a["ceilingMicros"])
        db.execute("UPDATE holds SET outstanding=0,micros=0 WHERE reservation=?", (pool,))
        db.execute("UPDATE edge_allowances SET closed=? WHERE id=?", (canonical(end), pool))
        return True
