#!/usr/bin/env python3
"""Synthetic staff sign-in and control-group proof. Called by test-local.sh."""
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import threading
import time
import urllib.parse

WORK = Path(sys.argv[1])
ROOT = os.environ["BAO_TOKEN"]
ISSUER = "https://staff.example/realms/staff"
started = time.monotonic()


def bao(*args, token=ROOT, payload=None, ok=True):
    env = {**os.environ, "BAO_TOKEN": token, "BAO_FORMAT": "json"}
    result = subprocess.run(["bao", *args], input=json.dumps(payload).encode() if payload else None,
                            env=env, capture_output=True)
    if ok:
        assert result.returncode == 0, f"bao {args[0]} failed (output withheld)"
        return json.loads(result.stdout) if result.stdout.lstrip().startswith(b"{") else {}
    assert result.returncode != 0, "request unexpectedly passed"
    return result.stderr


def encode(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=")


def jwt(sub, groups, **claims):
    now = int(time.time())
    body = {"iss": ISSUER, "aud": "openbao", "sub": sub, "groups": groups,
            "iat": now, "exp": now + 300, **claims}
    message = b".".join(encode(json.dumps(x).encode()) for x in ({"alg": "ES256"}, body))
    signature = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(WORK / "staff.key")],
                               input=message, capture_output=True, check=True).stdout
    # OpenSSL returns DER integers; ES256 uses two fixed-width integers.
    rlen = signature[3]
    r = int.from_bytes(signature[4:4 + rlen], "big")
    slen = signature[5 + rlen]
    s = int.from_bytes(signature[6 + rlen:6 + rlen + slen], "big")
    return (message + b"." + encode(r.to_bytes(32, "big") + s.to_bytes(32, "big"))).decode()


def login(sub, groups, **claims):
    return bao("write", "-format=json", "auth/jwt-staff/login", "-",
               payload={"role": "staff", "jwt": jwt(sub, groups, **claims)})["auth"]


def released_again(token, wrapping_token=None):
    args = ["bao", "write", "-format=json", "-f", "sys/wrapping/unwrap"]
    payload = None
    if wrapping_token:
        args.append("-")
        payload = json.dumps({"token": wrapping_token}).encode()
    result = subprocess.run(args, input=payload, capture_output=True,
                            env={**os.environ, "BAO_TOKEN": token})
    if result.returncode:
        assert b"permission denied" in result.stderr or b"wrapping token is not valid" in result.stderr
        return False
    reply = json.loads(result.stdout) if result.stdout.strip() else {}
    return reply.get("data", {}).get("data", {}).get("value") == "synthetic"


config = bao("read", "-format=json", "auth/jwt-staff/config")["data"]
assert config["bound_issuer"] == ISSUER and config["jwt_supported_algs"] == ["ES256"]
assert config["jwt_validation_pubkeys"] and not config.get("jwks_url") and not config.get("oidc_discovery_url")
role = bao("read", "-format=json", "auth/jwt-staff/role/staff")["data"]
assert role["role_type"] == "jwt" and role["bound_audiences"] == ["openbao"]
assert role["user_claim"] == "sub" and role["groups_claim"] == "groups"
for bad in ({"iss": "https://wrong.example"}, {"aud": "wrong"}, {"exp": 1}):
    bao("write", "auth/jwt-staff/login", "-", ok=False,
        payload={"role": "staff", "jwt": jwt("writer", ["staff-write"], **bad)})
writer = login("writer", ["staff-write"])
approver = login("approver", ["staff-approve"])
outsider = login("outsider", ["unknown", "admin-read", "platform-gateway"])
assert set(writer["identity_policies"]) == {"staff-write"}
assert set(approver["identity_policies"]) == {"staff-approve"}
assert not outsider.get("identity_policies")
for auth in (writer, approver, outsider):
    assert auth["lease_duration"] <= 300
    assert b"permission denied" in bao("read", "kv-admin/data/cloudflare/master",
                                       token=auth["client_token"], ok=False)
bao("kv", "put", "-mount=secret", "staff/test", "value=synthetic", token=writer["client_token"])
assert b"permission denied" in bao("read", "secret/data/staff/test", token=writer["client_token"], ok=False)
print("ok    pinned ES256 login, issuer/audience/expiry checks and group isolation")

# A test-only machine role models the later mint-job identity. Staff never get admin-read.
bao("write", "auth/jwt-staff/role/test-mint", "role_type=jwt", "bound_audiences=openbao",
    "user_claim=sub", "token_policies=admin-read", "token_ttl=5m")
machine = bao("write", "-format=json", "auth/jwt-staff/login", "-",
              payload={"role": "test-mint", "jwt": jwt("mint-job", [])})["auth"]["client_token"]
wrapped = bao("read", "-format=json", "kv-admin/data/cloudflare/master", token=machine)
assert not wrapped.get("data") and wrapped["wrap_info"]["token"]
accessor = wrapped["wrap_info"]["accessor"]
for token in (machine, outsider["client_token"]):
    bao("write", "sys/control-group/authorize", f"accessor={accessor}", token=token, ok=False)
# Unwrap before approval must fail. Use the requester token so the wrap survives.
bao("write", "sys/wrapping/unwrap", "-", token=machine,
    payload={"token": wrapped["wrap_info"]["token"]}, ok=False)
state = bao("write", "-format=json", "sys/control-group/request", f"accessor={accessor}",
            token=approver["client_token"])["data"]
assert not state["approved"] and state["request_path"] == "kv-admin/data/cloudflare/master"
bao("write", "sys/control-group/authorize", f"accessor={accessor}", token=approver["client_token"])
result = bao("write", "-format=json", "sys/wrapping/unwrap", "-", token=machine,
             payload={"token": wrapped["wrap_info"]["token"]})
assert result["data"]["data"]["value"] == "synthetic"
third_party_replay = released_again(machine, wrapped["wrap_info"]["token"])
own_wrap = bao("read", "-format=json", "kv-admin/data/cloudflare/master", token=machine)["wrap_info"]
bao("write", "sys/control-group/authorize", f"accessor={own_wrap['accessor']}", token=approver["client_token"])
own_result = bao("write", "-format=json", "-f", "sys/wrapping/unwrap", token=own_wrap["token"])
assert own_result["data"]["data"]["value"] == "synthetic"
own_replay = released_again(own_wrap["token"])
write_wrap = bao("write", "-format=json", "kv-admin/data/test", "-", token=writer["client_token"],
                 payload={"data": {"value": "synthetic"}})
assert write_wrap.get("wrap_info") and not write_wrap.get("data")
both = login("writer", ["staff-write", "staff-approve"])["client_token"]
bao("write", "sys/control-group/authorize", f"accessor={write_wrap['wrap_info']['accessor']}", token=both, ok=False)
print("ok    parent read waits for approval, writes wait, self-approval fails")

# Run the real helper and bao against a loopback stand-in for Keycloak.
# The stand-in supplies an ES256 token; OpenBao still validates it itself.
issued_tokens = []


class Keycloak(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        fields = urllib.parse.parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
        assert fields["client_id"] == ["openbao-cli"]
        if self.path.endswith("auth/device"):
            reply = {"verification_uri_complete": "https://staff.example/device?user_code=TEST",
                     "user_code": "TEST", "device_code": "synthetic", "expires_in": 30, "interval": 0}
        else:
            assert fields["device_code"] == ["synthetic"]
            reply = {"access_token": jwt("helper", ["staff-write"], iss=helper_issuer)}
            issued_tokens.append(reply["access_token"])
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(reply).encode())


server = ThreadingHTTPServer(("127.0.0.1", 0), Keycloak)
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(WORK / "localhost.crt", WORK / "localhost.key")
server.socket = ctx.wrap_socket(server.socket, server_side=True)
helper_issuer = f"https://127.0.0.1:{server.server_port}/realms/staff"
pins = json.loads(Path(os.environ["OPENBAO_STAFF_JWT_FILE"]).read_text())
pins["bound_issuer"] = helper_issuer
Path(os.environ["OPENBAO_STAFF_JWT_FILE"]).write_text(json.dumps(pins))
subprocess.run([str(Path(__file__).with_name("configure-staff.sh"))], check=True, capture_output=True)
threading.Thread(target=server.serve_forever, daemon=True).start()
try:
    env = {**os.environ, "HOME": str(WORK), "BAO_TOKEN_PATH": str(WORK / "helper-token"),
           "STAFF_KEYCLOAK_CA": str(WORK / "localhost.crt")}
    helper = subprocess.run([sys.executable, str(Path(__file__).with_name("staff-login.py"))],
                            env=env, capture_output=True, timeout=15)
    assert helper.returncode == 0, "helper failed (output withheld)"
    cached = (WORK / "helper-token").read_text().strip()
    assert (WORK / "helper-token").stat().st_mode & 0o777 == 0o600
    assert cached.encode() not in helper.stdout + helper.stderr
    assert issued_tokens and all(t.encode() not in helper.stdout + helper.stderr for t in issued_tokens)
    saved = bao("token", "lookup", "-format=json", token=cached)["data"]
    policies = set(saved["policies"]) | set(saved.get("identity_policies", []))
    assert "staff-write" in policies and "staff-approve" not in policies
finally:
    server.shutdown()
    server.server_close()
print("ok    device helper stores a usable staff token without token output")
print(f"staff proof wall time: {time.monotonic() - started:.2f}s")
assert not (third_party_replay or own_replay), (
    "SECURITY GATE FAILED: OpenBao 2.7.1 releases the parent again after one approval "
    f"(body token: {third_party_replay}; bearer token: {own_replay}). Do not activate; see README.md."
)
