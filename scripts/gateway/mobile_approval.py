"""Private, owner-side mobile consent. No listener, execution or credential access."""

from dataclasses import asdict, dataclass
from html import escape
import json
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager


class Refused(Exception):
    """Safe for a generic refusal response."""


@dataclass(frozen=True)
class Job:
    action: str
    target: str
    source: str
    plan: str
    journal: str
    owner: str
    session: str

    def wire(self):
        fields = asdict(self)
        for key, value in fields.items():
            pattern = {"source": "[0-9a-f]{40}", "plan": "[0-9a-f]{64}"}.get(
                key, "[A-Za-z0-9][A-Za-z0-9._:/@=-]{0,159}")
            if not isinstance(value, str) or not re.fullmatch(pattern, value):
                raise Refused
        return json.dumps(fields, sort_keys=True)


@dataclass(frozen=True, repr=False)
class VerifiedLogin:
    """Only the trusted Staff verifier may construct this after code exchange."""
    issuer: str
    audience: str
    subject: str
    nonce: str
    auth_time: int
    hardware_verified: bool


def review_page(job, expires, csrf):
    rows = "".join(f"<dt>{k.title()}</dt><dd>{escape(v)}</dd>"
                   for k, v in asdict(job).items())
    until = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(expires))
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Review one gateway job</title>
<style>
body{{font:1rem/1.45 system-ui;margin:1.5rem auto;padding:0 1.15rem;max-width:34rem;color:#142c3d}}
h1{{font-size:1.45rem;margin:.25rem 0}}
dl{{padding:1rem;background:#f1f6f9;border-radius:.7rem}}
dt,small{{font-size:.85rem;font-weight:650;color:#34586c}}
dd{{margin:0 0 .65rem;overflow-wrap:anywhere;font: .94rem/1.4 monospace}}
dd:last-child{{margin:0}}
form{{display:flex;flex-wrap:wrap;gap:.6rem}}
button{{font:inherit;font-weight:600;padding:.8rem;border:1px solid;border-radius:.45rem;
background:white;color:#982e30;flex:auto}}
button[value=approve]{{background:#145646;color:white}}
</style>
<small>STAFF REVIEW</small>
<h1>Review one gateway job</h1>
<p>Compare every field with your trusted order. Deny if anything differs.</p>
<dl>{rows}</dl><p>Expires at {until}</p>
<form method="post"><input type="hidden" name="csrf" value="{escape(csrf)}">
<button type="submit" name="choice" value="deny">Deny</button>
<button type="submit" name="choice" value="approve">Approve once with security key</button>
</form></html>"""


class Inbox:
    """One connection per worker. Store in a private directory on the owner host."""

    def __init__(self, path, issuer, audience, reviewer, clock=time.time):
        if not all((issuer, audience, reviewer)):
            raise Refused
        self.identity = issuer, audience, reviewer
        self.clock = clock
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        try:
            with self.transaction():
                tables = {r[0] for r in self.db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'")}
                if not tables and not self.db.execute("PRAGMA user_version").fetchone()[0]:
                    self.db.execute("""CREATE TABLE jobs(
                        id TEXT PRIMARY KEY, wire TEXT, reviewer TEXT, expires INTEGER,
                        binding TEXT, csrf TEXT, journal TEXT UNIQUE,
                        state TEXT, nonce TEXT, started INTEGER, last_seen INTEGER)""")
                    self.db.execute("CREATE TABLE audit(id TEXT, event TEXT, observed INTEGER)")
                    self.db.execute("PRAGMA user_version=1")
                elif tables != {"jobs", "audit"} or self.db.execute(
                        "PRAGMA user_version").fetchone()[0] != 1:
                    raise Refused
        except BaseException:
            self.db.close()
            raise

    @contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield int(self.clock())
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def _record(self, key, state, now, nonce=None):
        self.db.execute("UPDATE jobs SET state=?, nonce=?, started=?, last_seen=? WHERE id=?",
                        (state, nonce, now, now, key))
        self.db.execute("INSERT INTO audit VALUES (?,?,?)", (key, state, now))

    def issue(self, job, deadline):
        with self.transaction() as now:
            if type(deadline) is not int or deadline <= now:
                raise Refused
            key = secrets.token_hex(24)
            self.db.execute("INSERT INTO jobs(id,wire,reviewer,expires,binding,journal) VALUES (?,?,?,?,?,?)",
                            (key, job.wire(), self.identity[2], min(now + 300, deadline),
                             json.dumps(self.identity), job.journal))
            self._record(key, "pending", now)
            return key

    def _active(self, key, now):
        row = self.db.execute("SELECT * FROM jobs WHERE id=?", (key,)).fetchone()
        if not row or row["binding"] != json.dumps(self.identity) or row["state"] not in (
                "pending", "challenge", "approved"):
            return None
        if not row["last_seen"] <= now < row["expires"]:
            self._record(key, "expired", now)
            return None
        self.db.execute("UPDATE jobs SET last_seen=? WHERE id=?", (now, key))
        return row

    def pending(self, subject):
        """Return private request handles to the authenticated server session."""
        if subject != self.identity[2]:
            raise Refused
        with self.transaction() as now:
            keys = self.db.execute(
                "SELECT id FROM jobs WHERE binding=? AND state='pending' ORDER BY rowid",
                (json.dumps(self.identity),)).fetchall()
            result = []
            for (key,) in keys:
                row = self._active(key, now)
                if row:
                    result.append((key, json.loads(row["wire"])["journal"], row["expires"]))
            return result

    def view(self, key, subject):
        with self.transaction() as now:
            row = self._active(key, now)
            if row and subject == row["reviewer"] and row["state"] == "pending":
                csrf = secrets.token_urlsafe(32)
                self.db.execute("UPDATE jobs SET csrf=? WHERE id=?", (csrf, key))
                self.db.execute("INSERT INTO audit VALUES (?,?,?)", (key, "viewed", now))
                return review_page(Job(**json.loads(row["wire"])), row["expires"], csrf)
        raise Refused

    def choose(self, key, subject, choice, csrf):
        with self.transaction() as now:
            row = self._active(key, now)
            if (row and subject == row["reviewer"] and row["csrf"]
                    and isinstance(csrf, str) and csrf.isascii()
                    and secrets.compare_digest(csrf, row["csrf"])):
                if choice == "deny":
                    self._record(key, "denied", now)
                    return None
                if choice == "approve" and row["state"] == "pending":
                    nonce = secrets.token_urlsafe(32)
                    self._record(key, "challenge", now, nonce)
                    return {"nonce": nonce, "prompt": "login", "max_age": 0,
                            "client_id": self.identity[1]}
        raise Refused

    def finish(self, key, login):
        with self.transaction() as now:
            row = self._active(key, now)
            if not row or row["state"] != "challenge":
                return False
            ok = (isinstance(login, VerifiedLogin)
                  and (login.issuer, login.audience, login.subject) == self.identity
                  and login.hardware_verified is True
                  and type(login.auth_time) is int
                  and row["started"] < login.auth_time <= now
                  and login.nonce == row["nonce"])
            self._record(key, "approved" if ok else "refused", now)
            return ok

    def revoke(self, key):
        with self.transaction() as now:
            if self._active(key, now):
                self._record(key, "revoked", now)
                return True
            return False

    def claim(self, key, current):
        # Only the installed owner calls this under its existing job lock.
        with self.transaction() as now:
            row = self._active(key, now)
            if not row or row["state"] != "approved":
                return False
            events = [r[0] for r in self.db.execute(
                "SELECT event FROM audit WHERE id=? ORDER BY rowid", (key,))]
            if ("viewed" not in events or [e for e in events if e != "viewed"] !=
                    ["pending", "challenge", "approved"]):
                self._record(key, "incomplete", now)
                return False
            try:
                ok = current.wire() == row["wire"]
            except Refused:
                ok = False
            self._record(key, "spent" if ok else "changed", now)
            return ok
