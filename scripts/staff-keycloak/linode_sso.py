#!/usr/bin/env python3
"""Linode (Akamai Cloud) single sign-on through the staff Keycloak: step D.

Every write here changes who can sign in to Cloud Manager. Each one needs
Samuel's go on its own decision card first (platform#182, handover section
3), and the card goes in --go. Run from prod-forge-gateway only.

    linode_sso.py status
    linode_sso.py create   --certs certs.json --go <card>
    linode_sso.py include  [<username>...]  --go <card>   # none: empty list
    linode_sso.py exclude  <username>...  --go <card>
    linode_sso.py enforce  --emergency-proven <username>... --go <card>
    linode_sso.py rollback --go <card>          # enforce false
    linode_sso.py add-cert --certs certs.json --go <card>

status    Reads the IDP configuration, its users and certificates, and the
          Linode users (username, email, restricted). Checks every realm
          staff email against a Linode user. Read only.
create    Makes the IDP configuration with enabled true and enforce false:
          nothing changes for anyone until `include`. Prints the new id.
include   Sets the SSO-required users (replaces the list). Samuel's own
          username only, to test.
exclude   Sets the SSO user exceptions (replaces the list): the emergency
          users.
enforce   Sets enforce true. Refused unless every --emergency-proven user is
          in the exception list: an emergency user must have signed in first.
rollback  Sets enforce false. Use it from an emergency user if Keycloak or
          Tailscale is down.
add-cert  Adds the highest-priority Keycloak certificate. Do this BEFORE the
          new key signs (tofu/staff-keycloak README, Rotate the signing key).

certs.json is `tofu -chdir=tofu/staff-keycloak output -json
saml_signing_certificates` (public certificates only).

The token is a short-lived personal access token with account read/write,
in --token-file (root 0600). It is never printed and never in argv. Revoke
it when the step is done. Standard library only.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

API = "https://api.linode.com/v4"
TOKEN_FILE = "/etc/arcforge/secrets/platform/linode-sso.token"
KC = "https://prod-staff-keycloak.tail652898.ts.net:8443/realms/staff"
LABEL = "staff-keycloak"
STAFF_EMAILS = {"samuel@arcforge.au"}  # tofu/staff-keycloak/staff.auto.tfvars


class Linode:
    def __init__(self, token_file: str) -> None:
        st = os.stat(token_file)
        if st.st_mode & 0o077:
            sys.exit(f"{token_file} must be 0600")
        with open(token_file) as f:
            self.token = f.read().strip()

    def call(self, method, path, payload=None):
        body = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(API + path, data=body, method=method, headers={
            "Authorization": "Bearer " + self.token, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
        except urllib.error.HTTPError as e:
            sys.exit(f"{method} {path}: HTTP {e.code} {e.read()[:400].decode(errors='replace')}")
        return json.loads(data) if data else None

    def pages(self, path):
        out, page = [], 1
        while True:
            r = self.call("GET", f"{path}?page={page}&page_size=100")
            out += r["data"]
            if page >= r.get("pages", 1):
                return out
            page += 1

    def usernames(self, cfg_id, which):
        # GET answers {"data": [{"id": "<username>", ...}]}; PUT takes {"usernames": [...]}.
        return [u["id"] for u in self.pages(f"/iam/idp-configs/{cfg_id}/{which}")]

    def config(self):
        cfgs = self.pages("/iam/idp-configs")
        if len(cfgs) > 1:
            sys.exit("more than one IDP configuration; Linode allows one")
        return cfgs[0] if cfgs else None


def top_cert(path: str) -> str:
    with open(path) as f:
        certs = json.load(f)
    active = [c for c in certs.values() if c["status"] == "ACTIVE"]
    if not active:
        sys.exit("no ACTIVE certificate in " + path)
    return max(active, key=lambda c: c["priority"])["certificate"]


def say(change: str, go: str) -> None:
    # One line for the Deploy record: what, and whose go.
    print(f"change: {change}; go: {go}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--token-file", default=TOKEN_FILE)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    for name in ("create", "add-cert"):
        s = sub.add_parser(name)
        s.add_argument("--certs", required=True)
        s.add_argument("--go", required=True)
    for name in ("include", "exclude"):
        s = sub.add_parser(name)
        # No usernames empties the list: the undo for include (README row 3).
        s.add_argument("usernames", nargs="*")
        s.add_argument("--go", required=True)
    s = sub.add_parser("enforce")
    s.add_argument("--emergency-proven", nargs="+", required=True)
    s.add_argument("--go", required=True)
    sub.add_parser("rollback").add_argument("--go", required=True)
    a = p.parse_args()

    ln = Linode(a.token_file)
    cfg = ln.config()

    if a.cmd == "status":
        users = ln.pages("/account/users")
        emails = {u["email"].lower(): u["username"] for u in users}
        for u in users:
            print("user", u["username"], u["email"], "restricted" if u["restricted"] else "unrestricted")
        for e in sorted(STAFF_EMAILS):
            print("staff email", e, "->", emails.get(e, "NO LINODE USER WITH THIS EMAIL"))
        if not cfg:
            print("idp config: none")
            return
        i = cfg["id"]
        print("idp config", i, "label", cfg["label"], "enabled", cfg["enabled"], "enforce", cfg["enforce"])
        print("  entity_id", cfg["saml"]["entity_id"], "idp_url", cfg["saml"]["idp_url"],
              "identity_element", cfg["saml"]["identity_element"])
        print("  included", ln.usernames(i, "users-included"))
        print("  excluded", ln.usernames(i, "users-excluded"))
        print("  certificates", len(ln.pages(f"/iam/idp-configs/{i}/certificates")))
        return

    if a.cmd == "create":
        if cfg:
            sys.exit(f"an IDP configuration exists already (id {cfg['id']})")
        body = {
            "label": LABEL,
            "enabled": True,
            "enforce": False,
            "saml": {
                "entity_id": KC,
                "idp_url": KC + "/protocol/saml",
                "identity_element": "name_id",
                "public_certificates": [{"certificate": top_cert(a.certs)}],
            },
        }
        say("create IDP configuration, enabled true, enforce false", a.go)
        r = ln.call("POST", "/iam/idp-configs", body)
        print("idp config id", r["id"])
        return

    if not cfg:
        sys.exit("no IDP configuration yet: run create first")
    i = cfg["id"]

    if a.cmd == "add-cert":
        say("add the top Keycloak certificate", a.go)
        ln.call("POST", f"/iam/idp-configs/{i}/certificates", {"certificate": top_cert(a.certs)})
    elif a.cmd in ("include", "exclude"):
        which = "users-included" if a.cmd == "include" else "users-excluded"
        say(f"{which} = {a.usernames}", a.go)
        ln.call("PUT", f"/iam/idp-configs/{i}/{which}", {"usernames": a.usernames})
    elif a.cmd == "enforce":
        excluded = set(ln.usernames(i, "users-excluded"))
        missing = [u for u in a.emergency_proven if u not in excluded]
        if missing or not excluded:
            sys.exit(f"refused: emergency users {missing or '(none)'} are not SSO exceptions")
        say("enforce true", a.go)
        ln.call("PUT", f"/iam/idp-configs/{i}", {"enforce": True})
    elif a.cmd == "rollback":
        say("enforce false", a.go)
        ln.call("PUT", f"/iam/idp-configs/{i}", {"enforce": False})
    print("done")


if __name__ == "__main__":
    main()
