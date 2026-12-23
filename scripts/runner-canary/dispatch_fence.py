"""One durable authority on the independent host. No remote SQLite clients.

Provision the private directory once, separately from service attempts. Never
create or replace a missing authority during normal startup. The daemon is the
only writer. A held row survives process loss, timeout and context exit.
"""
from contextlib import contextmanager, closing
from dataclasses import dataclass, asdict
import json
import os
import re
import sqlite3
import stat
import time
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from install_service import require
from supervised_install import canonical, digest

NAME = "dispatch.sqlite"
ALL = "*"


def private(directory):
    info = directory.lstat()
    require(directory.is_absolute() and directory.resolve() == directory and stat.S_ISDIR(info.st_mode)
            and info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700)


def provision(directory, control, delegation, audit_key, targets):
    require(type(targets) is tuple and targets and len(targets) == len(set(targets))
            and all(re.fullmatch("[a-z][a-z0-9-]{0,62}", target) for target in targets))
    require(type(audit_key) is bytes and len(audit_key) == 32)
    private(directory)
    require(all(re.fullmatch("[a-f0-9]{64}", pin) for pin in (control, delegation)))
    path = directory / NAME
    os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600))
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE authority(control TEXT, delegation TEXT, auditor BLOB, pause TEXT)")
        db.execute("INSERT INTO authority VALUES (?,?,?,?)", (control, delegation, audit_key, str(uuid4())))
        db.execute("CREATE TABLE targets(target TEXT PRIMARY KEY)")
        db.executemany("INSERT INTO targets VALUES (?)", [(name,) for name in targets])
        db.execute("""CREATE TABLE attempts(generation INTEGER PRIMARY KEY AUTOINCREMENT,
                    target TEXT NOT NULL, scope TEXT NOT NULL, pause TEXT NOT NULL, nonce TEXT UNIQUE NOT NULL,
                    deadline INTEGER NOT NULL, released TEXT, evidence BLOB, signature BLOB)""")
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@dataclass(frozen=True)
class Attempt:
    installation: str
    generation: int
    target: str
    scope: str
    pause_id: str
    nonce: str
    deadline: int

    @property
    def identity(self):
        return digest(asdict(self))


class Lease:
    def __init__(self, attempt, authority):
        self.attempt = attempt
        self._check = authority.current
        self.until = time.monotonic() + max(0, min(1800, attempt.deadline - time.time()))
        self.open = True

    def check(self):
        try:
            if self.open and self._check(self.attempt) and time.monotonic() < self.until:
                return True
        except Exception:
            self.open = False
            raise
        self.open = False
        return False

    @property
    def identity(self):
        return self.attempt.identity

    @property
    def generation(self):
        return self.attempt.generation

    @property
    def pause_id(self):
        return self.attempt.pause_id


class Authority:
    """All targets share this host and pinned control plan. Target names come from service config."""

    def __init__(self, directory, control, delegation, audit_key):
        require(type(audit_key) is bytes and len(audit_key) == 32)
        self.audit_key = audit_key
        private(directory)
        self.directory = directory
        self.control, self.delegation = control, delegation
        self.file = directory / NAME
        self.inode = self.file.lstat()

    @contextmanager
    def transaction(self):
        private(self.directory)
        info = self.file.lstat()
        require(os.path.samestat(self.inode, info) and stat.S_ISREG(info.st_mode)
                and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1 and info.st_uid == os.geteuid())
        with closing(sqlite3.connect(self.file.as_uri() + "?mode=rw", uri=True, timeout=2)) as db, db:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            (row,) = db.execute("SELECT control, delegation, auditor, pause FROM authority")
            require(row[:3] == (self.control, self.delegation, self.audit_key))
            yield db, row[3]

    @contextmanager
    def exclusive(self, pin, scope=None, *, target="pilot"):
        restore = scope is None
        if restore:
            require(pin == self.control)
            target, scope = ALL, self.control
        else:
            require(pin == self.delegation and re.fullmatch("[a-f0-9]{64}", scope)
                    and re.fullmatch("[a-z][a-z0-9-]{0,62}", target))
        with self.transaction() as (db, pause):
            if not restore:
                require(db.execute("SELECT target FROM targets WHERE target=?", (target,)).fetchone() == (target,))
            active = {row[0] for row in db.execute("SELECT target FROM attempts WHERE released IS NULL")}
            require(not active if restore else target not in active and ALL not in active)
            if target == "pilot":
                # Refuse an lease that cannot be released before creating a durable hold.
                # The same BEGIN IMMEDIATE covers admission and the insert.
                rows = db.execute("SELECT pause,released,evidence,signature FROM attempts "
                                  "WHERE target='pilot' LIMIT 2").fetchall()
                require(len(rows) < 2)
                if rows:
                    self._predecessor(rows[0], pause)
            if restore:
                pause = str(uuid4())
                db.execute("UPDATE authority SET pause=?", (pause,))
            nonce, deadline = str(uuid4()), int(time.time()) + 1800
            generation = db.execute("""INSERT INTO attempts(target, scope, pause, nonce, deadline)
                                    VALUES (?,?,?,?,?)""", (target, scope, pause, nonce, deadline)).lastrowid
        lease = Lease(Attempt(self.control, generation, target, scope, pause, nonce, deadline), self)
        try:
            yield lease
        finally:
            lease.open = False

    def matches(self, db, pause, attempt):
        row = db.execute("""SELECT target, scope, pause, nonce, deadline FROM attempts
                          WHERE generation=? AND released IS NULL""", (attempt.generation,)).fetchone()
        return (attempt.installation == self.control and attempt.pause_id == pause and
                row == (attempt.target, attempt.scope, pause, attempt.nonce, attempt.deadline))

    def current(self, attempt):
        with self.transaction() as (db, pause):
            return self.matches(db, pause, attempt) and time.time() < attempt.deadline

    def continuity(self, db, attempt, previous):
        # This installation has exactly one pilot pair. Other targets neither
        # consume a position nor serialize behind this evidence check.
        if attempt.target != "pilot":
            require(previous is None)
            return
        rows = db.execute("SELECT pause,released,evidence,signature FROM attempts "
                          "WHERE target='pilot' AND generation < ?", (attempt.generation,)).fetchall()
        if previous is None:
            require(not rows)
            return
        require(re.fullmatch("[a-f0-9]{64}", previous) and len(rows) == 1)
        require(self._predecessor(rows[0], attempt.pause_id) == previous)

    def _predecessor(self, row, expected_pause):
        pause, released, data, signature = row
        require(pause == expected_pause and type(data) is type(signature) is bytes)
        statement = json.loads(data)
        require(data == canonical(statement) and digest(statement) == released
                and re.fullmatch("[a-f0-9]{64}", statement["completion"]) and statement["target"] == "pilot"
                and statement["installation"] == self.control and statement["delegation"] == self.delegation
                and statement["pause_id"] == pause and "prior_completion" not in statement)
        Ed25519PublicKey.from_public_bytes(self.audit_key).verify(signature, b"writer-2059/fence-release\0" + data)
        return statement["completion"]

    def release(self, attempt, completion, observer, *, previous=None):
        """Independent supervisor only. Closing a context never frees a slot."""
        require(re.fullmatch("[a-f0-9]{64}", completion))
        with self.transaction() as (db, pause):
            require(self.matches(db, pause, attempt))
            self.continuity(db, attempt, previous)
        started = time.monotonic()
        issued = int(time.time())
        challenge = dict(installation=self.control, delegation=self.delegation,
                         attempt=asdict(attempt), issued=issued, expires=issued+5,
                         fence=attempt.identity, pause_id=attempt.pause_id,
                         generation=attempt.generation, scope=attempt.scope, target=attempt.target,
                         completion=completion, nonce=str(uuid4()))
        expected = dict(challenge, cumulative=True, complete=True, signed_out=True,
                        credentials_retired=True, executor_stopped=True, pending=[], uncertain=[])
        if previous is not None:
            challenge["prior_completion"] = previous
            expected.update(prior_completion=previous, no_intervening_admin=True, no_intervening_pilot=True)
        raw, signature = observer(json.loads(canonical(challenge)))
        require(type(raw) is bytes and type(signature) is bytes and raw == canonical(expected))
        Ed25519PublicKey.from_public_bytes(self.audit_key).verify(signature, b"writer-2059/fence-release\0" + raw)
        with self.transaction() as (db, pause):
            require(self.matches(db, pause, attempt))
            self.continuity(db, attempt, previous)
            require(issued <= time.time() < issued + 5 and 0 <= time.monotonic() - started < 5)
            require(db.execute("UPDATE attempts SET released=?, evidence=?, signature=? WHERE generation=? AND released IS NULL",
                               (digest(expected), raw, signature, attempt.generation)).rowcount == 1)
        return True
