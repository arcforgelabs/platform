"""Offline #1534 proof model. No network, signer, or runtime registration."""

from contextlib import contextmanager
from hashlib import sha256
import hmac
import json
import sqlite3
import uuid


FIXTURE_BOX = "c2t2pv"
SUBJECT = f"arc-support-{FIXTURE_BOX}-inspect"
AUDIENCE = f"arcforge:platform:support-pilot:{FIXTURE_BOX}"
SECOND = 1_000_000_000


def canonical(fields):
    return json.dumps(fields, sort_keys=True, separators=(",", ":"))


def proof(key, purpose, *fields):
    # Distinct in-memory fixture keys stand in for independent verifiers.
    return hmac.digest(key, canonical([purpose, *fields]).encode(), sha256)


class Denied(ValueError):
    pass


class Pilot:
    """One synthetic box; SQLite represents the proposed ordering boundary."""

    def __init__(self, path, target, attestor, approver, host, clock, *, enabled=False):
        self.path = path
        self.target = target  # Trusted account, box, instance and host pin.
        self.attestor = attestor
        self.approver = approver
        self.host = host
        self.clock = clock
        self.enabled = enabled
        with self.transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS grant_state (
                slot INTEGER PRIMARY KEY CHECK (slot = 1), target TEXT NOT NULL,
                generation TEXT, deadline INTEGER, pending INTEGER NOT NULL, applied INTEGER NOT NULL,
                revision TEXT, enrolled INTEGER NOT NULL
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS issuance (
                approval TEXT PRIMARY KEY, generation TEXT NOT NULL, revision TEXT NOT NULL,
                keyprint TEXT NOT NULL,
                deadline INTEGER NOT NULL, state TEXT NOT NULL
            )""")
            db.execute("INSERT OR IGNORE INTO grant_state VALUES (1, ?, NULL, NULL, 0, 0, NULL, 0)",
                       (canonical(target),))
            if db.execute("SELECT target FROM grant_state").fetchone()[0] != canonical(target):
                raise Denied("database belongs to a different pinned host")

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path)
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db
        finally:
            db.close()

    def replace_enrollment(self, expected_revision, *, withdraw=False):
        """Synthetic authority transition; preserve the underlying grant."""
        revision = uuid.uuid4().hex
        with self.transaction() as db:
            count = db.execute("""UPDATE grant_state SET revision = ?, enrolled = ?, applied = 0
                WHERE revision IS ?""", (revision, not withdraw, expected_revision)).rowcount
            if count != 1:
                raise Denied("not a current enrollment")
        return revision

    def stage_mutation(self):
        # This must commit *before* contacting the external grant writer.
        generation = uuid.uuid4().hex
        with self.transaction() as db:
            count = db.execute("""UPDATE grant_state
                SET generation = ?, deadline = NULL, pending = 1, applied = 0 WHERE pending = 0""",
                (generation,)).rowcount
            if count != 1:
                raise Denied("an unresolved grant write is already pending")
        return generation

    def confirm_commit(self, generation, deadline):
        # Internal authority result, not a caller-facing claim. Do not call on
        # ambiguous results. A confirmed NULL deadline represents withdrawal.
        with self.transaction() as db:
            count = db.execute("""UPDATE grant_state SET deadline = ?, pending = 0
                WHERE generation = ? AND pending = 1""",
                (deadline, generation)).rowcount
            if count != 1:
                raise Denied("not a current pending grant")

    def acknowledge(self, revision, generation, deadline, receipt):
        self.verify(self.host, receipt, "applied", self.target, revision, generation, deadline)
        with self.transaction() as db:
            count = db.execute("""UPDATE grant_state SET applied = 1
                WHERE enrolled = 1 AND revision = ? AND generation = ?
                AND deadline = ? AND deadline > ? AND pending = 0""",
                (revision, generation, deadline, self.clock())).rowcount
            if count != 1:
                raise Denied("not a current committed grant")

    @staticmethod
    def verify(key, receipt, purpose, *fields):
        if not hmac.compare_digest(receipt, proof(key, purpose, *fields)):
            raise Denied("receipt does not match the trusted binding")

    def current(self, db, revision, generation):
        row = db.execute("""SELECT deadline FROM grant_state
            WHERE enrolled = 1 AND revision = ? AND generation = ? AND applied = 1 AND deadline > ?""",
            (revision, generation, self.clock())).fetchone()
        if not self.enabled or row is None:
            raise Denied("pilot has no current applied grant")
        return row[0]

    def verify_workload(self, attestation, fields):
        self.verify(self.attestor, attestation, "workload", SUBJECT, AUDIENCE, *fields)

    def reserve(self, revision, generation, approval, keyprint, deadline, attestation, touch):
        fields = (self.target, revision, generation, approval, keyprint, deadline)
        self.verify_workload(attestation, fields)
        self.verify(self.approver, touch, "attended", SUBJECT, AUDIENCE, *fields)
        with self.transaction() as db:
            grant_deadline = self.current(db, revision, generation)
            if not self.clock() < deadline <= grant_deadline:
                raise Denied("approval deadline is outside the grant")
            # A lost signing result leaves this approval permanently reserved
            # in the model. A second signer invocation is never permitted.
            count = db.execute("INSERT OR IGNORE INTO issuance VALUES (?, ?, ?, ?, ?, 'reserved')",
                               (approval, generation, revision, keyprint, deadline)).rowcount
            if count != 1:
                raise Denied("approval already reserved")

    def confirm_issuance(self, approval, certificate_deadline):
        # Called only for a known successful synthetic signing outcome.
        with self.transaction() as db:
            count = db.execute("""UPDATE issuance SET state = 'issued', deadline = ?
                WHERE approval = ? AND state = 'reserved' AND deadline >= ?""",
                (certificate_deadline, approval, certificate_deadline)).rowcount
            if count != 1 or certificate_deadline <= self.clock():
                raise Denied("no valid reserved issuance")

    def admit(self, revision, generation, approval, keyprint):
        with self.transaction() as db:
            grant_deadline = self.current(db, revision, generation)
            if db.execute("SELECT 1 FROM issuance WHERE state = 'admitted'").fetchone():
                raise Denied("a previous pilot scope has not closed")
            now = self.clock()
            row = db.execute("""UPDATE issuance SET state = 'admitted'
                WHERE revision = ? AND generation = ? AND approval = ? AND keyprint = ?
                AND state = 'issued' AND deadline > ? RETURNING deadline""",
                (revision, generation, approval, keyprint, now + 3 * SECOND)).fetchone()
            if row is None:
                raise Denied("no unused issuance with enough time to arm the guard")
            deadline = min(row[0], grant_deadline)
            return min(now + 10 * SECOND, deadline - 3 * SECOND), deadline

    def still_current(self, revision, generation, approval):
        with self.transaction() as db:
            self.current(db, revision, generation)
            if not db.execute("""SELECT 1 FROM issuance WHERE revision = ? AND generation = ?
                AND approval = ? AND state = 'admitted' AND deadline > ?""",
                (revision, generation, approval, self.clock())).fetchone():
                raise Denied("no current admitted scope")

    def confirm_closed(self, approval):
        # Internal result; only after the fixture scope is no longer running.
        with self.transaction() as db:
            if db.execute("""UPDATE issuance SET state = 'closed'
                WHERE approval = ? AND state = 'admitted'""", (approval,)).rowcount != 1:
                raise Denied("no admitted scope to close")
