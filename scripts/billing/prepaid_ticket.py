"""Private wallet to Worker bridge. No key access, inference, or automatic retries."""
from hashlib import sha256
import json
import re

import key_day
from prepaid_wallet import Insufficient
from router_runtime import MAX_VERSION, Held, canonical, require

FIELDS = ("account customer contract grantId purchase project serviceAccountId keyRef "
          "version revision policy resource freezeId supplier requestId reservationId "
          "model at expires ceilingMicros").split()
PREFIX = ["arcforge-prepaid-v1", "production", "POST", "https://api.openai.com/v1/responses"]


def operation_digest(model, text, limit):
    require(type(model) is str and re.fullmatch(r"[A-Za-z0-9_.-]{1,180}", model))
    require(type(text) is str and text and type(limit) is int and 0 < limit <= MAX_VERSION)
    body = dict(model=model, input=text, max_output_tokens=limit, store=False)
    return sha256(json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def admission_bytes(claim, quote, digest):
    require(set(claim) == set(FIELDS) and claim["supplier"] == "openai")
    values = PREFIX + [claim[k] for k in FIELDS] + [quote["priceId"], quote["maximumE8"], digest]
    require(all((type(v) is str and v.isascii()) or (type(v) is int and 0 < v <= MAX_VERSION)
                for v in values))
    return canonical(values).encode("ascii")


class Tickets:
    def __init__(self, wallet, authority):
        self.wallet, self.authority = wallet, authority
        wallet.db.execute("""CREATE TABLE IF NOT EXISTS prepaid_operations(
            request TEXT PRIMARY KEY, reservation TEXT UNIQUE NOT NULL,
            digest TEXT NOT NULL, quote TEXT NOT NULL
        ) STRICT""")

    def reserve(self, job, revision, quote, text, output_limit):
        """First commit the real wallet hold. Only its winner may seal the operation."""
        w = self.wallet
        try:
            j, q = dict(job), dict(quote)
            digest = operation_digest(q["model"], text, output_limit)
            require(self.authority.operation_verified(dict(j), revision, dict(q), digest) is True)
            reservation = key_day.reserve_openai(w, j, revision, q)
            # A crash between transactions leaves an unsealed, unsignable hold.
            # Do not backfill it from caller input. Cancel via verified non-use.
            with w.runtime._write():
                self._match(j, revision, q)
                w.db.execute("INSERT INTO prepaid_operations VALUES(?,?,?,?)",
                             (q["requestId"], reservation, digest, canonical(q)))
            return reservation
        except Insufficient:
            raise
        except Exception:
            pass
        raise Held("prepaid reservation unavailable")

    def _match(self, job, revision, q):
        w = self.wallet
        row = w.db.execute("""SELECT h.quote FROM holds h
            JOIN chargeable_calls c USING(reservation)
            LEFT JOIN claims d USING(reservation)
            WHERE h.request=? AND h.reservation=? AND h.receipt IS NULL
              AND c.account=? AND c.revision=? AND d.reservation IS NULL""",
                           (q["requestId"], q["reservationId"], job["account"], revision)).fetchone()
        require(row and row[0] == canonical(q))
        require(canonical(w.runtime._binding(job["account"], revision)) == canonical(job))

    def claim(self, job, revision, quote, text, output_limit):
        """Only one committed claim can request a signature. Never return to a client."""
        w = self.wallet
        try:
            j, q = dict(job), dict(quote)
            digest = operation_digest(q["model"], text, output_limit)
            with w.runtime._write():
                self._match(j, revision, q)
                row = w.db.execute("""SELECT digest, quote FROM prepaid_operations
                    WHERE request=? AND reservation=?""",
                                   (q["requestId"], q["reservationId"])).fetchone()
                require(row and row[0] == digest and row[1] == canonical(q))
                require(self.authority.operation_verified(dict(j), revision, dict(q), digest) is True)
            # claim_ai repeats funding and identity checks and rejects any
            # concurrent claim or cancellation under its own writer lock.
            claim = w.claim_ai(j, revision, q)
            message = admission_bytes(claim, q, digest)
            signature = self.authority.sign_ed25519_once(message)
            require(type(signature) is bytes and len(signature) == 64)
            now = w.readers.now_ms()
            require(type(now) is int and claim["at"] <= now < claim["expires"])
            return dict(claim=claim, priceId=q["priceId"], maximumE8=q["maximumE8"],
                        sha256=digest, signature=signature, input=text, outputLimit=output_limit)
        except Exception:
            pass
        raise Held("prepaid claim held for reconciliation")
