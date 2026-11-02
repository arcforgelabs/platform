#!/usr/bin/env python3
"""Staff and Arc sign-in checks with synthetic ES256 tokens (platform#220).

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
ttl = json.loads(bao(["token", "lookup", "-format=json"], staff).stdout)["data"]
check(ttl["explicit_max_ttl"] == 900 and set(ttl["policies"]) == {"default", "staff-write"},
      "staff: 15-minute token with default and staff-write only")
for what, token_jwt in [
    ("no staff-write group", jwt("person-2", "openbao-cli", ["other"])),
    ("wrong client", jwt("person-1", "arc-openbao", ["staff-write"])),
    ("wrong issuer", jwt("person-1", "openbao-cli", ["staff-write"], iss="https://wrong.example")),
    ("wrong audience", jwt("person-1", "openbao-cli", ["staff-write"], aud="other")),
    ("expired", jwt("person-1", "openbao-cli", ["staff-write"], exp=int(time.time()) - 60)),
    ("unpinned key", jwt("person-1", "openbao-cli", ["staff-write"], key="other.key")),
]:
    check(login("staff", token_jwt) is None, f"staff sign-in refused: {what}")

check(bao(["kv", "put", "-mount=secret", "arc/flow-cloudflare", "value=synthetic"], GATEWAY).returncode == 0,
      "gateway: write Arc's key under secret/arc/")
arc = login("arc", jwt("service-account-arc", "arc-openbao"))
check(arc is not None, "Arc signs in as client arc-openbao")
got = bao(["kv", "get", "-format=json", "-mount=secret", "arc/flow-cloudflare"], arc)
check(got.returncode == 0 and json.loads(got.stdout)["data"]["data"]["value"] == "synthetic", "Arc: reads its own key")
check(denied(bao(["kv", "get", "-mount=secret", "flow/test"], arc)), "Arc: refused outside secret/arc/")
check(denied(bao(["kv", "put", "-mount=secret", "arc/flow-cloudflare", "value=x"], arc)), "Arc: cannot write its keys")
check(login("arc", jwt("person-1", "openbao-cli", ["staff-write"])) is None, "Arc role refuses a staff token")

print(f"{passed} passed, {failed} failed (staff and Arc sign-in)")
sys.exit(1 if failed else 0)
