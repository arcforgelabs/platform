"""Qualify the isolated canary policy on disposable loopback OpenBao."""
from pathlib import Path
import runpy
import secrets
import sys
import time


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from first_install import APPROVER_POLICY, REQUESTER_POLICY
REEF = runpy.run_path(str(HERE.parent / "openbao/test-reef-support-approval.py"))
NATIVE = REEF["APPROVAL"]
GRANT = "20000000-0000-0000-0000-000000000002"


def exercise(call, root):
    call("POST", "sys/mounts/runner-canary", root, {"type": "kv", "options": {"version": "2"}}, 204)
    call("POST", "sys/auth/userpass", root, {"type": "userpass"}, 204)
    requester_acl = (HERE / "openbao/requester.hcl.tmpl").read_text().replace("CANARY_GRANT_UUID", GRANT)
    approver_acl = (HERE / "openbao/approver.hcl").read_text()
    for policy, acl in ((REQUESTER_POLICY, requester_acl), (APPROVER_POLICY, approver_acl)):
        call("POST", f"sys/policies/acl/{policy}", root, {"policy": acl}, 204)
    requester = call("POST", "auth/token/create", root, {
        "policies": [REQUESTER_POLICY], "no_default_policy": True, "ttl": "5m",
    })["auth"]["client_token"]
    password = secrets.token_urlsafe(24)
    for user in ("correct", "wrong"):
        call("POST", f"auth/userpass/users/{user}", root, {
            "password": password, "token_policies": [APPROVER_POLICY],
            "token_no_default_policy": True, "token_ttl": "5m", "token_num_uses": 2,
        }, 204)

    def sign_in(user):
        return call("POST", f"auth/userpass/login/{user}", root, {"password": password})["auth"]

    entity = sign_in("correct")["entity_id"]
    call("POST", "identity/group/name/runner-canary-approvers", root,
         {"type": "internal", "member_entity_ids": [entity]})
    prefix = f"runner-canary/data/jobs/{GRANT}"
    request = {"operation": "runner-canary-create", "request_sha256": "a" * 64,
               "expires_at": int(time.time()) + 90, "monthly_cap_cents": 3000}
    other_path = "runner-canary/data/jobs/20000000-0000-0000-0000-000000000003/attempt"
    call("POST", other_path, requester, {"options": {"cas": 0}, "data": request}, 403)
    call("POST", "sys/control-group/authorize", requester, {"accessor": "fixture-invalid"}, 403)
    wrapper = {}

    def api(method, path, token, body=None):
        response = call(method, path, token, body, 204 if method == "DELETE" else 200)
        if method == "GET" and "wrap_info" in response:
            wrapper.update(response["wrap_info"])
        return response

    def authorize(terms, accessor):
        assert terms == request and accessor == wrapper["accessor"]
        wrong = sign_in("wrong")["client_token"]
        path = "sys/control-group/authorize"
        assert call("POST", path, wrong, {"accessor": accessor})["data"]["approved"] is False
        correct = sign_in("correct")["client_token"]
        assert call("POST", path, correct, {"accessor": accessor})["data"]["approved"] is True
        call("POST", "auth/token/revoke-self", correct, {}, 204)

    assert NATIVE["wait_for_approval"](api, requester, entity, request, authorize, path_prefix=prefix) == request
    call("POST", "sys/wrapping/unwrap", wrapper["token"], {}, 400)


if __name__ == "__main__":
    REEF["fixture"](sys.argv[1], checks=exercise)
    print("Canary policy confined one grant to the named Staff entity and released its proof once.")
