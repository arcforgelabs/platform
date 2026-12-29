"""Retired compute only. No CLI, network access or production authority.

Trusted adapters own authentication, live reads and the cross-writer box lock.
See docs/operations/server-retirement.md for the activation requirements.
"""

from dataclasses import asdict, dataclass, fields, replace
import http.client
import concurrent.futures
import json
import sqlite3
import time
from uuid import UUID, uuid4


class Refused(ValueError):
    """Only fixed field names and actions are suitable for operator output."""


class NotSent(Refused):
    """Local admission failed before entering the provider transport."""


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
    replacement_label: str = ""
    firewall: str = ""
    ongoing_cost: str = ""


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


def preview(target, actor, version, observe):
    start = time.time_ns()
    if not all(type(s) is str and s.strip() for s in (actor, version)):
        raise Refused("operation: missing actor or installed version")
    current = observe(target)
    validate(target, current)
    action = "destroy-root-keep-disks" if current.source_present else "record-absence"
    return Preview(uuid4(), actor, version, current, action, start)


def encoding(value):
    return json.dumps(asdict(value), sort_keys=True, default=str)


class Ledger:
    """One durable intent per immutable instance, even across worker restarts."""

    def __init__(self, path):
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
        validate(target, fresh)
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
            try:
                destroy(target.provider_account, target.instance)
            except NotSent:
                self.db.execute("UPDATE retirements SET phase='not-sent' WHERE operation=?",
                                (str(plan.operation),))
                raise
        return self.reconcile(plan, observe)

    def reconcile(self, plan, observe):
        """Read back only. A timeout or missing evidence never authorizes deletion."""
        row = self.db.execute("SELECT preview,phase FROM retirements WHERE operation=?",
                              (str(plan.operation),)).fetchone()
        if not row or row[0] != encoding(plan):
            raise Refused("server: no matching retirement intent")
        if row[1] in ("verified", "not-sent"):
            return row[1]
        target = plan.snapshot.target
        current = observe(target)
        validate(target, current)
        if current.source_present:
            return "pending"
        if current.retained_disks != plan.snapshot.retained_disks:
            raise Refused("storage: retained disks changed")
        if current != replace(plan.snapshot, source_present=False):
            raise Refused("server: verification dependencies changed")
        self.db.execute("""UPDATE retirements SET phase='verified',verified_ns=?
                           WHERE operation=? AND phase='pending'""",
                        (time.time_ns(), str(plan.operation)))
        return "verified"


def decode_snapshot(data):
    values = dict(data)
    target = dict(values.pop("target"))
    for field in ("instance", "replacement"):
        target[field] = UUID(target[field])
    values["active_instance"] = UUID(values["active_instance"])
    values["retained_disks"] = tuple(map(UUID, values["retained_disks"]))
    return Snapshot(Target(**target), **values)


def inventory(db):
    db.execute("""CREATE TABLE IF NOT EXISTS eligible (
        selector TEXT PRIMARY KEY, instance TEXT UNIQUE NOT NULL,
        snapshot TEXT NOT NULL, evidence TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS measurements (
        operation TEXT PRIMARY KEY, elapsed_ms INTEGER, approval_ms INTEGER,
        status TEXT NOT NULL, source TEXT NOT NULL)""")


def register(db, snapshot, evidence):
    """Trusted cutover writer only. Never import operator input."""
    validate(snapshot.target, snapshot)
    db.execute("INSERT INTO eligible VALUES (?,?,?,?)",
               (uuid4().hex, str(snapshot.target.instance), encoding(snapshot),
                json.dumps(evidence, sort_keys=True)))


def selection(db, selector, observe):
    row = db.execute("SELECT instance,snapshot,evidence FROM eligible WHERE selector=?",
                     (selector,)).fetchone()
    if not row:
        raise Refused("server: expected eligible inventory, observed unknown selection")
    instance, raw, evidence = row
    snapshot = decode_snapshot(json.loads(raw))
    target = snapshot.target
    validate(target, snapshot)
    if (instance != str(target.instance) or not snapshot.replacement_label
            or not snapshot.ongoing_cost or not snapshot.firewall):
        raise Refused("server: incomplete inventory binding")

    def read(expected):
        fresh = db.execute("SELECT instance,snapshot,evidence FROM eligible WHERE selector=?",
                           (selector,)).fetchone()
        if expected != target or fresh != row:
            raise Refused("server: expected unchanged inventory, observed stale selection")
        current = observe(snapshot, json.loads(evidence))
        validate(target, current)
        if current != replace(snapshot, source_present=current.source_present):
            raise Refused("server: expected registered dependencies, observed drift")
        return current

    return target, read


def recover(ledger, selector, observe):
    """Reopen the original preview under the same lock, without a write client."""
    target, read = selection(ledger.db, selector, observe)
    row = ledger.db.execute("SELECT preview FROM retirements WHERE instance=?",
                            (str(target.instance),)).fetchone()
    if row:
        data = json.loads(row[0])
        data["snapshot"] = decode_snapshot(data["snapshot"])
        data["operation"] = UUID(data["operation"])
        return ledger.reconcile(Preview(**data), read)


def retire(ledger, selector, observe, delete, approve, actor, version, started, admitted):
    """One selection, approval and durable intent under the gateway lock."""
    db = ledger.db
    target, read = selection(db, selector, observe)
    if db.execute("SELECT 1 FROM retirements WHERE instance=?", (str(target.instance),)).fetchone():
        raise Refused("server: existing intent, reconcile only")
    plan = preview(target, actor, version, read)
    state = plan.snapshot
    binding = encoding(plan)
    action = "Permanently delete root" if state.source_present else "Record prior absence only"
    retained = ", ".join(map(str, state.retained_disks)) or "none"
    scope = (f"{action} {state.label} {state.region} {state.plan}. "
             f"Keep detached disks: {retained}. Keep firewall and {state.replacement_label}. "
             f"{state.ongoing_cost}")
    before = time.monotonic()
    receipt = approve(scope, binding)
    approval_ms = int((time.monotonic() - before) * 1000)

    def consume(candidate):
        if encoding(candidate) != binding:
            raise Refused("server: changed approval binding")
        admitted()
        return receipt

    def dispatch(account, identity):
        if account != target.provider_account or identity != target.instance:
            raise Refused("server: wrong dispatch")
        delete("instances/" + str(identity))

    result = "pending"
    uncertain = (ValueError, OSError, http.client.HTTPException, KeyError, TypeError)
    try:
        result = ledger.execute(plan, read, consume, dispatch)
    except NotSent:
        raise
    except uncertain:
        if not db.execute("SELECT 1 FROM retirements WHERE operation=?", (str(plan.operation),)).fetchone():
            raise
    while result == "pending" and time.monotonic() - started < 27:
        time.sleep(0.5)
        try:
            result = ledger.reconcile(plan, read)
        except uncertain:
            continue
    elapsed = int((time.monotonic() - started) * 1000)
    db.execute("INSERT INTO measurements VALUES (?,?,?,?,?)",
               (str(plan.operation), elapsed, approval_ms, result, version))
    print(f"{plan.action} {result} elapsed_ms={elapsed} approval_ms={approval_ms} "
          f"peer={'running' if result == 'verified' else 'unconfirmed'} operation={plan.operation} "
          f"timing={'missed' if elapsed >= 30000 or result != 'verified' else 'within-budget'}", flush=True)
    return result


def vultr_snapshot(state, evidence, get, collection, check_firewall):
    """Check registered compute, peer and storage against complete live lists."""
    members = evidence["members"]
    source, active = str(state.target.instance), str(state.target.replacement)
    if (members[source]["label"] != state.label or members[active]["label"] != state.replacement_label
            or members[source]["region"] != state.region or members[source]["plan"] != state.plan
            or any(m["firewall_group_id"] != state.firewall for m in members.values())):
        raise Refused("server: expected registered identity, observed inconsistent dependencies")
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        machines, blocks = pool.map(lambda name: collection(get, name), ("instances", "blocks"))
    disks = {b["id"]: b["attached_to_instance"] for b in blocks}
    if (any(owner in members for owner in disks.values())
            or any(disks.get(str(d), "missing") not in ("", None) for d in state.retained_disks)):
        raise Refused("storage: expected detached, observed attached or missing disk")
    live = {}
    for row in machines:
        uid = row["id"]
        if uid not in members:
            if row["firewall_group_id"] == state.firewall:
                raise Refused("firewall: expected registered members, observed shared firewall")
            continue
        for field, value in members[uid].items():
            if row.get(field) != value:
                raise Refused("server: expected registered value, observed changed " + field)
        if row.get("block_devices") or row["features"]:
            raise Refused("server: expected isolated compute, observed storage or feature change")
        live[uid] = row
    check_firewall(get, state.firewall, evidence["description"], len(live), rule=evidence["rule"])
    if source not in live and get("instances/" + source) is not None:
        raise Refused("server: expected absence, observed conflicting inventory")
    for uid in (active, source):
        if uid == source and uid not in live:
            continue
        if uid not in live:
            raise Refused("replacement: expected running, observed missing")
        for field, value in (("status", "active"), ("power_status", "running"), ("server_status", "ok")):
            if live[uid][field] != value:
                raise Refused("server: expected healthy, observed changed " + field)
    return replace(state, source_present=source in live)
