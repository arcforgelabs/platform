"""End-to-end isolated enrollment. All keys and subjects are synthetic."""
import base64
from hashlib import sha256
from http.client import HTTPConnection
from ipaddress import IPv4Network
import json
from pathlib import Path
import runpy
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import time
from unittest.mock import patch
from uuid import uuid4

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import enroll
import github_inspector as inspector
import install_service as service
from first_install import install, policies


def uid():
    return str(uuid4())


def encode(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=")


def sign(directory, user, issuer):
    claims = dict(iss=issuer, aud="openbao", sub=user["subject"], azp="openbao-cli",
                  jti=user["jti"], iat=user["iat"], exp=user["exp"])
    return signed_claims(directory, claims)


def signed_claims(directory, claims):
    msg = b".".join(encode(json.dumps(part).encode()) for part in ({"alg": "ES256"}, claims))
    der = subprocess.check_output(["openssl", "dgst", "-sha256", "-sign", str(directory / "key")], input=msg)
    n = der[3]
    r = int.from_bytes(der[4:4+n], "big")
    s = int.from_bytes(der[6+n:6+n+der[5+n]], "big")
    return (msg + b"." + encode(r.to_bytes(32, "big") + s.to_bytes(32, "big"))).decode()


def exercise(call, root, port):
    with TemporaryDirectory() as folder:
        base = Path(folder)
        with patch.object(enroll, "JOURNAL", base), patch.object(service, "STATE", base / "direct"), \
                patch.object(enroll, "STAFF_PINS", base / "staff.json"), \
                patch.object(enroll, "TAILNET", IPv4Network("127.0.0.0/8")), \
                patch.object(service, "HTTPSConnection", lambda host, remote, timeout:
                             HTTPConnection("127.0.0.1", port, timeout=timeout)):
            check(base, call, root)


def check(base, call, root):
    service.STATE.mkdir(mode=0o700)
    key = base / "key"
    subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt",
                    "ec_paramgen_curve:prime256v1", "-out", str(key)], check=True)
    pub = subprocess.check_output(["openssl", "pkey", "-in", str(key), "-pubout"]).decode()
    issuer = "https://prod-staff-keycloak.tail652898.ts.net:8443/realms/staff"
    mount = enroll.MOUNT
    call("POST", "sys/" + mount, root, {"type": "jwt"}, 204)
    def pin(key):
        enroll.STAFF_PINS.write_text(json.dumps(dict(bound_issuer=issuer, bound_audiences=["openbao"],
                                                     public_keys={"fixture": {"public_key": key}})))

    public_key = "".join(pub.splitlines()[1:-1])
    pin(public_key)
    call("POST", mount + "/config", root, enroll.staff_config(), 204)
    config = call("GET", mount + "/config", root)["data"]
    now = int(time())
    call("POST", "sys/auth/userpass", root, {"type": "userpass"}, 204)
    owner_acl = 'path "auth/token/lookup-self" { capabilities = ["read"] }\n'
    owner_acl += f'path "{mount}/config" {{ capabilities = ["read"] }}\n'
    for name in service.ROLES:
        for prefix in ("sys/policies/acl/", mount + "/role/"):
            owner_acl += f'path "{prefix}{name}" {{ capabilities = ["read","update","create"] }}\n'
    call("POST", "sys/policies/acl/" + enroll.OWNER, root, {"policy": owner_acl}, 204)
    password = secrets.token_urlsafe(24)
    call("POST", "auth/userpass/users/fixture", root, dict(
        password=password, token_policies=[enroll.OWNER], token_no_default_policy=True,
        token_explicit_max_ttl=150, token_ttl=120), 204)
    owner = call("POST", "auth/userpass/login/fixture", None, {"password": password})["auth"]
    token = owner["client_token"]
    source = "c"*40
    plan = dict(deploy=2059, grant=service.PILOT, node=5, start=now-2, end=now+298,
                cluster=call("GET", "sys/health", None)["cluster_id"], source=source,
                release=service.release_digest(), owner=owner["entity_id"],
                config_sha256=sha256(json.dumps(config, sort_keys=True, separators=(",", ":")).encode()).hexdigest())
    writer, reader = service.ROLES
    for name in service.ROLES:
        plan[name] = dict(subject=uid(), jti="onrtdg:" + uid(), iat=now-140, exp=now+160, address="127.0.0.1")
    for delta in (dict(address="192.0.2.1"), dict(address="127.0.0.1/8"), dict(iat=now-141),
                  dict(iat=now+100), dict(iat=now, exp=now+300),
                  dict(exp=now), dict(exp=plan["end"]-129), dict(exp=True)):
        try:
            enroll.checked(dict(plan, **{writer: plan[writer] | delta}), source)
        except (ValueError, RuntimeError):
            pass
        else:
            raise AssertionError("unsafe login bounds")
    pin("wrong-key")
    try:
        enroll.enroll(plan, source, token)
    except RuntimeError:
        pass
    else:
        raise AssertionError("trusted caller hash overrode installed Staff keys")
    pin(public_key)
    for candidate, session in ((plan, root), (dict(plan, owner=uid()), token),
                               (dict(plan, config_sha256="0"*64), token),
                               (dict(plan, **{reader: plan[writer]}), token)):
        try:
            enroll.enroll(candidate, source, session)
        except RuntimeError:
            pass
        else:
            raise AssertionError("untrusted enrollment")
    assert not (base / "reserved").exists()
    real = enroll.api
    health = call("GET", "sys/health", None)
    for version in ("2.7.3", None):
        with patch.object(enroll, "api", return_value=(200, dict(health, version=version))) as old:
            try:
                enroll.enroll(plan, source, token)
            except RuntimeError:
                pass
            else:
                raise AssertionError("unqualified server accepted")
            old.assert_called_once_with(5, "GET", "sys/health", None)
            assert not (base / "reserved").exists()
    def save(method, path):
        return method == "GET" and path == mount + "/role/" + reader

    seen = []
    def drift(node, method, path, *args):
        status, result = real(node, method, path, *args)
        if status == 200 and save(method, path):
            seen.append(True)
            if len(seen) == 2:
                result["data"]["verbose_oidc_logging"] = True
        return status, result

    with TemporaryDirectory() as temp, patch.object(enroll, "JOURNAL", Path(temp)), patch.object(enroll, "api", drift):
        try:
            enroll.enroll(plan, source, token)
        except RuntimeError:
            pass
        else:
            raise AssertionError("late role drift accepted")
        assert len(seen) == 2 and (Path(temp) / "reserved").exists() and not (Path(temp) / "enrolled").exists()
    # Reset only the disposable server between the failure and success cases.
    for name in service.ROLES:
        call("DELETE", mount + "/role/" + name, root, None, 204)
        call("DELETE", "sys/policies/acl/" + name, root, None, 204)
    enroll.enroll(plan, source, token)
    assert (base / "enrolled").is_file()
    assert (base / "reserved").read_bytes() == (base / "enrolled").read_bytes()
    assert json.loads((base / "enrolled").read_bytes())["plan_sha256"] == sha256(
        json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    try:
        enroll.enroll(plan, source, token)
    except RuntimeError:
        pass
    else:
        raise AssertionError("replay")
    sessions = {}
    direct = {k: plan[k] for k in ("cluster", "node", "start", "end", "grant", "deploy", "release")}
    direct.update(target="prod-forge-openbao", digests={p: sha256(t.encode()).hexdigest() for p,t in policies().items()})
    for name, field in ((reader, "reader"), (writer, "writer")):
        other = enroll.binding(name, plan[name] | {"address": "127.0.0.2"})
        call("POST", mount + "/role/other", root, other, 204)
        call("POST", mount + "/login", None, {"role": "other", "jwt": sign(base, plan[name], issuer)}, 403)
        call("DELETE", mount + "/role/other", root, None, 204)
        for bad in (dict(plan[name], subject=uid()), dict(plan[name], jti=uid()),
                    dict(plan[name], iat=now-139), dict(plan[name], exp=now+159)):
            call("POST", mount + "/login", None, {"role": name, "jwt": sign(base, bad, issuer)}, 400)
        login = call("POST", mount + "/login", None, {"role": name, "jwt": sign(base, plan[name], issuer)})["auth"]
        sessions[name] = login["client_token"]
        direct[field] = login["entity_id"]
    path, text = next(iter(policies().items()))
    call("POST", path, sessions[reader], {"cas": 0, "policy": text}, 403)
    call("POST", path, sessions[writer], {"cas": 0, "policy": text + "# drift"}, 403)
    call("POST", path, sessions[writer], {"cas": 1, "policy": text}, 403)
    call("POST", path, sessions[writer], {"policy": text}, 403)
    assert len(install(service.Service(direct, sessions))["installed"]) == 2
    call("POST", path, sessions[writer], {"cas": 0, "policy": text}, 400)
    assert call("GET", path, sessions[reader])["data"]["version"] == 1
    check_github(base, call, root, plan)


def check_github(base, call, root, plan):
    # Stand in for GitHub discovery with a disposable signing key. No external requests.
    run, source = "123456", plan["source"]
    name, role, policy = inspector.configuration(run, source)
    issuer = "https://token.actions.githubusercontent.com"
    mount = "auth/" + inspector.AUTH_MOUNT
    call("POST", "sys/" + mount, root, {"type": "jwt"}, 204)
    call("POST", mount + "/config", root, enroll.staff_config() | {"bound_issuer": issuer}, 204)
    call("POST", "sys/policies/acl/" + name, root, {"cas": 0, "policy": policy}, 204)
    call("POST", mount + "/role/" + name, root, role, 204)
    now = int(time())
    claims = dict(iss=issuer, aud=inspector.AUDIENCE, sub=inspector.SUBJECT, iat=now, exp=now+60,
                  **role["bound_claims"])
    for k in list(role["bound_claims"]) + ["aud", "sub"]:
        bad = signed_claims(base, claims | {k: "not-allowed"})
        call("POST", mount + "/login", None, dict(role=name, jwt=bad), 400)
    jwt = signed_claims(base, claims)
    auth = call("POST", mount + "/login", None, dict(role=name, jwt=jwt))["auth"]
    token = auth["client_token"]
    for path, text in policies().items():
        call("POST", path, token, dict(cas=0, policy=text), 403)
    for path in ("sys/policies/acl/" + name, "auth/token/lookup-self", "sys/policies/acl/default"):
        call("GET", path, token, None, 403)
    cluster = sha256(plan["cluster"].encode()).hexdigest()
    env = dict(GITHUB_RUN_ID=run, GITHUB_SHA=source, GITHUB_WORKFLOW_SHA=source,
               GITHUB_REPOSITORY=inspector.REPOSITORY, GITHUB_JOB="verify-policies",
               GITHUB_WORKFLOW_REF=f"{inspector.REPOSITORY}/{inspector.WORKFLOW}@refs/heads/main",
               GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_REF="refs/heads/main", GITHUB_RUN_ATTEMPT="1",
               GRANT=plan["grant"], VERIFY_TARGET=f'2059-5-{cluster}',
               ACTIONS_ID_TOKEN_REQUEST_URL="https://pipelines.actions.githubusercontent.com/token",
               ACTIONS_ID_TOKEN_REQUEST_TOKEN="fixture")
    with patch.object(inspector, "metadata", return_value={"value": jwt}) as get_jwt:
        for change in (dict(GITHUB_RUN_ATTEMPT="2"), dict(GITHUB_JOB="read-plan"),
                       dict(VERIFY_TARGET=f'2059-5-{"a"*64}'), dict(GITHUB_WORKFLOW_SHA="0"*40)):
            try:
                inspector.inspect(env | change)
            except RuntimeError:
                pass
            else:
                raise AssertionError("untrusted GitHub run")
        get_jwt.assert_not_called()
        receipt = inspector.inspect(env)
        assert receipt == dict(run=run, commit=source, grant=plan["grant"], deploy=2059, node=5,
                               cluster_sha256=cluster, version=1,
                               policy_sha256={p: sha256(v.encode()).hexdigest() for p,v in policies().items()})
        # Even an identical text written a second time is an invalid installation.
        path, text = next(iter(policies().items()))
        call("POST", path, root, dict(cas=1, policy=text), 204)
        try:
            inspector.inspect(env)
        except RuntimeError:
            pass
        else:
            raise AssertionError("accepted rewritten policy")


if __name__ == "__main__":
    fixture = runpy.run_path(str(HERE.parent / "openbao/test-reef-support-approval.py"))["fixture"]
    fixture(sys.argv[1], checks=exercise, with_port=True)
    print("Scoped enrollment, direct install and GitHub policy readback passed on disposable OpenBao.")
