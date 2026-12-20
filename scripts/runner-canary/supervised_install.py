"""Fixed first grant under an attended, separately authenticated owner.

The owner authenticates the exact plan digest before this transaction.
No credential creation, recovery, renewal, caller-selected paths or ACLs.
The workstation and protected GitHub job never receive the owner session.
"""
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import sys
import time
from uuid import UUID

import enroll
from first_install import policies, temporary_name
from github_inspector import configuration
from github_plan import AUTH_MOUNT
from install_service import QUALIFIED_VERSION, ROLES, api, record, release_digest, require
from writer_release import PILOT


STAFF = "auth/jwt-runner-first"
GITHUB = "auth/" + AUTH_MOUNT
ACL = "sys/policies/acl/"
DISCOVERY = "https://token.actions.githubusercontent.com"
JOURNAL = Path("/var/lib/platform-openbao/runner-first")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value):
    return sha256(canonical(value)).hexdigest()


def validate(plan, source, approved):
    require(digest(plan) == approved and set(plan) == {
        "source", "cluster", "node", "grant", "deploy", "release", "run", "staff",
        "start", "end", "dispatch_sha256", "inventory_sha256",
    })
    require(plan["source"] == source and re.fullmatch("[0-9a-f]{40}", source))
    require(plan["release"] == release_digest() and plan["grant"] == PILOT)
    require(type(plan["node"]) is int and plan["node"] == 1)
    require(type(plan["deploy"]) is int and 0 < plan["deploy"] < 10**10)
    require(type(plan["start"]) is int and type(plan["end"]) is int
            and plan["start"] <= time.time() < plan["end"] <= plan["start"] + 300)
    for field in ("dispatch_sha256", "inventory_sha256"):
        require(re.fullmatch("[0-9a-f]{64}", plan[field]) and int(plan[field], 16))
    require(plan["dispatch_sha256"] != plan["inventory_sha256"])
    user = plan["staff"]
    enroll.check_login(user, plan["end"])
    ids = {plan["cluster"], user["subject"], enroll.login_uuid(user["jti"])}
    require(len(ids) == 3 and all(UUID(v).int and str(UUID(v)) == v for v in ids))
    configuration(plan["run"], source)


def objects(plan):
    inspector, role, acl = configuration(plan["run"], plan["source"])
    installer = temporary_name(ROLES[0], plan["run"])
    staff = enroll.binding(installer, plan["staff"])
    staff["bound_claims"]["groups"] = ["staff-write"]
    return {
        ACL + inspector: {"cas": 0, "policy": acl},
        ACL + installer: {"cas": 0, "policy": enroll.enrollment_rules()[ROLES[0]]},
        GITHUB + "/role/" + inspector: role,
        STAFF + "/role/" + installer: staff,
    }


def verify(path, payload, result):
    data = dict(result)
    if path.startswith(ACL):
        require(datetime.fromisoformat(data.pop("modified")).tzinfo is not None)
        expected = dict(name=path.split("/")[-1], policy=payload["policy"], version=1,
                        allow_slashes_in_identity_templates=False,
                        allow_wildcards_in_identity_templates=False, cas_required=False)
    else:
        expected = dict(allowed_redirect_uris=None, callback_mode="client", claim_mappings=None,
                        groups_claim="", max_age=0, oauth2_metadata=None, oidc_disable_confirmation=False,
                        oidc_scopes=None, token_bound_cidrs=[], token_num_uses=0, token_period=0,
                        token_max_ttl=0, token_policies_template_claims=False, token_strictly_bind_ip=False,
                        user_claim_json_pointer=False, verbose_oidc_logging=False) | payload
    require(canonical(data) == canonical(expected))


def expected_staff(pins):
    return dict(default_role="", jwks_ca_pem="", jwks_url="", namespace_in_state=True,
                oidc_client_id="", oidc_discovery_ca_pem="", oidc_discovery_url="",
                oidc_response_mode="", oidc_response_types=[], override_allowed_server_names=[],
                provider_config={}, status="valid") | pins


def install(plan, source, approved, journal, request, arm):
    """Run once under the owner's exclusive lock. Never retry after reservation."""
    validate(plan, source, approved)
    changes = objects(plan)
    pins = enroll.staff_config()
    expected = expected_staff(pins)
    receipt = dict(source=source, grant=PILOT, deploy=plan["deploy"], run=plan["run"],
                   plan_sha256=approved, objects_sha256=digest(changes), staff_sha256=digest(expected))

    def read(path):
        code, response = request("GET", path, None)
        require(code == 200)
        return response["data"]

    def absent(path):
        code, response = request("GET", path, None)
        require(code == 404 and response == {"errors": []})

    def active():
        validate(plan, source, approved)
        code, data = request("GET", "sys/health", None)
        require(code == 200 and data["version"] == QUALIFIED_VERSION and data["cluster_id"] == plan["cluster"]
                and data["initialized"] is True and data["sealed"] is False and data["standby"] is False
                and abs(data["server_time_utc"] - time.time()) < 10)

    def trust(configured):
        active()
        mounts = read("sys/auth")
        require(mounts[AUTH_MOUNT + "/"]["type"] == "jwt")
        key = STAFF.removeprefix("auth/") + "/"
        if configured:
            require(mounts[key]["type"] == "jwt")
        else:
            require(key not in mounts)
        github = expected_staff(dict(bound_issuer=DISCOVERY, oidc_discovery_url=DISCOVERY,
                                     jwt_supported_algs=["RS256"], jwt_validation_pubkeys=[]))
        require(canonical(read(GITHUB + "/config")) == canonical(github))
        if configured:
            require(canonical(read(STAFF + "/config")) == canonical(expected))
            require(digest(read("sys/" + STAFF)) == mount_sha256)
        for path in policies():
            absent(path)

    def write(path, body):
        active()
        code, result = request("POST", path, body)
        require(code == 204 and result is None)

    require(not any(journal.iterdir()))
    trust(False)
    for path in changes:
        if not path.startswith(STAFF + "/"):
            absent(path)
    from first_inventory import inspect
    proposed = {path[len(ACL):] for path in [*policies(), *changes] if path.startswith(ACL)}
    proposed.add(temporary_name("runner-first-retire", plan["run"]))
    counts = inspect(request, proposed, AUTH_MOUNT, plan["run"])
    receipt["inventory"] = counts
    receipt["inventory_sha256"] = plan["inventory_sha256"]
    record(journal, "reserved", receipt)
    trust(False)
    try:
        arm(plan, request, journal)
    except Exception:
        record(journal, "cleanup-uncertain", dict(plan_sha256=approved))
        raise
    trust(False)
    write("sys/" + STAFF, {"type": "jwt", "description": "runner-first-" + approved})
    mount = read("sys/" + STAFF)
    require(mount["type"] == "jwt" and mount["description"] == "runner-first-" + approved
            and UUID(mount["uuid"]).int)
    mount_sha256 = digest(mount)
    record(journal, "mount", dict(sha256=mount_sha256, plan_sha256=approved))
    write(STAFF + "/config", pins)
    for path, payload in changes.items():
        trust(True)
        absent(path)
        write(path, payload)
        verify(path, payload, read(path))
    trust(True)
    for path, payload in changes.items():
        verify(path, payload, read(path))
    active()
    record(journal, "configured", receipt)


def main(stage):
    """Only staff-setup.sh invokes these stages, inside the hardware-approved lock."""
    require(os.geteuid() == 0 and stage in ("check", "reserve", "install", "finish"))
    source, approved = os.environ["PILOT_SOURCE"], os.environ["PILOT_DIGEST"]
    raw = sys.stdin.buffer.read(4097)
    plan = json.loads(raw)
    require(len(raw) <= 4096 and raw == canonical(plan))
    owner = os.environ.pop("BAO_TOKEN", None)
    require(bool(owner) == (stage == "install"))
    require(os.environ["BAO_ADDR"] == "https://prod-forge-openbao.tail652898.ts.net:8200")
    receipt = dict(source=source, plan_sha256=approved)
    directory = JOURNAL / "changes"
    if stage == "finish":
        require((JOURNAL / "attempt").read_bytes() == canonical_receipt(receipt))
        require((directory / "configured").is_file())
        record(JOURNAL, "self-revoked", receipt)
        return
    validate(plan, source, approved)
    code, state = api(1, "GET", "sys/health", None)
    require(code == 200 and state["version"] == QUALIFIED_VERSION and state["cluster_id"] == plan["cluster"]
            and state["initialized"] is True and state["sealed"] is False and state["standby"] is False
            and abs(state["server_time_utc"] - time.time()) < 10)
    if stage == "check":
        require(not os.path.lexists(JOURNAL))
        return
    if stage == "reserve":
        JOURNAL.mkdir(mode=0o700)
        record(JOURNAL, "attempt", receipt)
        directory.mkdir(mode=0o700)
        return
    for parent in (JOURNAL, directory):
        info = parent.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o700)
    require((JOURNAL / "attempt").read_bytes() == canonical_receipt(receipt))
    require(not os.path.lexists(JOURNAL / "self-revoked"))
    from supervised_cleanup import arm
    install(plan, source, approved, directory,
            lambda method, path, payload: api(1, method, path, None if path == "sys/health" else owner, payload),
            arm)


def canonical_receipt(receipt):
    return json.dumps(receipt, sort_keys=True).encode()
