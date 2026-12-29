"""Retired compute only. No CLI, network access or production authority.

Trusted adapters own authentication, live reads and the cross-writer box lock.
See docs/operations/server-retirement.md for the activation requirements.
"""

from dataclasses import asdict, dataclass, fields
import json
import sqlite3
import time
from uuid import UUID, uuid4


class Refused(ValueError):
    """Only fixed field names and actions are suitable for operator output."""


@dataclass(frozen=True)
class Target:
    account: str
    box: str
    provider_account: str
    instance: UUID
    replacement: UUID
    revision: int


@dataclass(frozen=True)
class Snapshot:
    """Normalized registry and provider evidence, never a client request.

    A missing server requires a confirmed provider absence and complete list.
    retained_disks lists all registered source volumes, including detached ones.
    """

    target: Target
    label: str
    region: str
    plan: str
    retained_disks: tuple[UUID, ...]
    lifecycle: str
    inventory_complete: bool
    registry_exclusive: bool
    source_fenced: bool
    replacement_active: bool
    replacement_healthy: bool
    routes_switched: bool
    monitoring_switched: bool
    backups_switched: bool
    storage_verified: bool
    disks_detached: bool
    active_instance: UUID
    source_present: bool


@dataclass(frozen=True)
class Preview:
    operation: UUID
    actor: str
    version: str
    snapshot: Snapshot
    action: str
    started_ns: int


def validate(target, current):
    if type(current) is not Snapshot or current.target != target:
        raise Refused("server: expected registered target, observed inventory mismatch")
    if type(target) is not Target or type(target.revision) is not int or target.revision < 1:
        raise Refused("server: invalid inventory revision")
    if not all(type(s) is str and s.strip() for s in (
            target.account, target.box, target.provider_account,
            current.label, current.region, current.plan)):
        raise Refused("server: missing identity")
    if type(current.retained_disks) is not tuple:
        raise Refused("storage: unknown retention list")
    ids = (target.instance, target.replacement, *current.retained_disks)
    if not all(type(i) is UUID and i.int for i in ids) or len(set(ids)) != len(ids):
        raise Refused("server: invalid or overlapping identities")
    if current.active_instance != target.replacement:
        raise Refused("server: active instance differs from replacement")
    if current.lifecycle != "retired" or type(current.source_present) is not bool:
        raise Refused("server: expected retired lifecycle and known presence")
    failed = [f.name for f in fields(current)
              if f.type is bool and f.name != "source_present" and getattr(current, f.name) is not True]
    if failed:
        raise Refused("server: retirement blocked by " + ", ".join(failed))


def preview(target, actor, version, observe, *, check=validate):
    start = time.time_ns()
    if not all(type(s) is str and s.strip() for s in (actor, version)):
        raise Refused("operation: missing actor or installed version")
    current = observe(target)
    check(target, current)
    action = "destroy-root-keep-disks" if current.source_present else "record-absence"
    return Preview(uuid4(), actor, version, current, action, start)


def encoding(value):
    return json.dumps(asdict(value), sort_keys=True, default=str)


class Ledger:
    """One durable intent per immutable instance, even across worker restarts."""

    def __init__(self, path, *, check=validate):
        self.check = check
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS retirements (
            instance TEXT PRIMARY KEY, operation TEXT UNIQUE NOT NULL,
            preview TEXT NOT NULL, approval TEXT UNIQUE NOT NULL, approved_ns INTEGER NOT NULL,
            phase TEXT NOT NULL, verified_ns INTEGER)""")

    def execute(self, plan, observe, consume_approval, destroy):
        """Under the caller's lifecycle lock. No automatic dispatch retries."""
        target = plan.snapshot.target
        key = str(target.instance)
        if self.db.execute("SELECT 1 FROM retirements WHERE instance=?", (key,)).fetchone():
            raise Refused("server: existing intent, reconcile only")
        fresh = observe(target)
        self.check(target, fresh)
        if fresh != plan.snapshot:
            changed = [f.name for f in fields(fresh)
                       if getattr(fresh, f.name) != getattr(plan.snapshot, f.name)]
            raise Refused("server: stale preview, changed " + ", ".join(changed))
        if plan.action != ("destroy-root-keep-disks" if fresh.source_present else "record-absence"):
            raise Refused("server: action mismatch")
        receipt = consume_approval(plan)
        if type(receipt) is not str or not receipt.strip():
            raise Refused("server: no valid approval receipt")
        try:
            self.db.execute("INSERT INTO retirements VALUES (?,?,?,?,?,?,NULL)",
                            (key, str(plan.operation), encoding(plan), receipt, time.time_ns(), "pending"))
        except sqlite3.IntegrityError:
            raise Refused("server: duplicate intent, reconcile only") from None
        if fresh.source_present:
            # If the call fails or the response is lost the durable intent stays pending.
            destroy(target.provider_account, target.instance)
        return self.reconcile(plan, observe)

    def reconcile(self, plan, observe):
        """Read back only. A timeout or missing evidence never authorizes deletion."""
        row = self.db.execute("SELECT preview,phase FROM retirements WHERE operation=?",
                              (str(plan.operation),)).fetchone()
        if not row or row[0] != encoding(plan):
            raise Refused("server: no matching retirement intent")
        if row[1] == "verified":
            return "verified"
        target = plan.snapshot.target
        current = observe(target)
        self.check(target, current)
        if current.source_present:
            return "pending"
        if current.retained_disks != plan.snapshot.retained_disks:
            raise Refused("storage: retained disks changed")
        self.db.execute("""UPDATE retirements SET phase='verified',verified_ns=?
                           WHERE operation=? AND phase='pending'""",
                        (time.time_ns(), str(plan.operation)))
        return "verified"
