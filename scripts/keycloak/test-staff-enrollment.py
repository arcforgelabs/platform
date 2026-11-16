#!/usr/bin/env python3
"""Offline protocol-boundary proof of the fixed public staff operations.

No network, real credentials, or mail. Fixture tools exercise the real shell
entry point; the installed wrapper's separate suite owns main-SHA admission.
"""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SUBJECT = "12345678-1234-1234-1234-123456789abc"
EMAIL = "person@arcforge.au"

# Test-only process/HTTP fixtures reject every unrecognized operation.
# Keep non-HTTP tools in shell: this suite exercises many fresh shell runs.
LOCAL_TOOL = r'''#!/usr/bin/env bash
set -eu
tool="${0##*/}"
jq -cn --arg tool "$tool" --args '{tool:$tool,args:$ARGS.positional}' -- "$@" >>"$FIXTURE/calls.jsonl"
case "$tool:$*" in
  id:-u) echo 0 ;;
  bao:status*) echo '{"initialized":true,"sealed":false}' ;;
  bao:login*) echo fixture-bao-token ;;
  'bao:token revoke -self') ;;
  'bao:kv get -mount=secret keycloak-customer/management-client' | \
  'bao:kv get -mount=secret -field=secret keycloak-customer/management-client')
    jq -e '.custody != false' "$FIXTURE/fixture.json" >/dev/null || exit 2
    if [[ "$*" == *-field=secret* ]]; then echo fixture-client-secret; else echo '{}'; fi ;;
  'platform-tofu:tofu '* )
    # Match the real raw()/root_only() boundary: piped stdin is forbidden.
    [ -t 0 ] || { echo 'tofu is interactive: run it from a root shell on the gateway' >&2; exit 1; }
    echo 'raw mode is not an admitted fixture operation' >&2; exit 2 ;;
  'platform-tofu:output tofu/keycloak')
    # The real output mode initializes and returns the full output envelope.
    # Other sensitive outputs must never reach operator output or argv.
    jq '{application_staff_subjects: {sensitive:false, value:.roster},
         management_client_secret: {sensitive:true, value:"fixture-state-secret"}}' "$FIXTURE/fixture.json" ;;
  *) echo 'unexpected local operation' >&2; exit 2 ;;
esac
'''

HTTP_TOOL = r'''#!/usr/bin/env python3
import json, os, pathlib, stat, sys
from urllib.parse import urlsplit
root = pathlib.Path(os.environ["FIXTURE"])
f = json.loads((root / "fixture.json").read_text())
tool = pathlib.Path(sys.argv[0]).name
a = sys.argv[1:]
with (root / "calls.jsonl").open("a") as log:
    log.write(json.dumps({"tool": tool, "args": a}) + "\n")
if tool == "curl":
    url = a[-1]
    assert url.startswith("https://prod-keycloak.tail652898.ts.net/")
    path = urlsplit(url).path
    def value(flag): return a[a.index(flag) + 1]
    def private_file(name):
        p = pathlib.Path(name)
        assert stat.S_IMODE(p.stat().st_mode) == 0o600
        return p.read_text()
    if path == "/realms/arcforge/protocol/openid-connect/token":
        assert "client_id=platform-management" in a
        secret = next(x.split("@", 1)[1] for x in a if x.startswith("client_secret@"))
        assert private_file(secret) == "fixture-client-secret"
        print('{"access_token":"fixture-access-token"}')
    else:
        assert private_file(value("--header")[1:]) == "Authorization: Bearer fixture-access-token\n"
        expected = "/admin/realms/arcforge/users/12345678-1234-1234-1234-123456789abc"
        if path == expected:
            if f.get("get_failure"): sys.exit(22)
            print(json.dumps(f["user"]))
        elif path == expected + "/execute-actions-email":
            assert value("--request") == "PUT"
            assert urlsplit(url).query == "lifespan=3600"
            body = json.loads(private_file(value("--data-binary")[1:]))
            with (root / "effects.jsonl").open("a") as log:
                log.write(json.dumps(body) + "\n")
            pathlib.Path(value("--output")).write_text("response-not-a-receipt")
            if f.get("timeout"): sys.exit(28)
            print(f.get("http_status", 204), end="")
        else: sys.exit("unexpected admin operation")
else: sys.exit("unexpected tool")
'''


class StaffEnrollmentTests(unittest.TestCase):
    def run_staff(self, step="staff-invite", email=EMAIL, **overrides):
        fixture = {
            "roster": {EMAIL: {"subject": SUBJECT, "enabled": True}},
            "user": {"id": SUBJECT, "email": EMAIL, "username": EMAIL,
                     "enabled": True, "emailVerified": False,
                     "requiredActions": ["VERIFY_EMAIL", "CONFIGURE_TOTP", "UPDATE_PASSWORD"]},
        }
        fixture.update(overrides)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            binary = root / "bin"
            binary.mkdir()
            run = root / "run"
            run.mkdir()
            for tool in ("id", "bao", "platform-tofu", "curl"):
                path = binary / tool
                path.write_text(HTTP_TOOL if tool == "curl" else LOCAL_TOOL)
                path.chmod(0o755)
            (root / "fixture.json").write_text(json.dumps(fixture))
            result = subprocess.run(
                ["bash", str(HERE / "gateway-deploy.sh"), step],
                input=email + "\n", text=True, capture_output=True,
                env={**os.environ, "PATH": str(binary) + ":" + os.environ["PATH"],
                     "FIXTURE": tmp, "BAO_ADDR": "https://fixture.invalid",
                     "KEYCLOAK_RUN_DIR": str(run), "PLATFORM_TOFU": str(binary / "platform-tofu")},
                timeout=5,
            )
            def records(name):
                path = root / name
                return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
            calls, effects = records("calls.jsonl"), records("effects.jsonl")
            self.assertEqual(list(run.iterdir()), [], "private runtime artifacts leaked")
            exposed = result.stdout + result.stderr + json.dumps(calls)
            for secret in ("fixture-client-secret", "fixture-access-token", "fixture-bao-token",
                           "fixture-state-secret"):
                self.assertNotIn(secret, exposed)
            return result, calls, effects

    def test_status_reports_observed_subject_state_without_email(self):
        result, _, effects = self.run_staff("staff-status")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), [{
            "email": EMAIL, "subject": SUBJECT, "managed_enabled": True,
            "enabled": True, "email_verified": False,
            "required_actions": ["VERIFY_EMAIL", "CONFIGURE_TOTP", "UPDATE_PASSWORD"],
        }])
        self.assertEqual(effects, [])

    def test_invite_sends_only_outstanding_stock_actions(self):
        result, _, effects = self.run_staff()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(effects, [["CONFIGURE_TOTP", "UPDATE_PASSWORD", "VERIFY_EMAIL"]])
        self.assertIn("delivery and enrollment not yet proven", result.stdout)
        user = {"id": SUBJECT, "email": EMAIL, "username": EMAIL, "enabled": True,
                "emailVerified": True, "requiredActions": ["CONFIGURE_TOTP"]}
        result, _, effects = self.run_staff(user=user)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(effects, [["CONFIGURE_TOTP"]], "must not reset completed password/verification")

    def test_missing_custody_or_unmanaged_email_stops_before_authentication(self):
        for overrides, error in (({"custody": False}, "no secret/keycloak-customer/management-client"),
                                 ({"email": "unknown@arcforge.au"}, "email is not in application_staff_subjects"),
                                 ({"roster": {EMAIL: {"subject": "../master", "enabled": True}}},
                                  "invalid managed staff output")):
            with self.subTest(overrides=overrides):
                result, calls, effects = self.run_staff(**overrides)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, result.stderr)
                self.assertEqual([c for c in calls if c["tool"] == "curl"], [])
                self.assertEqual(effects, [])

    def test_changed_identity_failed_get_or_unknown_action_never_sends(self):
        user = {"id": SUBJECT, "email": EMAIL, "username": EMAIL, "enabled": True,
                "emailVerified": False, "requiredActions": ["UPDATE_PASSWORD"]}
        for overrides, error in (({"user": {**user, "id": "other"}}, "subject/email mismatch"),
                                 ({"user": {**user, "email": "other@arcforge.au"}}, "subject/email mismatch"),
                                 ({"user": {**user, "requiredActions": ["DELETE_ACCOUNT"]}},
                                  "unexpected required action"),
                                 ({"get_failure": True}, None)):
            with self.subTest(overrides=overrides):
                result, calls, effects = self.run_staff(**overrides)
                self.assertNotEqual(result.returncode, 0)
                if error:
                    self.assertIn(error, result.stderr)
                self.assertEqual(len([c for c in calls if c["tool"] == "curl"]), 2)
                self.assertEqual(effects, [])

    def test_disabled_or_complete_staff_is_not_reinvited(self):
        user = {"id": SUBJECT, "email": EMAIL, "username": EMAIL, "enabled": True,
                "emailVerified": True, "requiredActions": []}
        for overrides in ({"user": user},
                          {"user": {**user, "enabled": False, "emailVerified": False,
                                    "requiredActions": ["UPDATE_PASSWORD"]}},
                          {"roster": {EMAIL: {"subject": SUBJECT, "enabled": False}}}):
            with self.subTest(overrides=overrides):
                result, _, effects = self.run_staff(**overrides)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("skipped", result.stdout)
                self.assertEqual(effects, [])

    def test_uncertain_or_rejected_email_is_not_retried(self):
        for overrides in ({"timeout": True}, {"http_status": 500}, {"http_status": 403}):
            with self.subTest(overrides=overrides):
                result, _, effects = self.run_staff(**overrides)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("do not retry", result.stderr)
                self.assertNotIn("accepted", result.stdout)
                self.assertEqual(len(effects), 1)


if __name__ == "__main__":
    unittest.main()
