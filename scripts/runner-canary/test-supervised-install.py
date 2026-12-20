"""Disposable OpenBao, simulated discovery, no production credentials or writes."""
from http.client import HTTPConnection
from ipaddress import IPv4Network
import json
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import time
from unittest.mock import patch
from uuid import UUID, uuid4

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import enroll
import install_service as service
import supervised_install as setup
import supervised_cleanup as cleanup
from first_install import APPROVER_POLICY, POLICY_SCOPE, policies, temporary_name


def exercise(call, root, port, *, interrupt=False):
    with TemporaryDirectory() as folder:
        base = Path(folder)
        with patch.object(enroll, "TAILNET", IPv4Network("127.0.0.0/8")), \
                patch.object(enroll, "STAFF_PINS", base / "staff.json"), \
                patch.object(service, "HTTPSConnection", lambda host, remote, timeout:
                             HTTPConnection("127.0.0.1", port, timeout=timeout)):
            check(base, call, root, interrupt)


def check(base, call, root, interrupt):
    key = base / "key"
    subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt",
                    "ec_paramgen_curve:prime256v1", "-out", str(key)], check=True)
    pub = subprocess.check_output(["openssl", "pkey", "-in", str(key), "-pubout"]).decode()
    enroll.STAFF_PINS.write_text(json.dumps(dict(bound_issuer=enroll.STAFF_ISSUER, bound_audiences=["openbao"],
        public_keys={"fixture": {"public_key": "".join(pub.splitlines()[1:-1])}})))
    call("POST", "sys/" + setup.GITHUB, root, {"type": "jwt"}, 204)
    call("POST", setup.GITHUB + "/config", root, enroll.staff_config(), 204)
    call("POST", "sys/auth/cert", root, {"type": "cert"}, 204)
    certificate = subprocess.check_output(["openssl", "req", "-x509", "-key", str(key), "-days", "1",
                                           "-subj", "/CN=isolated-test"]).decode()
    call("POST", "auth/cert/certs/site-test", root,
         dict(certificate=certificate, token_policies=["default"], token_ttl="1h"), 204)
    call("POST", setup.GITHUB + "/role/fixture", root,
         dict(role_type="jwt", bound_audiences=["openbao"], user_claim="sub", groups_claim="groups",
              bound_claims={"azp": "openbao-cli", "groups": ["staff-write", "staff-approve"]}, token_ttl="15m"), 204)
    call("POST", "auth/token/roles/fixture", root, {"allowed_policies": ["default"]}, 204)
    entity = call("POST", "identity/entity", root, {"name": "fixture", "policies": ["default"]})["data"]
    call("POST", "identity/group", root, {"name": "fixture", "policies": []})
    accessor = call("GET", "sys/auth", root)["data"][setup.GITHUB[5:] + "/"]["accessor"]
    call("POST", "identity/entity-alias", root, {"name": "9876", "canonical_id": entity["id"],
                                                 "mount_accessor": accessor})
    now = int(time())
    user = dict(subject=str(uuid4()), jti="onrtdg:" + str(uuid4()), iat=now-140, exp=now+160, address="127.0.0.1")
    plan = dict(cluster=call("GET", "sys/health", None)["cluster_id"], source="c"*40,
                deploy=2059, node=1, start=now-2, end=now+298, grant=service.PILOT,
                release=service.release_digest(), staff=user, run="12345",
                dispatch_sha256="d"*64, inventory_sha256="e"*64)
    journal = base / "install"
    names = [p[len(setup.ACL):] for p in [*policies(), *setup.objects(plan)] if p.startswith(setup.ACL)]
    names.append(cleanup.cleanup_rule(plan)[0])
    assert len(set(names)) == 5 and all(POLICY_SCOPE in n for n in names)
    assert json.loads((HERE / "openbao/oidc-role.json").read_text())["token_policies"] == [APPROVER_POLICY]
    old_names = [n.replace("-" + POLICY_SCOPE, "") for n in names]
    old = call("POST", "auth/token/create", root, dict(type="batch", ttl="5m",
               policies=old_names, no_default_policy=True))["auth"]
    assert old["token_type"] == "batch"
    journal.mkdir(mode=0o700)
    mutations = []
    custody = []

    def arm(candidate, request, directory):
        custody.append(cleanup.provision(candidate, request))

    def retire():
        def limited(method, path, body):
            return service.api(1, method, path, custody[0], body)
        for path, text in policies().items():
            call("GET", path, custody[0], None, 403)
            call("DELETE", path, custody[0], None, 403)
        call("GET", "sys/policies/acl/default", custody[0], None, 403)
        changes, rule = setup.objects(plan), cleanup.cleanup_rule(plan)
        if interrupt == "replaced":
            mount = "sys/" + setup.STAFF
            call("DELETE", mount, root, None, 204)
            call("POST", mount, root, {"type": "jwt", "description": "runner-first-" + setup.digest(plan)}, 204)
            call("POST", setup.STAFF + "/config", root, enroll.staff_config(), 204)
            try:
                cleanup.retire(plan, limited, journal, changes, rule)
            except RuntimeError:
                pass
            else:
                raise AssertionError("replaced mount accepted")
            assert call("GET", mount, root)["data"]["type"] == "jwt"
            assert json.loads((journal / "reconcile").read_bytes())["uncertain"] == [mount]
            for path in [*changes, setup.ACL + rule[0]]:
                call("GET", path, root, None, 404)
            return
        with patch.object(cleanup, "objects", side_effect=AssertionError("source unavailable")):
            cleanup.retire(plan, limited, journal, changes, rule)
        assert (journal / "retired").exists()
        for path in [*setup.objects(plan), setup.ACL + cleanup.cleanup_rule(plan)[0]]:
            call("GET", path, root, None, 404)
        assert setup.STAFF.removeprefix("auth/") + "/" not in call("GET", "sys/auth", root)["data"]

    def api(method, path, body):
        if method not in ("GET", "LIST") and path != "auth/token/lookup-accessor":
            mutations.append(path)
        code, result = service.api(1, method, path, root, body)
        if path == setup.GITHUB + "/config" and method == "GET":
            # Replace only the discovery provider in the fixture.
            result["data"].update(bound_issuer=setup.DISCOVERY, oidc_discovery_url=setup.DISCOVERY,
                                  jwt_supported_algs=["RS256"], jwt_validation_pubkeys=[])
        return code, result

    def refused(candidate, request=api):
        try:
            setup.install(candidate, plan["source"], setup.digest(plan), journal, request, arm)
        except RuntimeError:
            return
        raise AssertionError("unsafe admission")

    refused(plan | {"run": "12346"})
    suffix = user["jti"].split(":")[1]
    assert enroll.login_uuid(suffix) == enroll.login_uuid(user["jti"]) == suffix
    for bad in (None, 1, "", "onrtdg:", "onrtdg:" + user["subject"], "onrtdg:" + plan["cluster"],
                "onrtdg:" + str(UUID(int=0)), "onrtdg:" + user["jti"], "onrtd*:" + suffix,
                "short:" + suffix, "onrtdg:" + suffix + "\n"):
        refused(plan | {"staff": user | {"jti": bad}})
    def contaminated(method, path, body):
        status, result = api(method, path, body)
        if path == "auth/token/lookup-accessor":
            result["data"]["policies"].append(APPROVER_POLICY)
        return status, result
    refused(plan, contaminated)
    def unreadable(method, path, body):
        if path == "identity/group/id":
            return 403, {"errors": ["permission denied"]}
        return api(method, path, body)
    refused(plan, unreadable)
    for field in ("alias", "wildcard", "other-root", "mount"):
        def conflict(method, path, body):
            status, result = api(method, path, body)
            if field == "alias" and path.startswith("identity/entity-alias/id/"):
                result["data"]["name"] = plan["run"]
            if field == "wildcard" and path == "auth/token/roles/fixture":
                result["data"]["allowed_policies_glob"] = ["runner-*"]
            if field == "other-root" and path == "auth/token/lookup-accessor":
                result["data"]["policies"] = ["default"]
            if field == "mount" and path == "sys/auth":
                result["data"]["unknown/"] = {"type": "unknown"}
            return status, result
        refused(plan, conflict)
    refused(plan, lambda method, path, body: service.api(1, method, path, root, body))
    for path in policies():
        def occupied(method, route, body):
            return (200, {"data": {}}) if route == path else api(method, route, body)
        refused(plan, occupied)
    assert not mutations and not any(journal.iterdir())
    if interrupt is True:
        def lost(method, path, body):
            status, result = api(method, path, body)
            if method == "POST" and path == next(iter(setup.objects(plan))):
                assert status == 204
                raise TimeoutError("reply lost after successful write")
            return status, result
        try:
            setup.install(plan, plan["source"], setup.digest(plan), journal, lost, arm)
        except TimeoutError:
            pass
        else:
            raise AssertionError("missing reply accepted")
        assert (journal / "reserved").is_file() and not (journal / "configured").exists()
        refused(plan)
        assert mutations[2:] == ["sys/" + setup.STAFF, setup.STAFF + "/config", next(iter(setup.objects(plan)))]
        retire()
        for path in policies():
            call("GET", path, root, None, 404)
        return
    setup.install(plan, plan["source"], setup.digest(plan), journal, api, arm)
    assert (journal / "configured").read_bytes() == (journal / "reserved").read_bytes()
    refused(plan)
    assert mutations[2:] == ["sys/" + setup.STAFF, setup.STAFF + "/config", *setup.objects(plan)]
    signing = runpy.run_path(str(HERE / "test-enroll.py"))["signed_claims"]
    claims = dict(iss=enroll.STAFF_ISSUER, aud="openbao", sub=user["subject"], azp="openbao-cli",
                  jti=user["jti"], iat=user["iat"], exp=user["exp"])
    name = temporary_name(service.ROLES[0], plan["run"])
    for wrong in (suffix, "onrtcc:" + suffix):
        other = signing(base, claims | {"groups": ["staff-write"], "jti": wrong})
        call("POST", setup.STAFF + "/login", None, dict(role=name, jwt=other), 400)
    for groups, expected in ((["staff-approve"], 400), (["staff-write"], 200)):
        jwt = signing(base, claims | {"groups": groups})
        result = call("POST", setup.STAFF + "/login", None, dict(role=name, jwt=jwt), expected)
    token = result["auth"]["client_token"]
    for path, text in policies().items():
        call("POST", path, token, dict(cas=0, policy=text+"#"), 403)
        call("POST", path, token, dict(cas=0, policy=text), 204)
        call("POST", path, token, dict(cas=0, policy=text), 400)
    call("POST", "auth/token/revoke-self", token, {}, 204)
    call("GET", "auth/token/lookup-self", token, None, 403)
    paths = [*policies(), "sys/control-group/authorize", "runner-canary/data/jobs/" + service.PILOT + "/attempt",
             "sys/" + setup.STAFF, *setup.objects(plan)]
    caps = call("POST", "sys/capabilities", root, {"token": old["client_token"], "paths": paths})["data"]
    assert all(caps[path] == ["deny"] for path in paths)
    retire()
    for path, text in policies().items():
        assert call("GET", path, root)["data"]["policy"] == text


if __name__ == "__main__":
    fixture = runpy.run_path(str(HERE.parent / "openbao/test-reef-support-approval.py"))["fixture"]
    fixture(sys.argv[1], checks=exercise, with_port=True)
    fixture(sys.argv[1], checks=lambda *args: exercise(*args, interrupt=True), with_port=True)
    fixture(sys.argv[1], checks=lambda *args: exercise(*args, interrupt="replaced"), with_port=True)
    print("Supervised configuration and bounded direct Staff writes passed in isolation.")
