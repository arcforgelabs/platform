#!/usr/bin/env python3
"""Sign in to OpenBao with a staff YubiKey. Standard library only.

Set BAO_ADDR, then run scripts/openbao/staff-login.py on your workstation.
Open the link and use your YubiKey. The link carries the code, so you do not
type it. Use only a link that this script printed for you. The OpenBao token
goes to the configured bao token helper. No access token goes to the
terminal or a command argument.
"""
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


def login(deliver, *, mint=False, git_repair=False):
    """Return a short-lived staff token in memory; deliver link only via caller custody."""
    pins = Path(os.environ.get("OPENBAO_STAFF_JWT_FILE", Path(__file__).with_name("staff-jwt.json")))
    issuer = json.loads(pins.read_text())["bound_issuer"]
    if not issuer.startswith("https://") or not os.environ.get("BAO_ADDR", "").startswith("https://"):
        sys.exit("Set BAO_ADDR and the pinned staff issuer to HTTPS addresses; see scripts/openbao/README.md.")
    ctx = ssl.create_default_context(cafile=os.environ.get("STAFF_KEYCLOAK_CA"))
    op = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=ctx), NoRedirect(),
    )
    if mint and git_repair:
        raise ValueError("ambiguous device purpose")
    client = "openbao-git-repair" if git_repair else "openbao-mint" if mint else "openbao-cli"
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
    deliver(link)
    deadline = time.monotonic() + lifetime
    while time.monotonic() < deadline:
        time.sleep(interval)
        if time.monotonic() >= deadline:
            break
        code, token = post(op, issuer, "token", {
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            "client_id": client, "device_code": dev["device_code"],
        })
        if code == 200:
            env = os.environ.copy()
            # An old token or a wrapping setting must not change this login.
            for name in ("BAO_TOKEN", "VAULT_TOKEN", "BAO_WRAP_TTL", "VAULT_WRAP_TTL"):
                env.pop(name, None)
            mount = "auth/jwt-git-repair/login" if git_repair else "auth/jwt-mint/login" if mint else "auth/jwt-staff/login"
            reply = bao(["write", "-format=json", mount, "-"],
                        json.dumps({"role": "c235hc-git-repair" if git_repair else "mint-parent" if mint else "staff", "jwt": token["access_token"]}).encode(), env)
            validated = json.loads(reply)
            auth = validated["auth"]
            if git_repair:
                # Only signature-validated OpenBao metadata is authority.
                # Never decode an unverified JWT or trust STAFF_UUID.
                try:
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
