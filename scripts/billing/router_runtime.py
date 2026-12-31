"""Inactive dedicated OpenAI runtime boundary for openai_provisioning.first_credit.

No entry point or network client. The trusted authority must authenticate fresh
runtime readbacks and atomically enforce revision, freeze and no fallback at the
actual dispatch point. Local state alone is never proof of a remote change.
"""
from contextlib import contextmanager
import json
import secrets
import sqlite3

from openai_provisioning import ACCOUNT, IDENTIFIER, MAX_VERSION, Held, require, valid_key


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def identifier(value):
    return isinstance(value, str) and IDENTIFIER.fullmatch(value) is not None


OWNER = ("account", "customer", "contract", "grantId", "purchase", "project", "serviceAccountId")


def validate(job):
    require(type(job) is dict and set(job) == {*OWNER, "keyRef", "secretRef", "version", "provider"})
    require(all(identifier(job[k]) for k in (*OWNER, "keyRef")))
    require(ACCOUNT.fullmatch(job["account"]) and job["account"] != "c8g5zq")
    require(job["provider"] == "openai" and job["project"].startswith("proj_"))
    require(type(job["version"]) is int and 1 <= job["version"] <= MAX_VERSION)
    require(job["secretRef"] == f"prod/openai/{job['account']}/v{job['version']}")


class Runtime:
    """Single durable coordinator. Only trusted server dependencies may construct this."""

    def __init__(self, path, authority, verify, ready, payer, verify_usage):
        require(bool(path) and str(path) != ":memory:")
        self.authority, self.verify, self.ready, self.payer = authority, verify, ready, payer
        self.verify_usage = verify_usage
        self.wallet_checkpoint = None
        self.db = sqlite3.connect(path, isolation_level=None, timeout=2)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA synchronous=FULL;
            CREATE TABLE IF NOT EXISTS tenants(
                account TEXT PRIMARY KEY, frozen INTEGER NOT NULL, revision INTEGER NOT NULL,
                pending TEXT, epoch TEXT NOT NULL) STRICT;
            CREATE TABLE IF NOT EXISTS owners(
                account TEXT PRIMARY KEY, customer TEXT UNIQUE NOT NULL, contract TEXT UNIQUE NOT NULL,
                grant_id TEXT UNIQUE NOT NULL, purchase TEXT UNIQUE NOT NULL, service TEXT UNIQUE NOT NULL
            ) STRICT;
            CREATE TABLE IF NOT EXISTS versions(
                account TEXT, revision INTEGER, binding TEXT NOT NULL, key_id TEXT UNIQUE NOT NULL,
                PRIMARY KEY(account,revision)) STRICT;
            CREATE TABLE IF NOT EXISTS edge_allowances(
                id TEXT PRIMARY KEY, account TEXT NOT NULL, revision INTEGER NOT NULL,
                issued INTEGER NOT NULL, expires INTEGER NOT NULL, closed TEXT
            ) STRICT;
            CREATE UNIQUE INDEX IF NOT EXISTS one_edge_pool
                ON edge_allowances(account) WHERE closed IS NULL;
            CREATE TABLE IF NOT EXISTS edge_imports(
                pool TEXT NOT NULL, request TEXT PRIMARY KEY, reservation TEXT UNIQUE NOT NULL,
                receipt TEXT NOT NULL
            ) STRICT;
            CREATE TABLE IF NOT EXISTS bridge_observations(
                reservation TEXT PRIMARY KEY, provider_request TEXT UNIQUE NOT NULL,
                digest TEXT NOT NULL) STRICT;
            CREATE TABLE IF NOT EXISTS prepaid_operations(
                request TEXT PRIMARY KEY, reservation TEXT UNIQUE NOT NULL,
                digest TEXT NOT NULL, quote TEXT NOT NULL
            ) STRICT;
            CREATE TABLE IF NOT EXISTS claims(
                reservation TEXT PRIMARY KEY, epoch TEXT NOT NULL
            ) STRICT;
            CREATE TABLE IF NOT EXISTS calls(
                account TEXT, request TEXT, revision INTEGER, reservation TEXT UNIQUE NOT NULL,
                at INTEGER NOT NULL, policy TEXT NOT NULL, resource TEXT NOT NULL, model TEXT NOT NULL,
                ceiling INTEGER NOT NULL, generation TEXT UNIQUE, usage TEXT,
                PRIMARY KEY(account,request)) STRICT;
            CREATE UNIQUE INDEX IF NOT EXISTS logical_request ON calls(request);
            CREATE TABLE IF NOT EXISTS ai_releases(
                reservation TEXT PRIMARY KEY, evidence TEXT UNIQUE
            ) STRICT;
            CREATE VIEW IF NOT EXISTS chargeable_calls AS
                SELECT * FROM calls WHERE NOT EXISTS (
                    SELECT 1 FROM ai_releases WHERE ai_releases.reservation=calls.reservation
                );
        """)

    @contextmanager
    def _write(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            if self.wallet_checkpoint is not None:
                self.wallet_checkpoint()
            self.db.execute("COMMIT")
        except Exception:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise Held("runtime reconciliation required") from None

    def _row(self, account):
        return self.db.execute("SELECT * FROM tenants WHERE account=?", (account,)).fetchone()

    def _binding(self, account, revision):
        row = self.db.execute("SELECT binding FROM versions WHERE account=? AND revision=?",
                              (account, revision)).fetchone()
        require(row is not None)
        return json.loads(row["binding"])

    def _observe(self, account, job, *, frozen=None):
        # The verifier is independent of the transport. It must validate the
        # issuer, audience, signature, challenge and freshness before decoding.
        nonce = secrets.token_hex(32)
        receipt = self.verify(self.authority.read(account, nonce), nonce)
        require(receipt["account"] == account and receipt["provider"] == "openai")
        require(type(receipt["revision"]) is int and 0 <= receipt["revision"] <= MAX_VERSION)
        require(type(receipt["frozen"]) is bool and receipt["fallback"] is False)
        require(receipt["freezeId"] == self._row(account)["epoch"])
        if frozen is not None:
            require(receipt["frozen"] is frozen)
        if receipt["frozen"]:
            require(receipt["drained"] is True)
        if job is None:
            require(receipt["legacyVerified"] is True and receipt["binding"] is None)
        else:
            validate(job)
            require(job["account"] == account and canonical(receipt["binding"]) == canonical(job))
            require(receipt["exclusive"] is True and receipt["identityVerified"] is True)
        return receipt["revision"]

    def freeze_and_drain(self, account):
        require(ACCOUNT.fullmatch(account) and account != "c8g5zq")
        # Commit first. Neither failure nor an uncertain response lifts the fence.
        epoch = secrets.token_hex(32)
        with self._write():
            self.db.execute("""INSERT INTO tenants VALUES(?,1,0,NULL,?)
                ON CONFLICT(account) DO UPDATE SET frozen=1, epoch=excluded.epoch""", (account, epoch))
        self.authority.freeze_and_drain(account, epoch)
        require(self.frozen_and_drained(account))

    def frozen_and_drained(self, account):
        row = self._row(account)
        require(row and row["frozen"])
        require(not self.db.execute("SELECT 1 FROM edge_allowances WHERE account=? AND closed IS NULL",
                                    (account,)).fetchone())
        require(not self.db.execute("SELECT 1 FROM chargeable_calls WHERE account=? AND usage IS NULL",
                                    (account,)).fetchone())
        job = self._binding(account, row["revision"]) if row["revision"] else None
        observed = self._observe(account, job, frozen=True)
        require(not job or observed == row["revision"])
        return True

    def attested_revision(self, account, job):
        row = self._row(account)
        require(row and row["pending"] is None)
        if job is None:
            require(row["frozen"] and row["revision"] == 0)
            return self._observe(account, None, frozen=True)
        require(canonical(self._binding(account, row["revision"])) == canonical(job))
        revision = self._observe(account, job, frozen=bool(row["frozen"]))
        require(revision == row["revision"])
        return revision

    def installed_exclusively(self, job):
        return self.attested_revision(job["account"], job) > 0

    def replace_exclusively(self, job, value, *, expected_revision):
        validate(job)
        require(valid_key(value) and type(expected_revision) is int)
        account = job["account"]
        with self._write():
            row = self._row(account)
            require(row and row["frozen"] and row["pending"] is None)
            prior = self._binding(account, row["revision"]) if row["revision"] else None
            require(job["version"] == (prior["version"] + 1 if prior else 1))
            require(not prior or all(job[k] == prior[k] for k in OWNER))
            require(self.frozen_and_drained(account))
            require(self.attested_revision(account, prior) == expected_revision)
            require(not self.db.execute("SELECT 1 FROM versions WHERE key_id=?", (job["keyRef"],)).fetchone())
            if not prior:
                self.db.execute("INSERT INTO owners VALUES(?,?,?,?,?,?)",
                                (account, job["customer"], job["contract"], job["grantId"],
                                 job["purchase"], job["serviceAccountId"]))
            self.db.execute("UPDATE tenants SET pending=? WHERE account=?", (job["keyRef"], account))
        # A lost ACK leaves pending durable. Recovery must reconcile, never retry blindly.
        self.authority.replace(dict(job), value, expected_revision=expected_revision,
                               freeze_id=row["epoch"])
        installed = self._observe(account, job, frozen=True)
        require(installed > expected_revision)
        with self._write():
            after = self._row(account)
            require(after["frozen"] and after["epoch"] == row["epoch"]
                    and after["pending"] == job["keyRef"])
            self.db.execute("INSERT INTO versions VALUES(?,?,?,?)",
                            (account, installed, canonical(job), job["keyRef"]))
            self.db.execute("UPDATE tenants SET pending=NULL, revision=? WHERE account=?", (installed, account))

    def confirm_resume(self, job, revision):
        """Record an independently approved runtime resume. Never initiate one."""
        validate(job)
        account = job["account"]
        with self._write():
            row = self._row(account)
            require(row and row["frozen"] and row["pending"] is None)
            require(type(revision) is int and row["revision"] == revision)
            require(canonical(self._binding(account, revision)) == canonical(job))
            require(self.ready(dict(job), revision) is True)
            require(self._observe(account, job, frozen=False) == revision)
            self.db.execute("UPDATE tenants SET frozen=0 WHERE account=?", (account,))

    def _journal_locked(self, job, revision, reservation):
        """Called only inside Wallet.reserve after the local debit hold."""
        require(self.db.in_transaction)
        validate(job)
        a = job["account"]
        row = self._row(a)
        require(row and not row["frozen"] and type(revision) is int)
        require(self.attested_revision(a, job) == revision and self.ready(dict(job), revision) is True)
        require(self.payer(dict(job), revision, dict(reservation)) is True)
        require(reservation["account"] == a and reservation["customer"] == job["customer"])
        require(reservation["contract"] == job["contract"] and reservation["grantId"] == job["grantId"])
        require(reservation["verified"] is True and reservation["held"] is True)
        require(all(identifier(reservation[k]) for k in ("policy", "resource", "requestId", "reservationId")))
        require(isinstance(reservation["model"], str) and identifier(reservation["model"].replace(".", "_")))
        at, ceiling = reservation["reservedAt"], reservation["ceilingMicros"]
        require(type(at) is int and 0 < at <= MAX_VERSION and type(ceiling) is int and 0 < ceiling <= 100000)
        self.db.execute("""INSERT INTO calls VALUES(?,?,?,?,?,?,?,?,?,NULL,NULL)""",
                        (a, reservation["requestId"], revision, reservation["reservationId"], at,
                         reservation["policy"], reservation["resource"], reservation["model"], ceiling))

    def record_usage(self, envelope, *, expected_reservation=None):
        """Match a trusted, signed supplier observation to a saved reservation."""
        with self._write():
            return self._record_usage_locked(envelope, expected_reservation)

    def _record_usage_locked(self, envelope, expected_reservation, *, imported=False):
        require(self.db.in_transaction)
        event = self.verify_usage(envelope)
        slot = self.db.execute("SELECT 1 FROM edge_imports WHERE reservation=?",
                               (event["reservationId"],)).fetchone()
        require(bool(slot) == imported)
        if expected_reservation is not None:
            require(event["reservationId"] == expected_reservation)
        record = self.db.execute("SELECT * FROM chargeable_calls WHERE reservation=?",
                                 (event["reservationId"],)).fetchone()
        require(record is not None)
        require(self.db.execute("SELECT 1 FROM claims WHERE reservation=?",
                                (record["reservation"],)).fetchone())
        job = self._binding(record["account"], record["revision"])
        expected = self._dispatch(job, record)
        require(all(event[k] == v and type(event[k]) is type(v) for k, v in expected.items()))
        require(identifier(event["generationId"]))
        require(all(type(event[k]) is int and 0 <= event[k] <= MAX_VERSION
                    for k in ("input", "output", "cached")))
        require(event["cached"] <= event["input"])
        counts = canonical({k: event[k] for k in ("input", "output", "cached")})
        if record["usage"] is not None:
            require(record["generation"] == event["generationId"] and record["usage"] == counts)
            return False
        self.db.execute("UPDATE calls SET generation=?, usage=? WHERE reservation=?",
                        (event["generationId"], counts, record["reservation"]))
        return True

    @staticmethod
    def _dispatch(job, record):
        return {**{k: job[k] for k in (*OWNER, "keyRef", "version")},
                "supplier": "openai", "revision": record["revision"],
                "policy": record["policy"], "resource": record["resource"],
                "at": record["at"], "requestId": record["request"],
                "reservationId": record["reservation"], "model": record["model"],
                "ceilingMicros": record["ceiling"]}

    def usage_day(self, project, key_ref, start):
        """Local observations only. Billing independently checks coverage and final cost."""
        require(type(start) is int and start >= 0 and start % 86400000 == 0)
        with self._write():
            scope = self.db.execute("SELECT * FROM versions WHERE key_id=?", (key_ref,)).fetchone()
            require(scope is not None)
            job = json.loads(scope["binding"])
            require(job["project"] == project)
            require(not self.db.execute("""SELECT 1 FROM edge_allowances WHERE account=? AND revision=?
                AND issued>=? AND issued<? AND closed IS NULL""",
                (job["account"], scope["revision"], start, start + 86400000)).fetchone())
            rows = self.db.execute("""SELECT * FROM chargeable_calls WHERE account=? AND revision=?
                AND at>=? AND at<? ORDER BY at,request""",
                                   (job["account"], scope["revision"], start, start + 86400000))
            result = []
            for row in rows:
                require(row["usage"] is not None)
                result.append(dict(self._dispatch(job, row), generationId=row["generation"],
                                   **json.loads(row["usage"])))
            return result

    def attributed_day(self, project, key_ref, start, now, mapping, inventory):
        """Bind the entire closed UTC day to one payer. No inference about remote completeness."""
        require(type(now) is int and type(start) is int and start + 86400000 <= now)
        rows = self.usage_day(project, key_ref, start)
        require(rows)
        resource = mapping.Resource("openai", project, "api_key", key_ref)
        period = mapping.Period(start // 1000, start // 1000 + 86400)
        match = mapping.resolve(rows[0]["account"], resource, period, inventory)
        require(match is not None and match.customer == rows[0]["customer"]
                and match.contract == rows[0]["contract"] and match.grant_id == rows[0]["grantId"])
        return {"rows": rows, "ownershipEvidence": match.ownership_evidence,
                "payerEvidence": match.payer_evidence}

    def close(self):
        self.db.close()
