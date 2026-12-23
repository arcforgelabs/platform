"""Offline #2059 inventory boundary. No issuance, secrets or CLI.

The owner's isolated broker binds an existing finite reader to the approved
node and install_service.api. It must arm independent expiry before issue,
hold exclusive custody and keep replies private. Public keys are installed
independently of the caller. The observer must verify retirement out of band.
"""
import re
import secrets
import time

from install_service import NODES, record, require
from owner_inventory import _metadata, _uuid, inventory, jobs
from restore_service import authenticated


def paths():
    scope = sorted(_metadata())
    require(jobs.digest(scope) == "5f03d65aafc2c12435f3211bd4bb5400a49d3b78a159ea95803d5c127d7ac152")
    return tuple(p for p in scope if p != "sys/health")


def policy():
    return "".join('path "' + path + '" { capabilities = ["read"] }\n' for path in paths())


def _proof(key, purpose, response, expected):
    row = authenticated(key, purpose, response)
    require(jobs.canonical(row) == jobs.canonical(expected))


def run(plan, approval, directory, supervisor, observer, supervisor_key, observer_key):
    """Single locked owner operation. Never retry after reservation."""
    require(set(plan) == {"attempt", "cluster", "node", "subject", "expected_entity", "expected_store",
                          "deploy", "source", "fence", "start", "end", "policy"})
    require(jobs.digest(plan) == approval and plan["policy"] == jobs.digest(policy()))
    require(supervisor is not observer and supervisor_key != observer_key and all(type(k) is bytes and len(k) == 32
                                                  for k in (supervisor_key, observer_key)))
    for field in ("attempt", "cluster", "subject"):
        _uuid(plan[field])
    for field in ("expected_entity", "expected_store"):
        if plan[field] is not None:
            _uuid(plan[field])
    node, start, end = plan["node"], plan["start"], plan["end"]
    require(type(node) is int and node in NODES and type(plan["deploy"]) is int and plan["deploy"] > 0
            and re.fullmatch("[0-9a-f]{40}", plan["source"])
            and re.fullmatch("[0-9a-f]{64}", plan["fence"])
            and type(start) is int and type(end) is int and start <= time.time() < end <= start + 60)
    deadline = time.monotonic() + min(35, end - time.time())
    context = dict(approval=approval, attempt=plan["attempt"], cluster=plan["cluster"], node=node,
                   fence=plan["fence"], policy=plan["policy"], end=end, nonce=secrets.token_hex(32))
    def check():
        require(jobs.digest(plan) == approval and time.monotonic() < deadline and start <= time.time() < end)

    def locked():
        check()
        require(supervisor.current(dict(context)) is True)
        check()

    # Require both challenges before arming. Never depend on fresh entropy
    # during retirement when the login might already be active.
    close = dict(context, challenge=secrets.token_hex(32))
    require(close["challenge"] != context["nonce"])
    record(directory, "inventory-reserved", context)
    check()
    try:
        _proof(supervisor_key, b"inventory-armed", supervisor.arm(dict(context)),
               dict(context, exclusive=True, expiry_armed=True, reader_only=True, no_inheritance=True))
        locked()
        _proof(observer_key, b"inventory-admitted", observer.admit(dict(context)),
               dict(context, source_verified=True, exact_acl=True, rollback_ready=True, audit=True))
        locked()
        calls = []

        def get(method, path, body):
            require(method == "GET" and body is None and (path == "sys/health" or path in paths()))
            locked()
            # Broker uses install_service.api(node, "GET", path, reader).
            # Public health must use no reader. No token crosses this boundary.
            result = supervisor.get(dict(context), path)
            locked()
            calls.append([path, jobs.digest(result)])
            return result

        status = inventory(get, cluster=plan["cluster"], subject=plan["subject"],
                           expected_entity=plan["expected_entity"], expected_store=plan["expected_store"])
        locked()
        observation = dict(context, reads=jobs.digest(calls), status=status, continuous_custody=True)
        _proof(observer_key, b"inventory-observed", observer.verify(dict(context)), observation)
        locked()
        record(directory, "inventory-observed", observation)
    finally:
        try:
            _proof(supervisor_key, b"inventory-closed", supervisor.retire(dict(close)),
                   dict(close, reader_closed=True, cannot_reissue=True))
        finally:
            _proof(observer_key, b"inventory-denied", observer.denial(dict(close)),
                   dict(close, revoked=True, audit_complete=True, unrelated_unchanged=True,
                        denied=jobs.digest(list(paths()))))
        record(directory, "inventory-retired", close)
    record(directory, "inventory-complete", {"approval": approval})
    return status
