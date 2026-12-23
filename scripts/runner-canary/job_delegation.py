"""Held one-time OpenBao delegation for two independently approved GitHub jobs.

No owner credentials, private signing keys or production transport. The caller
authenticates the approval and exclusive inventory, and isolates each signer.
"""
import re
import time
from uuid import UUID

from first_install import REQUESTER_POLICY
from github_plan import RUN_ID
from github_plan_role import configurations
from install_service import record, require
from pilot_owner import (absent, active, check_store, confirm_staff, existing, post, read)
from supervised_install import ACL, DISCOVERY, canonical, digest, expected_staff, verify
from writer_release import PILOT

PREFIX = "runner-canary-delegated-"
SERVICES = ("requester", "verifier", "publisher", "cleanup", "inspector")
LANES = (*SERVICES, "github")
STORE = "runner-canary-delegated"
BASE = STORE + "/data/"
TTL = dict(requester=120, verifier=120, publisher=120, cleanup=480, inspector=120, github=60)


def paths(run, source):
    require(RUN_ID.fullmatch(run) and re.fullmatch("[a-f0-9]{40}", source))
    key = run + "-" + source + "-" + source
    return BASE + "admissions/" + key, BASE + "create/" + key


def mount(lane):
    require(lane in LANES)
    return "auth/" + PREFIX + lane


def config(lane, keys):
    if lane == "github":
        return dict(oidc_discovery_url=DISCOVERY, bound_issuer=DISCOVERY, jwt_supported_algs=["RS256"])
    return dict(jwt_validation_pubkeys=[keys[lane]], bound_issuer=PREFIX + lane, jwt_supported_algs=["RS256"])


def role(lane):
    name = PREFIX + lane
    if lane == "github":
        # Bind the run and BOTH signed revisions in the path instead of
        # updating the JWT role for each approved dispatch.
        base, _ = configurations("1", "0" * 40, "github", operation="create")
        claims = dict(base["bound_claims"])
        del claims["run_id"], claims["workflow_sha"]
        auth = dict(bound_audiences=base["bound_audiences"], bound_subject=base["bound_subject"],
                    user_claim="run_id", claim_mappings={"sha": "source", "workflow_sha": "workflow"},
                    bound_claims=claims)
    else:
        auth = dict(bound_audiences=[name], bound_subject=name, user_claim="job",
                    bound_claims=dict(grant=PILOT, operation="create", compute="github"))
    return dict(role_type="jwt", bound_claims_type="string", token_type="batch", token_no_default_policy=True,
                token_ttl=TTL[lane], token_explicit_max_ttl=TTL[lane], clock_skew_leeway=-1,
                expiration_leeway=-1, not_before_leeway=-1,
                token_policies=[REQUESTER_POLICY if lane == "requester" else name], **auth)


def rules(accessors):
    require(set(accessors) == set(LANES) and len(set(accessors.values())) == len(LANES))
    policies = {}
    for lane, accessor in accessors.items():
        require(re.fullmatch("auth_jwt_[a-f0-9]+", accessor))
        if lane in ("requester", "inspector"):
            continue
        alias = "{{identity.entity.aliases." + accessor + "."
        suffix = alias + "name}}"
        if lane == "github":
            suffix += "-" + alias + "metadata.source}}-" + alias + "metadata.workflow}}"
        admission, custody = (BASE + part + "/" + suffix for part in ("admissions", "create"))
        if lane == "cleanup":
            grants = {p.replace("/data/", "/metadata/"): ["read", "delete"] for p in (admission, custody)}
        elif lane == "github":
            grants = {custody: ["read"]}
        elif lane == "publisher":
            grants = {admission: ["read"], custody: ["create"]}
        else:
            require(lane == "verifier")
            grants = {admission: ["create"]}
        policies[ACL + PREFIX + lane] = "".join(
            'path "' + path + '" { capabilities = ["' + '", "'.join(caps) + '"] }\n'
            for path, caps in grants.items())
    inspector = ACL + PREFIX + "inspector"
    visible = [*policies, inspector, ACL + REQUESTER_POLICY, STORE + "/config"]
    for lane in LANES:
        visible.extend([mount(lane) + "/role/job", mount(lane) + "/config"])
    policies[inspector] = "".join('path "' + p + '" { capabilities = ["read"] }\n' for p in sorted(visible))
    return policies


def check_config(request, keys, lane):
    expected = expected_staff(dict(oidc_discovery_url="", jwt_validation_pubkeys=[]) | config(lane, keys))
    expected["jwt_validation_pubkeys"] = [text.rstrip("\n") for text in expected["jwt_validation_pubkeys"]]
    require(canonical(read(request, mount(lane) + "/config")) == canonical(expected))


def retention(request):
    data = read(request, STORE + "/config")
    require(data["cas_required"] is True and data["delete_version_after"] == "1m30s"
            and data["max_versions"] == 1)


def inspect(request, keys, stamp, accessors):
    """Use owner-attested accessors. The inspector cannot read sys/auth."""
    for lane in LANES:
        path = mount(lane)
        check_config(request, keys, lane)
        verify(path + "/role/job", role(lane), read(request, path + "/role/job"))
    retention(request)
    from first_install import policies
    texts = rules(accessors) | {ACL + REQUESTER_POLICY: policies()[ACL + REQUESTER_POLICY]}
    for path, text in texts.items():
        verify(path, {"policy": text}, read(request, path))
    return digest([stamp, accessors, texts, keys])


def read_installation(load, expected):
    """Both private files use the existing 4096-byte limit and one combined pin."""
    public = load("delegation-keys.json")
    body = load("delegation.json")
    require("keys" not in body and set(public) == set(SERVICES))
    installed = dict(body, keys=public)
    require(digest(installed) == expected)
    return installed


def install(plan, approved, journal, request):
    """Run once after bind_staff, with fresh independent key and identity inventory."""
    from cryptography.hazmat.primitives import serialization as pem
    from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey

    require(set(plan) == {"cluster", "entity", "subject", "source", "inventory", "deploy", "start",
                          "end", "keys", "store"} and approved == digest(plan)
            and type(plan["deploy"]) is int and plan["deploy"] > 0
            and re.fullmatch("[0-9a-f]{40}", plan["source"]) and re.fullmatch("[0-9a-f]{64}", plan["inventory"]))
    ids = {plan[k] for k in ("cluster", "entity", "subject", "store")}
    require(len(ids) == 4 and all(UUID(i).int and str(UUID(i)) == i for i in ids))
    keys = plan["keys"]
    require(set(keys) == set(SERVICES) and len(set(keys.values())) == len(SERVICES))
    require(len(canonical(keys)) <= 4096)
    for text in keys.values():
        key = pem.load_pem_public_key(text.encode("ascii"))
        require(isinstance(key, RSAPublicKey) and key.key_size == 3072 and key.public_numbers().e == 65537
                and key.public_bytes(pem.Encoding.PEM, pem.PublicFormat.SubjectPublicKeyInfo).decode() == text)

    def check():
        active(request, plan["cluster"])
        require(type(plan["start"]) is int and type(plan["end"]) is int
                and plan["start"] <= time.time() < plan["end"] <= plan["start"] + 300
                and digest(plan) == approved)

    def preflight():
        check()
        mounts = existing(request)
        confirm_staff(request, plan["subject"], plan["entity"], True)
        require(check_store(request) == plan["store"])
        return mounts

    mounts = preflight()
    for lane in LANES:
        require(mount(lane)[5:] + "/" not in mounts)
        absent(request, ACL + PREFIX + lane)
    require(STORE + "/" not in read(request, "sys/mounts"))
    stamp = PREFIX + approved
    record(journal, "delegate-reserved", {"approval": approved})
    check()
    post(request, "sys/mounts/" + STORE, dict(type="kv", description=stamp, options={"version": "2"}))
    store = read(request, "sys/mounts")[STORE + "/"]
    require(store["description"] == stamp and store["type"] == "kv" and store["local"] is False
            and store["options"]["version"] == "2" and UUID(store["uuid"]).int)
    check()
    post(request, STORE + "/config", dict(cas_required=True, max_versions=1, delete_version_after="90s"))
    retention(request)
    accessors = {}
    for lane in LANES:
        path = mount(lane)
        require(path[5:] + "/" not in read(request, "sys/auth"))
        check()
        post(request, "sys/" + path, dict(type="jwt", description=stamp))
        row = read(request, "sys/" + path)
        require(row["type"] == "jwt" and row["description"] == stamp and row["local"] is False)
        accessors[lane] = row["accessor"]
        check()
        post(request, path + "/config", config(lane, keys))
        check_config(request, keys, lane)
    for path, text in rules(accessors).items():
        absent(request, path)
        check()
        post(request, path, dict(policy=text, cas=0))
        verify(path, {"policy": text}, read(request, path))
    preflight()
    retention(request)
    for lane in LANES:
        check_config(request, keys, lane)
    for lane in ("inspector", "cleanup", "github", "verifier", "publisher", "requester"):
        path = mount(lane) + "/role/job"
        absent(request, path)
        check()
        post(request, path, role(lane))
        verify(path, role(lane), read(request, path))
    preflight()
    proof = inspect(request, keys, stamp, accessors)
    check()
    require(store == read(request, "sys/mounts")[STORE + "/"])
    record(journal, "delegate-installed", dict(approval=approved, proof=proof, accessors=accessors, store=store["uuid"]))
    return proof, accessors, store["uuid"]


def claim(lane, receipt, now):
    """Private input to the named signer's one-time exchange, never an OpenBao token."""
    from uuid import uuid4
    require(lane in SERVICES and receipt["start"] <= now < receipt["start"] + 45
            and receipt["end"] >= receipt["start"] + 290)
    name = PREFIX + lane
    key = paths(receipt["run"], receipt["source"])[0].split("/")[-1]
    return dict(iss=name, aud=name, sub=name, job=key, grant=PILOT, operation="create", compute="github",
                purpose=receipt["operation"], approval=receipt["approval"], exp=now + 15, iat=now, nbf=now, jti=str(uuid4()))


def session(lane, result):
    auth = result["auth"]
    require(not result.get("warnings") and not result.get("errors") and auth["entity_id"]
            and auth["token_policies"] == auth["policies"] == role(lane)["token_policies"]
            and not auth.get("identity_policies") and auth["renewable"] is False
            and auth["token_type"] == "batch" and auth["lease_duration"] == TTL[lane]
            and auth["client_token"])
    return auth["client_token"]


def proposal_for(dispatch, get, installed):
    from writer_permissions import preview
    if dispatch.inputs.operation in ("verify", "remove"):
        from github_writer_dispatch import verify_pending
        require(dispatch.inputs.grant == PILOT and dispatch.inputs.compute == "github"
                and get("commits/main")["sha"] == dispatch.source)
        verify_pending(dispatch, get)
        base = dict(run=str(dispatch.run), source=dispatch.source, plan_sha256=dispatch.inputs.plan_sha256)
    else:
        base = preview(dispatch, get)
    return dict(run=base["run"], source=base["source"], plan=base["plan_sha256"], grant=PILOT,
                operation=dispatch.inputs.operation, compute="github", probe=dispatch.inputs.probe_sha256,
                paths=paths(base["run"], base["source"]),
                expiration_seconds=90, policies=rules(installed["accessors"]),
                roles={mount(k) + "/role/job": role(k) for k in LANES})


def verify_window(dispatch, get, installed, window, proposal):
    from pilot_owner import approved_job
    from writer_permissions import preview
    import writer_release

    if proposal["operation"] in ("verify", "remove"):
        require(set(window) == {"start", "end", "inventory", "cluster", "entity", "subject", "deploy"}
                and re.fullmatch("[a-f0-9]{64}", window["inventory"])
                and (proposal["operation"] == "remove" or int(dispatch.inputs.probe_end) == window["end"])
                and type(window["deploy"]) is int and type(window["start"]) is type(window["end"]) is int)
        ids = {window[k] for k in ("cluster", "entity", "subject")}
        require(len(ids) == 3 and all(UUID(i).int and str(UUID(i)) == i for i in ids))
        from writer_release import current
        release = current(dispatch.source, dispatch=dispatch)
        issuer = release.check(PILOT, proposal["plan"], proposal["operation"], "github", time.time(),
                               probe=proposal["probe"], probe_end=dispatch.inputs.probe_end)
        entry, = release.RELEASES
        require(entry[4:6] == (window["deploy"], issuer)
                and entry[6] <= window["start"] < window["end"] <= entry[7])
    else:
        approved_job(dispatch, get, window, digest([preview(dispatch, get), window]))
    require(digest(installed) == writer_release.DELEGATION_SHA256
            and installed["qualification"] == writer_release.ISSUER_QUALIFICATION
            and installed["cluster"] == window["cluster"] and installed["entity"] == window["entity"]
            and installed["subject"] == window["subject"] and UUID(installed["store"]).int
            and re.fullmatch("[a-f0-9]{64}", installed["proof"]))


def stage(dispatch, get, window, installed, approved, journal, arm, exchange, *, removal=None):
    """Separate private signer services must check the authenticated request themselves.

    Never pass a secret between services. Require a durable watchdog receipt
    first. On interruption, reconcile the reservation without reissuing.
    """
    def previous_job(proposal):
        import json
        import writer_release
        first, second = writer_release.VERIFY_LOGINS
        if proposal["probe"] == second:
            require("probe-" + first in {p.name for p in journal.iterdir()})
            previous = json.loads((journal / ("probe-" + first)).read_bytes())
            require(previous["run"] != proposal["run"] and RUN_ID.fullmatch(previous["run"])
                    and previous["source"] == proposal["source"] and previous["operation"] == "verify"
                    and all(previous[k] == installed[k] for k in ("proof", "store", "cluster"))
                    and previous["window"]["deploy"] == window["deploy"])
            for name in ("reserved-", "watching-", "staged-", "retired-"):
                require(json.loads((journal / (name + previous["run"])).read_bytes()) == previous)
            names = {p.name for p in journal.iterdir()}
            require(all(flag + previous["run"] not in names for flag in ("reconcile-", "uncertain-")))

    def validate():
        proposal = proposal_for(dispatch, get, installed)
        require(digest([proposal, window, installed]) == approved)
        verify_window(dispatch, get, installed, window, proposal)
        if proposal["operation"] == "verify":
            previous_job(proposal)
        if proposal["operation"] == "remove":
            from hosted_removal import prior_job
            require(type(removal) is dict and set(removal) == {"created", "observed"}
                    and removal["observed"]["delegation"] == digest(installed)
                    and removal["observed"]["run"] != proposal["run"])
            prior_job(removal["created"], removal["observed"], installed, journal, source=dispatch.source)
        else:
            require(removal is None)
        require(window["start"] <= time.time() < window["start"] + 45
                and 290 <= window["end"] - window["start"] <= 300)
        return proposal

    proposal = validate()
    run = proposal["run"]
    receipt = dict(run=run, source=dispatch.source, approval=approved, start=window["start"],
                   end=window["end"], cluster=window["cluster"], store=installed["store"],
                   proof=installed["proof"], window=dict(window), operation=proposal["operation"])
    if proposal["operation"] == "verify":
        # The independent, durable pilot journal is shared across both jobs.
        record(journal, "probe-" + proposal["probe"], receipt)
    record(journal, "reserved-" + run, receipt)
    try:
        validate()
        require(arm(claim("cleanup", receipt, int(time.time())), dict(receipt)) == digest(receipt))
        # Staff must approve the write before SQL admission and publication.
        # Retain the original non-writing verification sequence.
        order = (("inspector", "verifier", "publisher", "requester") if proposal["operation"] == "verify"
                 else ("inspector", "requester", "verifier", "publisher"))
        for lane in order:
            validate()
            expected = digest([receipt, installed["proof"]]) if lane == "inspector" else digest(receipt)
            require(exchange(lane, claim(lane, receipt, int(time.time())), dict(receipt)) == expected)
        validate()
        record(journal, "staged-" + run, receipt)
        return receipt
    except Exception:
        record(journal, "uncertain-" + run, receipt)
        raise


class CleanupChannel:
    """Worker-local operation capability, never a filesystem path."""
    def __init__(self, invoke, fingerprint):
        self.invoke, self.fingerprint = invoke, fingerprint

    def checkpoint(self, receipt, step):
        require(digest(receipt) == self.fingerprint)
        require(self.invoke("checkpoint", dict(receipt=self.fingerprint, step=step)) is True)


def arm_cleanup(receipt, journal, request):
    """Run on the independent timer host before acknowledging receipt."""
    import json
    run = receipt["run"]
    if type(journal) is CleanupChannel:
        journal.checkpoint(receipt, "reserved")
    else:
        require(json.loads((journal / ("reserved-" + run)).read_bytes()) == receipt)
    active(request, receipt["cluster"])
    require(receipt["start"] <= time.time() < receipt["start"] + 60
            and 290 <= receipt["end"] - receipt["start"] <= 300)
    for key in paths(run, receipt["source"]):
        absent(request, key.replace("/data/", "/metadata/"))
    if type(journal) is CleanupChannel:
        journal.checkpoint(receipt, "watching")
    else:
        record(journal, "watching-" + run, receipt)
    return digest(receipt)


def supervise(receipt, journal, request, ready, evidence):
    """Independent cleanup login and timer. Never remove unverified versions."""
    import json
    from pilot_owner import check_key
    run = receipt["run"]
    keys = [p.replace("/data/", "/metadata/") for p in paths(run, receipt["source"])]

    remote = type(journal) is CleanupChannel

    def check():
        if remote:
            journal.checkpoint(receipt, "check")
        else:
            for name in ("reserved", "watching", "staged"):
                require(json.loads((journal / (name + "-" + run)).read_bytes()) == receipt)

    def check_version(path, proof):
        from datetime import datetime, timedelta
        data = read(request, path)
        check_key(data, proof["metadata"][path])
        version = data["versions"]["1"]
        created = datetime.fromisoformat(version["created_time"])
        expiry = datetime.fromisoformat(version["deletion_time"])
        require(created.tzinfo and expiry.tzinfo and expiry - created <= timedelta(seconds=90)
                and receipt["start"] - 10 <= created.timestamp() < expiry.timestamp() <= receipt["end"])

    def current():
        active(request, receipt["cluster"])
        require(receipt["end"] + 10 <= time.time() < receipt["start"] + 460)

    ack = arm_cleanup(receipt, journal, request)
    try:
        ready(ack)
    except Exception:
        pass
    # All 15s service assertions and 120s writer-side grants must have
    # expired before removing the keys, even when the issuer is lost.
    deadline = max(receipt["end"], receipt["start"] + 300) + 10
    time.sleep(max(0, deadline - time.time()))
    removed = []
    try:
        current()
        proof = evidence(dict(receipt))
        require(proof["receipt"] == digest(receipt) and proof["providers_revoked"] is True
                and proof["closed"] is True and proof["store"] == receipt["store"]
                and set(proof["metadata"]) == set(keys))
        for path in keys:
            check_version(path, proof)
        for path in reversed(keys):
            check()
            current()
            check_version(path, proof)
            current()
            if remote:
                journal.checkpoint(receipt, "deleting")
                current()
            else:
                check()
                require("uncertain-" + run not in {p.name for p in journal.iterdir()})
                record(journal, "deleting-" + digest(path), receipt)
            require(request("DELETE", path, None) == (204, None))
            absent(request, path)
            removed.append(path)
        if remote:
            journal.checkpoint(receipt, "complete")
        else:
            record(journal, "retired-" + run, receipt)
    except Exception:
        # A disconnected worker cannot certify its own partial progress.
        # The issuer retains its exclusive hold and every deletion intent.
        if not remote:
            record(journal, "reconcile-" + run, dict(approval=receipt["approval"], removed=removed))
        raise


def verify_admission(dispatch, get, installed, receipt, inspector, api, now):
    """Repeat before Staff, SQL and publication. The protected signer owns the private receipt."""
    proposal = proposal_for(dispatch, get, installed)
    window = receipt["window"]
    require(receipt["operation"] == proposal["operation"]
            and digest([proposal, window, installed]) == receipt["approval"]
            and all(window[k] == receipt[k] for k in ("start", "end", "cluster"))
            and all(window[k] == installed[k] for k in ("subject", "entity")))
    verify_window(dispatch, get, installed, window, proposal)
    require(receipt["run"] == proposal["run"] and receipt["source"] == proposal["source"]
            and receipt["cluster"] == installed["cluster"] and receipt["store"] == installed["store"]
            and receipt["proof"] == installed["proof"] and receipt["start"] <= now < receipt["start"] + 180
            and 290 <= receipt["end"] - receipt["start"] <= 300)

    def limited(method, path, body):
        require(method == "GET" and body is None)
        return 200, api("GET", path, inspector)

    require(inspect(limited, installed["keys"], PREFIX + installed["approval"],
                    installed["accessors"]) == receipt["proof"])
    require(proposal == proposal_for(dispatch, get, installed) and time.time() < receipt["start"] + 180)
    return paths(receipt["run"], receipt["source"])


def custody(opener, identity, run, source, fetch, *, operation="create", recheck=None):
    """The protected writer can only read the first version for this exact run."""
    import json
    from github_plan import BAO
    require(operation in {"create", "verify", "remove"})
    if operation == "remove":
        recheck()
    path = paths(run, source)[1]
    result = fetch(opener, BAO + "/v1/" + mount("github") + "/login", "OpenBao job login",
                   headers={"Content-Type": "application/json"},
                   payload=json.dumps(dict(role="job", jwt=identity)).encode())
    token = session("github", result)
    if operation in ("verify", "remove"):
        recheck()
    reply = fetch(opener, BAO + "/v1/" + path, "OpenBao job custody", headers={"X-Vault-Token": token})
    data = reply["data"]
    require(data["metadata"]["version"] == 1 and not data["metadata"]["destroyed"]
            and data["data"]["run"] == run and data["data"]["source"] == source
            and data["data"]["operation"] == operation)
    return data["data"]
