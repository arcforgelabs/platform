"""Private, in-process Console journal for the shared dispatch_fence.Authority.

Only the authority service owns the database and callbacks. Never load this
module, its verifier or the independent observer from a release candidate.
"""
from dataclasses import asdict, dataclass
import hashlib
import json
import re
import time


TARGET = "console-production"
OPERATION = "console-artifacts-v1"


def require(ok):
    if not ok:
        raise ValueError("Console journal refused")


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def reservation(order):
    """Bind the request before the shared authority allocates generation and pause."""
    fields = asdict(order)
    del fields["generation"], fields["pause_id"]
    return hashlib.sha256(encoded([TARGET, OPERATION, fields])).hexdigest()


def install(authority):
    """One-time, offline provisioning only. Never initialize on a delivery attempt."""
    with authority.transaction() as (db, _):
        require(db.execute("SELECT 1 FROM targets WHERE target=?", (TARGET,)).fetchone())
        require(not db.execute("SELECT 1 FROM attempts WHERE released IS NULL OR target=?",
                               (TARGET,)).fetchone())
        db.execute("""CREATE TABLE console_orders(
            generation INTEGER PRIMARY KEY, pause TEXT NOT NULL, scope TEXT UNIQUE NOT NULL,
            deploy TEXT UNIQUE NOT NULL, run INTEGER UNIQUE NOT NULL, plan TEXT UNIQUE NOT NULL,
            body BLOB NOT NULL, approval TEXT UNIQUE, permit TEXT UNIQUE, delivery_run INTEGER UNIQUE, job INTEGER UNIQUE,
            challenge TEXT UNIQUE, proof TEXT UNIQUE, started INTEGER, result TEXT, verified TEXT, failed TEXT)""")
        db.execute("""CREATE TABLE console_reads(
            generation INTEGER NOT NULL, outcome TEXT NOT NULL, proof TEXT NOT NULL, baseline BLOB)""")
        # A signed failure transfers the hold to forward recovery, never restore.
        db.execute("""CREATE TRIGGER console_restore BEFORE INSERT ON attempts
            WHEN NEW.target='*' AND (SELECT failed FROM console_orders WHERE started IS NOT NULL
                                    ORDER BY generation DESC LIMIT 1) IS NOT NULL
            BEGIN SELECT RAISE(ABORT, 'Console repair pending'); END""")
        # Even the generic release path must carry the exact latest authenticated
        # observation, signed by the authority's independent retirement auditor.
        db.execute("""CREATE TRIGGER console_release BEFORE UPDATE OF released ON attempts
            WHEN OLD.target='console-production' AND OLD.released IS NULL AND NEW.released IS NOT NULL
              AND EXISTS (SELECT 1 FROM console_orders WHERE generation=OLD.generation AND started IS NOT NULL)
            BEGIN
              SELECT CASE WHEN NOT EXISTS (
                SELECT 1 FROM console_reads WHERE rowid=(
                  SELECT max(rowid) FROM console_reads WHERE generation=OLD.generation)
                AND outcome IN ('verified','failed') AND proof=json_extract(CAST(NEW.evidence AS TEXT),'$.completion')
              ) THEN RAISE(ABORT, 'Console observation required') END;
              UPDATE console_orders SET (verified,failed)=(
                SELECT CASE WHEN outcome='verified' THEN proof END, CASE WHEN outcome='failed' THEN proof END
                FROM console_reads WHERE generation=OLD.generation ORDER BY rowid DESC LIMIT 1)
                WHERE generation=OLD.generation;
            END""")


@dataclass(frozen=True)
class Delivery:
    """Authenticated first-attempt job and independently published challenge."""
    run: int
    job: int
    workflow_sha: str
    challenge: str
    expires: int
    digest: str

    def matches(self, order, now, deadline):
        if not (type(self.run) is type(self.job) is int and 0 < self.run < 2**63
                and 0 < self.job < 2**63 and self.run != order.run
                and type(self.expires) is int and now < self.expires <= min(deadline, now + 60)
                and type(self.workflow_sha) is str and re.fullmatch("[0-9a-f]{40}", self.workflow_sha)
                and type(self.challenge) is str and re.fullmatch("[0-9a-f]{64}", self.challenge)):
            return False
        proof = dict(scope_sha256=order.scope, workflow_sha=self.workflow_sha, run_id=str(self.run),
                     challenge_sha256=self.challenge, expires_at=str(self.expires))
        return type(self.digest) is str and self.digest == hashlib.sha256(encoded(proof)).hexdigest()


@dataclass(frozen=True)
class Admission:
    """Result of the installed Staff verifier, never serialized job input."""
    scope: str
    fence: str
    state: str
    receipt: str
    issued: int
    expires: int
    delivery: Delivery


class Journal:
    def __init__(self, authority, attempt, verify_start, auditor, *, lease=None):
        require(attempt.target == TARGET)
        self.authority, self.attempt = authority, attempt
        self.lease = lease
        self.verify_start, self.auditor = verify_start, auditor

    def _match(self, db, pause, key):
        a = self.attempt
        require(key.generation == a.generation and key.pause_id == pause
                and self.authority.matches(db, pause, a))

    def _live(self):
        # Lease.check opens a second write transaction. _match already checks
        # persistent ownership in the caller's BEGIN IMMEDIATE transaction.
        require(self.lease is not None and self.lease.attempt is self.attempt
                and self.lease.open is True and time.monotonic() < self.lease.until
                and time.time() < self.attempt.deadline)

    @staticmethod
    def _lineage(db, order):
        previous = db.execute("""SELECT generation, scope, body, failed FROM console_orders
            WHERE started IS NOT NULL ORDER BY generation DESC LIMIT 1""").fetchone()
        if not previous or previous[3] is None:
            require(order.recovery_of is None)
            return
        generation, scope, body, failed = previous
        baseline, = db.execute("""SELECT baseline FROM console_reads WHERE generation=?
            AND outcome='failed' AND proof=? ORDER BY rowid DESC LIMIT 1""", (generation, failed)).fetchone()
        require(order.recovery_of == scope and order.desired.source != json.loads(body)["desired"]["source"]
                and baseline == encoded([asdict(order.prior), order.baseline_version, order.state]))

    def prepare_once(self, order):
        with self.authority.transaction() as (db, pause):
            self._match(db, pause, order)
            self._live()
            self._lineage(db, order)
            require(reservation(order) == self.attempt.scope)
            return db.execute("""INSERT INTO console_orders(generation,pause,scope,deploy,run,plan,body)
                VALUES(?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""", (order.generation, pause, order.scope,
                order.deploy, order.run, order.plan, encoded(asdict(order)))).rowcount == 1

    def bind_approval(self, key, binding):
        """Persist the immutable lookup reference before requesting a touch."""
        require(re.fullmatch("[0-9a-f]{64}", binding))
        with self.authority.transaction() as (db, pause):
            self._match(db, pause, key)
            self._live()
            require(db.execute("""UPDATE console_orders SET approval=?
                WHERE generation=? AND pause=? AND scope=? AND approval IS NULL AND started IS NULL""",
                (binding, key.generation, pause, key.scope)).rowcount == 1)

    def approval_binding(self, key):
        with self.authority.transaction() as (db, pause):
            self._match(db, pause, key)
            row = db.execute("""SELECT approval FROM console_orders
                WHERE generation=? AND pause=? AND scope=?""", (key.generation, pause, key.scope)).fetchone()
            require(row and row[0] and re.fullmatch("[0-9a-f]{64}", row[0]))
            return row[0]

    def approval_receipt(self, key):
        with self.authority.transaction() as (db, pause):
            require(self._started(db, pause, key))
            row = db.execute("SELECT permit FROM console_orders WHERE generation=?",
                             (key.generation,)).fetchone()
            require(row and row[0] and re.fullmatch("[0-9a-f]{64}", row[0]))
            return row[0]

    def consume_and_start(self, order, key):
        """One transaction. The local verifier checks fresh Staff, state and runner evidence."""
        with self.authority.transaction() as (db, pause):
            self._match(db, pause, key)
            require(order.scope == key.scope and reservation(order) == self.attempt.scope)
            args = (key.generation, pause, key.scope, encoded(asdict(order)))
            condition = "generation=? AND pause=? AND scope=? AND body=? AND started IS NULL"
            if not db.execute("SELECT 1 FROM console_orders WHERE " + condition, args).fetchone():
                return False
            self._live()
            self._lineage(db, order)
            grant = self.verify_start(order, self.attempt)
            self._live()
            now = time.time()
            require(isinstance(grant, Admission) and grant.scope == key.scope
                    and grant.fence == self.attempt.identity and grant.state == order.state
                    and re.fullmatch("[a-f0-9]{64}", grant.receipt)
                    and type(grant.issued) is type(grant.expires) is int
                    and grant.issued <= now < grant.expires <= self.attempt.deadline
                    and grant.issued >= self.attempt.deadline - 1800
                    and isinstance(grant.delivery, Delivery)
                    and grant.delivery.matches(order, now, self.attempt.deadline))
            job = grant.delivery
            return db.execute("UPDATE console_orders SET permit=?,delivery_run=?,job=?,challenge=?,"
                              "proof=?,started=? WHERE " + condition,
                              (grant.receipt, job.run, job.job, job.challenge, job.digest,
                               int(now), *args)).rowcount == 1

    def _started(self, db, pause, key):
        self._match(db, pause, key)
        return db.execute("""SELECT 1 FROM console_orders WHERE generation=? AND pause=? AND scope=?
            AND started IS NOT NULL AND verified IS NULL""", (key.generation, pause, key.scope)).fetchone() == (1,)

    def started(self, key):
        with self.authority.transaction() as (db, pause):
            return self._started(db, pause, key)

    def record_exit(self, key, result):
        with self.authority.transaction() as (db, pause):
            require(self._started(db, pause, key) and result in ("applied", "uncertain"))
            return db.execute("""UPDATE console_orders SET result=? WHERE generation=? AND result IS NULL
                AND NOT EXISTS(SELECT 1 FROM console_reads WHERE generation=?)""",
                (result, key.generation, key.generation)).rowcount == 1

    def observe(self, key, outcome, proof):
        with self.authority.transaction() as (db, pause):
            require(self._started(db, pause, key) and outcome in ("verified", "held")
                    and re.fullmatch("[a-f0-9]{64}", proof))
            db.execute("INSERT INTO console_reads(generation,outcome,proof) VALUES (?,?,?)", (key.generation, outcome, proof))
        if outcome == "held":
            return True
        return self.authority.release(self.attempt, proof, self.auditor)

    def handoff(self, key, observation):
        """Independent auditor must rederive the domain-separated failure digest."""
        baseline = encoded([asdict(observation.artifacts), observation.version, observation.state_after])
        proof = hashlib.sha256(encoded(["console-failed-v1", asdict(observation)])).hexdigest()
        with self.authority.transaction() as (db, pause):
            require(self._started(db, pause, key) and observation.key == key)
            latest = db.execute("""SELECT outcome FROM console_reads WHERE generation=?
                ORDER BY rowid DESC LIMIT 1""", (key.generation,)).fetchone()
            require(latest == ("held",))
            db.execute("INSERT INTO console_reads VALUES (?,?,?,?)", (key.generation, "failed", proof, baseline))
        return self.authority.release(self.attempt, proof, self.auditor)
