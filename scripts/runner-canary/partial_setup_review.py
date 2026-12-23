"""Offline-only review of an interrupted writer delegation before policy writes.

No transport, grants, login, file access, replay or removal. Two independently
pinned services attest to an existing private packet on one fresh challenge.
The lock owner must supply a complete journal, never an extracted successful
prefix. An authenticated observer must derive the live snapshot independently.
"""
import re
from time import time
from owner_inventory import _uuid
from owner_witness import _steps
from reconcile_grant import jobs, require, _hash
from role_cleanup import _proof


def _same(actual, expected):
    require(jobs.canonical(actual) == jobs.canonical(expected))


def _hold(reason):
    return dict(review_only=[], reconciliation_required=True, reason=reason,
                automatic_action=False)


def _objects(plan, approval, attempt, journal, current, count):
    expected = {"owner-attempt": dict(attempt=attempt, approval=approval),
                "delegate-reserved": dict(approval=approval)}
    paths = []
    reads = set()
    accessors = set()
    steps = list(_steps(plan, approval))
    require(len(steps) == 14)
    for index, (path, body, readback) in enumerate(steps[:count]):
        stem = f"owner-delegate-{index:02d}-"
        intent = dict(path=path, reservation=approval, attempt=attempt,
                      phase="delegate", index=index, body=jobs.digest(body))
        audit = journal[stem + "pending"]["audit"]
        _hash(audit)
        require("owner-audit-" + audit not in expected)
        expected["owner-audit-" + audit] = expected[stem + "reserved"] = intent
        expected[stem + "pending"] = dict(intent, audit=audit)
        expected[stem + "ack"] = dict(audit=audit, ack=[204, None])
        row = current[readback]
        require(type(row) is dict)
        reads.add(readback)
        expected[stem + "observed"] = dict(path=path, reservation=approval, audit=audit,
                                           verified=jobs.digest(row), ack=[204, None])
        if index % 2 == 0:
            paths.append(path)
            require(row["description"] == jobs.PREFIX + approval and row["local"] is False)
            if index == 0:
                _uuid(row["uuid"])
                require(row["type"] == "kv" and row["options"]["version"] == "2"
                        and row["uuid"] not in {plan[k] for k in ("cluster", "subject", "entity", "store")})
            else:
                require(row["type"] == "jwt" and re.fullmatch("auth_jwt_[0-9a-f]+", row["accessor"])
                        and row["accessor"] not in accessors)
                accessors.add(row["accessor"])
        else:
            def read(method, key, data):
                require(method == "GET" and key == readback and data is None)
                return 200, {"data": row}
            if index == 1:
                jobs.retention(read)
            else:
                jobs.check_config(read, plan["keys"], jobs.LANES[(index - 3) // 2])
    _same(journal, expected)
    require(set(current) == reads)
    return paths


def review(packet, *, approval, attempt, fence, nonce, supervisor_key, observer_key,
           supervisor_receipt, observer_receipt):
    """Trust anchors, approval and challenge come from outside the packet.

    'current' is the exact data projection of the witnessed readbacks. The
    sys/mounts entry contains only the dedicated store row. The observer must
    also independently inventory all setup names, descendants and store history.
    """
    try:
        for pin in (approval, attempt, fence, nonce):
            _hash(pin)
        require(supervisor_key != observer_key and all(type(k) is bytes and len(k) == 32
                                                     for k in (supervisor_key, observer_key)))
        require(type(packet) is dict and set(packet) == {"plan", "journal", "current", "observed", "count"})
        plan, count, observed = packet["plan"], packet["count"], packet["observed"]
        require(type(count) is int and 1 <= count <= 13 and jobs.digest(plan) == approval)
        require(type(observed) is int and 0 <= time() - observed < 30)
        require(set(plan) == {"cluster", "entity", "subject", "source", "inventory", "deploy",
                              "start", "end", "keys", "store"} and set(plan["keys"]) == set(jobs.SERVICES))
        require(type(plan["deploy"]) is int and plan["deploy"] > 0
                and re.fullmatch("[0-9a-f]{40}", plan["source"]))
        require(type(plan["start"]) is int and type(plan["end"]) is int
                and plan["start"] <= observed and plan["start"] < plan["end"] <= plan["start"] + 300)
        _hash(plan["inventory"])
        for field in ("cluster", "subject", "store", "entity"):
            _uuid(plan[field])
        require(len({plan[k] for k in ("cluster", "subject", "store", "entity")}) == 4)
        common = dict(packet=jobs.digest(packet), approval=approval, attempt=attempt, fence=fence,
                      nonce=nonce, observed=observed, count=count)
        _proof(supervisor_key, b"partial-setup-journal", supervisor_receipt,
               dict(common, complete_journal=True, no_pending_writes=True, exclusive=True,
                    installer_retired=True, issuance_paused=True, single_use=True))
        paths = _objects(plan, approval, attempt, packet["journal"], packet["current"], count)
        _proof(observer_key, b"partial-setup-inventory", observer_receipt,
               dict(common, created=paths, absent_before=paths, unchanged=paths, continuous_lock=True,
                    audit_complete=True, no_other_changes=True, no_unseen_targets=True, active_cluster=True,
                    no_roles_or_aliases=True, no_dependents=True, no_sessions=True, empty_store=True,
                    no_store_history=True, no_store_metadata=True, unrelated_intact=True))
        require(0 <= time() - observed < 30 and jobs.digest(packet) == common["packet"])
        if count % 2:
            return _hold("mount_configuration_unwitnessed")
        return dict(review_only=paths[::-1], reconciliation_required=False, automatic_action=False)
    except Exception:
        return _hold("incomplete_or_unverified_evidence")
