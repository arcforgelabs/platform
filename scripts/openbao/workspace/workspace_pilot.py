"""#2847. Called only inside an admitted, exclusive OpenBao owner operation.

No login, network transport or credential storage here. The owner supplies
authenticated API operations, private inputs and a durable reservation.
"""
import json
import re

MOUNT = "oidc-workspace"
ROOT = "auth/" + MOUNT
ROLE = ROOT + "/role/workspace-check"
ENABLE = "sys/auth/" + MOUNT
LABEL = "Workspace login check #2847"
TENANT = "arcforge.au"
SERVICE_DOMAIN = "iam.gserviceaccount.com"
ISSUER = "https://accounts.google.com"


def require(ok):
    if not ok:
        raise ValueError("Workspace pilot mismatch. Stop and reconcile #2847.")


def plan(client, subject, reader, group):
    require(re.fullmatch(r"[0-9]+-[a-z0-9]+\.apps\.googleusercontent\.com", client))
    require(re.fullmatch(r"[0-9]{10,32}", subject))
    for address in (reader, group):
        require(re.fullmatch(r"[a-z][a-z0-9-]{2,62}", address.partition("@")[0]))
        require(address.partition("@")[2] == TENANT)
    require(reader != group)
    config = dict(
        oidc_discovery_url=ISSUER, bound_issuer=ISSUER,
        jwt_supported_algs=["RS256"], oidc_client_id=client,
        provider_config=dict(provider="gsuite", gsuite_admin_impersonate=reader,
                             fetch_groups=True, fetch_user_info=False,
                             groups_recurse_max_depth=0),
    )
    role = dict(
        role_type="oidc", user_claim="sub", groups_claim="groups",
        bound_audiences=[client], bound_claims_type="string",
        bound_claims=dict(hd=TENANT, sub=subject, groups=[group]),
        allowed_redirect_uris=["http://localhost:8250/oidc/callback"],
        oidc_scopes=["email"], token_no_default_policy=True,
        token_ttl=300, token_max_ttl=300, token_explicit_max_ttl=300,
    )
    return config, role


def match(data, expected):
    for key, value in expected.items():
        require(key in data and type(data[key]) is type(value))
        if isinstance(value, dict):
            match(data[key], value)
            require(set(data[key]) == set(value))
        else:
            require(data[key] == value)


def current(api):
    entry = api.read("sys/auth")[MOUNT + "/"]
    match(entry, {"type": "jwt", "description": LABEL})
    require(entry["accessor"] and entry["uuid"] and entry["config"]["max_lease_ttl"] == 300)
    return entry["accessor"], entry["uuid"]


def install(api, reservation, *, client, subject, reader, group, secret, account, account_email):
    config, role = plan(client, subject, reader, group)
    require(secret and re.fullmatch(r"[a-z][a-z0-9-]+@[a-z][a-z0-9-]+\." + re.escape(SERVICE_DOMAIN), account_email))
    require(account.get("type") == "service_account")
    match(account, {"client_email": account_email,
                    "token_uri": "https://oauth2.googleapis.com/token"})
    require(account.get("private_key") and account.get("private_key_id"))
    before = api.read("sys/auth")
    require("jwt-staff/" in before and MOUNT + "/" not in before)
    reservation.begin(MOUNT, client, subject, reader, group, account_email, account["private_key_id"])
    api.write(ENABLE, {"type": "jwt", "description": LABEL,
                       "config": {"default_lease_ttl": "5m", "max_lease_ttl": "5m"}})
    identity = current(api)
    reservation.record_mount(identity)
    api.write(ROOT + "/config", {
        **config, "oidc_client_secret": secret,
        "provider_config": {**config["provider_config"],
                            "gsuite_service_account": json.dumps(account)},
    })
    saved = api.read(ROOT + "/config")
    match(saved, config)
    require(not any(saved.get(k) for k in (
        "default_role", "jwks_url", "jwks_pairs", "jwt_validation_pubkeys",
        "oidc_discovery_ca_pem", "skip_discovery_validation", "oidc_client_secret")))
    require(current(api) == identity)
    api.write(ROLE, role)
    saved_role = api.read(ROLE)
    match(saved_role, role)
    require(not any(saved_role.get(k) for k in (
        "token_policies", "policies", "verbose_oidc_logging", "user_claim_json_pointer")))
    require(api.list(ROOT + "/role") == ["workspace-check"])
    require(current(api) == identity)
    require(api.read("sys/auth")["jwt-staff/"] == before["jwt-staff/"])
    reservation.configured(identity)


def withdraw(api, reservation):
    # Exclusive owner lock covers all reads and writes, including partial setup.
    identity = current(api)
    reservation.authorize_removal(identity)
    staff = api.read("sys/auth")["jwt-staff/"]
    require(current(api) == identity)
    api.delete(ENABLE)
    after = api.read("sys/auth")
    require(MOUNT + "/" not in after and after["jwt-staff/"] == staff)
    reservation.removed(identity)
