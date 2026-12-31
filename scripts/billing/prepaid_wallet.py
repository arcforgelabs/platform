"""Inactive single-writer prepaid admission. Never sends money or provider requests."""
from dataclasses import asdict
from datetime import datetime, timezone
import json

import credit_signals
import payer_mapping
from router_runtime import MAX_VERSION, canonical, identifier, require, validate
from verify_prepaid import verify_grant


class Insufficient(Exception):
    """Map only this denial to 402. Unknown state must fail closed."""


def amount(value):
    require(type(value) is int and 0 <= value <= MAX_VERSION)
    return value


class Wallet:
    def __init__(self, runtime, readers):
        self.runtime, self.db, self.readers = runtime, runtime.db, readers
        require(not self.db.in_transaction)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS balances(
                grant_id TEXT PRIMARY KEY, owner TEXT UNIQUE NOT NULL,
                observed INTEGER NOT NULL, remaining INTEGER NOT NULL, evidence TEXT NOT NULL
            ) STRICT;
            CREATE TABLE IF NOT EXISTS holds(
                request TEXT PRIMARY KEY, reservation TEXT UNIQUE NOT NULL,
                grant_id TEXT NOT NULL, service TEXT NOT NULL, policy TEXT NOT NULL,
                month TEXT NOT NULL, proof TEXT NOT NULL, quote TEXT NOT NULL,
                outstanding INTEGER NOT NULL, micros INTEGER NOT NULL,
                receipt TEXT, source TEXT UNIQUE, reflected INTEGER NOT NULL DEFAULT 0
            ) STRICT;
            CREATE INDEX IF NOT EXISTS wallet_scope ON holds(grant_id,reflected);
            CREATE INDEX IF NOT EXISTS monthly_cap ON holds(grant_id,service,month);
            CREATE TABLE IF NOT EXISTS prepaid_outbox(
                transaction_id TEXT PRIMARY KEY, body TEXT NOT NULL,
                state TEXT NOT NULL DEFAULT 'queued' CHECK(state IN ('queued','claimed','accepted'))
            ) STRICT;
        """)

        credit_signals.install(self.db)
        runtime.wallet_checkpoint = lambda: credit_signals.flush(self.db, readers)

    def _checkpoint(self, proof, *, matched_days=frozenset()):
        grant = proof.grant_id
        owner = canonical([proof.account, proof.customer, proof.contract, proof.purchase])
        prior = self.db.execute("SELECT * FROM balances WHERE grant_id=?", (grant,)).fetchone()
        received = set(proof.reflected_ids)
        if prior:
            require(prior["owner"] == owner and prior["observed"] <= proof.observed_at)
            if prior["observed"] == proof.observed_at:
                require(prior["evidence"] == proof.balance_evidence)
            confirmed = {r[0] for r in self.db.execute(
                "SELECT reservation FROM holds WHERE grant_id=? AND reflected=1", (grant,))}
            require(confirmed <= received)
            decrease = 0
            for key in received - confirmed:
                row = self.db.execute("""SELECT outstanding,policy FROM holds WHERE grant_id=?
                    AND reservation=? AND receipt IS NOT NULL AND outstanding>0""", (grant, key)).fetchone()
                require(row and proof.observed_at > prior["observed"]
                        and prior["evidence"] != proof.balance_evidence)
                # Only the reconciler with a matched supplier report and
                # event readback may clear an aggregate OpenAI charge.
                if key.startswith("openai_day_"):
                    require(row["policy"] == "key_day" and key in matched_days)
                decrease += row[0]
                self.db.execute("UPDATE holds SET reflected=1 WHERE reservation=?", (key,))
            require(prior["remaining"] - decrease == proof.remaining_e8)
        else:
            require(not received)
        self.db.execute("""INSERT INTO balances VALUES(?,?,?,?,?)
            ON CONFLICT(grant_id) DO UPDATE SET observed=excluded.observed,
            remaining=excluded.remaining, evidence=excluded.evidence""",
                        (grant, owner, proof.observed_at, proof.remaining_e8, proof.balance_evidence))
        total = self.db.execute("""SELECT coalesce(sum(outstanding),0) FROM holds
            WHERE grant_id=? AND reflected=0""", (grant,)).fetchone()[0]
        credit_signals.checkpoint(self.db, proof)
        return proof.remaining_e8 - total

    def _funding(self, job, revision, service, resource, at):
        if service == "ai":
            validate(job)
        binding = dict(job, revision=revision)
        proof = verify_grant(payer_mapping, self.readers.inventory(at), binding, at, self.readers,
                             service=service, resource=resource)
        if service == "ai":
            require(self.db.execute("""SELECT 1 FROM owners WHERE account=? AND customer=?
                AND contract=? AND grant_id=? AND purchase=? AND service=?""",
                                     (proof.account, proof.customer, proof.contract, proof.grant_id,
                                      proof.purchase, proof.service_account_id)).fetchone())
        return binding, proof

    def available_e8(self, job, revision, service, resource=None):
        """Authenticated server callers only. A balance observation never authorizes a send."""
        with self.runtime._write():
            at = amount(self.readers.now_ms())
            _, proof = self._funding(dict(job), revision, service, resource, at)
            free = amount(self._checkpoint(proof))
            require(at <= amount(self.readers.now_ms()) < proof.expires)
            return free

    def reserve(self, job, revision, quote):
        """Return the new reservation ID once. Any exception forbids dispatch."""
        job, q = dict(job), dict(quote)
        with self.runtime._write():
            at, service = q["reservedAt"], q["service"]
            binding, proof = self._funding(job, revision, service, None if service == "ai" else q["resource"], at)
            require(set(q) == {"service", "requestId", "reservationId", "resource", "policy",
                               "maximumE8", "priceId", "reservedAt", "expires", "ceilingMicros", "model"})
            require(all(identifier(q[k]) for k in ("requestId", "reservationId", "policy", "priceId")))
            require(not any(q[k].startswith(("openai_day_", "edge_pool_", "allow_")) for k in ("requestId", "reservationId")))
            # Infrastructure identifiers have already passed payer_mapping.Resource.
            require(service != "ai" or identifier(q["resource"]))
            require(type(q["model"]) is str and amount(q["expires"]) > at)
            if service == "ai":
                require(not self.db.execute("SELECT 1 FROM edge_allowances WHERE account=? AND closed IS NULL",
                                            (job["account"],)).fetchone())
                require(at // 86400000 == amount(self.readers.now_ms()) // 86400000)
            require(self.readers.quote_verified(dict(binding), dict(q), proof) is True)
            maximum, ceiling = amount(q["maximumE8"]), amount(q["ceilingMicros"])
            require(maximum > 0 and (ceiling > 0 if service == "ai" else ceiling == 0))
            require(not self.db.execute("SELECT 1 FROM holds WHERE request=? OR reservation=?",
                                        (q["requestId"], q["reservationId"])).fetchone())
            free = self._checkpoint(proof)
            month = datetime.fromtimestamp(at // 1000, timezone.utc).strftime("%Y-%m")
            used = self.db.execute("""SELECT coalesce(sum(micros),0) FROM holds
                WHERE grant_id=? AND service=? AND month=?""",
                                   (proof.grant_id, service, month)).fetchone()[0]
            denied = maximum > free or used + ceiling > 100_000
            if not denied:
                self.db.execute("""INSERT INTO holds(request,reservation,grant_id,service,policy,
                    month,proof,quote,outstanding,micros) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                                (q["requestId"], q["reservationId"], proof.grant_id, service, q["policy"],
                                 month, canonical(asdict(proof)), canonical(q), maximum, ceiling))
                if service == "ai":
                    owner = {k: job[k] for k in ("account", "customer", "contract", "grantId")}
                    self.runtime._journal_locked(job, revision, dict(q, **owner, verified=True, held=True))
            require(at <= amount(self.readers.now_ms()) < min(proof.expires, q["expires"]))
        if denied:
            raise Insufficient()
        return q["reservationId"]

    def claim_ai(self, job, revision, quote):
        """One local dispatch claim. The serving edge must enforce this fence atomically."""
        job, q = dict(job), dict(quote)
        validate(job)
        with self.runtime._write():
            key = q["reservationId"]
            require(not self.db.execute("SELECT 1 FROM edge_imports WHERE reservation=?", (key,)).fetchone())
            row = self.db.execute("""SELECT * FROM holds WHERE reservation=? AND service='ai'
                AND receipt IS NULL""", (key,)).fetchone()
            require(row and row["quote"] == canonical(q) and not row["reflected"]
                    and row["outstanding"] == q["maximumE8"] and row["micros"] == q["ceilingMicros"])
            call = self.db.execute("SELECT * FROM chargeable_calls WHERE reservation=?", (key,)).fetchone()
            require(call and call["account"] == job["account"] and type(revision) is int
                    and call["revision"] == revision and call["usage"] is None)
            state = self.runtime._row(job["account"])
            require(not state["frozen"] and state["pending"] is None)
            require(self.runtime.attested_revision(job["account"], job) == revision
                    and self.runtime.ready(dict(job), revision) is True)
            proof = json.loads(row["proof"])
            at = amount(self.readers.now_ms())
            day_end = (q["reservedAt"] // 86400000 + 1) * 86400000
            expires = min(proof["expires"], q["expires"], day_end)
            require(q["reservedAt"] <= at < expires)
            _, current = self._funding(job, revision, "ai", None, at)
            require(current.grant_id == row["grant_id"])
            for field in ("account", "customer", "contract", "grant_id", "purchase", "project",
                          "key_ref", "service_account_id", "version", "revision"):
                require(proof[field] == getattr(current, field))
            # The checkpoint already subtracts this reservation. Exact funding is sufficient.
            require(self._checkpoint(current) >= 0)
            require(self.readers.claim_verified(dict(job, revision=revision), dict(q), proof.copy()) is True)
            expires = min(expires, current.expires)
            require(at <= amount(self.readers.now_ms()) < expires)
            self.db.execute("INSERT INTO claims VALUES(?,?)", (key, state["epoch"]))
            return dict(self.runtime._dispatch(job, call), freezeId=state["epoch"], expires=expires)

    def cancel_ai(self, job, revision, quote):
        """Cancel before dispatch claim. Claim and cancellation share the writer lock."""
        return self._release_ai(job, revision, quote, None)

    def release_ai(self, job, revision, quote, envelope):
        """Release after claim only on independent proof of terminal non-use."""
        require(type(envelope) is dict and set(envelope) == {"requestId", "reservationId", "evidence"})
        require(all(identifier(v) for v in envelope.values()))
        return self._release_ai(job, revision, quote, dict(envelope))

    def _release_ai(self, job, revision, quote, envelope):
        job, q = dict(job), dict(quote)
        validate(job)
        require(type(revision) is int and 0 < revision <= MAX_VERSION)
        with self.runtime._write():
            key = q["reservationId"]
            require(not self.db.execute("SELECT 1 FROM edge_imports WHERE reservation=?", (key,)).fetchone())
            row = self.db.execute("""SELECT * FROM holds WHERE reservation=? AND service='ai'
                AND receipt IS NULL AND reflected=0""", (key,)).fetchone()
            require(row and row["quote"] == canonical(q) and row["grant_id"] == job["grantId"])
            call = self.db.execute("SELECT * FROM calls WHERE reservation=?", (key,)).fetchone()
            require(call and call["account"] == job["account"] and call["revision"] == revision
                    and call["request"] == row["request"] == q["requestId"]
                    and call["usage"] is None and call["generation"] is None)
            require(canonical(self.runtime._binding(job["account"], revision)) == canonical(job))
            claim = self.db.execute("SELECT epoch FROM claims WHERE reservation=?", (key,)).fetchone()
            require((claim is None) == (envelope is None))
            evidence = None
            if envelope is not None:
                require(envelope["reservationId"] == key and envelope["requestId"] == call["request"])
                evidence = envelope["evidence"]
            prior = self.db.execute("SELECT evidence FROM ai_releases WHERE reservation=?", (key,)).fetchone()
            if prior:
                require(prior["evidence"] == evidence)
                return False
            if claim:
                dispatch = dict(self.runtime._dispatch(job, call), freezeId=claim["epoch"])
                require(self.readers.no_charge_verified(dispatch, dict(envelope)) is True)
            self.db.execute("INSERT INTO ai_releases VALUES(?,?)", (key, evidence))
            self.db.execute("UPDATE holds SET outstanding=0,micros=0 WHERE reservation=?", (key,))
            return True

    def settle(self, envelope, *, expected_reservation=None):
        """Replace the hold with one final cost. Unknown outcomes retain the hold."""
        with self.runtime._write():
            receipt = self.readers.authenticate(envelope)
            require(set(receipt) == {"reservationId", "sourceId", "amountE8", "micros", "evidence"})
            require(all(identifier(receipt[k]) for k in ("reservationId", "sourceId", "evidence")))
            key = receipt["reservationId"]
            require(not self.db.execute("SELECT 1 FROM edge_imports WHERE reservation=?", (key,)).fetchone())
            if expected_reservation is not None:
                require(key == expected_reservation)
            row = self.db.execute("SELECT * FROM holds WHERE reservation=?", (key,)).fetchone()
            require(row is not None)
            encoded = canonical(receipt)
            if row["receipt"] is not None:
                require(encoded == row["receipt"])
                return False
            call = self.db.execute("SELECT * FROM chargeable_calls WHERE reservation=?", (key,)).fetchone()
            if row["service"] == "ai":
                require(self.db.execute("SELECT 1 FROM claims WHERE reservation=?", (key,)).fetchone())
                require(call and call["usage"] and call["generation"] == receipt["sourceId"])
            else:
                require(call is None)
            require(self.readers.final_verified(json.loads(row["proof"]), json.loads(row["quote"]),
                                                dict(call) if call else None, dict(receipt)) is True)
            require(amount(receipt["amountE8"]) <= row["outstanding"]
                    and amount(receipt["micros"]) <= row["micros"])
            self.db.execute("""UPDATE holds SET outstanding=?,micros=?,receipt=?,source=?
                WHERE reservation=?""", (receipt["amountE8"], receipt["micros"], encoded,
                                         receipt["sourceId"], key))
            return True
