"""Offline draft for an independently authenticated, exclusively locked owner.

No transport, login, grants or job data. Returned observations never authorize
an install. The caller must separately verify custody, identity, prior issuance,
audit, cluster, rollback and source. The callbacks must never log responses.
"""
from time import monotonic
from uuid import UUID

import job_delegation as jobs
import pilot_owner as owner
import writer_control as control
from install_service import require


REVIEW_BASE = "d879a929eb94b3f3acb69a71751da4e2a9a85586"


def _acl(lane):
    return jobs.ACL + jobs.PREFIX + lane


def _metadata():
    return {
        "sys/health", "sys/auth", "sys/mounts", owner.GITHUB + "/config",
        "sys/" + owner.STAFF, owner.STAFF + "/config", owner.ENTITY,
        owner.GROUP, owner.ROLE, owner.KV + "config", *owner.policies(),
        *(_acl(lane) for lane in jobs.LANES),
        *(jobs.ACL + control.NAME + "-" + action for action in control.ACTIONS),
        *(control.ROLE + "-" + action for action in control.ACTIONS),
    }


def _uuid(value):
    require(type(value) is str and UUID(value).int and str(UUID(value)) == value)


def inventory(request, *, cluster, subject, expected_entity=None, expected_store=None):
    """Report missing dependencies. Require separate pins to verify existing objects."""
    _uuid(cluster)
    _uuid(subject)
    require(cluster != subject)
    paths = _metadata()
    deadline = monotonic() + 35

    def get(method, path, body):
        require(method == "GET" and path in paths and body is None and monotonic() < deadline)
        result = request(method, path, body)
        require(monotonic() < deadline)
        return result

    owner.active(get, cluster)
    mounts = owner.existing(get)
    stores = owner.read(get, "sys/mounts")
    require("token/" in mounts and mounts["token/"]["type"] == "token"
            and "sys/" in stores and stores["sys/"]["type"] == "system")
    if owner.STAFF[5:] + "/" in mounts:
        _uuid(expected_entity)
        owner.confirm_staff(get, subject, expected_entity, True)
        staff = "matched"
    else:
        require(expected_entity is None)
        owner.absent(get, owner.ENTITY)
        owner.absent(get, owner.GROUP)
        staff = "absent"
    if owner.KV in stores:
        _uuid(expected_store)
        require(owner.check_store(get) == expected_store)
        store = "matched"
    else:
        require(expected_store is None)
        store = "absent"
    ids = [x for x in (cluster, subject, expected_entity, expected_store) if x is not None]
    require(len(ids) == len(set(ids)))
    for lane in jobs.LANES:
        require(jobs.mount(lane)[5:] + "/" not in mounts)
        owner.absent(get, _acl(lane))
    for action in control.ACTIONS:
        owner.absent(get, jobs.ACL + control.NAME + "-" + action)
        if staff == "matched":
            owner.absent(get, control.ROLE + "-" + action)
    require(jobs.STORE + "/" not in stores)
    require(owner.read(get, "sys/mounts") == stores and owner.read(get, "sys/auth") == mounts)
    owner.active(get, cluster)
    return dict(staff=staff, requester_store=store, delegation_names="unused", authority="unproven")


def capability_sample(request):
    """Optional read-only self query. No accessors or other principals.

    Observe a necessary subset on existing routes. Dynamic config and role
    paths are unavailable before mount creation. Never infer install authority.
    """
    paths = sorted(_metadata() - {"sys/health"})
    status, result = request("POST", "sys/capabilities-self", {"paths": paths})
    require(status == 200 and not result.get("errors") and not result.get("warnings"))
    data = result["data"]
    require(type(data) is dict and set(data) == set(paths))
    for caps in data.values():
        require(type(caps) is list and caps == ["read"])
    return dict(sampled_read_only_paths=len(paths), authority="unproven")
