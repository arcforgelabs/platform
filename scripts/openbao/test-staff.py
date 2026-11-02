#!/usr/bin/env python3
"""Staff sign-in checks with synthetic ES256 tokens (platform#220).

Called by test-local.sh after staff-setup.sh has run against its throwaway
OpenBao: python3 test-staff.py <work dir with staff.key>. BAO_ADDR,
BAO_CACERT and GATEWAY_TOKEN come from the environment. Loopback only.
"""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import time

WORK = Path(sys.argv[1])
ISSUER = json.loads((WORK / "staff-jwt.json").read_text())["bound_issuer"]
GATEWAY = os.environ["GATEWAY_TOKEN"]
passed = failed = 0


def b64(data: bytes) -> bytes:
    return base64.urlsafe_b64encode(data).rstrip(b"=")


def jwt(sub, azp, groups=None, key="staff.key", **claims):
    now = int(time.time())
    body = {"iss": ISSUER, "aud": "openbao", "sub": sub, "azp": azp, "iat": now, "exp": now + 300, **claims}
    if groups is not None:
        body["groups"] = groups
    msg = b".".join(b64(json.dumps(x).encode()) for x in ({"alg": "ES256", "typ": "JWT"}, body))
    der = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(WORK / key)],
                         input=msg, capture_output=True, check=True).stdout
    # DER ECDSA signature to the fixed 64-byte form JWS uses.
    rlen = der[3]
    r = int.from_bytes(der[4:4 + rlen], "big")
    s = int.from_bytes(der[6 + rlen:6 + rlen + der[5 + rlen]], "big")
    return (msg + b"." + b64(r.to_bytes(32, "big") + s.to_bytes(32, "big"))).decode()


def bao(args, token="", payload=None):
    env = {**os.environ, "BAO_TOKEN": token}
    return subprocess.run(["bao", *args], input=json.dumps(payload).encode() if payload else None,
                          env=env, capture_output=True)


def login(role, token_jwt):
    r = bao(["write", "-format=json", "auth/jwt-staff/login", "-"], payload={"role": role, "jwt": token_jwt})
    return json.loads(r.stdout)["auth"]["client_token"] if r.returncode == 0 else None


def check(ok, what):
    global passed, failed
    if ok:
        passed += 1
        print(f"ok    {what}")
    else:
        failed += 1
        print(f"FAIL  {what}")


def denied(r):
    return r.returncode != 0 and b"permission denied" in r.stderr


staff = login("staff", jwt("person-1", "openbao-cli", ["staff-write"]))
check(staff is not None, "a person in staff-write signs in through openbao-cli")
check(bao(["kv", "put", "-mount=secret", "flow/test", "value=synthetic"], staff).returncode == 0,
      "staff: put a key under secret/")
check(denied(bao(["kv", "get", "-mount=secret", "flow/test"], staff)), "staff: cannot read a key back")
check(denied(bao(["kv", "put", "-mount=secret", "break-glass/x", "value=x"], staff)), "staff: cannot write the canary path")
check(denied(bao(["auth", "enable", "userpass"], staff)), "staff: cannot change sign-in")
info = json.loads(bao(["token", "lookup", "-format=json"], staff).stdout)["data"]
check(info["explicit_max_ttl"] == 900 and info["policies"] == ["default"]
      and info.get("identity_policies") == ["staff-write"],
      "staff: 15-minute token with default and, through group staff-write, staff-write only")
for what, token_jwt in [
    ("no staff group", jwt("person-2", "openbao-cli", ["other"])),
    ("wrong client", jwt("person-1", "other-client", ["staff-write"])),
    ("wrong issuer", jwt("person-1", "openbao-cli", ["staff-write"], iss="https://wrong.example")),
    ("wrong audience", jwt("person-1", "openbao-cli", ["staff-write"], aud="other")),
    ("expired", jwt("person-1", "openbao-cli", ["staff-write"], exp=int(time.time()) - 60)),
    ("unpinned key", jwt("person-1", "openbao-cli", ["staff-write"], key="other.key")),
]:
    check(login("staff", token_jwt) is None, f"staff sign-in refused: {what}")

# A vendor parent key: staff put it, the gateway reads it only after approval.
check(bao(["kv", "put", "-mount=kv-admin", "cloudflare/master", "value=synthetic"], staff).returncode == 0,
      "staff: put a vendor parent key")
check(denied(bao(["read", "kv-admin/data/cloudflare/master"], staff)), "staff: cannot read a parent key")
held = bao(["read", "-format=json", "kv-admin/data/cloudflare/master"], GATEWAY)
wrap = json.loads(held.stdout).get("wrap_info", {}) if held.returncode == 0 else {}
check(bool(wrap.get("token")) and not json.loads(held.stdout).get("data"),
      "gateway: a parent key read waits for approval (no value yet)")
unwrap = ["write", "-format=json", "sys/wrapping/unwrap", "-"]
check(bao(unwrap, GATEWAY, {"token": wrap.get("token", "x")}).returncode != 0, "gateway: cannot unwrap before approval")
check(denied(bao(["write", "sys/control-group/authorize", f"accessor={wrap.get('accessor', 'x')}"], staff)),
      "staff-write alone cannot approve")
approver = login("staff", jwt("person-3", "openbao-cli", ["staff-approve"]))
check(approver is not None and bao(["write", "sys/control-group/authorize",
                                    f"accessor={wrap.get('accessor', 'x')}"], approver).returncode == 0,
      "a person in staff-approve approves the read")
got = bao(unwrap, GATEWAY, {"token": wrap.get("token", "x")})
check(got.returncode == 0 and json.loads(got.stdout)["data"]["data"]["value"] == "synthetic",
      "gateway: reads the parent key after approval")
check(denied(bao(["read", "kv-admin/data/cloudflare/master"], approver)), "staff-approve: cannot read a parent key")

# The Claude link hand-off (platform#221): the gateway writes it, staff-approve
# reads it once, nobody else reads it, and staff-approve reads no other key.
check(bao(["kv", "put", "-mount=secret", "handoff/claude-link", "authorization=synthetic"], GATEWAY).returncode == 0,
      "gateway: write the Claude link hand-off")
got = bao(["kv", "get", "-format=json", "-mount=secret", "handoff/claude-link"], approver)
check(got.returncode == 0 and json.loads(got.stdout)["data"]["data"]["authorization"] == "synthetic",
      "staff-approve: read the Claude link hand-off")
check(denied(bao(["kv", "get", "-mount=secret", "handoff/claude-link"], staff)), "staff-write: cannot read the hand-off")
check(denied(bao(["kv", "get", "-mount=secret", "flow/test"], approver)), "staff-approve: cannot read another key")
check(denied(bao(["kv", "get", "-mount=secret", "handoff/other"], approver)), "staff-approve: cannot read another hand-off")

print(f"{passed} passed, {failed} failed (staff sign-in)")
sys.exit(1 if failed else 0)
