#!/usr/bin/env python3
"""Real Keycloak 26.8.1 account-API regression. Synthetic loopback only.

KEYCLOAK_HOME, JAVA_HOME and TOFU must name existing pinned installations.
Copies the distribution into an isolated temporary directory; never starts or
changes a host service. No production credential, browser or provider is used.
"""
import base64
import copy
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def request(url, method="GET", body=None, token=None, form=False):
    headers = {}
    if body is not None:
        body = urllib.parse.urlencode(body).encode() if form else json.dumps(body).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        with HTTP.open(urllib.request.Request(url, body, headers, method=method), timeout=10) as response:
            data = response.read()
            return response.status, json.loads(data) if data else None
    except urllib.error.HTTPError as error:
        return error.code, None  # Never log a token/error body.


def main():
    kc = Path(os.environ["KEYCLOAK_HOME"])
    tofu = os.environ["TOFU"]
    assert "26.8.1" in kc.name, "Use the approved pinned Keycloak distribution"
    with tempfile.TemporaryDirectory(prefix="platform-profile-") as tmp:
        work = Path(tmp)
        runtime = work / "keycloak-26.8.1"
        shutil.copytree(kc, runtime, ignore=shutil.ignore_patterns("data", "log", "logs"))
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        password = secrets.token_urlsafe(32)
        env = {key: os.environ[key] for key in ("PATH", "JAVA_HOME", "HOME") if key in os.environ}
        env.update(KC_BOOTSTRAP_ADMIN_USERNAME="synthetic-admin",
                   KC_BOOTSTRAP_ADMIN_PASSWORD=password, JAVA_OPTS_KC_HEAP="-Xms128m -Xmx384m",
                   JAVA_OPTS_APPEND="-XX:ActiveProcessorCount=2")
        with (work / "server.log").open("w") as log:
            server = subprocess.Popen([str(runtime / "bin/kc.sh"), "start-dev", "--http-host=127.0.0.1",
                f"--http-port={port}", f"--hostname={url}", "--cache=local"],
                env=env, stdout=log, stderr=subprocess.STDOUT)
            try:
                deadline = time.monotonic() + 90
                while True:
                    assert server.poll() is None, "Keycloak exited during startup"
                    try:
                        if request(url + "/realms/master/.well-known/openid-configuration")[0] == 200:
                            break
                    except OSError:
                        pass
                    assert time.monotonic() < deadline, "Keycloak startup exceeded 90 seconds: " + (work / "server.log").read_text()[-3000:]
                    time.sleep(0.3)  # Release-only process readiness, not a policy clock.
                status, auth = request(url + "/realms/master/protocol/openid-connect/token", "POST", {
                    "grant_type": "password", "client_id": "admin-cli", "username": "synthetic-admin",
                    "password": password}, form=True)
                assert status == 200, "Synthetic admin login failed"
                admin = auth["access_token"]
                api = url + "/admin/realms/arcforge"
                assert request(url + "/admin/realms", "POST", {"realm": "arcforge", "enabled": True,
                    "verifyEmail": True, "resetPasswordAllowed": True}, admin)[0] == 201
                assert request(api + "/clients", "POST", {"clientId": "profile-proof", "publicClient": True,
                    "directAccessGrantsEnabled": True, "standardFlowEnabled": False}, admin)[0] == 201
                # Capture actual stock rules and existing synthetic extensions.
                status, baseline = request(api + "/users/profile", token=admin)
                assert status == 200
                baseline["attributes"].append({
                    "name": "syntheticDepartment", "displayName": "Department",
                    "group": "synthetic-metadata", "multivalued": True,
                    "permissions": {"view": ["admin", "user"], "edit": ["admin"]},
                    "validations": {"length": {"max": 90}},
                    "annotations": {"inputType": "textarea", "inputTypePlaceholder": "Synthetic"},
                })
                baseline["groups"].append({
                    "name": "synthetic-metadata", "displayHeader": "Synthetic metadata",
                    "displayDescription": "Existing extension, not a new identity grant",
                    "annotations": {"synthetic": {"nested": "retained"}},
                })
                baseline["attributes"][0]["annotations"] = {"synthetic": {"nested": "retained"}}
                baseline["unmanagedAttributePolicy"] = "ADMIN_EDIT"
                assert request(api + "/users/profile", "PUT", baseline, admin)[0] == 200
                _, baseline = request(api + "/users/profile", token=admin)
                original = "synthetic@example.com"
                target = "preallowed@example.com"
                user = {"username": "synthetic", "email": original, "emailVerified": True,
                        "firstName": "Synthetic", "lastName": "User", "enabled": True,
                        "credentials": [{"type": "password", "value": password, "temporary": False}]}
                assert request(api + "/users", "POST", user, admin)[0] == 201
                _, users = request(api + "/users?username=synthetic&exact=true", token=admin)
                uid = users[0]["id"]

                def login():
                    status, result = request(url + "/realms/arcforge/protocol/openid-connect/token", "POST", {
                        "grant_type": "password", "client_id": "profile-proof", "username": "synthetic",
                        "password": password}, form=True)
                    assert status == 200, "Synthetic user login failed"
                    return result["access_token"]

                # Real negative control: default stock ownership admits the edit.
                token = login()
                payload = {"username": "synthetic", "email": target, "firstName": "Synthetic", "lastName": "User"}
                status, _ = request(url + "/realms/arcforge/account", "POST", payload, token)
                _, observed = request(api + "/users/" + uid, token=admin)
                assert status == 204 and observed["email"] == target and not observed["emailVerified"], "Baseline did not reproduce email edit"
                print("RED: stock account API changed email to a pre-allowlisted unused address, unverified")
                assert request(api + "/users/" + uid, "PUT", {"email": original, "emailVerified": True}, admin)[0] == 204

                harness = work / "tofu"
                harness.mkdir()
                (harness / "profile.tf").write_bytes((ROOT / "tofu/keycloak/profile.tf").read_bytes())
                (harness / "main.tf").write_text('''terraform {
  required_providers { keycloak = { source = "keycloak/keycloak", version = "5.10.0" } }
}
provider "keycloak" {}
resource "keycloak_realm" "arcforge" {
  realm = "arcforge"
  enabled = true
  verify_email = true
  reset_password_allowed = true
}
''')
                (harness / ".terraform.lock.hcl").write_bytes((ROOT / "tofu/keycloak/.terraform.lock.hcl").read_bytes())
                (harness / ".terraform").symlink_to(ROOT / "tofu/keycloak/.terraform", target_is_directory=True)
                tenv = dict(env, KEYCLOAK_URL=url, KEYCLOAK_REALM="master", KEYCLOAK_CLIENT_ID="admin-cli",
                            KEYCLOAK_USER="synthetic-admin", KEYCLOAK_PASSWORD=password)
                tenv["TF_VAR_application_user_profile_json"] = json.dumps(baseline)
                for args in [["import", "keycloak_realm.arcforge", "arcforge"], ["apply", "-auto-approve", "-input=false"]]:
                    result = subprocess.run([tofu, "-chdir=" + str(harness), *args], env=tenv,
                                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=45)
                    assert result.returncode == 0, "Local OpenTofu profile application failed: " + result.stdout.decode()[-2000:]
                def preserved_profile():
                    _, actual = request(api + "/users/profile", token=admin)
                    expected = copy.deepcopy(baseline)
                    for attribute in expected["attributes"]:
                        if attribute["name"] in ("email", "username"):
                            attribute["permissions"]["edit"] = ["admin"]
                    # The provider normalizes validator numbers to strings
                    # and groups to a set; neither changes their meaning.
                    def canonical(profile):
                        profile = copy.deepcopy(profile)
                        profile["groups"] = sorted(profile.get("groups", []), key=lambda g: g["name"])
                        for attribute in profile["attributes"]:
                            for config in attribute.get("validations", {}).values():
                                for key, value in config.items():
                                    if isinstance(value, (int, float, bool)):
                                        config[key] = str(value).lower()
                        return profile
                    assert canonical(actual) == canonical(expected), "Provider PUT lost adopted profile defaults or extensions"

                preserved_profile()
                print("GREEN: stock rules, metadata group, extra attribute/group and nested annotations preserved; only identity edit permissions changed")
                token = login()
                status, _ = request(url + "/realms/arcforge/account", "POST", payload, token)
                _, observed = request(api + "/users/" + uid, token=admin)
                assert status in (204, 400, 403) and observed["email"] == original and observed["emailVerified"], "Protected identity changed"
                # Existing token and fresh authentication both retain the owner.
                claims = json.loads(base64.urlsafe_b64decode(login().split(".")[1] + "=="))
                assert claims.get("email") == original and claims.get("email_verified") is True
                print("GREEN: unchanged production profile applied by pinned provider; account edit cannot change email; fresh token retains verified owner")

                # Exercise the declarative enrollment/revocation owner itself,
                # including immutable subject and Keycloak-owned verification.
                (harness / "staff.tf").write_bytes((ROOT / "tofu/keycloak/staff.tf").read_bytes())
                roster = {"staff@arcforge.au": {"first_name": "Synthetic", "last_name": "Staff", "enabled": True}}

                def apply_staff():
                    tenv["TF_VAR_application_staff"] = json.dumps(roster)
                    result = subprocess.run([tofu, "-chdir=" + str(harness), "apply", "-auto-approve", "-input=false"],
                                            env=tenv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=45)
                    assert result.returncode == 0, "Local roster apply failed"

                apply_staff()
                _, staff = request(api + "/users?username=staff%40arcforge.au&exact=true", token=admin)
                staff_id = staff[0]["id"]
                assert staff[0]["enabled"] and not staff[0]["emailVerified"]
                _, credentials = request(api + "/users/" + staff_id + "/credentials", token=admin)
                assert credentials == [], "Operator must not install a staff password"
                assert request(api + "/users/" + staff_id, "PUT", {"emailVerified": True, "requiredActions": []}, admin)[0] == 204
                apply_staff()
                _, person = request(api + "/users/" + staff_id, token=admin)
                assert person["emailVerified"] and person["requiredActions"] == [], "Apply reset completed enrollment"
                roster["staff@arcforge.au"]["enabled"] = False
                apply_staff()
                _, person = request(api + "/users/" + staff_id, token=admin)
                assert person["id"] == staff_id and not person["enabled"], "Revoke replaced or failed to disable subject"
                tenv["TF_VAR_application_staff"] = "{}"
                result = subprocess.run([tofu, "-chdir=" + str(harness), "plan", "-input=false"], env=tenv,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=45)
                assert result.returncode != 0 and b"prevent_destroy" in result.stdout, "Deleting roster entry must refuse subject destruction"
                print("GREEN: real declarative enrollment has no credentials; repeat apply preserves verification; revoke retains disabled UUID; deletion fails closed")

                (harness / "management.tf").write_bytes((ROOT / "tofu/keycloak/management.tf").read_bytes())
                apply_staff()
                # The managed client is evaluated by actual Keycloak, not mock
                # provider role names. Keep its secret/token transient.
                status, auth = request(url + "/realms/master/protocol/openid-connect/token", "POST", {
                    "grant_type": "password", "client_id": "admin-cli", "username": "synthetic-admin",
                    "password": password}, form=True)
                assert status == 200
                admin = auth['access_token']
                _, clients = request(api + "/clients?clientId=platform-management", token=admin)
                _, credential = request(api + "/clients/" + clients[0]['id'] + "/client-secret", token=admin)
                status, managed = request(url + "/realms/arcforge/protocol/openid-connect/token", "POST", {
                    "grant_type": "client_credentials", "client_id": "platform-management",
                    "client_secret": credential['value']}, form=True)
                assert status == 200, "Managed service-client authentication failed"
                mt = managed['access_token']
                assert request(api, token=mt)[0] == 200
                status, event_config = request(api + "/events/config", token=mt)
                assert status == 200, "Durable management cannot read its owned audit configuration"
                assert request(api + "/events/config", "PUT", event_config, mt)[0] == 204, "Durable management cannot write its owned audit configuration"
                assert request(url + "/admin/realms/master", token=mt)[0] == 403, "Durable client crossed into master"
                assert request(url + "/admin/realms", "POST", {"realm": "forbidden"}, mt)[0] == 403, "Durable client created another realm"
                preserved_profile()
                print("GREEN: durable realm client authenticates and manages owned audit policy; master access and realm creation denied")
            finally:
                server.terminate()
                try:
                    server.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)
                print("CLEANUP: isolated Keycloak stopped; temporary synthetic state removed")


if __name__ == "__main__":
    main()
