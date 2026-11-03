#!/usr/bin/env python3
"""Small admin jobs on the staff Keycloak, from prod-forge-gateway.

    scripts/staff-keycloak/kc_admin.py [--realm staff|master] enrol <username>
    scripts/staff-keycloak/kc_admin.py [--realm staff|master] keys <username>
    scripts/staff-keycloak/kc_admin.py [--realm staff|master] delete-key <username> <credential id>
    scripts/staff-keycloak/kc_admin.py [--realm staff|master] test-email
    scripts/staff-keycloak/kc_admin.py lock-down

enrol       Sends the person a 15-minute link (execute-actions email) that
            registers one YubiKey passkey. Run it once for each of their two
            keys. The link is the only way to add a key: there is no password.
keys        Lists the person's passkeys: id, label, created. No secret.
delete-key  Removes one passkey, for a lost YubiKey. Use the spare first.
test-email  Sends Keycloak's test email, with the realm's mail settings and
            email theme, to the signed-in admin's own email address. Proves
            mail and the theme after a change, with no enrolment link.
lock-down   After the first apply only: checks that a master admin with a
            passkey exists, then deletes the bootstrap admin client
            `platform-tofu`. Run it through lock-down.sh.

Sign-in, from the stack's apply env file: KEYCLOAK_ACCESS_TOKEN (a 15-minute
token from admin-token.py) if present, else the bootstrap admin client
(KEYCLOAK_CLIENT_ID, KEYCLOAK_CLIENT_SECRET), which exists only until
lock-down. Secrets and tokens are never printed and never in argv.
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
BOOTSTRAP_CLIENT = "platform-tofu"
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
        if env.get("KEYCLOAK_ACCESS_TOKEN"):
            self.token = env["KEYCLOAK_ACCESS_TOKEN"]
            return
        if not env.get("KEYCLOAK_CLIENT_SECRET"):
            sys.exit("no admin sign-in: run scripts/staff-keycloak/admin-token.py first (YubiKey)")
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

    def call(self, realm, method, path, payload=None):
        body = json.dumps(payload).encode() if payload is not None else None
        return self._call(method, f"/admin/realms/{realm}{path}", body, {"Content-Type": "application/json"})

    def user_id(self, realm: str, username: str) -> str:
        q = urllib.parse.urlencode({"username": username, "exact": "true"})
        users = self.call(realm, "GET", f"/users?{q}")
        if len(users) != 1:
            sys.exit(f"no single user {username!r} in realm {realm}")
        return users[0]["id"]


def lock_down(kc: Admin) -> None:
    """Delete the bootstrap admin client, but only if a person can still get in."""
    ready = []
    for u in kc.call("master", "GET", "/roles/admin/users"):
        if not u.get("enabled"):
            continue
        creds = kc.call("master", "GET", f"/users/{u['id']}/credentials")
        if any(c["type"] == "webauthn-passwordless" for c in creds):
            ready.append(u["username"])
    if not ready:
        sys.exit("refused: no enabled master admin has a passkey; enrol one first (--realm master enrol)")
    q = urllib.parse.urlencode({"clientId": BOOTSTRAP_CLIENT})
    clients = kc.call("master", "GET", f"/clients?{q}")
    if not clients:
        print(f"bootstrap client {BOOTSTRAP_CLIENT} is already gone")
        return
    kc.call("master", "DELETE", f"/clients/{clients[0]['id']}")
    print(f"deleted bootstrap client {BOOTSTRAP_CLIENT}; master admins with a passkey: {', '.join(ready)}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--realm", choices=["staff", "master"], default="staff")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("enrol").add_argument("username")
    sub.add_parser("keys").add_argument("username")
    d = sub.add_parser("delete-key")
    d.add_argument("username")
    d.add_argument("credential_id")
    sub.add_parser("test-email")
    sub.add_parser("lock-down")
    a = p.parse_args()

    kc = Admin()
    if a.cmd == "lock-down":
        lock_down(kc)
        return
    realm = a.realm
    if a.cmd == "test-email":
        # Keycloak sends to the admin who calls it, with the settings given.
        smtp = kc.call(realm, "GET", "")["smtpServer"]
        kc.call(realm, "POST", "/testSMTPConnection", smtp)
        print(f"test email sent ({realm}) to the signed-in admin's email address")
        return
    uid = kc.user_id(realm, a.username)
    if a.cmd == "enrol":
        q = urllib.parse.urlencode({"lifespan": ENROL_SECONDS})
        kc.call(realm, "PUT", f"/users/{uid}/execute-actions-email?{q}", ["webauthn-register-passwordless"])
        print(f"enrolment link sent to {a.username}'s email ({realm}); it expires in {ENROL_SECONDS // 60} minutes")
    elif a.cmd == "keys":
        for c in kc.call(realm, "GET", f"/users/{uid}/credentials"):
            print(c["id"], c["type"], c.get("userLabel", "-"), c.get("createdDate"))
    elif a.cmd == "delete-key":
        creds = {c["id"]: c for c in kc.call(realm, "GET", f"/users/{uid}/credentials")}
        if a.credential_id not in creds or creds[a.credential_id]["type"] != "webauthn-passwordless":
            sys.exit("no such passkey for this user")
        if len(creds) == 1:
            sys.exit("refused: this is the user's last passkey; enrol the spare first")
        kc.call(realm, "DELETE", f"/users/{uid}/credentials/{a.credential_id}")
        print(f"deleted passkey {a.credential_id} of {a.username} ({realm})")

if __name__ == "__main__":
    main()
