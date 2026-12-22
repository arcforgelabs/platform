"""One approved OpenBao owner window. No root generation, shell or gateway.

The caller owns exclusive custody, authentication of the approved digest,
issuer qualification, separate delivery channels and the audit observer.
One private, durable journal per pilot, outside the operator's control.
"""
from datetime import datetime
import json
from pathlib import Path
import re
import time
from uuid import UUID

from enroll import STAFF_ISSUER
from first_install import APPROVER_POLICY, REQUESTER_POLICY, policies
from first_inventory import inspect
from github_custody import paths
from github_plan import AUTH_MOUNT, RUN_ID
from install_service import QUALIFIED_VERSION, record, require
from supervised_install import ACL, DISCOVERY, GITHUB, canonical, digest, expected_staff, verify
from writer_permissions import preview, verify_installed

STAFF = "auth/oidc-runner-canary"
CLIENT = "openbao-runner-canary"
NAME = "runner-canary-approver"
ENTITY = "identity/entity/name/" + NAME
GROUP = "identity/group/name/" + NAME + "s"
ROLE = STAFF + "/role/" + NAME
KV = "runner-canary/"


def read(request, path):
    status, reply = request("GET", path, None)
    require(status == 200 and not reply.get("warnings") and not reply.get("errors"))
    return reply["data"]


def absent(request, path):
    require(request("GET", path, None) == (404, {"errors": []}))


def post(request, path, body):
    require(request("POST", path, body) == (204, None))


def active(request, cluster):
    status, row = request("GET", "sys/health", None)
    require(status == 200 and row["cluster_id"] == cluster and row["version"] == QUALIFIED_VERSION
            and row["initialized"] is True and row["sealed"] is False and row["standby"] is False
            and abs(row["server_time_utc"] - time.time()) < 10)


def existing(request):
    for path, text in policies().items():
        verify(path, {"policy": text}, read(request, path))
    mounts = read(request, "sys/auth")
    require(mounts[AUTH_MOUNT + "/"]["type"] == "jwt")
    expected = expected_staff(dict(bound_issuer=DISCOVERY, oidc_discovery_url=DISCOVERY,
                                   jwt_supported_algs=["RS256"], jwt_validation_pubkeys=[]))
    require(canonical(read(request, GITHUB + "/config")) == canonical(expected))
    return mounts


def staff_role(subject):
    require(str(UUID(subject)) == subject and UUID(subject).int)
    role = json.loads((Path(__file__).parent / "openbao/oidc-role.json").read_bytes())
    require(role["bound_subject"] == "UNCONFIGURED" and role["token_policies"] == [APPROVER_POLICY])
    return role | {"bound_subject": subject}


def confirm_staff(request, subject, entity, role):
    mount = read(request, "sys/" + STAFF)
    require(mount["type"] == "oidc" and not mount["local"])
    pins = expected_staff(dict(oidc_client_id=CLIENT, bound_issuer=STAFF_ISSUER,
                               oidc_discovery_url=STAFF_ISSUER, jwt_supported_algs=["ES256"],
                               jwt_validation_pubkeys=[]))
    require(canonical(read(request, STAFF + "/config")) == canonical(pins))
    row = read(request, ENTITY)
    group = read(request, GROUP)
    require(row["id"] == entity and not row["policies"] and row["disabled"] is False
            and not row["inherited_group_ids"] and not row["merged_entity_ids"]
            and row["group_ids"] == row["direct_group_ids"] == [group["id"]])
    alias, = row["aliases"]
    require(alias["mount_accessor"] == mount["accessor"] and alias["name"] == subject
            and alias["canonical_id"] == entity)
    require(group["type"] == "internal" and group["member_entity_ids"] == [entity]
            and not any(group[key] for key in ("policies", "member_group_ids", "parent_group_ids", "alias")))
    if role:
        expected = staff_role(subject) | dict(bound_claims_type="string", clock_skew_leeway=0,
            expiration_leeway=0, not_before_leeway=0, token_ttl=300, token_max_ttl=300,
            token_explicit_max_ttl=300)
        verify(ROLE, expected, read(request, ROLE))


def bind_staff(plan, approved, journal, request, secret):
    """Create only a fresh dedicated binding. Any partial result requires reconciliation."""
    require(set(plan) == {"cluster", "source", "deploy", "subject", "start", "end", "inventory", "new_store"}
            and digest(plan) == approved and type(plan["deploy"]) is int and plan["deploy"] > 0
            and re.fullmatch("[0-9a-f]{40}", plan["source"]) and re.fullmatch("[0-9a-f]{64}", plan["inventory"])
            and str(UUID(plan["cluster"])) == plan["cluster"] and plan["subject"] != plan["cluster"]
            and isinstance(secret, str) and secret.strip() == secret and 16 <= len(secret) <= 4096)
    require(type(plan["new_store"]) is bool)
    role = staff_role(plan["subject"])

    def check():
        active(request, plan["cluster"])
        require(type(plan["start"]) is int and type(plan["end"]) is int
                and plan["start"] <= time.time() < plan["end"] <= plan["start"] + 300)

    def write(path, body):
        check()
        return request("POST", path, body)

    check()
    require(STAFF[5:] + "/" not in existing(request))
    for path in (ENTITY, GROUP):
        absent(request, path)
    require((KV not in read(request, "sys/mounts")) == plan["new_store"])
    record(journal, "staff-reserved", {"approval": approved})
    if plan["new_store"]:
        check()
        require(KV not in read(request, "sys/mounts"))
        check()
        post(request, "sys/mounts/" + KV[:-1], dict(type="kv", options={"version": "2"},
             description="runner-canary-" + approved))
        check()
        require(read(request, "sys/mounts")[KV]["description"] == "runner-canary-" + approved)
        check()
        post(request, KV + "config", dict(cas_required=True, delete_version_after="600s"))
    check_store(request)
    check()
    post(request, "sys/" + STAFF, {"type": "oidc", "description": "runner-canary-" + approved})
    mount = read(request, "sys/" + STAFF)
    require(mount["type"] == "oidc" and mount["description"] == "runner-canary-" + approved)
    check()
    post(request, STAFF + "/config", dict(oidc_client_id=CLIENT, oidc_client_secret=secret,
         oidc_discovery_url=STAFF_ISSUER, bound_issuer=STAFF_ISSUER, jwt_supported_algs=["ES256"]))
    absent(request, ENTITY)
    status, result = write("identity/entity", {"name": NAME, "policies": []})
    require(status == 200)
    entity = result["data"]["id"]
    require(str(UUID(entity)) == entity and UUID(entity).int)
    status, result = write("identity/entity-alias", dict(
        name=plan["subject"], canonical_id=entity, mount_accessor=mount["accessor"]))
    require(status == 200 and result["data"]["canonical_id"] == entity)
    absent(request, GROUP)
    status, result = write("identity/group", dict(
        name=NAME + "s", type="internal", member_entity_ids=[entity], policies=[]))
    require(status == 200)
    confirm_staff(request, plan["subject"], entity, False)
    absent(request, ROLE)
    check()
    post(request, ROLE, role)
    confirm_staff(request, plan["subject"], entity, True)
    check()
    record(journal, "staff-bound", {"approval": approved, "entity_digest": digest(entity)})
    return entity


def resources(proposal):
    run = proposal["run"]
    require(RUN_ID.fullmatch(run))
    role, = proposal["job_role"]
    rules = {ACL + name: {"policy": text, "cas": 0} for name, text in proposal["policies"].items()}
    inspector = "runner-canary-inspector-" + run
    rules[ACL + inspector] = dict(cas=0, policy="".join(
        'path "' + p + '" { capabilities = ["read"] }\n' for p in [role, *rules]))
    keys = {p.replace("/data/", "/metadata/"): None for p in paths(run)}
    cleanup = ACL + "runner-canary-retire-" + run
    rules[cleanup] = dict(cas=0, policy="".join(
        'path "' + p + '" { capabilities = ["read", "delete"] }\n' for p in [role, *rules, *keys, cleanup]))
    return {cleanup: rules.pop(cleanup), **keys, **rules, **proposal["job_role"]}


def check_store(request):
    mount = read(request, "sys/mounts")[KV]
    require(mount["type"] == "kv" and mount["options"]["version"] == "2" and not mount["local"])
    config = read(request, KV + "config")
    require(config["cas_required"] is True and config["delete_version_after"] == "10m0s")
    return mount["uuid"]


def check_key(data, attestation):
    require(attestation == digest(data) and data["current_metadata_version"] == 0
            and data["current_version"] == 1 and set(data["versions"]) == {"1"})
    version = data["versions"]["1"]
    delta = datetime.fromisoformat(version["deletion_time"]) - datetime.fromisoformat(version["created_time"])
    require(version["destroyed"] is False and 0 < delta.total_seconds() <= 600)


def batch(request, name, ttl):
    require(type(ttl) is int and 0 < ttl <= 480)
    status, reply = request("POST", "auth/token/create-orphan", dict(
        type="batch", policies=[name], no_default_policy=True, renewable=False, ttl=ttl))
    require(status == 200 and not reply.get("warnings"))
    auth = reply["auth"]
    require(auth["policies"] == auth["token_policies"] == [name] and not auth.get("identity_policies")
            and not auth.get("entity_id") and auth["orphan"] is True and auth["renewable"] is False
            and auth["token_type"] == "batch" and auth["lease_duration"] == ttl and auth["client_token"])
    return auth["client_token"]


def approved_job(dispatch, get, window, approved):
    require(set(window) == {"cluster", "subject", "entity", "inventory", "start", "end", "deploy"}
            and type(window["deploy"]) is int and window["deploy"] > 0
            and type(window["start"]) is int and type(window["end"]) is int
            and window["start"] <= time.time() < window["end"] <= window["start"] + 300
            and re.fullmatch("[0-9a-f]{64}", window["inventory"]))
    ids = {window[k] for k in ("cluster", "entity", "subject")}
    require(len(ids) == 3 and all(UUID(i).int and str(UUID(i)) == i for i in ids))
    proposal = preview(dispatch, get)
    require(digest([proposal, window]) == approved)
    args = (proposal["grant"], proposal["plan_sha256"], "create", "github")
    from writer_release import current
    release = current(dispatch.source, dispatch=dispatch)
    receipt = release.check(*args, int(time.time()))
    require(any(r[:4] == args and r[4:6] == (window["deploy"], receipt)
                and r[6] <= window["start"] < window["end"] <= r[7] for r in release.RELEASES))
    return proposal


def issue(dispatch, get, window, approved, journal, request, arm, deliver):
    """Caller holds the lock. Arm accepts the private cleanup token and acknowledges custody.
    Deliver must stage each token only for its named independent recipient.
    Keep all consumers held for owner revocation and independent readback.
    """
    import writer_release
    require(writer_release._active.get() is None)
    proposal = approved_job(dispatch, get, window, approved)
    changes = resources(proposal)
    run = proposal["run"]
    cleanup = next(iter(changes))
    receipt = dict(approval=approved, run=run, source=proposal["source"], cluster=window["cluster"],
                   end=window["end"], objects=digest(changes))

    def check():
        active(request, window["cluster"])
        require(window["start"] <= time.time() < window["end"])

    store = check_store(request)
    receipt["store"] = store

    def trust():
        check()
        existing(request)
        confirm_staff(request, window["subject"], window["entity"], True)
        require(check_store(request) == store)

    trust()
    inspect(request, {p[len(ACL):] for p in changes if p.startswith(ACL)}, AUTH_MOUNT, run,
            pilot_staff=True)
    for path in changes:
        absent(request, path)
    record(journal, "job-reserved", receipt)
    try:
        for path, spec in changes.items():
            check()
            absent(request, path)
            if path.startswith(KV):
                continue
            if path.startswith(GITHUB):
                approved_job(dispatch, get, window, approved)
            check()
            post(request, path, spec)
            data = read(request, path)
            if path.startswith(ACL):
                verify(path, spec, data)
            if path == cleanup:
                check()
                token = batch(request, cleanup[len(ACL):], 480)
                require(arm(token, dict(receipt)) == digest(receipt))
                record(journal, "cleanup-armed", receipt)
        trust()
        for path, spec in changes.items():
            if path.startswith(KV):
                absent(request, path)
            elif path.startswith(ACL):
                verify(path, spec, read(request, path))
        verify_installed(dispatch, get, lambda path: {"data": read(request, path)})
        approved_job(dispatch, get, window, approved)
        for recipient, policy in (
            ("inspector", "runner-canary-inspector-" + run),
            ("verifier", "runner-canary-verifier-" + run),
            ("publisher", "runner-canary-publisher-" + run),
            ("requester", REQUESTER_POLICY),
        ):
            check()
            ttl = window["end"] - int(time.time()) - 10
            require(ttl >= 30)
            token = batch(request, policy, ttl)
            check()
            require(deliver(recipient, token, approved) is True)
        approved_job(dispatch, get, window, approved)
        check()
        record(journal, "staged", receipt)
    except Exception:
        record(journal, "issue-uncertain", receipt)
        raise


def reserved_changes(receipt, journal):
    from github_custody import policies as custody
    from github_plan_role import configurations

    require(json.loads((journal / "job-reserved").read_bytes()) == receipt)
    run = receipt["run"]
    role, rule = configurations(run, receipt["source"], "github", operation="create")
    verifier, publisher = custody(run)
    changes = resources(dict(run=run, job_role={GITHUB + "/role/writer-create-" + run: role},
        policies={role["token_policies"][0]: rule, "runner-canary-verifier-" + run: verifier,
                  "runner-canary-publisher-" + run: publisher}))
    require(digest(changes) == receipt["objects"])
    return changes


def supervise(receipt, journal, request, ready, evidence):
    """Independent timer. No reliance on issuer availability after acknowledgement."""
    changes = reserved_changes(receipt, journal)
    cleanup = next(iter(changes))
    active(request, receipt["cluster"])
    verify(cleanup, changes[cleanup], read(request, cleanup))
    record(journal, "custody", receipt)
    try:
        ready(digest(receipt))
    except Exception:
        # The issuer may have disconnected. Its loss must not disarm retirement.
        pass
    delay = receipt["end"] + 10 - time.time()
    require(delay <= 310)
    time.sleep(max(0, delay))
    _retire(receipt, journal, request, changes, evidence)


def _retire(receipt, journal, request, changes, get_evidence):
    """Use the already verified snapshot even if the journal becomes unavailable."""
    require(time.time() >= receipt["end"] + 10)
    cleanup = next(iter(changes))
    uncertain = []
    removed = []
    evidence = None
    staged = False
    try:
        record(journal, "retirement-started", receipt)
        require(json.loads((journal / "job-reserved").read_bytes()) == receipt)
        staged = (journal / "staged").exists()
        if staged:
            require(json.loads((journal / "staged").read_bytes()) == receipt)
    except Exception:
        uncertain.append("journal")

    def inspect_path(path):
        active(request, receipt["cluster"])
        status, result = request("GET", path, None)
        if status == 404 and result == {"errors": []} and path != cleanup:
            return False
        require(status == 200)
        data = result["data"]
        if path.startswith(KV):
            require(evidence and evidence["approval"] == receipt["approval"] and evidence["store"] == receipt["store"])
            check_key(data, evidence["metadata"][path])
        else:
            spec = changes[path]
            if path.startswith(GITHUB):
                spec = dict(bound_claims_type="string", clock_skew_leeway=0,
                            expiration_leeway=0, not_before_leeway=0) | spec
            verify(path, spec, data)
        return True

    def confirmed():
        for name in ("job-reserved", "staged", "retirement-started", "custody"):
            require(json.loads((journal / name).read_bytes()) == receipt)
        require("issue-uncertain" not in {p.name for p in journal.iterdir()})

    def remove(path):
        if not inspect_path(path):
            require(not staged and not path.startswith(KV))
            return
        if path.startswith(KV):
            confirmed()
            record(journal, "removing-" + digest(path), receipt)
        require(request("DELETE", path, None) == (204, None))
        if path == cleanup:
            require(request("GET", path, None)[0] == 403)
        else:
            absent(request, path)
        removed.append(path)

    keys = [path for path in changes if path.startswith(KV)]
    for path in reversed(changes):
        if path in keys or path == cleanup:
            continue
        try:
            remove(path)
        except Exception:
            uncertain.append(path)
    try:
        require(not uncertain)
        evidence = get_evidence(dict(receipt))
        present = [inspect_path(path) for path in keys]
        if any(present) or evidence is not None or staged:
            require(all(present) and staged)
            confirmed()
            for path in keys:
                remove(path)
    except Exception:
        uncertain.extend(path for path in keys if path not in removed)
    try:
        remove(cleanup)
    except Exception:
        uncertain.append(cleanup)
    record(journal, "reconcile" if uncertain else "retired",
           dict(approval=receipt["approval"], removed=removed, uncertain=uncertain))
    require(not uncertain)
