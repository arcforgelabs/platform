#!/usr/bin/env python3
"""Offline #1084 contract proof: fixed project, one-member deltas and custody.

Google HTTP and the installed SDK executable are external fixtures. No auth,
provider call, sudo, live configuration, broad suite or Crabbox is used.
"""
import contextlib
import copy
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

FILES = Path(__file__).resolve().parent.parent / "files"
loader = importlib.machinery.SourceFileLoader("workspace_owner", str(FILES / "platform-workspace-owner"))
w = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(w)
SHA = "a" * 40
BASE = {"version": 3, "etag": "original-etag", "auditConfigs": [{"service": "allServices", "auditLogConfigs": [{"logType": "ADMIN_READ"}]}],
        "bindings": [{"role": "roles/owner", "members": ["user:samuel@arcforge.au", "group:other-owners@arcforge.au"]},
                     {"role": "roles/compute.viewer", "members": ["user:samuel@arcforge.au"],
                      "condition": {"title": "keep", "expression": 'request.time < timestamp("2030-01-01T00:00:00Z")'}},
                     {"role": "roles/editor", "members": ["serviceAccount:gog@example.iam.gserviceaccount.com"]}]}


class Provider:
    """Resource Manager's external etag and policy-storage contract."""
    def __init__(self):
        self.policy = copy.deepcopy(BASE)
        self.org = "162490701549"
        self.permission = True
        self.oauth = True
        self.writes = []
        self.lose_reply = False
        self.unapplied = False
        self.calls = []

    def open(self, request, timeout):
        url = request.full_url
        if not url.startswith("https://cloudresourcemanager.googleapis.com/v1/projects/arcforge-workspace-mail:"):
            raise AssertionError("wrong target " + url)
        method = url.split(":")[-1]
        body = json.loads(request.data)
        self.calls.append((method, body))
        if method == "getAncestry":
            result = {"ancestor": [{"resourceId": {"type": "project", "id": "123"}},
                                   {"resourceId": {"type": "organization", "id": self.org}}]}
        elif method == "testIamPermissions":
            allowed = ({"resourcemanager.projects.setIamPolicy"} if self.permission else set())
            if self.oauth: allowed |= {"clientauthconfig.clients.list", "clientauthconfig.clients.get", "clientauthconfig.clients.update"}
            result = {"permissions": [p for p in body["permissions"] if p in allowed]}
        elif method == "getIamPolicy":
            if body != {"options": {"requestedPolicyVersion": 3}}:
                raise AssertionError("conditions could be lost")
            result = self.policy
        elif method == "setIamPolicy":
            pending = json.loads((w.STATE / "1084.json").read_text())
            if pending["status"] not in {"grant-pending", "remove-pending"}:
                raise AssertionError("write-ahead receipt missing")
            if body["updateMask"] != "bindings,etag" or body["policy"]["etag"] != self.policy["etag"]:
                raise AssertionError("missing concurrency guard")
            if self.unapplied:
                raise TimeoutError("synthetic request never applied")
            self.writes.append(copy.deepcopy(body["policy"]))
            self.policy = copy.deepcopy(body["policy"])
            self.policy["etag"] = "etag-" + str(len(self.writes))
            if self.lose_reply:
                raise TimeoutError("synthetic lost provider reply")
            result = self.policy
        else:
            raise AssertionError("unexpected provider operation")
        return contextlib.closing(io.BytesIO(json.dumps(result).encode()))


class Contracts(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.state = self.root / "state"
        self.state.mkdir(mode=0o700)
        for name, value in [("STATE", self.state), ("AUTH", self.root / "auth")]:
            change = patch.object(w, name, value)
            change.start()
            self.addCleanup(change.stop)
        self.journal = {"sha": SHA, "deploy": 1200, "project": "arcforge-workspace-mail", "status": "new"}
        self.provider = Provider()
        self.api = w.Google("synthetic-token")
        self.api.opener = self.provider

    def phase(self, phase):
        w.execute(phase, self.journal, self.api)

    def test_grant_independent_check_then_only_samuel_owner_removal(self):
        self.phase("grant")
        granted = copy.deepcopy(BASE)
        granted["bindings"][0]["members"].append("user:identity@arcforge.au")
        self.assertEqual(self.provider.writes, [granted])
        self.phase("check")
        self.assertEqual(len(self.provider.writes), 1)  # independent check is read-only
        self.phase("remove")
        removed = copy.deepcopy(granted)
        removed["etag"] = "etag-1"
        removed["bindings"][0]["members"].remove("user:samuel@arcforge.au")
        self.assertEqual(self.provider.writes, [granted, removed])
        self.assertEqual(self.journal["status"], "removed")
        self.assertEqual(self.provider.policy["bindings"][1:], BASE["bindings"][1:])
        self.assertEqual(self.provider.policy["auditConfigs"], BASE["auditConfigs"])
        self.assertEqual(w.read_journal(SHA, 1200)["status"], "removed")

    def test_refusals_never_expand_org_account_or_phase_authority(self):
        for fault in ["organization", "permission", "order", "etag", "samuel"]:
            with self.subTest(fault=fault):
                self.provider = Provider()
                self.api.opener = self.provider
                self.journal["status"] = "new"
                if fault == "organization": self.provider.org = "999"
                if fault == "permission": self.provider.permission = False
                if fault == "etag": self.provider.policy.pop("etag")
                if fault == "samuel": self.provider.policy["bindings"][0]["members"].remove("user:samuel@arcforge.au")
                with self.assertRaises(w.Refused): self.phase("remove" if fault == "order" else "grant")
                self.assertEqual(self.provider.writes, [])
                self.assertNotIn("setIamPolicy", [m for m, _ in self.provider.calls])

    def test_missing_effective_oauth_client_administration_keeps_samuel_owner(self):
        self.phase("grant")
        self.provider.oauth = False
        with self.assertRaises(w.Refused): self.phase("check")
        with self.assertRaises(w.Refused): self.phase("remove")
        self.provider.oauth = True
        self.phase("check")
        self.provider.oauth = False
        with self.assertRaises(w.Refused): self.phase("remove")
        self.assertEqual(len(self.provider.writes), 1)
        self.assertIn("user:samuel@arcforge.au", self.provider.policy["bindings"][0]["members"])

    def test_drift_after_check_cannot_be_adopted_or_overwritten(self):
        self.phase("grant")
        self.phase("check")
        self.provider.policy["bindings"][2]["members"].append("user:someone@arcforge.au")
        with self.assertRaises(w.Refused): self.phase("remove")
        self.assertEqual(len(self.provider.writes), 1)
        self.assertEqual(self.journal["status"], "checked")

    def test_lost_reply_is_durable_and_reconcile_never_repeats_write(self):
        for phase in ["grant", "remove"]:
            with self.subTest(phase=phase):
                self.provider = Provider()
                self.api.opener = self.provider
                self.journal = {"sha": SHA, "deploy": 1200, "project": "arcforge-workspace-mail", "status": "new"}
                if phase == "remove": self.phase("grant"); self.phase("check")
                before_count = len(self.provider.writes)
                self.provider.lose_reply = True
                with self.assertRaises(TimeoutError): self.phase(phase)
                self.assertEqual(w.read_journal(SHA, 1200)["status"], phase + "-pending")
                with self.assertRaises(w.Refused): self.phase(phase)
                self.phase("reconcile")
                self.assertEqual(len(self.provider.writes), before_count + 1)
                self.assertEqual(self.journal["status"], {"grant": "granted", "remove": "removed"}[phase])

    def test_reconcile_unapplied_removal_restores_checked_snapshot_without_retry(self):
        self.phase("grant")
        self.phase("check")
        self.provider.unapplied = True
        with self.assertRaises(TimeoutError): self.phase("remove")
        self.phase("reconcile")
        self.assertEqual(len(self.provider.writes), 1)
        self.assertEqual(self.journal["status"], "checked")
        self.provider.unapplied = False
        self.phase("remove")  # Only a later explicit phase can submit a write.
        self.assertEqual(len(self.provider.writes), 2)
        self.assertEqual(self.journal["status"], "removed")

    def test_reconcile_refuses_unrelated_effects_and_retains_original_binding(self):
        self.provider.lose_reply = True
        with self.assertRaises(TimeoutError): self.phase("grant")
        self.provider.policy["bindings"][1]["condition"]["title"] = "changed"
        with self.assertRaises(w.Refused): self.phase("reconcile")
        self.assertEqual(w.read_journal(SHA, 1200)["status"], "grant-pending")
        with self.assertRaises(w.Refused): w.read_journal("b" * 40, 1200)

    def test_wrong_arguments_refuse_before_installed_source_or_login(self):
        for argv in [[], ["grant", "main", "1084"], ["grant", SHA, "0"], ["remove", SHA.upper(), "1084"],
                     ["grant", SHA, "1084", "--project=other"], ["shell", SHA, "1084"]]:
            with self.subTest(argv=argv), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(w.main(argv), 1)

    def test_wrong_host_refuses_before_source_credentials_or_login(self):
        import types
        logs = io.StringIO()
        with patch.object(w.os, "geteuid", return_value=0), patch.object(w.os, "uname", return_value=types.SimpleNamespace(nodename="workstation-01")), contextlib.redirect_stderr(logs):
            self.assertEqual(w.main(["grant", SHA, "1200"]), 1)
        self.assertIn("limited to prod-forge-gateway", logs.getvalue())
        self.assertFalse((w.STATE / "1084.json").exists())

    def sdk_fixture(self, fail_revoke=False):
        path = self.root / "gcloud"
        path.write_text('''#!/usr/bin/python3
import sys,json,os
assert set(os.environ) <= {"PATH","LANG","HOME","CLOUDSDK_CONFIG","CLOUDSDK_CORE_DISABLE_FILE_LOGGING","CLOUDSDK_CORE_DISABLE_USAGE_REPORTING","CLOUDSDK_COMPONENT_MANAGER_DISABLE_UPDATE_CHECK","CLOUDSDK_PYTHON","LC_CTYPE"}
assert os.environ["CLOUDSDK_CONFIG"].endswith("/auth/config")
if sys.argv[1:3] == ["auth","list"]: print(json.dumps([{"account":"identity@arcforge.au","status":"ACTIVE"}]))
elif sys.argv[1:3] == ["auth","revoke"]: sys.exit(FAIL_REVOKE)
else: sys.exit(3)
'''.replace("FAIL_REVOKE", str(int(fail_revoke))))
        path.chmod(0o700)
        return path

    def test_transient_custody_cleanup_on_failure_and_cancel(self):
        for fail_revoke in [False, True]:
            with self.subTest(fail_revoke=fail_revoke), patch.object(w, "SDK", str(self.sdk_fixture(fail_revoke))):
                with self.assertRaises(w.Refused if fail_revoke else RuntimeError):
                    with w.session(self.journal):
                        (w.AUTH / "config").mkdir(mode=0o700)
                        (w.AUTH / "config/credentials.db").write_text("synthetic credential")
                        raise RuntimeError("synthetic cancellation")
                self.assertFalse(w.AUTH.exists())
                self.assertEqual(self.journal["cleanup"], "remote-revocation-unconfirmed" if fail_revoke else "revoked")
        w.private_dir(w.AUTH)
        with self.assertRaises(w.Refused):
            with w.session(self.journal): self.fail("orphan custody admitted")
        with patch.object(w, "SDK", str(self.sdk_fixture())): w.cleanup(self.journal)
        self.assertFalse(w.AUTH.exists())
        self.assertEqual(self.journal["status"], "new")

    def test_deploy_is_separate_open_and_exactly_source_bound(self):
        body = "Workspace owner cut: project=arcforge-workspace-mail source=" + SHA + " step=1084\n"
        body += "\n".join("platform-tofu workspace-owner " + phase + " " + SHA + " 1200" for phase in ["grant", "check", "remove"])
        issue = {"title": "Deploy: Workspace owner correction", "labels": [{"name": "deploy"}], "body": body, "state": "open"}
        w.validate_deploy(issue, SHA, 1200, "grant")
        for field, value in [("labels", [{"name": "step"}]), ("state", "closed"), ("body", body.replace(SHA, "b" * 40)),
                             ("body", body.replace("arcforge-workspace-mail", "arcforge-staff-keycloak")), ("body", body.replace("check", "plan"))]:
            with self.subTest(field=field, value=value), self.assertRaises(w.Refused):
                w.validate_deploy({**issue, field: value}, SHA, 1200, "grant")

    def login_fixture(self, account="identity@arcforge.au", port=8085, deny=False):
        path = self.root / "gcloud-login"
        path.write_text('''#!/usr/bin/python3
import sys,json,os
from pathlib import Path
config=Path(os.environ["CLOUDSDK_CONFIG"])
if sys.argv[1:3] == ["auth","login"]:
    assert sys.argv[3:] == ["identity@arcforge.au","--force","--launch-browser"]
    assert sys.stdin.read() == ""  # no secret-input route, even to the SDK
    print("https://accounts.google.com/o/oauth2/auth?state=synthetic-private-link&redirect_uri=http%3A%2F%2Flocalhost%3APORT%2F", flush=True)
    with open(config.parent/"callback", "rb") as callback: callback.read(1)
    if DENY: sys.exit(5)
    config.mkdir(mode=0o700)
    (config/"credentials.db").write_text("synthetic private credential")
elif sys.argv[1:3] == ["auth","list"]: print(json.dumps([{"account":ACCOUNT,"status":"ACTIVE"}]))
elif sys.argv[1:3] == ["auth","print-access-token"]: print("synthetic-private-token")
elif sys.argv[1:3] == ["auth","revoke"]: pass
else: sys.exit(3)
'''.replace("ACCOUNT", repr(account)).replace("PORT", str(port)).replace("DENY", repr(deny)))
        path.chmod(0o700)
        return path

    def test_official_sdk_loopback_login_account_gate_and_private_output(self):
        import pty
        import select
        import threading
        for account, deny in [("identity@arcforge.au", False), ("wrong@arcforge.au", False), ("identity@arcforge.au", True)]:
            with self.subTest(account=account, deny=deny):
                master, slave = pty.openpty()
                private_output = bytearray()
                errors = []
                def human():
                    try:
                        while b"redirect_uri=" not in private_output:
                            if not select.select([master], [], [], 5)[0]:
                                raise AssertionError("private sign-in link did not arrive")
                            private_output.extend(os.read(master, 8192))
                        with open(w.AUTH / "callback", "wb") as callback: callback.write(b"1")
                    except BaseException as error:
                        errors.append(error)
                thread = threading.Thread(target=human, daemon=True)
                logs = io.StringIO()
                try:
                    with patch.object(w, "SDK", str(self.login_fixture(account, deny=deny))), contextlib.redirect_stdout(logs), contextlib.redirect_stderr(logs):
                        with w.session(self.journal):
                            os.mkfifo(w.AUTH / "callback", 0o600)
                            thread.start()
                            if account != "identity@arcforge.au" or deny:
                                with self.assertRaises(w.Refused): w.login(slave, self.journal)
                            else:
                                self.assertEqual(w.login(slave, self.journal), "synthetic-private-token")
                    thread.join(6)
                    self.assertFalse(thread.is_alive())
                    self.assertEqual(errors, [])
                    while select.select([master], [], [], 0)[0]: private_output.extend(os.read(master, 8192))
                    self.assertIn(b"accounts.google.com", private_output)
                    self.assertNotIn(b"synthetic-private-token", private_output)
                    self.assertNotIn("synthetic-private", logs.getvalue())
                    self.assertFalse(w.AUTH.exists())
                finally:
                    os.close(master)
                    os.close(slave)

    def test_sdk_port_fallback_never_publishes_link_or_accepts_code_paste(self):
        import pty
        import select
        master, slave = pty.openpty()
        try:
            with patch.object(w, "SDK", str(self.login_fixture(port=8086))):
                with w.session(self.journal):
                    os.mkfifo(w.AUTH / "callback", 0o600)
                    with self.assertRaises(w.Refused): w.login(slave, self.journal)
            self.assertFalse(select.select([master], [], [], 0)[0])
            self.assertFalse(w.AUTH.exists())
        finally:
            os.close(master)
            os.close(slave)


if __name__ == "__main__":
    unittest.main()
