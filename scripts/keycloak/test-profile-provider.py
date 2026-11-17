#!/usr/bin/env python3
"""Exact profile.tf + real pinned provider PUT, synthetic loopback API only.

Requires TOFU (or PATH tofu) and tofu/keycloak initialized -backend=false.
No live Keycloak, backend, credential, external provider API or host mutation.
"""
import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("compatibility", Path(__file__).with_name("profile-compatibility.py"))
compatibility = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compatibility)


def main():
    stock = json.loads((ROOT / "tofu/keycloak/tests/fixtures/keycloak-26.8.1-user-profile.json").read_text())
    received = []
    unexpected = []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass
        def reply(self, value):
            payload = json.dumps(value).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            if self.path == "/realms/master/protocol/openid-connect/token":
                self.reply({"access_token": "synthetic-only", "expires_in": 300, "token_type": "Bearer"})
            else:
                unexpected.append(self.path)
                self.send_error(404)
        def do_GET(self):
            if self.path == "/admin/serverinfo":
                self.reply({"systemInfo": {"version": "26.8.1"}})
            elif self.path == "/admin/realms/arcforge/users/profile":
                self.reply(received[-1] if received else stock)
            else:
                unexpected.append(self.path)
                self.send_error(404)
        def body(self):
            if self.headers.get("Transfer-Encoding") == "chunked":
                chunks = []
                while True:
                    size = int(self.rfile.readline().strip(), 16)
                    if size == 0:
                        self.rfile.readline()
                        return b"".join(chunks)
                    chunks.append(self.rfile.read(size))
                    assert self.rfile.read(2) == b"\r\n"
            return self.rfile.read(int(self.headers["Content-Length"]))
        def do_PUT(self):
            if self.path == "/admin/realms/arcforge/users/profile":
                received.append(json.loads(self.body()))
                self.reply(received[-1])
            else:
                unexpected.append(self.path)
                self.send_error(404)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with tempfile.TemporaryDirectory(prefix="profile-provider-") as tmp:
            work = Path(tmp)
            # Exact production profile.tf, with ONLY its realm reference replaced
            # by the same literal. No realm resource or remote backend in proof.
            source = (ROOT / "tofu/keycloak/profile.tf").read_text()
            assert source.count("keycloak_realm.arcforge.id") == 1
            (work / "profile.tf").write_text(source.replace("keycloak_realm.arcforge.id", '"arcforge"'))
            (work / "main.tf").write_text('''terraform {
  required_providers { keycloak = { source = "keycloak/keycloak", version = "5.10.0" } }
}
provider "keycloak" {}
''')
            (work / ".terraform.lock.hcl").write_bytes((ROOT / "tofu/keycloak/.terraform.lock.hcl").read_bytes())
            (work / ".terraform").symlink_to(ROOT / "tofu/keycloak/.terraform", target_is_directory=True)
            env = {key: os.environ[key] for key in ("PATH", "HOME", "TF_PLUGIN_CACHE_DIR") if key in os.environ}
            env.update(KEYCLOAK_URL="http://127.0.0.1:" + str(server.server_port), KEYCLOAK_REALM="master",
                       KEYCLOAK_CLIENT_ID="synthetic", KEYCLOAK_CLIENT_SECRET="synthetic-only", NO_PROXY="127.0.0.1")
            extended = copy.deepcopy(stock)
            extended["attributes"].append({"name": "synthetic-private-name", "displayName": "Synthetic", "defaultValue": "Synthetic",
                "multivalued": True, "group": "synthetic-group", "permissions": {"view": ["admin"], "edit": ["admin"]},
                "required": {"roles": ["user"], "scopes": ["scope-b", "scope-a"]}, "selector": {"scopes": ["scope-b", "scope-a"]},
                "validations": {"synthetic": {"integer": 17, "boolean": True, "string": "literal", "array": ["one", "two"]}},
                "annotations": {"synthetic": {"nested": {"array": [True, None, 7]}}, "literal": "text"}})
            extended["groups"].append({"name": "synthetic-group", "displayHeader": "Header", "displayDescription": "Description",
                "annotations": {"nested": {"array": [False, None, 9]}, "literal": "text"}})
            extended["unmanagedAttributePolicy"] = "ADMIN_EDIT"
            for profile in (stock, extended):
                env["TF_VAR_application_user_profile_json"] = json.dumps(profile)
                result = subprocess.run([os.environ.get("TOFU", "tofu"), "-chdir=" + tmp, "apply", "-auto-approve", "-input=false", "-no-color"],
                                        env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=45)
                assert result.returncode == 0, result.stdout.decode()[-4000:]
                expected, _ = compatibility.representation(profile, protect=True)
                # Normalize ONLY documented set ordering; every other wire field
                # is compared, not reconstructed by the codec under test.
                actual = copy.deepcopy(received[-1])
                actual["groups"] = sorted(actual.get("groups", []), key=lambda group: group["name"])
                for attr in actual["attributes"]:
                    for values in (attr["permissions"], attr.get("required", {}), attr.get("selector", {})):
                        for name in values:
                            values[name].sort()
                assert actual == expected, "real 5.10.0 PUT differs from compatibility representation"
                # Independent preservation oracle: start from the ENTIRE input,
                # permit only the two edit restrictions and documented scalars/sets.
                retained = copy.deepcopy(profile)
                retained["groups"].sort(key=lambda group: group["name"])
                for attr in retained["attributes"]:
                    if attr["name"] in ("username", "email"):
                        attr["permissions"]["edit"] = ["admin"]
                    if attr["name"] in ("firstName", "lastName"):
                        attr.pop("required", None)
                    for values in (attr["permissions"], attr.get("required", {}), attr.get("selector", {})):
                        for name in values:
                            values[name].sort()
                    for config in attr.get("validations", {}).values():
                        for key, value in config.items():
                            if type(value) in (int, bool):
                                config[key] = str(value).lower()
                assert actual == retained, "real PUT lost or changed full baseline outside allowed normalizations"
            empty_permissions = copy.deepcopy(extended)
            empty_permissions["attributes"][-1]["permissions"] = {"view": [], "edit": []}
            try:
                compatibility.representation(empty_permissions)
            except compatibility.Unsupported as error:
                assert str(error) == "unsupported-empty-permissions"
            else:
                raise AssertionError("codec certified double-empty permissions")
            # A nonempty-view / empty-edit control is supported without widening.
            empty_edit = copy.deepcopy(extended)
            empty_edit["attributes"][-1]["permissions"]["edit"] = []
            env["TF_VAR_application_user_profile_json"] = json.dumps(empty_edit)
            result = subprocess.run([os.environ.get("TOFU", "tofu"), "-chdir=" + tmp, "apply", "-auto-approve", "-input=false", "-no-color"],
                                    env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=45)
            assert result.returncode == 0, result.stdout.decode()[-4000:]
            assert received[-1]["attributes"][-1]["permissions"] == {"view": ["admin"], "edit": []}
            decomposed = copy.deepcopy(extended)
            decomposed["attributes"][-1]["name"] = "cafe\u0301"
            try:
                compatibility.representation(decomposed)
            except compatibility.Unsupported as error:
                assert str(error) == "unsupported-non-nfc-string"
            else:
                raise AssertionError("codec certified a non-NFC identity")
            # Real negative control: exact production config/provider silently
            # normalizes the identity; our gate must refuse before delivery.
            env["TF_VAR_application_user_profile_json"] = json.dumps(decomposed)
            result = subprocess.run([os.environ.get("TOFU", "tofu"), "-chdir=" + tmp, "apply", "-auto-approve", "-input=false", "-no-color"],
                                    env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=45)
            assert result.returncode == 0, result.stdout.decode()[-4000:]
            assert received[-1]["attributes"][-1]["name"] == "caf\u00e9", "negative control did not reproduce NFC rename"
            print("PASS: non-NFC identity refused by gate; real provider PUT negative control renames it")
            assert not unexpected, "unexpected provider routes: " + str(unexpected)
            print("PASS: exact profile.tf + real provider 5.10.0 emitted complete stock/extended PUT, only two protected edit permissions, optional first/last name + documented normalizations")
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == "__main__":
    main()
