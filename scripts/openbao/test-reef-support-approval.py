#!/usr/bin/env python3
"""Prove the native Reef approval with a throwaway loopback OpenBao."""

import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
from pathlib import Path
import runpy
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import parse_qs, urlencode, urlsplit


ROOT = Path(__file__).resolve().parents[2]
FILES = ROOT / "ansible/roles/gateway-runner/files"
POLICY = ROOT / "scripts/openbao/reef-support-approval"
APPROVAL = runpy.run_path(str(FILES / "platform-reef-native-approval"))


def fixture(bao, checks=None, *, with_port=False):
    with socket.socket() as reserved:
        reserved.bind(("127.0.0.1", 0))
        port = reserved.getsockname()[1]
    token = secrets.token_urlsafe(24)

    def call(method, path, key, body=None, expect=200):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            headers = {"Content-Type": "application/json"}
            if key is not None:
                headers["X-Vault-Token"] = key
            conn.request(method, "/v1/" + path, None if body is None else APPROVAL["encode"](body),
                         headers)
            result = conn.getresponse()
            assert result.status == expect, (method, path, result.status, expect)
            data = result.read()
            return json.loads(data) if data else {}
        finally:
            conn.close()

    with tempfile.TemporaryDirectory() as home:
        with subprocess.Popen(
            [bao, "server", "-dev", f"-dev-listen-address=127.0.0.1:{port}", "-dev-root-token-id=" + token],
            env={"HOME": home, "PATH": os.defpath}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        ) as server:
            try:
                for _ in range(50):
                    try:
                        call("GET", "sys/health", token)
                        break
                    except OSError:
                        time.sleep(0.1)
                else:
                    raise RuntimeError("loopback OpenBao did not start")
                if checks is None:
                    exercise(call, token)
                    native_direct_request(call, token, port)
                else:
                    checks(call, token, port) if with_port else checks(call, token)
            finally:
                server.terminate()


def exercise(call, root):
    call("POST", "sys/mounts/reef-support", root, {"type": "kv", "options": {"version": "2"}}, 204)
    call("POST", "sys/auth/userpass", root, {"type": "userpass"}, 204)
    for policy in ("requester", "approver"):
        call("POST", "sys/policies/acl/reef-" + policy, root,
             {"policy": (POLICY / f"{policy}.hcl").read_text()}, 204)
    requester = call("POST", "auth/token/create", root,
                     {"policies": ["reef-requester"], "no_default_policy": True, "ttl": "5m"})["auth"]["client_token"]
    password = secrets.token_urlsafe(24)
    for user in ("correct", "wrong"):
        call("POST", f"auth/userpass/users/{user}", root, {
            "password": password, "token_policies": ["reef-approver"],
            "token_no_default_policy": True, "token_ttl": "5m", "token_num_uses": 2,
        }, 204)

    def sign_in(user):
        return call("POST", f"auth/userpass/login/{user}", root, {"password": password})["auth"]

    auth = sign_in("correct")
    identity = call("POST", "auth/token/lookup-accessor", root, {"accessor": auth["accessor"]})["data"]["entity_id"]
    call("POST", "identity/group/name/reef-support-approvers", root,
         {"type": "internal", "member_entity_ids": [identity]})
    plan = hashlib.sha256(b"fixture plan").hexdigest()
    # The installed requester policy is the independent limit on this test.
    box, = re.findall(r'^path "reef-support/data/jobs/([a-z0-9]+)/\*" ', (POLICY / "requester.hcl").read_text(), re.M)
    receipt = {"box": box, "source": "a" * 40, "plan_sha256": plan, "state_sha256": "b" * 64,
               "tools": "c" * 40, "state_verified": True, "approved": False, "applied": False}
    wrapped = {}

    def api(method, path, key, body=None, *, expect_spent_wrap=False):
        if expect_spent_wrap:
            assert call(method, path, key, body, 400)["errors"] == ["wrapping token is not valid or does not exist"]
            return {}
        response = call(method, path, key, body, 204 if method == "DELETE" else 200)
        if method == "GET" and "wrap_info" in response:
            wrapped.update(response["wrap_info"])
        return response

    def approve(job, accessor):
        assert job == request
        assert accessor == wrapped["accessor"]
        path = f"reef-support/data/jobs/{box}/{job['request_sha256']}"
        wrong = sign_in("wrong")["client_token"]
        assert call("POST", "sys/control-group/authorize", wrong, {"accessor": accessor})["data"]["approved"] is False
        assert call("POST", "sys/control-group/request", requester,
                    {"accessor": accessor})["data"]["request_path"] == path
        correct = sign_in("correct")["client_token"]
        call("GET", path, correct, expect=403)
        correct = sign_in("correct")["client_token"]
        assert call("POST", "sys/control-group/authorize", correct, {"accessor": accessor})["data"]["approved"]
        call("POST", "auth/token/revoke-self", correct, {}, 204)

    expires = int(time.time()) + 30
    requests = []
    for operation in (APPROVAL["OPERATION"], APPROVAL["CHECK_OPERATION"]):
        request = APPROVAL["job_request"](receipt, "d" * 40, "reef-native-test", plan, expires,
                                          "test nonce", operation=operation)
        requests.append(request)
        proof = APPROVAL["wait_for_approval"](api, requester, identity, request, approve)
        assert proof == request
    assert requests[0]["request_sha256"] != requests[1]["request_sha256"]
    # A different journal gets a different native request path for the same plan.
    other = APPROVAL["job_request"](receipt, "d" * 40, "reef-other-test", plan,
                                   request["expires_at"], "test nonce")
    assert other["request_sha256"] != requests[0]["request_sha256"]


def native_direct_request(call, root, port):
    class Discovery(BaseHTTPRequestHandler):
        def do_GET(self):
            assert self.path == "/.well-known/openid-configuration"
            body = APPROVAL["encode"]({
                "issuer": issuer, "authorization_endpoint": issuer + "/authorize",
                "token_endpoint": issuer + "/token", "jwks_uri": issuer + "/keys",
                "response_types_supported": ["code"], "subject_types_supported": ["public"],
                "id_token_signing_alg_values_supported": ["ES256"],
            })
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

    mount = "auth/oidc-support-ssh"
    redirect = f"http://127.0.0.1:{port}/v1/{mount}/oidc/callback"
    with ThreadingHTTPServer(("127.0.0.1", 0), Discovery) as provider:
        issuer = f"http://127.0.0.1:{provider.server_port}"
        thread = threading.Thread(target=provider.serve_forever, daemon=True)
        thread.start()
        try:
            call("POST", "sys/auth/oidc-support-ssh", root, {"type": "oidc"}, 204)
            call("POST", mount + "/config", root, {
                "oidc_discovery_url": issuer, "oidc_client_id": "openbao-support-ssh-approval",
                "oidc_client_secret": secrets.token_urlsafe(24), "jwt_supported_algs": ["ES256"],
            }, 204)
            role = json.loads((POLICY / "oidc-role.json").read_bytes())
            role["allowed_redirect_uris"] = [redirect]
            call("POST", mount + "/role/support-ssh-approver", root, role, 204)
            nonce = secrets.token_hex(32)
            reply = call("POST", mount + "/oidc/auth_url", None, {
                "role": "support-ssh-approver", "redirect_uri": redirect, "client_nonce": nonce,
            })["data"]
            params = parse_qs(urlsplit(reply["auth_url"]).query)
            assert params["max_age"] == ["1"]
            assert params["redirect_uri"] == [redirect] and params["state"] == [reply["state"]]
            assert 1 <= int(reply["poll_interval"]) <= 15
            assert call("POST", mount + "/oidc/poll", None, {
                "state": reply["state"], "client_nonce": nonce,
            }, 400)["errors"] == ["authorization_pending"]
        finally:
            provider.shutdown()
            thread.join()


def direct_sign_in():
    entity = "8ab2baf7-0fc8-4726-82fb-6116d02aded0"
    address = "https://prod-forge-openbao.tail652898.ts.net:8200"
    mount = "auth/oidc-support-ssh/oidc"
    job = {"expires_at": 15}
    request_accessor = "waiting-accessor"
    token = "fresh-staff-token"
    redirect = address + "/v1/" + mount + "/callback"
    details = {"client_id": "openbao-support-ssh-approval", "redirect_uri": redirect, "max_age": "1",
               "state": "waiting-session-state", "response_type": "code"}
    base = "https://prod-staff-keycloak.tail652898.ts.net:8443/realms/staff/protocol/openid-connect/auth?"
    for scenario in ("correct", "wrong-subject", "cached-url", "expired"):
        calls = []
        nonces = []
        now = [0]

        def api(method, path, key, body=None):
            calls.append(path)
            assert method == "POST"
            if path == mount + "/auth_url":
                assert key is None and body["redirect_uri"] == redirect
                nonces.append(body["client_nonce"])
                return {"data": {"poll_interval": "2", "state": details["state"],
                                 "auth_url": base + urlencode(
                                     details if scenario != "cached-url" else dict(details, max_age="300"))}}
            if path == mount + "/poll":
                assert key is None and body == {"state": details["state"], "client_nonce": nonces[0]}
                if scenario == "expired" or now[0] == 2:
                    return {"errors": ["authorization_pending"]}
                return {"auth": {"client_token": token,
                                 "entity_id": entity if scenario != "wrong-subject" else "wrong",
                                 "policies": ["reef-support-approver"],
                                 "token_policies": ["reef-support-approver"], "lease_duration": 240}}
            assert key == token
            if path == "sys/control-group/authorize":
                assert body == {"accessor": request_accessor}
                return {"data": {"approved": True}}
            assert path == "auth/token/revoke-self"
            return {}

        def deliver(value, link):
            assert value == job and link == base + urlencode(details)

        def sleep(seconds):
            now[0] += seconds

        try:
            APPROVAL["authorize_staff"](api, address, entity, job, request_accessor, deliver,
                                        now=lambda: now[0], sleep=sleep)
        except ValueError as error:
            assert scenario != "correct", scenario
            if scenario == "wrong-subject":
                assert isinstance(error, APPROVAL["StaffSignInRefused"])
            if scenario == "expired":
                assert isinstance(error, APPROVAL["ApprovalExpired"])
        else:
            assert scenario == "correct", scenario
        assert ("sys/control-group/authorize" in calls) == (scenario == "correct"), calls
        assert ("auth/token/revoke-self" in calls) == (scenario in ("correct", "wrong-subject")), calls


if __name__ == "__main__":
    direct_sign_in()
    fixture(sys.argv[1])
    print("Reef native OpenBao approval passed on loopback")
