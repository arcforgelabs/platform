"""Offline inspection only. No OpenBao transport, credential, or deletion logic.

The independent, trusted supervisor must authenticate the private packet and
pin, serialize on the current active cluster, prove issuer shutdown and audit
continuity, and issue a fresh single-use challenge. A hash is not a signature.
Only records independently witnessed under that lock may enter this packet.
"""
import re

import writer_control as control
from owner_inventory import owner, jobs, require, _uuid


def _hash(value):
    require(type(value) is str and re.fullmatch("[0-9a-f]{64}", value))


def _expectations(plan, approval, installed, controls, journal):
    require(journal["delegate-reserved"] == {"approval": approval})
    require(set(journal) <= {"delegate-reserved", "delegate-installed", "control-reserved", "control-ready"})
    require(set(plan) == {"cluster", "entity", "subject", "source", "inventory",
                         "deploy", "start", "end", "keys", "store"})
    require(jobs.digest(plan) == approval and type(plan["deploy"]) is int and plan["deploy"] > 0
            and re.fullmatch("[0-9a-f]{40}", plan["source"])
            and set(plan["keys"]) == set(jobs.SERVICES))
    _hash(plan["inventory"])
    require(type(plan["start"]) is int and type(plan["end"]) is int
            and plan["start"] < plan["end"] <= plan["start"] + 300)
    ids = {plan[k] for k in ("cluster", "subject", "entity", "store")}
    require(len(ids) == 4)
    for value in ids:
        _uuid(value)
    # Finalized declaration or independently observed provisional mount pins.
    require(set(installed) == {"accessors", "store"})
    _uuid(installed["store"])
    require(installed["store"] not in ids)
    accessors = installed["accessors"]
    require(set(accessors) == set(jobs.LANES))
    rules = jobs.rules({lane: accessors[lane] for lane in jobs.LANES})
    paths = {p: {"policy": text} for p, text in rules.items()}
    for lane in ("inspector", "cleanup", "github", "verifier", "publisher", "requester"):
        paths[jobs.mount(lane) + "/role/job"] = jobs.role(lane)
    complete = "delegate-installed" in journal
    if complete:
        texts = rules | {jobs.ACL + jobs.REQUESTER_POLICY: owner.policies()[jobs.ACL + jobs.REQUESTER_POLICY]}
        proof = jobs.digest([jobs.PREFIX + approval, accessors, texts, plan["keys"]])
        require(journal["delegate-installed"] == dict(installed, approval=approval, proof=proof))
    if "control-reserved" in journal:
        require(complete and set(controls) == {"installation", "address", "restore_address",
                                               "start", "end", "deploy", "source"})
        require(controls["address"] != controls["restore_address"])
        require(controls["source"] == plan["source"] and controls["deploy"] == plan["deploy"])
        require(type(controls["start"]) is int and type(controls["end"]) is int
                and controls["start"] < controls["end"] <= controls["start"] + 300)
        saved = controls["installation"]
        require(all(saved[k] == plan[k] for k in ("subject", "cluster", "keys", "entity")))
        require(all(saved[k] == v for k, v in journal["delegate-installed"].items()))
        require(journal["control-reserved"] == {"approval": jobs.digest(controls)})
        for action, address in (("stop", controls["address"]), ("restore", controls["restore_address"])):
            paths[jobs.ACL + control.NAME + "-" + action] = {"policy": control.policy(accessors, action)}
            paths[control.ROLE + "-" + action] = control.role(plan["subject"], address, action) | dict(
                bound_claims_type="string", clock_skew_leeway=0, expiration_leeway=0,
                not_before_leeway=0, token_bound_cidrs=[address])
    else:
        require(controls is None)
    if "control-ready" in journal:
        require("control-reserved" in journal and journal["control-ready"] == journal["control-reserved"])
    return paths


def reconcile(packet, *, independent_pin, nonce, now):
    """Calculate review candidates only. Never return an executable instruction."""
    _hash(nonce)
    require(set(packet) == {"nonce", "observed", "plan", "approval", "installed", "controls",
                            "journal", "observations", "writes", "staff_accessor"})
    require(jobs.digest(packet) == independent_pin and packet["nonce"] == nonce)
    require(type(now) is int and type(packet["observed"]) is int and 0 <= now - packet["observed"] < 30)
    plan, installed, journal = packet["plan"], packet["installed"], packet["journal"]
    approval = packet["approval"]
    expected = _expectations(plan, approval, installed, packet["controls"], journal)
    require(packet["observed"] >= plan["start"])
    allowed = {"sys/health", "sys/mounts", "sys/auth", "sys/" + owner.STAFF, owner.STAFF + "/config",
               owner.ENTITY, owner.GROUP, owner.ROLE, owner.KV + "config", owner.GITHUB + "/config",
               jobs.STORE + "/config", jobs.ACL + jobs.PREFIX + "requester", *owner.policies(), *expected}
    for lane in jobs.LANES:
        allowed.update({"sys/" + jobs.mount(lane), jobs.mount(lane) + "/config"})
    for action in control.ACTIONS:
        allowed.update({control.ROLE + "-" + action, jobs.ACL + control.NAME + "-" + action})
    require(set(packet["observations"]) == allowed)

    def read(method, path, body):
        require(method == "GET" and body is None and path in allowed)
        pair = packet["observations"][path]
        require(type(pair) is list and len(pair) == 2 and type(pair[0]) is int)
        return tuple(pair)

    owner.active(read, plan["cluster"])
    owner.absent(read, jobs.ACL + jobs.PREFIX + "requester")
    mounts = owner.existing(read)
    owner.confirm_staff(read, plan["subject"], plan["entity"], True)
    require(owner.read(read, "sys/" + owner.STAFF)["accessor"] == packet["staff_accessor"])
    require(mounts[owner.STAFF[5:] + "/"]["accessor"] == packet["staff_accessor"])
    require(owner.check_store(read) == plan["store"])
    store = owner.read(read, "sys/mounts")[jobs.STORE + "/"]
    require(store["uuid"] == installed["store"] and store["type"] == "kv" and store["local"] is False
            and store["options"]["version"] == "2" and store["description"] == jobs.PREFIX + approval)
    jobs.retention(read)
    for lane in jobs.LANES:
        row = owner.read(read, "sys/" + jobs.mount(lane))
        require(row["description"] == jobs.PREFIX + approval and row["type"] == "jwt"
                and row["local"] is False and row["accessor"] == installed["accessors"][lane]
                and mounts[jobs.mount(lane)[5:] + "/"]["accessor"] == row["accessor"])
        jobs.check_config(read, plan["keys"], lane)

    writes = packet["writes"]
    require(type(writes) is list and len(writes) <= len(expected))
    if "delegate-installed" in journal:
        require(len(writes) >= len(jobs.LANES) + len(jobs.SERVICES))
    if "control-ready" in journal:
        require(len(writes) == len(expected))
    for path in allowed - set(expected):
        if path.startswith((control.ROLE + "-", jobs.ACL + control.NAME + "-")):
            owner.absent(read, path)
    owned, held, untouched = [], [], []
    events = set()
    for index, (path, spec) in enumerate(expected.items()):
        if index >= len(writes):
            owner.absent(read, path)
            untouched.append(path)
            continue
        event = writes[index]
        require(set(event) == {"path", "reservation", "before", "ack", "verified", "audit"})
        is_control = path.startswith((control.ROLE + "-", jobs.ACL + control.NAME + "-"))
        reservation = journal["control-reserved" if is_control else "delegate-reserved"]["approval"]
        require(event["path"] == path and event["reservation"] == reservation)
        _hash(event["audit"])
        require(event["audit"] not in events)
        events.add(event["audit"])
        require(event["before"] == [404, {"errors": []}])
        if event["ack"] != [204, None] or event["verified"] is None:
            held.append(path)
            continue
        _hash(event["verified"])
        current = owner.read(read, path)
        jobs.verify(path, spec, current)
        require(jobs.digest(current) == event["verified"])
        owned.append(path)
    return dict(review_only=list(reversed(owned)), uncertain=held, untouched=untouched,
                automatic_action=False, snapshot=independent_pin)
