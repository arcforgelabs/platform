"""Vultr trial adapter. Only resources returned by this operator's create calls.

No CLI or caller-supplied URL, resource ID, body, price, region or credential.
Never log provider bodies (even a list response can contain credentials).
"""
import concurrent.futures
import hashlib
import json
import time
from uuid import UUID, uuid4


PLAN = "vc2-1c-1gb"
REGION = "syd"
OS = 2760
RELEASE = "vultr-3013"
RULE = dict(protocol="icmp", ip_type="v4", subnet="192.0.2.1", subnet_size=32)


class Hold(ValueError):
    """Only fixed, operator-safe diagnostics."""


def require(ok, field):
    if not ok:
        raise Hold(field)


def identifier(value):
    result = UUID(value)
    require(str(result) == value and result.int, "invalid provider identity")
    return result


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
        lifecycle TEXT NOT NULL,
        PRIMARY KEY(batch,slot))""")


def setup(core, db, batch, version, slots, get, post, approve):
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

    def create(slot, endpoint, field, body, lifecycle):
        db.execute("INSERT INTO resources(batch,slot,lifecycle) VALUES (?,?,?)", (batch, slot, lifecycle))
        obj = post(endpoint, body)[field]
        identity = str(identifier(obj["id"]))
        db.execute("UPDATE resources SET id=?,created_ns=? WHERE batch=? AND slot=?",
                   (identity, time.time_ns(), batch, slot))
        return identity

    fw = create("fw", "firewalls", "firewall_group", {"description": name}, "firewall")
    post("firewalls/" + fw + "/rules", RULE.copy())
    check_firewall(get, fw, name, 0)
    for slot in slots:
        label = name + "-" + slot
        create(slot, "instances", "instance", dict(region=REGION, plan=PLAN, os_id=OS,
               label=label, hostname=label, tags=[name], activation_email=False,
               backups="disabled", enable_ipv6=False, firewall_group_id=fw),
               "active" if slot == "p" else "retired")
    # Publish only the fixed allocation receipts. No adoption or caller IDs.
    _, _, ids = bindings(db, batch)
    members = {uid: dict(label=name + "-" + slot, hostname=name + "-" + slot,
                         tags=[name], region=REGION, plan=PLAN, firewall_group_id=fw, os_id=OS)
               for slot, uid in ids.items() if slot != "fw"}
    evidence = dict(members=members, description=name, rule=RULE, version=version)
    db.execute("BEGIN IMMEDIATE")
    try:
        for slot in ("a", "b"):
            target = core.Target(RELEASE, batch, "customers", identifier(ids[slot]), identifier(ids["p"]), 1)
            # These isolated machines have no service, persistent storage or cutover dependencies.
            snapshot = core.Snapshot(
                target, members[ids[slot]]["label"], REGION, PLAN, (), lifecycle="retired",
                inventory_complete=True, registry_exclusive=True, source_fenced=True,
                replacement_active=True, replacement_healthy=True, routes_switched=True,
                monitoring_switched=True, backups_switched=True, storage_verified=True,
                disks_detached=True, active_instance=target.replacement, source_present=True,
                replacement_label=name + "-p", firewall=fw,
                ongoing_cost="Remaining VMs up to USD 5/month each.")
            core.register(db, snapshot, evidence)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return "created"


def check_firewall(get, fw, name, count, allow_empty=False, *, rule=RULE, listed=None):
    result = get("firewalls/" + fw)
    require(result is not None, "missing trial firewall")
    group = result.get("firewall_group")
    require(isinstance(group, dict) and group.get("id") == fw and group.get("description") == name,
            "firewall: expected registered id and description")
    if listed is None:
        require(type(group.get("instance_count")) is int and group["instance_count"] == count,
                "firewall: missing or changed instance_count")
        require(type(group.get("rule_count")) is int, "firewall: missing rule_count")
        if allow_empty and count == 0 and group["rule_count"] == 0:
            return 0
    else:
        # Only the no-VM recovery path supplies a group from the complete list.
        require(allow_empty and count == 0, "firewall: expected isolated recovery")
        for record in (group, listed):
            if "instance_count" in record:
                value = record["instance_count"]
                require((type(value) is int and value == 0) or value == "0",
                        "firewall: conflicting instance_count")
    rules = get("firewalls/" + fw + "/rules?per_page=500")
    rows = rules.get("firewall_rules")
    require(isinstance(rows, list) and len(rows) in ((0, 1) if listed is not None else (1,)),
            "firewall: unexpected firewall_rules")
    total = len(rows)
    meta = rules.get("meta", {})
    require(isinstance(meta, dict) and isinstance(meta.get("links", {}), dict)
            and meta.get("links", {}).get("next") in ("", None), "firewall: unexpected next page")
    counts = [r["rule_count"] for r in (group, listed or {}) if "rule_count" in r]
    if "total" in meta:
        counts.append(meta["total"])
    require(counts and all((type(n) is int and n == total) or n == str(total) for n in counts),
            "firewall: missing or conflicting rules total")
    if listed is not None:
        if total:
            verify_isolated_rule(rows[0])
        # Bind even an equivalent replacement rule to a new approval. Keep
        # the provider identity and raw rule out of terminal and journal.
        data = json.dumps([fw, name, rows], sort_keys=True, allow_nan=False)
        return total, hashlib.sha256(data.encode()).hexdigest()
    require(isinstance(rows[0], dict)
            and all(rows[0].get(k) == v for k, v in rule.items())
            and rows[0].get("action", "accept") == "accept"
            and not rows[0].get("source"), "unexpected firewall rules")
    return 1


def verify_isolated_rule(row):
    """Only the empty group's fixed ICMP rule. Never print provider values."""
    require(isinstance(row, dict), "firewall rules: expected one rule object")
    fields = dict(row)
    if "type" in fields and "ip_type" not in fields:
        fields["ip_type"] = fields["type"]
    if fields.get("subnet_size") == "32":
        fields["subnet_size"] = 32
    changed = []
    expected = dict(RULE, action="accept", type="v4")
    for field, wanted in expected.items():
        if field not in fields:
            if field not in ("action", "type"):
                changed.append(field + " missing")
            continue
        value = fields[field]
        if type(value) is str and field in ("protocol", "ip_type", "type", "action"):
            value = value.lower()
        if type(value) is not type(wanted) or value != wanted:
            changed.append(field + (" changed" if type(value) is type(wanted) else " wrong type"))
    # Vultr displays the host as the source. Still require the independent
    # subnet, prefix, address family and protocol above to match exactly.
    source = fields.get("source")
    host = RULE["subnet"]
    if source not in (None, "", host, f"{host}/{RULE['subnet_size']}"):
        if source in ("cloudflare", "custom", "anywhere", "any", "ip", "address", "subnet"):
            changed.append("source nonempty preset " + source)
        else:
            changed.append("source nonempty " + ("text" if type(source) is str else "wrong type"))
    for field in ("port", "notes"):
        if fields.get(field) not in (None, ""):
            changed.append(field + " nonempty")
    require(not changed, "firewall rules: expected original IPv4 ICMP host rule, observed "
            + ", ".join(changed))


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


def firewall_only(db, batch, ids):
    # A null VM receipt still means creation may have happened. Never drop it.
    return set(ids) == {"fw"} and db.execute(
        "SELECT slot FROM resources WHERE batch=?", (batch,)).fetchall() == [("fw",)]


def isolated_firewall(get, name, fw):
    for row in collection(get, "instances"):
        require(isinstance(row.get("firewall_group_id"), str) and row["firewall_group_id"] != fw
                and name not in (row.get("tags") or []) and not row["label"].startswith(name + "-"),
                "firewall: expected no attached or matching instances")
    groups = [g for g in collection(get, "firewalls") if g["id"] == fw or g["description"] == name]
    if not groups:
        require(get("firewalls/" + fw) is None, "firewall absence unconfirmed")
        return None
    require(len(groups) == 1 and groups[0]["id"] == fw and groups[0]["description"] == name,
            "firewall: changed or ambiguous allocation")
    return check_firewall(get, fw, name, 0, allow_empty=True, listed=groups[0])


def inspect(db, batch, get, reconcile):
    name, slots, ids = bindings(db, batch, partial=True)
    if firewall_only(db, batch, ids):
        print("No VM allocation attempted")
        observed = isolated_firewall(get, name, ids["fw"])
        print("No matching instances. Firewall", "absent" if observed is None else f"present, rules={observed[0]}")
        return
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
    for slot, selector in db.execute("""
        SELECT slot,selector FROM resources JOIN eligible ON instance=id WHERE batch=?""", (batch,)):
        print(slot, "selection", selector)
        reconcile(selector)
    for slot, phase, elapsed, wait, timed in db.execute("""
        SELECT r.slot,t.phase,m.elapsed_ms,m.approval_ms,m.status FROM resources r
        JOIN retirements t ON t.instance=r.id LEFT JOIN measurements m ON m.operation=t.operation
        WHERE r.batch=?""", (batch,)):
        print(slot, phase, "timed", timed, "elapsed_ms", elapsed, "approval_ms", wait)


def cleanup(core, db, batch, get, delete, approve, *, abort=False, interrupted=False):
    """Never adopt a resource whose creation receipt was lost."""
    name, slots, ids = bindings(db, batch, partial=abort)
    require("fw" in ids, "no registered firewall")
    incomplete = set(ids) != set(slots) | {"fw"}
    if abort and not incomplete and not interrupted:
        observed = observe(get, name, ids)
        require("p" not in observed or any(not ready(row) for row in observed.values()),
                "abort only an incomplete, unhealthy or interrupted trial")
    if not abort:
        require(not incomplete, "incomplete setup")

    def check():
        live = observe(get, name, ids, partial=abort)
        for slot in live:
            require(not db.execute("SELECT 1 FROM retirements WHERE instance=? AND phase!='not-sent' UNION ALL "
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
        try:
            delete(path)
        except core.NotSent:
            db.execute("DELETE FROM cleanup_intent WHERE id=? AND receipt=?", (ids[slot], receipt))
            raise
        for _ in range(15):
            if get(path) is None:
                return
            time.sleep(1)
        raise Hold("cleanup unconfirmed")

    if abort and firewall_only(db, batch, ids):
        fw = ids["fw"]
        observed = isolated_firewall(get, name, fw)
        if observed is None:
            receipt = approve(f"Close {name} after verified absence. No provider writes.")
        else:
            require(not db.execute("SELECT 1 FROM cleanup_intent WHERE id=?", (fw,)).fetchone(),
                    "firewall: unresolved prior delete")
            count, binding = observed
            receipt = approve(f"Remove only empty firewall {name} and {count} rule(s). No servers.", binding)
        require(isolated_firewall(get, name, fw) == observed, "firewall changed during approval")
        if observed is not None:
            remove("firewalls", "fw")
            require(isolated_firewall(get, name, fw) is None, "firewall still listed")
        db.execute("UPDATE trial SET closed=1 WHERE batch=?", (batch,))
        print("Verified no matching instances or firewall")
        return "closed"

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


def admit(db, state, evidence, version):
    """Until transfer is implemented, only our isolated allocations have an owner."""
    target = state.target
    name, slots, ids = bindings(db, target.box)
    roles = dict(db.execute("SELECT id,lifecycle FROM resources WHERE batch=? AND created_ns IS NOT NULL",
                            (target.box,)))
    require(target.account == RELEASE and target.provider_account == "customers"
            and target.revision == 1 and set(ids) == set(slots) | {"fw"}
            and set(roles) == set(ids.values()) and roles[ids["fw"]] == "firewall"
            and roles.get(str(target.instance)) == "retired"
            and [k for k, v in roles.items() if v == "active"] == [str(target.replacement)]
            and state.firewall == ids["fw"] and not state.retained_disks
            and evidence["description"] == name and evidence["rule"] == RULE
            and evidence["members"] == {
                ids[k]: dict(label=name + "-" + k, hostname=name + "-" + k, tags=[name],
                             region=REGION, plan=PLAN, firewall_group_id=ids["fw"], os_id=OS)
                for k in slots}, "missing exclusive allocation evidence")
    require(db.execute("SELECT version FROM trial WHERE batch=?", (target.box,)).fetchone()
            == (version,) and evidence["version"] == version, "installed version changed")
    require(not db.execute("SELECT 1 FROM cleanup_intent JOIN resources USING(id) WHERE batch=?",
                           (target.box,)).fetchone(), "trial cleanup started")
