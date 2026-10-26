#!/usr/bin/env python3
"""Small admin jobs on the staff Keycloak (realm staff), from prod-forge-gateway.

    scripts/staff-keycloak/kc_admin.py enrol <username>
    scripts/staff-keycloak/kc_admin.py keys <username>
    scripts/staff-keycloak/kc_admin.py delete-key <username> <credential id>

enrol       Sends the person a 15-minute link (execute-actions email) that
            registers one YubiKey passkey. Run it once for each of their two
            keys. The link is the only way to add a key: there is no password.
keys        Lists the person's passkeys: id, label, created. No secret.
delete-key  Removes one passkey, for a lost YubiKey. Use the spare first.

The admin client is the bootstrap service account `platform-tofu`, read from
the stack's apply env file (KEYCLOAK_CLIENT_ID, KEYCLOAK_CLIENT_SECRET). The
secret and the access token are never printed and never in argv.
Standard library only.
"""
import argparse
import json
import os
import ssl
import sys
import urllib.parse
import urllib.request

ENV_FILE = os.environ.get("STAFF_KEYCLOAK_ENV", "/etc/arcforge/secrets/platform/apply/staff-keycloak.env")
URL = os.environ.get("STAFF_KEYCLOAK_URL", "https://prod-staff-keycloak.tail652898.ts.net:8443")
REALM = "staff"
ENROL_SECONDS = 900


def read_env(path: str) -> dict:
    out = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k] = v
    return out


class Admin:
    def __init__(self) -> None:
        env = read_env(ENV_FILE)
        ca = os.environ.get("STAFF_KEYCLOAK_CA")
        self.ctx = ssl.create_default_context(cafile=ca) if ca else ssl.create_default_context()
        # The tailnet name never goes through an HTTP proxy.
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=self.ctx)
        )
        body = urllib.parse.urlencode({
            "grant_type": "client_credentials",
            "client_id": env["KEYCLOAK_CLIENT_ID"],
            "client_secret": env["KEYCLOAK_CLIENT_SECRET"],
        }).encode()
        tok = self._call("POST", "/realms/master/protocol/openid-connect/token", body,
                         {"Content-Type": "application/x-www-form-urlencoded"}, auth=False)
        self.token = tok["access_token"]

    def _call(self, method, path, body=None, headers=None, auth=True):
        h = dict(headers or {})
        if auth:
            h["Authorization"] = "Bearer " + self.token
        req = urllib.request.Request(URL + path, data=body, method=method, headers=h)
        try:
            with self.opener.open(req, timeout=30) as r:
                data = r.read()
        except urllib.error.HTTPError as e:
            # The body is Keycloak's error text; it holds no secret.
            sys.exit(f"{method} {path}: HTTP {e.code} {e.read()[:300].decode(errors='replace')}")
        return json.loads(data) if data else None

    def call(self, method, path, payload=None):
        body = json.dumps(payload).encode() if payload is not None else None
        return self._call(method, f"/admin/realms/{REALM}{path}", body, {"Content-Type": "application/json"})

    def user_id(self, username: str) -> str:
        q = urllib.parse.urlencode({"username": username, "exact": "true"})
        users = self.call("GET", f"/users?{q}")
        if len(users) != 1:
            sys.exit(f"no single user {username!r} in realm {REALM}")
        return users[0]["id"]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("enrol").add_argument("username")
    sub.add_parser("keys").add_argument("username")
    d = sub.add_parser("delete-key")
    d.add_argument("username")
    d.add_argument("credential_id")
    a = p.parse_args()

    kc = Admin()
    uid = kc.user_id(a.username)
    if a.cmd == "enrol":
        q = urllib.parse.urlencode({"lifespan": ENROL_SECONDS})
        kc.call("PUT", f"/users/{uid}/execute-actions-email?{q}", ["webauthn-register-passwordless"])
        print(f"enrolment link sent to {a.username}'s email; it expires in {ENROL_SECONDS // 60} minutes")
    elif a.cmd == "keys":
        for c in kc.call("GET", f"/users/{uid}/credentials"):
            print(c["id"], c["type"], c.get("userLabel", "-"), c.get("createdDate"))
    elif a.cmd == "delete-key":
        creds = {c["id"]: c for c in kc.call("GET", f"/users/{uid}/credentials")}
        if a.credential_id not in creds or creds[a.credential_id]["type"] != "webauthn-passwordless":
            sys.exit("no such passkey for this user")
        if len(creds) == 1:
            sys.exit("refused: this is the user's last passkey; enrol the spare first")
        kc.call("DELETE", f"/users/{uid}/credentials/{a.credential_id}")
        print(f"deleted passkey {a.credential_id} of {a.username}")


if __name__ == "__main__":
    main()
