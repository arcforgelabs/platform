"""Disabled #2059 setup rollback. No credentials, provisioning, CLI or transport.

The isolated owner observes the pre-rollback snapshot before role removal.
The worker has only a pre-bound single-use broker, never a metadata login.
No broad sys/mounts read, role deletion, ACL update or arbitrary API request.
The observer must independently reconstruct all statements from actual evidence.
"""
from secrets import token_hex
from time import monotonic, time

from reconcile_grant import jobs, control, reconcile, require, _hash, _uuid
from role_cleanup import RetirementUnproven, _proof
from owner_witness import _steps


POLICIES = tuple(jobs.ACL + control.NAME + "-" + a for a in ("restore", "stop")) + tuple(
    jobs.ACL + jobs.PREFIX + lane for lane in ("github", "publisher", "verifier", "cleanup", "inspector"))
MOUNTS = tuple("sys/" + jobs.mount(lane) for lane in reversed(jobs.LANES))
STORE = "sys/mounts/" + jobs.STORE
ORDER = POLICIES + MOUNTS + (STORE,)


def _fresh(scope):
    require(type(scope["observed"]) is int and 0 <= time() - scope["observed"] < 30)


def candidate(packet, setup, *, audit_pin, nonce, fence, attempt):
    """Owner only. Never send raw snapshot or audit rows to the worker.

    All 14 setup writes must have independently witnessed first readbacks.
    Fewer than 14, missing replies or changed observations require reconciliation.
    A candidate alone conveys no authority. Live proof of prior absence and
    unchanged ownership is independently required again for every deletion.
    """
    _uuid(attempt)
    _hash(fence)
    result = reconcile(packet, independent_pin=audit_pin, nonce=nonce, now=int(time()))
    require(not result["uncertain"] and type(setup) is list and len(setup) == 14)
    observations = packet["observations"]
    audits = {w["audit"] for w in packet["writes"]}
    approval = packet["approval"]
    resources = {}
    for event, (path, _, readback) in zip(setup, _steps(packet["plan"], approval), strict=True):
        require(set(event) == {"path", "audit", "verified", "ack", "reservation"})
        _hash(event["audit"])
        require(event["audit"] not in audits and event["ack"] == [204, None]
                and event["reservation"] == approval and event["path"] == path)
        audits.add(event["audit"])
        row = observations[readback][1]["data"]
        if path == STORE:
            row = row[jobs.STORE + "/"]
        require(event["verified"] == jobs.digest(row))
        if path in MOUNTS or path == STORE:
            target = path
            resources[target] = dict(row=event["verified"], creation=event["audit"])
        else:
            resources[target].update(config=event["verified"], configuration=event["audit"])
    for event in packet["writes"]:
        path = event["path"]
        if path in POLICIES:
            require(path in result["review_only"])
            resources[path] = dict(row=event["verified"], creation=event["audit"])
    paths = [path for path in ORDER if path in resources]
    scope = dict(attempt=attempt, fence=fence, snapshot=audit_pin, approval=approval,
                 deploy=packet["plan"]["deploy"], cluster=packet["plan"]["cluster"],
                 observed=packet["observed"], paths=paths, resources=resources)
    _validate(scope)
    return scope


def _validate(scope):
    require(set(scope) == {"attempt", "fence", "snapshot", "approval", "deploy", "cluster",
                           "observed", "paths", "resources"})
    _uuid(scope["attempt"])
    _uuid(scope["cluster"])
    for field in ("fence", "snapshot", "approval"):
        _hash(scope[field])
    require(type(scope["deploy"]) is int and scope["deploy"] > 0)
    resources = scope["resources"]
    require(type(resources) is dict and set(resources) == set(scope["paths"])
            and scope["paths"] == [p for p in ORDER if p in resources]
            and all(p in resources for p in (*MOUNTS, STORE)))
    seen = set()
    for path, proof in resources.items():
        fields = {"row", "creation"}
        if path not in POLICIES:
            fields |= {"config", "configuration"}
        require(set(proof) == fields)
        for k, value in proof.items():
            _hash(value)
            if k in ("creation", "configuration"):
                require(value not in seen)
                seen.add(value)
    _fresh(scope)


def execute(scope, *, approved, supervisor_key, observer_key, supervisor, observer, retirement_nonce):
    """The watchdog must be armed before the service login exists.

    Before login the owner reserves a fresh independent retirement_nonce exactly
    once for this scope. Both services must bind it to the same finite login.
    A malformed nonce still triggers shutdown and independent denial, and can
    never satisfy the proof. Neither service may gate shutdown on a valid nonce.
    Only the supervisor may use its already-bound one-shot broker. It must
    independently enforce scope, lease and expiry, exact path, compare-before-
    delete, durable reservations and no retry. Loss of exclusive control holds.
    """
    removed, pending, complete = [], None, False
    try:
        _hash(retirement_nonce)
        _validate(scope)
        _hash(approved)
        require(jobs.digest(scope) == approved and supervisor is not observer
                and supervisor_key != observer_key
                and all(type(k) is bytes and len(k) == 32 for k in (supervisor_key, observer_key)))
        start = monotonic()

        def check():
            require(supervisor.current() is True and jobs.digest(scope) == approved
                    and 0 <= monotonic() - start < 30)
            _fresh(scope)

        def guard(phase, path):
            check()
            nonce = token_hex(32)
            common = dict(scope=approved, phase=phase, path=path, nonce=nonce,
                          retirement_pin=jobs.digest(retirement_nonce),
                          completed=jobs.digest(removed))
            _proof(supervisor_key, b"setup-rollback-reserve", supervisor.reserve(phase, path, nonce),
                   dict(common, durable=True, exclusive=True, armed=True, exact_grant=True, single_use=True))
            check()
            expected = dict(common, exclusive=True, continuous=True, audit_complete=True,
                            installer_retired=True, issuance_paused=True, roles_absent=True,
                            unrelated_intact=True, shutdown_armed=True, sessions_retired=True,
                            no_dependents=True)
            if phase == "delete":
                expected.update(scope["resources"][path], absent_before=True, unchanged=True,
                                owned_by_setup=True, no_other_writes=True)
                if path in MOUNTS:
                    expected.update(no_other_roles=True, no_aliases=True, no_other_children=True)
                elif path == STORE:
                    expected.update(empty=True, metadata_empty=True, versions_empty=True,
                                    no_prior_data_writes=True, no_pending_writes=True)
            elif phase == "absent":
                expected.update(absent=True, exact_deletion_audited=True)
            observation = observer.verify(phase, path, nonce)
            _proof(observer_key, b"setup-rollback-observe", observation, expected)
            check()
            return nonce, observation

        guard("open", "")
        for path in tuple(scope["paths"]):
            require(path in ORDER)
            reservation, proof = guard("delete", path)
            pending = path
            # The broker must verify the same signed observation against its
            # own reservation, clock, object pins and exclusive fence.
            require(supervisor.delete(path, reservation, proof) == (204, None))
            guard("absent", path)
            removed.append(path)
            pending = None
        guard("closed", "")
        complete = True
    finally:
        # Both services are bound independently of untrusted plan fields. An
        # invalid plan must never choose the account, denial paths or revoke target.
        try:
            try:
                retired = supervisor.retire(retirement_nonce)
            finally:
                denial = observer.denial(retirement_nonce)
            _hash(retirement_nonce)
            result = dict(scope=approved, nonce=retirement_nonce, completed=jobs.digest(removed),
                          unresolved=pending, success=complete, revoked=True)
            require(supervisor is not observer and supervisor_key != observer_key)
            _proof(supervisor_key, b"setup-rollback-retire", retired, result)
            _proof(observer_key, b"setup-rollback-denial", denial, dict(
                result, no_reissue=True, account_disabled=True, all_operations_denied=True,
                audit_complete=True, unrelated_intact=True))
        except BaseException:
            raise RetirementUnproven("Rollback retirement or independent denial unverified.") from None
    return dict(scope=approved, removed=len(removed), retired=True)
