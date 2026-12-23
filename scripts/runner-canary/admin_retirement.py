"""Verify the normal retirement of one known temporary #2059 administrator.

No issuance, OpenBao transport, credential input, root generation or permission
to execute an installer. The independent observer must reconstruct its own
events from the complete audit and independently observed cluster inventory.
All rows use fingerprints only. Never submit bearer material or raw accessors.
"""
import json
import re
import secrets
import time

from install_service import QUALIFIED_VERSION, record, require
from owner_inventory import _uuid
from reconcile_grant import _hash
from restore_service import authenticated
from supervised_install import canonical, digest


class Unresolved(RuntimeError):
    """Hold the setup for reconciliation. Do not reissue or replay."""


def _same(actual, expected):
    require(canonical(actual) == canonical(expected))


def _context(plan, approval, owner_key, observer_key, supervisor_key, source_key):
    keys=dict(owner_key=owner_key,observer_key=observer_key,supervisor_key=supervisor_key,source_key=source_key)
    require(all(type(key) is bytes and len(key)==32 and any(key) for key in keys.values())
            and len(set(keys.values()))==4)
    _hash(approval)
    require(digest(plan) == approval and set(plan) == {
        "attempt", "fence", "cluster", "node", "source", "deploy", "start", "end",
        "inventory", "backup", "installer", "rollback", *keys})
    for name in ("attempt", "fence", "inventory", "backup", "installer", "rollback"):
        _hash(plan[name])
    _uuid(plan["cluster"])
    require(type(plan["node"]) is int and plan["node"] == 1 and type(plan["deploy"]) is int
            and plan["deploy"] > 0 and re.fullmatch("[0-9a-f]{40}", plan["source"]))
    require(all(plan[name]==digest(key.hex()) for name,key in keys.items()))
    require(type(plan["start"]) is int and type(plan["end"]) is int
            and plan["start"] < plan["end"] <= plan["start"] + 300)
    return dict(approval=approval, attempt=plan["attempt"], fence=plan["fence"],
                cluster=plan["cluster"], node=1, version=QUALIFIED_VERSION)


def reserve(directory, plan, *, approval, owner_key, observer_key, supervisor_key, source_key):
    """Trusted supervisor calls under the global lock BEFORE any issuance.

    The directory is private, fixed per attempt and independently protected
    against replacement or rollback. Keys and approval are independent pins.
    Return only the committed challenge for both private evidence producers.
    """
    context = _context(plan, approval, owner_key, observer_key, supervisor_key, source_key)
    now = int(time.time())
    require(plan["start"] <= now < plan["end"])
    context.update(reserved=now, nonce=secrets.token_hex(32))
    record(directory, "admin-retirement-reserved", context)
    return context


def _verify(context, plan, owner_key, observer_key, owner_receipt, independent_receipt):
    owner = authenticated(owner_key, b"admin-self-retirement", owner_receipt)
    audit = authenticated(observer_key, b"admin-independent-retirement", independent_receipt)
    # Fingerprint a private accessor, never a bearer token. Require separate,
    # uniquely identifiable issuance, revoke and denied lookup audit events.
    subject = owner["subject"]
    _hash(subject)
    events = owner["events"]
    require(type(events) is list and len(events) == 3)
    ids, times = [], []
    for event in events:
        require(set(event) == {"id", "at", "subject", "operation", "response"})
        _hash(event["id"])
        require(event["subject"] == subject and type(event["at"]) is int)
        ids.append(event["id"])
        times.append(event["at"])
    require(len(set(ids + [subject])) == 4)
    # The issuance receipt is a commitment to the independently witnessed
    # result. No root generation response or raw lookup data belongs here.
    operations = [("issued", "known"), ("POST auth/token/revoke-self", [204, None]),
                  ("GET auth/token/lookup-self", [403, {"errors": ["permission denied"]}])]
    _same(owner, dict(context, subject=subject, events=[
        dict(id=ids[i], at=times[i], subject=subject, operation=op, response=reply)
        for i, (op, reply) in enumerate(operations)]))
    # An inventory projection is a digest of the sorted unrelated entries,
    # excluding only the operation-bound administrator. Explicitly bind count
    # as well as commitment and compare the prior view with BOTH later reads.
    views = audit["inventories"]
    require(type(views) is list and len(views) == 3)
    baseline = views[0]["unrelated"]
    _hash(baseline)
    others = views[0]["other_count"]
    require(type(others) is int and others >= 0)
    stamps = []
    for i, view in enumerate(views):
        _hash(view["id"])
        require(view["id"]==digest([context,i,{k:v for k,v in view.items() if k!="id"}]))
        ids.append(view["id"])
        require(type(view["at"]) is int)
        stamps.append(view["at"])
        _same(view, dict(id=view["id"], at=view["at"], roots=[subject] if i == 0 else [],
                         unrelated=baseline, other_count=others, complete=True))
    require(len(set(ids + [subject])) == 7)
    _same(audit, dict(context, subject=subject, events=events, inventories=views,
                      continuous_lock=True, leader_unchanged=True, audit_complete=True,
                      single_issuance=True, no_other_revocations=True, no_outstanding_admin=True,
                      admission_paused=True, rollback_armed=True))
    now = time.time()
    require(plan["start"] <= context["reserved"] <= times[0] <= stamps[0] <= times[1]
            <= times[2] <= stamps[1] <= stamps[2] <= now < plan["end"] and now - stamps[2] < 30)
    return dict(approval=context["approval"], attempt=context["attempt"],
                owner=digest(owner), observer=digest(audit))


def verify(directory, plan, *, approval, owner_key, observer_key, supervisor_key, source_key, owner_receipt, independent_receipt):
    """Administrator only. This marker never releases setup or proves observer exit.

    One receipt submission. A missing completion always requires review.

    Independent retirement and watchdogs run outside this verifier even on
    lost responses. No path here can create a replacement admin or approve work.
    """
    try:
        base = _context(plan, approval, owner_key, observer_key, supervisor_key, source_key)
        saved = json.loads((directory / "admin-retirement-reserved").read_bytes())
        _hash(saved["nonce"])
        require(type(saved["reserved"]) is int)
        _same(saved, dict(base, nonce=saved["nonce"], reserved=saved["reserved"]))
        record(directory, "admin-retirement-submitted", base)
        receipt = _verify(saved, plan, owner_key, observer_key, owner_receipt, independent_receipt)
        require(digest(plan) == approval)
        record(directory, "admin-retirement-verified", receipt)
        return receipt
    except Exception:
        raise Unresolved("Administrator retirement unverified. Preserve the attempt.") from None
