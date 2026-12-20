"""One-time gateway task. Enroll only the two short-lived pilot roles.

The gateway is a courier. A separate approved OpenBao owner must supply
the enrollment session and identity pins. No recovery, mount or token creation.
"""
from ipaddress import IPv4Address, IPv4Network
import json
import os
from pathlib import Path
import re
import stat
import time
from uuid import UUID

from first_install import policies
from install_service import api, record, require, ROLES, release_digest, QUALIFIED_VERSION
from writer_release import PILOT


MOUNT = "auth/jwt-runner-install"
DIRECTORY = Path("/run/runner-enrollment")
JOURNAL = Path("/var/lib/platform-openbao/runner-enrollment")
OWNER = "runner-enrollment-owner"
STAFF_PINS = Path(__file__).resolve().parents[1] / "openbao/staff-jwt.json"
STAFF_ISSUER = "https://prod-staff-keycloak.tail652898.ts.net:8443/realms/staff"
TAILNET = IPv4Network("100.64.0.0/10")
SESSION_SECONDS = 120


def staff_config():
    """Trust only the keys in the reviewed snapshot, even with a matching plan hash."""
    pins = json.loads(STAFF_PINS.read_bytes())
    require(pins["bound_issuer"] == STAFF_ISSUER and pins["bound_audiences"] == ["openbao"])
    keys = ["-----BEGIN PUBLIC KEY-----\n" + row["public_key"] + "\n-----END PUBLIC KEY-----"
            for row in pins["public_keys"].values()]
    require(keys and len(set(keys)) == len(keys))
    return dict(bound_issuer=STAFF_ISSUER, jwt_supported_algs=["ES256"], jwt_validation_pubkeys=keys)


def enrollment_rules():
    """OpenBao checks the literal policy body AND create-only version."""
    base = ('path "auth/token/lookup-self" { capabilities = ["read"] }\n'
            'path "sys/capabilities-self" { capabilities = ["update"] }\n'
            'path "auth/token/revoke-self" { capabilities = ["update"] }\n')
    write = read = base
    for path, text in policies().items():
        read += 'path "' + path + '" { capabilities = ["read"] }\n'
        write += ('path "' + path + '" {\n capabilities = ["update"]\n'
                  ' required_parameters = ["cas", "policy"]\n'
                  ' allowed_parameters = { "cas" = [0], "policy" = [' + json.dumps(text) + '] }\n}\n')
    return {ROLES[0]: write, ROLES[1]: read}


def login_uuid(value):
    """Compare UUIDs for collisions only. Always bind the original signed jti."""
    require(isinstance(value, str))
    # Keycloak 26.8 encodes a six-character session/token/grant context.
    match = re.fullmatch(r"(?:[a-z0-9]{6}:)?([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})", value)
    require(match is not None and UUID(match[1]).int != 0)
    return match[1]


def check_login(user, end):
    require(set(user) == {"subject", "jti", "iat", "exp", "address"})
    require(type(user["iat"]) is int and type(user["exp"]) is int
            and user["iat"] <= time.time() < user["exp"] <= user["iat"] + 300
            and user["exp"] + SESSION_SECONDS + 10 <= end)
    require(isinstance(user["address"], str) and IPv4Address(user["address"]) in TAILNET
            and str(IPv4Address(user["address"])) == user["address"])


def checked(plan, source):
    require(set(plan) == {"deploy", "cluster", "grant", "node", "start", "end", "source",
                          "release", "owner", "config_sha256", *ROLES})
    require(plan["source"] == source and re.fullmatch("[0-9a-f]{40}", source))
    require(plan["grant"] == PILOT and plan["release"] == release_digest())
    require(type(plan["deploy"]) is int and plan["deploy"] > 0)
    require(re.fullmatch("[0-9a-f]{64}", plan["config_sha256"]))
    require(type(plan["start"]) is int and type(plan["end"]) is int
            and plan["start"] <= time.time() < plan["end"] <= plan["start"] + 300)
    pins = [plan["cluster"], plan["owner"]]
    for role in ROLES:
        user = plan[role]
        check_login(user, plan["end"])
        pins.extend([user["subject"], login_uuid(user["jti"])])
    require(len(set(pins)) == len(pins) and all(UUID(v).int and str(UUID(v)) == v for v in pins))


def binding(role, user):
    return dict(role_type="jwt", user_claim="sub", bound_subject=user["subject"],
                bound_claims_type="string", bound_claims={"azp": "openbao-cli", "jti": user["jti"],
                                                        "iat": user["iat"], "exp": user["exp"]},
                bound_audiences=["openbao"], token_no_default_policy=True,
                token_type="service", token_ttl=SESSION_SECONDS, token_max_ttl=SESSION_SECONDS,
                token_explicit_max_ttl=SESSION_SECONDS, token_bound_cidrs=[user["address"]],
                token_policies=[role], clock_skew_leeway=-1, expiration_leeway=-1,
                not_before_leeway=-1)


def enroll(plan, source, session):
    from hashlib import sha256
    checked(plan, source)
    node = plan["node"]

    def active():
        checked(plan, source)
        code, health = api(node, "GET", "sys/health", None)
        require(code == 200 and health.get("version") == QUALIFIED_VERSION
                and health["initialized"] is True and health["sealed"] is False
                and health["standby"] is False and health["cluster_id"] == plan["cluster"]
                and abs(health["server_time_utc"] - time.time()) < 10)

    def read(path):
        status, response = api(node, "GET", path, session)
        require(status == 200)
        return response["data"]

    def absent(path):
        code, response = api(node, "GET", path, session)
        require(code == 404 and response == {"errors": []})

    def preflight():
        active()
        owner = read("auth/token/lookup-self")
        require(owner["entity_id"] == plan["owner"] and owner["policies"] == [OWNER]
                and not owner.get("identity_policies") and owner.get("period", 0) == 0
                and owner["type"] == "service" and 0 < owner["ttl"] <= owner["explicit_max_ttl"] <= 300
                and plan["start"] <= owner["creation_time"]
                and owner["creation_time"] + owner["explicit_max_ttl"] <= plan["end"])
        config = read(MOUNT + "/config")
        require(config == dict(default_role="", jwks_ca_pem="", jwks_url="", namespace_in_state=True,
                              oidc_client_id="", oidc_discovery_ca_pem="", oidc_discovery_url="",
                              oidc_response_mode="", oidc_response_types=[], override_allowed_server_names=[],
                              provider_config={}, status="valid", **staff_config()))
        encoded = json.dumps(config, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        require(sha256(encoded).hexdigest() == plan["config_sha256"])

    preflight()
    rules = enrollment_rules()
    changes = {}
    for name in reversed(ROLES):
        changes["sys/policies/acl/" + name] = {"cas": 0, "policy": rules[name]}
    for name in reversed(ROLES):
        changes[MOUNT + "/role/" + name] = binding(name, plan[name])
    for path in changes:
        absent(path)
    def canonical(value):
        return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()

    def verify(path, payload):
        from datetime import datetime
        data = dict(read(path))
        if "policy" in payload:
            require(datetime.fromisoformat(data.pop("modified")).tzinfo is not None)
            expected = dict(name=path.split("/")[-1], policy=payload["policy"], version=1,
                            allow_slashes_in_identity_templates=False,
                            allow_wildcards_in_identity_templates=False, cas_required=False)
        else:
            expected = dict(allowed_redirect_uris=None, callback_mode="client", claim_mappings=None,
                            groups_claim="", max_age=0, oauth2_metadata=None, oidc_disable_confirmation=False,
                            oidc_scopes=None, token_num_uses=0, token_period=0,
                            token_policies_template_claims=False, token_strictly_bind_ip=False,
                            user_claim_json_pointer=False, verbose_oidc_logging=False) | payload
        require(canonical(data) == canonical(expected))

    receipt = {k: plan[k] for k in ("cluster", "node", "source", "deploy", "grant", "release")}
    receipt["plan_sha256"] = sha256(canonical(plan)).hexdigest()
    record(JOURNAL, "reserved", receipt)
    for path, payload in changes.items():
        preflight()
        absent(path)
        checked(plan, source)
        status, body = api(node, "POST", path, session, payload)
        require(status == 204 and body is None)
        verify(path, payload)
    preflight()
    for path, payload in changes.items():
        verify(path, payload)
    checked(plan, source)
    record(JOURNAL, "enrolled", receipt)


def private_file(name):
    fd = os.open(DIRECTORY / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        meta = os.fstat(fd)
        require(stat.S_ISREG(meta.st_mode) and meta.st_uid == 0 and meta.st_nlink == 1
                and stat.S_IMODE(meta.st_mode) == 0o600 and 0 < meta.st_size <= 8192)
        raw = stream.read(8193)
        require(len(raw) == meta.st_size)
        return raw


def main(source):
    require(os.geteuid() == 0)
    JOURNAL.mkdir(mode=0o700, exist_ok=True)
    for directory in (DIRECTORY, JOURNAL):
        meta = directory.lstat()
        require(stat.S_ISDIR(meta.st_mode) and meta.st_uid == 0 and stat.S_IMODE(meta.st_mode) == 0o700)
    require(not any(JOURNAL.iterdir()))
    plan = json.loads(private_file("plan"))
    checked(plan, source)
    session = private_file("owner").decode("ascii").strip()
    require(session and not any(c.isspace() for c in session))
    enroll(plan, source, session)
