#!/usr/bin/env python3
"""Offline c0test rebind contract through main -> real Api -> fake curl.

python3 scripts/cloudflare/test-backup-key-rebind.py
No real credentials, network, installed paths or provider operations.
"""
import copy
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
loader = importlib.machinery.SourceFileLoader("rebind_mint", str(HERE / "mint-token"))
mt = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(mt)
TOKEN_ID = "a" * 32
MINTER = "N" * 40
SECRET = "b" * 64
OLD = ["45.76.10.7/32", "2001:19f0:5801::7/128"]
NEW = ["45.76.10.8/32", "2001:19f0:5801::8/128"]
GROUPS = [{"id": "item-write", "name": mt.BACKUP_PERM, "scopes": [mt.R2_BUCKET_SCOPE]}]
FAKE = r'''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
state = Path(os.environ["REBIND_STATE"])
args = sys.argv[1:]
method = args[args.index("-X") + 1]
url = next(a for a in args if a.startswith("https://"))
body = json.loads(sys.stdin.read()) if method == "PUT" else None
with (state / "calls").open("a") as log:
    log.write(json.dumps({"args": args, "method": method, "url": url, "body": body}) + "\n")
mode = (state / "mode").read_text() if (state / "mode").exists() else ""
token = json.loads((state / "token").read_text())
if method == "GET" and url.endswith("/permission_groups"):
    result = json.loads((state / "groups").read_text())
elif method == "GET" and url.endswith("/" + token["id"]):
    if mode == "invisible":
        print(json.dumps({"success": False, "errors": [{"code": 9109, "message": "refused"}]}))
        sys.exit(0)
    result = token
elif method == "PUT" and url.endswith("/" + token["id"]):
    if mode == "refuse":
        print(json.dumps({"success": False, "errors": [{"code": 9109, "message": "secret-reflection-do-not-print"}]}))
        sys.exit(0)
    if mode != "unchanged":
        token.update(body)
        (state / "token").write_text(json.dumps(token))
    if mode == "drop":
        sys.exit(28)
    result = token
else:
    raise AssertionError("unexpected or destructive API call")
print(json.dumps({"success": True, "result": result}))
'''


class RebindTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.env = self.root / "c0test-backup.env"
        self.env.write_text(f"r2_access_key_id={TOKEN_ID}\nr2_secret_access_key={SECRET}\n")
        self.env.chmod(0o600)
        self.original = self.env.read_bytes()
        self.receipt = Path(str(self.env) + ".rebind.json")
        self.curl = self.root / "curl"
        self.curl.write_text(FAKE)
        self.curl.chmod(0o700)
        self.token = {"id": TOKEN_ID, "name": "c0test-gw-backups", "status": "active",
                      "expires_on": "2027-03-01T00:00:00Z", "not_before": "2026-11-01T00:00:00Z",
                      "policies": [{"id": "policy-id", "effect": "allow",
                                    "resources": {f"{mt.R2_BUCKET_SCOPE}.{mt.ACCOUNT_ID}_default_c0test-gw-backups": "*"},
                                    "permission_groups": [{"id": "item-write", "name": mt.BACKUP_PERM}]}],
                      "condition": {"request_ip": {"in": OLD}}}
        self.set_token(self.token)
        (self.root / "groups").write_text(json.dumps(GROUPS))
        for mocked in (patch.dict(os.environ, {"REBIND_STATE": str(self.root)}),
                       patch.object(mt, "BACKUP_ENV", str(self.root / "{box}-backup.env")),
                       patch.object(mt, "backup_rebind_job"),
                       patch.object(mt, "minter_from_openbao", return_value=MINTER),
                       patch.object(mt, "master_from_openbao", side_effect=AssertionError("master read forbidden"))):
            mocked.start()
            self.addCleanup(mocked.stop)

    def set_token(self, token):
        (self.root / "token").write_text(json.dumps(token))

    def args(self, preflight=False):
        args = ["backup-key-rebind", "--expected-old-provider-id", "110786270"]
        for ip in OLD:
            args += ["--old-allow-ip", ip]
        if preflight:
            return args + ["--preflight"]
        args += ["--new-provider-id", "110999999"]
        for ip in NEW:
            args += ["--allow-ip", ip]
        return args

    def cli(self, args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                mt.main(args, curl=str(self.curl))
            except SystemExit as e:
                code = e.code
            else:
                code = 0
        logged = (self.root / "calls").read_text() if (self.root / "calls").exists() else ""
        for secret in (SECRET, MINTER, "secret-reflection-do-not-print"):
            self.assertNotIn(secret, out.getvalue() + err.getvalue() + logged)
        self.assertEqual(self.env.read_bytes(), self.original)
        return code, out.getvalue(), err.getvalue()

    def calls(self):
        return [json.loads(line) for line in (self.root / "calls").read_text().splitlines()]

    def puts(self):
        return [c for c in self.calls() if c["method"] == "PUT"]

    def test_preflight_proves_update_and_rebind_changes_only_addresses(self):
        inode = self.env.stat().st_ino
        self.assertEqual(self.cli(self.args(True))[0], 0)
        before = {key: copy.deepcopy(self.token[key]) for key in
                  ("name", "policies", "condition", "expires_on", "not_before", "status")}
        self.assertEqual(self.puts()[0]["body"], before)
        self.assertEqual(json.loads(self.receipt.read_text())["status"], "confirmed")
        self.assertEqual(self.cli(self.args())[0], 0)
        after = copy.deepcopy(before)
        after["condition"] = {"request_ip": {"in": sorted(NEW)}}
        self.assertEqual(self.puts()[1]["body"], after)
        self.assertEqual(self.env.stat().st_ino, inode)
        self.assertEqual(self.receipt.stat().st_mode & 0o777, 0o600)
        self.assertNotIn(SECRET, self.receipt.read_text())
        for call in self.calls():
            self.assertIn("/user/tokens/", call["url"])
            self.assertIn(call["method"], ("GET", "PUT"))
            self.assertNotIn("--retry", call["args"])
            self.assertNotIn("/value", call["url"])
        self.assertEqual(self.cli(self.args())[0], 0)  # confirmed replay reads, no second write
        self.assertEqual(len(self.puts()), 2)

    def test_apply_requires_predeletion_permission_receipt(self):
        self.assertEqual(self.cli(self.args())[0], 1)
        self.assertEqual(self.puts(), [])

    def test_invisible_old_account_or_other_user_token_stops_before_put(self):
        (self.root / "mode").write_text("invisible")
        self.assertEqual(self.cli(self.args(True))[0], 1)
        self.assertEqual(self.puts(), [])
        self.assertFalse(self.receipt.exists())

    def test_refusal_and_lost_ack_retain_pending_and_block_retry(self):
        for mode in ("refuse", "drop"):
            with self.subTest(mode=mode):
                if self.receipt.exists():
                    self.receipt.unlink()  # fixture reset, never production recovery
                (self.root / "mode").write_text(mode)
                self.assertEqual(self.cli(self.args(True))[0], 4)
                count = len(self.puts())
                self.assertEqual(json.loads(self.receipt.read_text())["status"], "pending")
                self.assertEqual(self.cli(self.args(True))[0], 1)
                self.assertEqual(len(self.puts()), count)

    def test_apply_lost_ack_is_not_retried_even_if_provider_committed(self):
        self.assertEqual(self.cli(self.args(True))[0], 0)
        (self.root / "mode").write_text("drop")
        self.assertEqual(self.cli(self.args())[0], 4)
        self.assertEqual(self.cli(self.args())[0], 1)
        self.assertEqual(len(self.puts()), 2)

    def test_success_with_wrong_readback_is_uncertain(self):
        self.assertEqual(self.cli(self.args(True))[0], 0)
        (self.root / "mode").write_text("unchanged")
        self.assertEqual(self.cli(self.args())[0], 4)
        self.assertEqual(json.loads(self.receipt.read_text())["status"], "pending")

    def test_configuration_drift_since_preflight_stops_before_apply(self):
        self.assertEqual(self.cli(self.args(True))[0], 0)
        self.token["expires_on"] = "2027-02-01T00:00:00Z"
        self.set_token(self.token)
        self.assertEqual(self.cli(self.args())[0], 1)
        self.assertEqual(len(self.puts()), 1)

    def test_wrong_policy_bucket_name_status_and_ip_rules_are_refused(self):
        invalid = []
        for key, value in (("name", "another-box"), ("status", "disabled"), ("id", "c" * 32),
                           ("condition", {}), ("condition", {"request_ip": {"in": OLD, "not_in": [OLD[0]]}})):
            token = copy.deepcopy(self.token)
            token[key] = value
            invalid.append(token)
        token = copy.deepcopy(self.token)
        token["policies"][0]["resources"] = {f"{mt.ACCOUNT_SCOPE}.{mt.ACCOUNT_ID}": "*"}
        invalid.append(token)
        token = copy.deepcopy(self.token)
        token["policies"][0]["permission_groups"].append({"id": "other"})
        invalid.append(token)
        for token in invalid:
            with self.subTest(token=token), self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                mt.rebind_body(token, TOKEN_ID, GROUPS, mt.ACCOUNT_ID)

    def test_writer_pair_change_since_preflight_refuses_apply(self):
        self.assertEqual(self.cli(self.args(True))[0], 0)
        self.env.write_text(f"r2_access_key_id={TOKEN_ID}\nr2_secret_access_key={'c' * 64}\n")
        self.original = self.env.read_bytes()  # new external fixture state, not a tool write
        code, out, err = self.cli(self.args())
        self.assertEqual(code, 1)
        self.assertNotIn("c" * 64, out + err)
        self.assertEqual(len(self.puts()), 1)

    def test_old_host_address_mismatch_is_refused(self):
        self.token["condition"]["request_ip"]["in"] = NEW
        self.set_token(self.token)
        self.assertEqual(self.cli(self.args(True))[0], 1)
        self.assertEqual(self.puts(), [])

    def test_bad_arguments_and_overrides_stop_before_any_minter_read(self):
        args = self.args(True)
        invalid = [args + ["--allow-ip", NEW[0]], [*args[:2], "999", *args[3:]],
                   ["--master", "stdin", *args], ["--job-approval", *args],
                   args + ["--bucket", "other"], args + ["--env-file", "/tmp/other"],
                   args + ["--token-id", TOKEN_ID], args + ["--any-ip"],
                   self.args() + ["--new-provider-id", "110786270"]]
        with patch.object(mt, "minter_from_openbao", side_effect=AssertionError("no minter read")):
            for argv in invalid:
                with self.subTest(argv=argv):
                    self.assertNotEqual(self.cli(argv)[0], 0)
        self.assertFalse((self.root / "calls").exists())

    def test_empty_not_in_is_preserved(self):
        self.token["condition"]["request_ip"]["not_in"] = []
        self.set_token(self.token)
        self.assertEqual(self.cli(self.args(True))[0], 0)
        self.assertEqual(self.cli(self.args())[0], 0)
        self.assertEqual(self.puts()[-1]["body"]["condition"]["request_ip"],
                         {"in": sorted(NEW), "not_in": []})

    def test_completed_rebind_cannot_be_reset_by_preflight(self):
        self.assertEqual(self.cli(self.args(True))[0], 0)
        self.assertEqual(self.cli(self.args())[0], 0)
        self.assertEqual(self.cli(self.args(True))[0], 1)
        self.assertEqual(len(self.puts()), 2)

    def test_invalid_existing_receipt_is_not_treated_as_absent(self):
        self.receipt.write_text("null")
        self.receipt.chmod(0o600)
        self.assertEqual(self.cli(self.args(True))[0], 1)
        self.assertFalse((self.root / "calls").exists())

    def test_public_host_address_shape(self):
        for ips in (["10.0.0.1/32"], ["45.76.10.0/24"], [OLD[1]], [OLD[0], NEW[0]], [OLD[0], OLD[0]],
                    ["224.0.0.1/32"], [OLD[0], "ff0e::1/128"]):
            with self.subTest(ips=ips), self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                mt.rebind_addresses(ips)

    def test_unsafe_env_modes_and_links_refused_before_minter(self):
        self.env.chmod(0o644)
        self.assertEqual(self.cli(self.args(True))[0], 1)
        self.env.chmod(0o600)
        original = self.root / "saved-env"
        self.env.rename(original)
        self.env.symlink_to(original)
        with self.assertRaises(OSError):
            self.cli(self.args(True))
        self.assertFalse((self.root / "calls").exists())

    def test_root_job_guard(self):
        # Read original implementation in a separate module: normal tests replace
        # only this admission check, never the CLI/Api/request/update boundary.
        loader2 = importlib.machinery.SourceFileLoader("guard_mint", str(HERE / "mint-token"))
        guard = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader2.name, loader2))
        loader2.exec_module(guard)
        with patch.object(guard.os, "geteuid", return_value=1000), self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            guard.backup_rebind_job()
        with patch.object(guard.os, "geteuid", return_value=0), patch.dict(os.environ, {"SUDO_UID": "1000"}), self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            guard.backup_rebind_job()


if __name__ == "__main__":
    unittest.main()
