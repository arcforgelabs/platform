"""Initial enrollment for the Staff preview reader. No login or recovery operation.

The deployment owner supplies the separately delegated OpenBao session and
serializes this run. Never retry a partial installation automatically.
"""
import http.client
import json
import os
from pathlib import Path
import re
import ssl
import sys

HERE = Path(__file__).resolve().parent
NAME = "prod-forge-gateway-preview"
POLICY = "staff-preview-reader"
ACL = "sys/policies/acl/" + POLICY
PKI = "pki-machines/roles/" + NAME
CERT = "auth/cert/certs/" + NAME


class Stop(Exception):
    pass


def enroll(request, *, apply):
    marker = HERE / "staff-preview-enrollment"
    if marker.is_symlink() or marker.read_bytes() != (NAME + "\n").encode():
        raise Stop("missing or incorrect reviewed enrollment")
    policy = (HERE / (POLICY + ".hcl")).read_text()
    ca = request("GET", "pki-machines/cert/ca")["certificate"]
    if not ca.startswith("-----BEGIN CERTIFICATE-----"):
        raise Stop("machine CA missing")
    objects = {
        ACL: {"policy": policy},
        PKI: dict(allowed_domains=[NAME], allow_bare_domains=True, allow_subdomains=False,
                  allow_localhost=False, allow_ip_sans=False, enforce_hostnames=True,
                  server_flag=False, client_flag=True, key_type="ec", key_bits=256,
                  ttl=2592000, max_ttl=2592000),
        CERT: dict(display_name=NAME, certificate=ca, allowed_common_names=[NAME],
                   token_policies=[POLICY], token_no_default_policy=True,
                   token_ttl=3600, token_max_ttl=3600, token_explicit_max_ttl=3600),
    }
    for path in objects:
        if request("GET", path) is not None:
            raise Stop("existing entry requires reconciliation at " + path)
    if not apply:
        return
    for path, body in objects.items():
        if request("GET", path) is not None:
            raise Stop("changed entry at " + path)
        print("Starting " + path, flush=True)
        request("POST", path, body)
        actual = request("GET", path)
        for key, expected in body.items():
            value = actual.get(key)
            if key in ("certificate", "policy") and isinstance(value, str):
                value, expected = value.strip(), expected.strip()
            if value != expected or type(value) is not type(expected):
                raise Stop("readback differs for " + path + " field " + key)
        print("Verified " + path, flush=True)


def client(address, token, context):
    def request(method, path, body=None):
        conn = http.client.HTTPSConnection(address, timeout=15, context=context)
        try:
            conn.request(method, "/v1/" + path, None if body is None else json.dumps(body),
                         {"Content-Type": "application/json", "X-Vault-Token": token})
            response = conn.getresponse()
            raw = response.read(1048576)
            if method == "GET" and response.status == 404 and path in (ACL, PKI, CERT):
                if json.loads(raw).get("errors") == []:
                    return None
            if response.status not in (200, 204):
                raise Stop(f"{method} {path} returned {response.status}")
            if method == "GET":
                data = json.loads(raw)["data"]
                if not isinstance(data, dict):
                    raise Stop("invalid readback at " + path)
                return data
        finally:
            conn.close()
    return request


def main():
    address = os.environ.get("BAO_ADDR", "")
    token = os.environ.get("BAO_TOKEN", "")
    if (sys.argv[1:] not in (["check"], ["install"]) or not token or
            not re.fullmatch(r"https://prod-forge-openbao(?:-[2-5])?\.tail652898\.ts\.net:8200", address)):
        raise Stop("requires check or install, a production voter and delegated session")
    enroll(client(address.removeprefix("https://"), token, ssl.create_default_context()),
           apply=sys.argv[1] == "install")
    print("Staff preview " + sys.argv[1] + " complete")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        reason = str(error) if isinstance(error, Stop) else type(error).__name__
        sys.exit("Stopped. Reconcile before retry. " + reason)
