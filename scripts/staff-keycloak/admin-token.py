#!/usr/bin/env python3
"""A 15-minute admin token for the staff Keycloak, made with a YubiKey sign-in.

    scripts/staff-keycloak/admin-token.py          # make a token
    scripts/staff-keycloak/admin-token.py --clear  # remove it

Run it on prod-forge-gateway as root, just before a plan or apply of
tofu/staff-keycloak or a kc_admin.py job. It starts a device sign-in on the
master realm's public client `tofu-admin` and prints a link and a short code.
A master admin opens the link in a browser on the tailnet, checks the code,
and signs in with their YubiKey passkey (PIN and touch). The token then goes
into the stack's apply env file as KEYCLOAK_ACCESS_TOKEN, where platform-tofu
and kc_admin.py read it. It works for 15 minutes; --clear removes it sooner.

Never approve a code that you did not start yourself. The token is never
printed and never in argv. Standard library only.
"""
import argparse
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ENV_FILE = os.environ.get("STAFF_KEYCLOAK_ENV", "/etc/arcforge/secrets/platform/apply/staff-keycloak.env")
URL = os.environ.get("STAFF_KEYCLOAK_URL", "https://prod-staff-keycloak.tail652898.ts.net:8443")
CLIENT_ID = "tofu-admin"
KEY = "KEYCLOAK_ACCESS_TOKEN"


def opener():
    ca = os.environ.get("STAFF_KEYCLOAK_CA")
    ctx = ssl.create_default_context(cafile=ca) if ca else ssl.create_default_context()
    # The tailnet name never goes through an HTTP proxy.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=ctx))


def post(op, path, fields):
    req = urllib.request.Request(
        URL + path, data=urllib.parse.urlencode(fields).encode(), method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with op.open(req, timeout=30) as r:
            return 200, json.loads(r.read())
    except urllib.error.HTTPError as e:
        # Keycloak's error body holds an error code, no secret.
        try:
            return e.code, json.loads(e.read())
        except ValueError:
            return e.code, {}


def write_token(token):
    """Replace the KEYCLOAK_ACCESS_TOKEN line (or remove it, token=None); keep every other line."""
    if not os.path.exists(ENV_FILE):
        sys.exit(f"{ENV_FILE} missing: mint the R2 keys first (tofu/bootstrap README, Add a stack)")
    with open(ENV_FILE) as f:
        lines = [ln for ln in f if not ln.startswith(KEY + "=")]
    if token is not None:
        lines.append(f"{KEY}={token}\n")
    tmp = ENV_FILE + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.writelines(lines)
    os.replace(tmp, ENV_FILE)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--clear", action="store_true", help="remove the token from the env file")
    a = p.parse_args()
    if os.geteuid() != 0:
        sys.exit("run as root on prod-forge-gateway")
    if a.clear:
        write_token(None)
        print(f"removed {KEY} from {ENV_FILE}")
        return

    op = opener()
    code, dev = post(op, "/realms/master/protocol/openid-connect/auth/device", {"client_id": CLIENT_ID})
    if code != 200:
        sys.exit(f"device sign-in refused: HTTP {code} {dev.get('error', '')}")
    print("Open this link in a browser on the tailnet and sign in with your YubiKey:")
    print("  " + dev["verification_uri_complete"])
    print("Check that the page shows this code: " + dev["user_code"])
    deadline = time.time() + int(dev.get("expires_in", 300))
    interval = int(dev.get("interval", 5))
    while time.time() < deadline:
        time.sleep(interval)
        code, tok = post(op, "/realms/master/protocol/openid-connect/token", {
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            "client_id": CLIENT_ID,
            "device_code": dev["device_code"],
        })
        if code == 200:
            write_token(tok["access_token"])
            print(f"token written to {ENV_FILE}; it works for {int(tok.get('expires_in', 900)) // 60} minutes")
            return
        err = tok.get("error")
        if err == "slow_down":
            interval += 5
        elif err != "authorization_pending":
            sys.exit(f"sign-in failed: {err or 'HTTP ' + str(code)}")
    sys.exit("the code expired before sign-in; run it again")


if __name__ == "__main__":
    main()
