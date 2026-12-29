"""Vultr trial adapter. Only resources returned by this operator's create calls.

No CLI or caller-supplied URL, resource ID, body, price, region or credential.
Never log provider bodies (even a list response can contain credentials).
"""
import concurrent.futures
from contextlib import closing
from dataclasses import dataclass
import http.client
import json
import os
from pathlib import Path
import re
import time
from uuid import UUID, uuid4


PLAN = "vc2-1c-1gb"
REGION = "syd"
OS = 2760
ROOT = Path("/var/lib/platform-operator-journal/samuel-direct-retirement")
RELEASE = "vultr-3013"
RULE = dict(protocol="icmp", ip_type="v4", subnet="192.0.2.1", subnet_size=32)
LIMIT = 8 << 20


class Hold(ValueError):
    """Only fixed, operator-safe diagnostics."""


def require(ok, field):
    if not ok:
        raise Hold(field)


def identifier(value):
    result = UUID(value)
    require(str(result) == value and result.int, "invalid provider identity")
    return result


def unique(items):
    require(len(items) == len(dict(items)), "ambiguous provider response")
    return dict(items)


def request(key, method, path, body=None):
    conn = http.client.HTTPSConnection("api.vultr.com", timeout=5)
    try:
        conn.request(method, "/v2/" + path, json.dumps(body) if body else None,
                     {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        response = conn.getresponse()
        data = response.read(LIMIT + 1)
        require(len(data) <= LIMIT, "provider response too large")
        if response.status == 404 and method == "GET" and re.fullmatch(
                r"(instances|firewalls)/[a-f0-9-]{36}", path):
            require("not found" in json.loads(data)["error"].lower(), "absence unconfirmed")
            return None
        if method == "DELETE":
            require(response.status == 204, "delete response uncertain")
            return None
        allowed = (200, 201, 202) if method == "POST" else (200,)
        require(response.status in allowed, f"{method} {path.split('/')[0]} HTTP {response.status}")
        return json.loads(data, object_pairs_hook=unique)
    finally:
        conn.close()


def collection(get, name):
    data = get(name + "?per_page=500")
    rows = data["firewall_groups" if name == "firewalls" else name]
    meta = data["meta"]
    require(isinstance(rows, list) and type(meta["total"]) is int
            and len(rows) == meta["total"] and meta["links"]["next"] in ("", None)
            and len({r["id"] for r in rows}) == len(rows), "incomplete " + name)
    return rows


def registry(db):
    db.execute("CREATE TABLE IF NOT EXISTS cleanup_intent(id TEXT PRIMARY KEY, receipt TEXT NOT NULL)")
    db.execute("""CREATE TABLE IF NOT EXISTS trial (
        batch TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, setup TEXT UNIQUE NOT NULL,
        version TEXT NOT NULL, slots TEXT NOT NULL, closed INTEGER NOT NULL DEFAULT 0)""")
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS one_open ON trial(closed) WHERE closed=0""")
    db.execute("""CREATE TABLE IF NOT EXISTS resources (
        batch TEXT NOT NULL, slot TEXT NOT NULL, id TEXT UNIQUE, created_ns INTEGER,
        PRIMARY KEY(batch,slot))""")
    db.execute("""CREATE TABLE IF NOT EXISTS measurements (
        operation TEXT PRIMARY KEY, elapsed_ms INTEGER, approval_ms INTEGER,
        status TEXT NOT NULL, source TEXT NOT NULL)""")


def setup(db, batch, version, slots, get, post, approve):
    require(slots == "abp", "unsupported trial size")
    require(not db.execute("SELECT 1 FROM trial WHERE batch=? OR closed=0", (batch,)).fetchone(),
            "existing trial, inspect before creating")

    def capacity():
        plans = collection(get, "plans")
        plan, = [p for p in plans if p["id"] == PLAN]
        require(0 < plan["monthly_cost"] <= 5 and REGION in plan["locations"]
                and PLAN in get("regions/syd/availability")["available_plans"], "plan capacity or price")

    capacity()
    name = "retire-" + uuid4().hex[:16]
    receipt = approve(f"Create {len(slots)} isolated {REGION} {PLAN} test VM(s), USD 5/month each max, "
                      f"one restricted firewall, no backups or attached disks. {name}")
    capacity()
    db.execute("INSERT INTO trial VALUES (?,?,?,?,?,0)", (batch, name, receipt, version, slots))

    def create(slot, endpoint, field, body):
        db.execute("INSERT INTO resources(batch,slot) VALUES (?,?)", (batch, slot))
        obj = post(endpoint, body)[field]
        identity = str(identifier(obj["id"]))
        db.execute("UPDATE resources SET id=?,created_ns=? WHERE batch=? AND slot=?",
                   (identity, time.time_ns(), batch, slot))
        return identity

    fw = create("fw", "firewalls", "firewall_group", {"description": name})
    post("firewalls/" + fw + "/rules", RULE.copy())
    check_firewall(get, fw, name, 0)
    for slot in slots:
        label = name + "-" + slot
        create(slot, "instances", "instance", dict(region=REGION, plan=PLAN, os_id=OS,
               label=label, hostname=label, tags=[name], activation_email=False,
               backups="disabled", enable_ipv6=False, firewall_group_id=fw))
    return "created"


def check_firewall(get, fw, name, count, allow_empty=False):
    result = get("firewalls/" + fw)
    require(result is not None, "missing trial firewall")
    group = result["firewall_group"]
    require(group["id"] == fw and group["description"] == name
            and group["instance_count"] == count, "firewall membership, identity or rules")
    if allow_empty and count == 0 and group["rule_count"] == 0:
        return
    rules = get("firewalls/" + fw + "/rules?per_page=500")
    rows = rules["firewall_rules"]
    require(group["rule_count"] == rules["meta"]["total"] == len(rows) == 1
            and not rules["meta"]["links"]["next"]
            and all(rows[0].get(k) == v for k, v in RULE.items())
            and not rows[0].get("source"), "unexpected firewall rules")


def bindings(db, batch, *, partial=False):
    name, slots = db.execute("SELECT name,slots FROM trial WHERE batch=? AND closed=0", (batch,)).fetchone()
    ids = dict(db.execute("SELECT slot,id FROM resources WHERE batch=?", (batch,)))
    require("fw" in ids and set(ids) <= set(slots) | {"fw"}, "missing allocation evidence")
    if partial:
        ids = {k: v for k, v in ids.items() if v}
    for value in ids.values():
        require(value is not None, "uncertain allocation, reconcile manually")
        identifier(value)
    return name, slots, ids


def observe(get, name, ids, *, partial=False):
    """A complete scoped membership check, without comparing unrelated workspaces."""
    fw = ids["fw"]
    expected = {v: k for k, v in ids.items() if k != "fw"}
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        machines, disks = pool.map(lambda key: collection(get, key), ("instances", "blocks"))
    require(not any(b["attached_to_instance"] in expected for b in disks), "attached block storage")
    present = {}
    for row in machines:
        if row["id"] not in expected:
            require(row.get("firewall_group_id") != fw and name not in (row.get("tags") or [])
                    and not row["label"].startswith(name + "-"), "unexpected trial member")
            continue
        slot = expected[row["id"]]
        label = name + "-" + slot
        fields = dict(label=label, hostname=label, tags=[name], region=REGION, plan=PLAN,
                      firewall_group_id=fw, os_id=OS)
        for field, value in fields.items():
            require(row.get(field) == value, "instance changed " + field)
        require(not row.get("block_devices") and not row["features"],
                "instance storage changed")
        present[slot] = row
    check_firewall(get, fw, name, len(present), allow_empty=partial)
    return present


def ready(row):
    return (row["status"] == "active" and row["power_status"] == "running"
            and row["server_status"] == "ok")


def run_trial(core, ledger, batch, slot, get, delete, approve, version, started):
    """Use the same intent and readback path for every generated test identity."""
    db = ledger.db
    name, slots, ids = bindings(db, batch)
    require(slot in ("a", "b") and slot in ids and set(ids) == set(slots) | {"fw"},
            "missing registered target")
    require(db.execute("SELECT version FROM trial WHERE batch=?", (batch,)).fetchone() == (version,),
            "installed version changed")
    require(not db.execute("SELECT 1 FROM cleanup_intent JOIN resources USING(id) WHERE batch=?",
                           (batch,)).fetchone(), "trial cleanup started")
    peer = identifier(ids["p"])
    target = core.Target(RELEASE, batch, "customers", identifier(ids[slot]), peer, 1)
    label = name + "-" + slot

    def read(expected):
        require(expected == target, "wrong target")
        live = observe(get, name, ids)
        if slot not in live:
            require(get("instances/" + ids[slot]) is None, "absence not yet confirmed")
        else:
            require(ready(live[slot]), "source not ready")
        require("p" in live and ready(live["p"]), "peer not healthy")
        return TrialState(target, label, REGION, PLAN, (), slot in live, ids["fw"])

    plan = core.preview(target, "samuel", version, read, check=trial_check)
    require(not db.execute("SELECT 1 FROM retirements WHERE instance=?", (ids[slot],)).fetchone(),
            "existing intent, check only")
    binding = core.encoding(plan)
    action = "Permanently delete root" if plan.snapshot.source_present else "Record prior absence only"
    scope = (f"{action} {label} {REGION} {PLAN}. No attached disks. Keep firewall. "
             f"Keep {name}-p running and all other VMs at up to USD 5/month each.")
    before = time.monotonic()
    receipt = approve(scope, binding)
    approval_ms = int((time.monotonic() - before) * 1000)

    def consume(candidate):
        require(core.encoding(candidate) == binding, "preview changed")
        return receipt

    def dispatch(account, identity):
        require(account == target.provider_account and identity == target.instance, "wrong dispatch")
        delete("instances/" + str(identity))

    result = "pending"
    try:
        result = ledger.execute(plan, read, consume, dispatch)
    except (Hold, OSError, http.client.HTTPException):
        if not db.execute("SELECT 1 FROM retirements WHERE operation=?", (str(plan.operation),)).fetchone():
            raise
    while result == "pending" and time.monotonic() - started < 27:
        time.sleep(0.5)
        try:
            result = ledger.reconcile(plan, read)
        except (Hold, OSError, http.client.HTTPException):
            continue  # Only re-read. Never dispatch again.
    elapsed = int((time.monotonic() - started) * 1000)
    db.execute("INSERT INTO measurements VALUES (?,?,?,?,?)",
               (str(plan.operation), elapsed, approval_ms, result, version))
    print(f"{slot} {plan.action} {result} elapsed_ms={elapsed} approval_ms={approval_ms} "
          f"peer={'running' if result == 'verified' else 'unconfirmed'} operation={plan.operation}", flush=True)
    return result


@dataclass(frozen=True)
class TrialState:
    """A disposable VM has no service routes, backups or subscriber."""
    target: object
    label: str
    region: str
    plan: str
    retained_disks: tuple
    source_present: bool
    firewall: str


def trial_check(target, current):
    require(type(current) is TrialState and current.target == target
            and target.account == RELEASE and target.provider_account == "customers"
            and target.revision == 1 and type(target.instance) is UUID
            and target.instance != target.replacement and not current.retained_disks
            and type(current.source_present) is bool and current.plan == PLAN
            and current.region == REGION and re.fullmatch("retire-[a-f0-9]{16}-[ab]", current.label)
            and identifier(current.firewall) != target.instance, "trial identity mismatch")


def inspect(db, batch, get):
    name, slots, ids = bindings(db, batch, partial=True)
    unknown = {r[0] for r in db.execute("SELECT slot FROM resources WHERE batch=? AND id IS NULL", (batch,))}
    if unknown:
        print("Allocation uncertain", *sorted(unknown), "check provider for", name)
        for kind, field in (("instances", "label"), ("firewalls", "description")):
            print(kind, "unregistered matches", sum(
                r[field].startswith(name) and r["id"] not in ids.values() for r in collection(get, kind)))
    if "fw" not in ids:
        raise Hold("firewall allocation unconfirmed")
    live = observe(get, name, ids, partial=True)
    for slot in slots:
        if slot in unknown:
            print(slot, "unconfirmed")
        elif slot not in ids:
            print(slot, "not allocated")
        elif slot in live:
            print(slot, "running" if ready(live[slot]) else "waiting")
        else:
            require(get("instances/" + ids[slot]) is None, "inventory inconsistent")
            print(slot, "absent")
    if "p" in live and ready(live["p"]):
        for slot in ("a", "b"):
            if slot in ids and slot not in live:
                # No provider writes. A late observation never changes the recorded timed outcome.
                db.execute("""UPDATE retirements SET phase='verified',verified_ns=?
                              WHERE instance=? AND phase='pending'""", (time.time_ns(), ids[slot]))
    for slot, phase, elapsed, wait, timed in db.execute("""
        SELECT r.slot,t.phase,m.elapsed_ms,m.approval_ms,m.status FROM resources r
        JOIN retirements t ON t.instance=r.id LEFT JOIN measurements m ON m.operation=t.operation
        WHERE r.batch=?""", (batch,)):
        print(slot, phase, "timed", timed, "elapsed_ms", elapsed, "approval_ms", wait)


def cleanup(db, batch, get, delete, approve, *, abort=False, interrupted=False):
    """Never adopt a resource whose creation receipt was lost."""
    name, slots, ids = bindings(db, batch, partial=abort)
    require("fw" in ids, "no registered firewall")
    incomplete = set(ids) != set(slots) | {"fw"}
    if abort:
        require(incomplete or interrupted, "abort only an incomplete or interrupted trial")
    else:
        require(not incomplete, "incomplete setup")

    def check():
        live = observe(get, name, ids, partial=abort)
        for slot in live:
            require(not db.execute("SELECT 1 FROM retirements WHERE instance=? UNION ALL "
                                   "SELECT 1 FROM cleanup_intent WHERE id=?",
                                   (ids[slot], ids[slot])).fetchone(), "unresolved prior delete")
        require(abort or set(live) <= {"p"}, "retire both test targets first")
        for slot in slots:
            if slot in ids and slot not in live:
                require(get("instances/" + ids[slot]) is None, "target absence uncertain")
        return set(live)

    def remove(kind, slot):
        path = kind + "/" + ids[slot]
        db.execute("INSERT INTO cleanup_intent VALUES (?,?)", (ids[slot], receipt))
        delete(path)
        for _ in range(15):
            if get(path) is None:
                return
            time.sleep(1)
        raise Hold("cleanup unconfirmed")

    live = check()
    labels = ", ".join(name + "-" + k for k in sorted(live)) or "none"
    receipt = approve(f"Destroy disposable roots {labels}. Remove {name} firewall with its rule.")
    for slot in sorted(live):
        require(check() == live, "cleanup changed")
        remove("instances", slot)
        live.remove(slot)
    require(not check(), "trial resources still present")
    remove("firewalls", "fw")
    if db.execute("SELECT 1 FROM resources WHERE batch=? AND id IS NULL", (batch,)).fetchone():
        raise Hold("registered resources removed, verify uncertain allocation separately")
    db.execute("UPDATE trial SET closed=1 WHERE batch=?", (batch,))
    return "closed"


def provider_key(approval):
    """Use the installed team-cloud stack owner. A refused switched read stops."""
    helper = approval.load("trial_keys", approval.shelf / "libexec/platform-runner/platform-stack-keys")
    field = "TF_VAR_vultr_api_key"
    values = None
    if os.path.lexists(helper.CONFIG):
        script = approval.trusted(approval.shelf / "sbin/platform-tofu").read_text()
        allowed, = [line[9:-1] for line in script.splitlines() if line.startswith("ALLOWED='")]
        values = helper.keys("apply", "customers", allowed)
    if values is None:
        text = helper.trusted_file("/etc/arcforge/secrets/platform/apply/customers.env", 0, 0o600)
        key, = [line.partition("=")[2] for line in text.splitlines() if line.startswith(field + "=")]
    else:
        key = values[field]
    require(key and key.isascii() and key.isprintable() and not any(c.isspace() for c in key),
            "provider unavailable")
    return key


def execute(core, approval, started):
    import hashlib

    _, batch, step = approval.journal.split("-")
    require(approval.account == ROOT.name, "wrong journal")
    os.umask(0o077)
    key = provider_key(approval)
    native = approval.load("trial_native", approval.shelf / "sbin/platform-ordinary-provider")

    def get(path):
        return request(key, "GET", path)

    def write(method, path, body=None):
        require(approval.approved is not None and approval.admitted_session(native) == approval.session
                and time.monotonic() < approval.trial_deadline, "approval or session changed")
        return request(key, method, path, body)

    def post(path, body):
        return write("POST", path, body)

    def delete(path):
        return write("DELETE", path)

    def approve(scope, binding=""):
        approval.trial_scope = scope
        approval.trial_digest = hashlib.sha256((scope + "\n" + binding).encode()).hexdigest()
        approval.authorize("prod-forge-gateway", approval.sha)
        return approval.approved[1]["job"]

    ledger = core.Ledger(ROOT / "trials.sqlite", check=trial_check)
    with closing(ledger.db) as db:
        registry(db)
        if step == "check":
            inspect(db, batch, get)
            return 0
        if step == "setup":
            result = setup(db, batch, approval.sha, "abp", get, post, approve)
        elif step in ("close", "abort"):
            changed = db.execute("SELECT version FROM trial WHERE batch=?", (batch,)).fetchone() != (approval.sha,)
            result = cleanup(db, batch, get, delete, approve, abort=step == "abort",
                             interrupted=changed or approval.retry_of is not None or approval.trial_failed)
        else:
            result = run_trial(core, ledger, batch, step, get, delete, approve, approval.sha, started)
        print("Disposable trial", step, result, flush=True)
        return 0 if result != "pending" else 1
