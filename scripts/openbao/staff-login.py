#!/usr/bin/env python3
"""Sign in to OpenBao with a staff YubiKey. Standard library only.

Set BAO_ADDR, then run scripts/openbao/staff-login.py on your workstation.
Open the link and use your YubiKey. The link carries the code, so you do not
type it. Use only a link that this script printed for you. The OpenBao token
goes to the configured bao token helper. No access token goes to the
terminal or a command argument.
"""
import base64
import hashlib
import json
import os
import re
from pathlib import Path
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def post(op, issuer, path, fields):
    req = urllib.request.Request(
        issuer + "/protocol/openid-connect/" + path,
        data=urllib.parse.urlencode(fields).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with op.open(req, timeout=30) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        try:
            return error.code, json.load(error)
        except ValueError:
            return error.code, {}


# Under sudo, PATH has no /opt/platform-tools/bin; use the gateway's pinned bao
# there, as mint-token does, and the workstation's PATH bao elsewhere.
TOOLS_BAO = "/opt/platform-tools/bin/bao"


def bao(args, payload, env):
    exe = TOOLS_BAO if os.access(TOOLS_BAO, os.X_OK) else "bao"
    result = subprocess.run([exe, *args], input=payload, capture_output=True, env=env, timeout=30)
    if result.returncode:
        # A child or server error can contain a token. Do not echo it.
        sys.exit("OpenBao sign-in failed. Check the address, trust certificates, role and public pins; then try again.")
    return result.stdout


def login(deliver, *, mint=False, git_repair=False, gateway_role=False, environment=None):
    """Return a short-lived staff token in memory; deliver link only via caller custody."""
    environment = os.environ if environment is None else environment
    pins = Path(environment.get("OPENBAO_STAFF_JWT_FILE", Path(__file__).with_name("staff-jwt.json")))
    issuer = json.loads(pins.read_text())["bound_issuer"]
    if not issuer.startswith("https://") or not environment.get("BAO_ADDR", "").startswith("https://"):
        sys.exit("Set BAO_ADDR and the pinned staff issuer to HTTPS addresses; see scripts/openbao/README.md.")
    ctx = ssl.create_default_context(cafile=environment.get("STAFF_KEYCLOAK_CA"))
    op = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=ctx), NoRedirect(),
    )
    if sum((mint, git_repair, gateway_role)) > 1:
        raise ValueError("ambiguous device purpose")
    if gateway_role:
        client, mount, role = "openbao-gateway-role", "auth/jwt-gateway-role/login", "gateway-role"
    elif git_repair:
        client, mount, role = "openbao-git-repair", "auth/jwt-git-repair/login", "c235hc-git-repair"
    elif mint:
        client, mount, role = "openbao-mint", "auth/jwt-mint/login", "mint-parent"
    else:
        client, mount, role = "openbao-cli", "auth/jwt-staff/login", "staff"
    requested_at = int(time.time())
    started = time.monotonic()
    code, dev = post(op, issuer, "auth/device", {"client_id": client})
    if code != 200:
        sys.exit(f"Device sign-in refused (HTTP {code}). Check the staff client; then try again.")
    link = dev["verification_uri_complete"]
    target = urllib.parse.urlsplit(link)
    source = urllib.parse.urlsplit(issuer)
    if target.scheme != "https" or target.netloc != source.netloc or target.username or target.password:
        sys.exit("Device verification link is outside the pinned issuer")
    lifetime = int(dev["expires_in"])
    interval = int(dev.get("interval", 5))
    if not 1 <= lifetime <= 600 or not 1 <= interval <= 60:
        sys.exit("Device flow supplied invalid timing bounds")
    if gateway_role and time.monotonic() >= started + min(lifetime, 300):
        sys.exit("The code expired. Start sign-in again.")
    deliver(link)
    deadline = started + min(lifetime, 300) if gateway_role else time.monotonic() + lifetime
    while time.monotonic() < deadline:
        time.sleep(interval)
        if time.monotonic() >= deadline:
            break
        code, token = post(op, issuer, "token", {
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            "client_id": client, "device_code": dev["device_code"],
        })
        if code == 200:
            if gateway_role and time.monotonic() >= deadline:
                break
            env = environment.copy()
            # An old token or a wrapping setting must not change this login.
            for name in ("BAO_TOKEN", "VAULT_TOKEN", "BAO_WRAP_TTL", "VAULT_WRAP_TTL"):
                env.pop(name, None)
            reply = bao(["write", "-format=json", mount, "-"],
                        json.dumps({"role": role, "jwt": token["access_token"]}).encode(), env)
            validated = json.loads(reply)
            auth = validated["auth"]
            if git_repair or gateway_role:
                # Only signature-validated OpenBao metadata is authority.
                # Never decode an unverified JWT or trust STAFF_UUID.
                try:
                    if gateway_role:
                        receipt = gateway_role_receipt(validated, token["access_token"], requested_at, int(time.time()))
                        return {**receipt, "deadline": deadline}
                    return git_repair_receipt(validated)
                finally:
                    revoke_env = dict(env, BAO_TOKEN=auth["client_token"])
                    bao(["token", "revoke", "-self"], None, revoke_env)
            return auth["client_token"]
        if token.get("error") == "slow_down":
            interval += 5
        elif token.get("error") != "authorization_pending":
            sys.exit("Device sign-in stopped. Start again and approve your own code.")
    sys.exit("The code expired. Start sign-in again.")


def gateway_role_receipt(validated, verified_jwt, requested_at, now):
    auth = validated["auth"]
    metadata = auth.get("metadata") or {}
    subject = metadata.get("private_subject")
    # OpenBao has validated the signature of these same JWT bytes. Numeric
    # auth_time cannot be copied through its string-only claim mappings.
    _, payload, _ = verified_jwt.split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    auth_time = claims.get("auth_time")
    uuid = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
    if (not isinstance(subject, str) or not re.fullmatch(uuid, subject)
            or subject != metadata.get("configured_holder")
            or metadata.get("action") != "prod-forge-gateway/role-run"
            or claims.get("sub") != subject
            or type(auth_time) is not int or not requested_at < auth_time <= now
            or now - auth_time > 300
            or auth.get("policies") != ["gateway-role-auth"]
            or auth.get("token_policies") != ["gateway-role-auth"]
            or bool(auth.get("identity_policies"))
            or not isinstance(validated.get("request_id"), str)
            or not re.fullmatch(uuid, validated["request_id"])):
        raise ValueError("staff sign-in does not verify the fresh gateway-role entitlement")
    return {"staff_subject": subject, "approval_id": validated["request_id"],
            "proof_sha256": hashlib.sha256(verified_jwt.encode("ascii")).hexdigest()}


def git_repair_receipt(validated):
    auth = validated["auth"]
    metadata = auth.get("metadata") or {}
    subject, holder = metadata.get("private_subject"), metadata.get("configured_holder")
    uuid = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
    if (not isinstance(subject, str) or not re.fullmatch(uuid, subject) or subject != holder
            or metadata.get("action") != "c235hc/git-repair"
            or auth.get("policies") != ["git-repair-auth"]
            or bool(auth.get("identity_policies"))
            or auth.get("token_policies", ["git-repair-auth"]) != ["git-repair-auth"]
            or not isinstance(validated.get("request_id"), str)
            or not re.fullmatch(uuid, validated["request_id"])):
        raise ValueError("private staff subject does not hold the fixed Git entitlement")
    return {"staff_subject": subject, "holder": holder, "action": metadata["action"],
            "approval_id": validated["request_id"]}


def main():
    if len(sys.argv) != 1:
        sys.exit(__doc__)
    token = login(lambda link: print("Open this link and sign in with your YubiKey:\n" + link))
    env = os.environ.copy()
    for name in ("BAO_TOKEN", "VAULT_TOKEN", "BAO_WRAP_TTL", "VAULT_WRAP_TTL"):
        env.pop(name, None)
    bao(["login", "-no-print", "-"], token.encode(), env)
    print("Staff sign-in complete; token helper holds the token for at most 15 minutes.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, urllib.error.URLError):
        sys.exit("Sign-in failed. Check the addresses, certificates and bao installation; then try again.")
    except KeyboardInterrupt:
        sys.exit("Sign-in stopped.")
