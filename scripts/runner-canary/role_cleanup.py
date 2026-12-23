"""Disabled one-shot remediation. No network, token, sign-in or host entry point.

The supervisor computes the candidate and the reviewer approves its exact digest.
The locked worker receives only the candidate, pinned trust anchors and handles.
It never receives the owner's metadata snapshot or an administrator credential.
"""
import secrets
from time import monotonic, time

from restore_service import authenticated
from reconcile_grant import reconcile, control, jobs, require, _hash, _uuid


ACCOUNT = "writer-grant-cleanup"
# Revoke the ability to resume before stopping the other sign-ins.
ROLES = tuple(control.ROLE + "-" + a for a in ("restore", "stop")) + tuple(
    jobs.mount(lane) + "/role/job" for lane in
    ("requester", "publisher", "verifier", "github", "cleanup", "inspector"))


def policy(paths):
    """Generate literal ACL text only for the independently approved subset."""
    require(type(paths) is list and 0 < len(paths) <= 8
            and paths == [p for p in ROLES if p in paths])
    return "".join('path "' + p + '" { capabilities = ["read", "delete"] }\n' for p in paths)


def candidate(packet, *, audit_pin, nonce, fence, attempt):
    """Supervisor only. Audit pin, challenge and exclusive fence are trusted inputs."""
    _hash(fence)
    _uuid(attempt)
    result = reconcile(packet, independent_pin=audit_pin, nonce=nonce, now=int(time()))
    require(not result["uncertain"])
    paths = [path for path in ROLES if path in result["review_only"]]
    reads = {p: jobs.digest(packet["observations"][p][1]["data"]) for p in paths}
    plan = packet["plan"]
    return dict(attempt=attempt, fence=fence, account=ACCOUNT, snapshot=audit_pin,
                approval=packet["approval"], cluster=plan["cluster"], deploy=plan["deploy"],
                observed=packet["observed"], paths=paths, reads=reads, acl=jobs.digest(policy(paths)))


def _validate(scope):
    require(set(scope) == {"attempt", "fence", "account", "snapshot", "approval", "cluster",
                           "deploy", "observed", "paths", "reads", "acl"})
    require(scope["account"] == ACCOUNT and type(scope["deploy"]) is int and scope["deploy"] > 0)
    _uuid(scope["attempt"])
    _uuid(scope["cluster"])
    for value in (scope["fence"], scope["snapshot"], scope["approval"]):
        _hash(value)
    require(type(scope["observed"]) is int and scope["acl"] == jobs.digest(policy(scope["paths"])))
    require(type(scope["reads"]) is dict and set(scope["paths"]) == set(scope["reads"]))
    for value in scope["reads"].values():
        _hash(value)


def _proof(key, purpose, response, expected):
    row = authenticated(key, purpose, response)
    require(jobs.canonical(row) == jobs.canonical(expected))


class RetirementUnproven(RuntimeError):
    """The independent shutdown or actual refusal evidence is missing."""


def execute(scope, *, approved, supervisor_key, observer_key, supervisor, observer, channel, retirement_nonce):
    """One already bound service context. Retirement is tied to the channel,
    never to an input-supplied accessor. The caller must arm a crash watchdog
    and authorize this exact scope before provisioning the channel. The owner
    pre-reserves a fresh retirement challenge before issuance and binds its
    digest to both services. Shutdown must also run for an invalid challenge.
    """
    removed = []
    paths = ()
    pending = None
    completed = False
    try:
        _hash(retirement_nonce)
        _validate(scope)
        require(type(supervisor_key) is bytes and type(observer_key) is bytes
                and len(supervisor_key) == len(observer_key) == 32 and supervisor_key != observer_key)
        require(jobs.digest(scope) == approved)
        paths = tuple(scope["paths"])
        started = monotonic()

        def fresh():
            require(jobs.digest(scope) == approved and 0 <= time() - scope["observed"] < 30
                    and monotonic() - started < 30)

        def guard(phase, path):
            fresh()
            nonce = secrets.token_hex(32)
            common = dict(scope=approved, phase=phase, path=path, nonce=nonce,
                          retirement_pin=jobs.digest(retirement_nonce),
                          completed=jobs.digest(removed))
            # The supervisor consumes the attempt once and records each intent
            # durably BEFORE responding. No reopen or resumption after EOF.
            response = supervisor.reserve(phase, path, nonce)
            _proof(supervisor_key, b"grant-cleanup-reservation", response,
                   dict(common, locked=True, sole_owner=True, isolated=True, armed=True,
                        acl=scope["acl"], single_use=True))
            # Dedicated observer must inspect current ownership, intervening
            # writes, effective grants and the actual independent shutdown arm.
            response = observer.verify(phase, path, nonce)
            _proof(observer_key, b"grant-cleanup-observation", response,
                   dict(common, exclusive=True, account_locked=True, exact_grants=True,
                        installer_stopped=True, unchanged=True, unrelated_intact=True,
                        shutdown_armed=True, issuance_paused=True))
            fresh()

        guard("open", "")
        for path in paths:
            require(path in ROLES)
            fresh()
            row = owner_read(channel, path)
            require(jobs.digest(row) == scope["reads"][path])
            guard("delete", path)
            pending = path
            require(channel("DELETE", path, None) == (204, None))
            require(channel("GET", path, None) == (404, {"errors": []}))
            removed.append(path)
            pending = None
        guard("closed", "")
        completed = True
    finally:
        # Called even for rejected scope, disconnected worker and cancellation.
        # The watchdog is external and must remain armed for process loss.
        try:
            try:
                proof = supervisor.retire(retirement_nonce)
                for path in paths:
                    status, _ = channel("GET", path, None)
                    require(status == 403)
            finally:
                denial = observer.denial(retirement_nonce)
            _hash(retirement_nonce)
            expected = dict(scope=approved, nonce=retirement_nonce, account=ACCOUNT, revoked=True,
                            completed=jobs.digest(removed), unresolved=pending, success=completed)
            require(supervisor_key != observer_key)
            _proof(supervisor_key, b"grant-cleanup-retirement", proof, expected)
            _proof(observer_key, b"grant-cleanup-denial", denial,
                   dict(expected, account_disabled=True, reissue_blocked=True, unrelated_intact=True,
                        all_access_denied=True, audit_complete=True))
        except BaseException:
            raise RetirementUnproven("Hold. Independent retirement or denial is unverified.") from None
    return dict(scope=approved, roles_removed=len(removed), retired=True)


def owner_read(channel, path):
    require(path in ROLES)
    status, result = channel("GET", path, None)
    require(status == 200 and not result.get("warnings") and not result.get("errors")
            and type(result.get("data")) is dict)
    return result["data"]
