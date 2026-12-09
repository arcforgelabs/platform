#!/usr/bin/env python3
"""Synthetic protocol/lifecycle proof; no Keycloak, OpenBao or provider connection."""
import base64
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import stat
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]

def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module

staff = load("device_staff", ROOT / "scripts/openbao/staff-login.py")
mint = load("device_mint", ROOT / "scripts/cloudflare/mint-token")
linode = load("device_linode", ROOT / "scripts/linode/mint-token")


class DeviceTests(unittest.TestCase):
    def test_gateway_role_uses_signed_named_subject_and_fresh_login(self):
        holder = "f192bbde-aef1-4eb3-83c5-53d871a9fb2a"
        staff_receipt = {
            "request_id": "f22a4424-ced0-4d05-9e2a-984fb994792b",
            "auth": {
                "client_token": "synthetic-self-revoke",
                "metadata": {"private_subject": holder, "configured_holder": holder,
                             "action": "prod-forge-gateway/role-run"},
                "policies": ["gateway-role-auth"],
                "token_policies": ["gateway-role-auth"],
            },
        }
        for auth_time, ready in [(290, False), (310, True), (999, False), ("310", False)]:
            with self.subTest(auth_time=auth_time):
                payload = base64.urlsafe_b64encode(json.dumps({"sub": holder, "auth_time": auth_time}).encode()).decode()
                signed = f"synthetic.{payload.rstrip('=')}.signature"
                issuer = json.loads((ROOT / "scripts/openbao/staff-jwt.json").read_text())["bound_issuer"]
                replies = [(200, {"verification_uri_complete": issuer + "/device?user_code=SYNTHETIC",
                                  "device_code": "in-memory-code", "expires_in": 60, "interval": 1}),
                           (200, {"access_token": signed})]
                with patch.object(staff, "post", side_effect=replies) as post, \
                        patch.object(staff.time, "time", side_effect=[300, 311]), \
                        patch.object(staff.time, "sleep"), \
                        patch.object(staff, "bao", return_value=json.dumps(staff_receipt).encode()) as bao:
                    def login():
                        return staff.login(lambda _: None, gateway_role=True,
                                           environment={"BAO_ADDR": "https://synthetic.example"})
                    if ready:
                        receipt = login()
                        self.assertGreater(receipt.pop("deadline"), staff.time.monotonic())
                        self.assertEqual(receipt, {"staff_subject": holder, "approval_id": staff_receipt["request_id"],
                                                   "proof_sha256": hashlib.sha256(signed.encode()).hexdigest()})
                    else:
                        with self.assertRaises(ValueError):
                            login()
                self.assertTrue(all(c.args[3]["client_id"] == "openbao-gateway-role" for c in post.call_args_list))
                self.assertEqual(bao.call_args_list[0].args[0][2], "auth/jwt-gateway-role/login")
                self.assertEqual(json.loads(bao.call_args_list[0].args[1]), {"role": "gateway-role", "jwt": signed})
                self.assertEqual(bao.call_args_list[-1].args[0], ["token", "revoke", "-self"])

    def test_linode_cli_forwards_explicit_job_mode_through_real_parent_loader(self):
        execute = importlib.machinery.SourceFileLoader.exec_module
        for enabled in (False, True):
            observed = []
            def execute_parent(loader, module):
                execute(loader, module)  # Real reviewed minter source, not a fake loader.
                def parent_boundary(**options):
                    observed.append(options)
                    return "synthetic-linode-parent"
                module.master_from_openbao = parent_boundary  # Only external OpenBao boundary.
            with patch.object(linode, "CLOUDFLARE_MINT", [str(ROOT / "scripts/cloudflare/mint-token")]), \
                    patch.object(importlib.machinery.SourceFileLoader, "exec_module", autospec=True, side_effect=execute_parent), \
                    patch.object(linode, "Api") as api, patch.object(linode, "cmd_list"):
                linode.main((["--job-approval"] if enabled else []) + ["list"])
                self.assertEqual(observed, [{"path": "kv-admin/data/linode/parent", "job_approval": enabled}])
                self.assertEqual(api.call_args.args[0], "synthetic-linode-parent")
                api.return_value.close.assert_called_once()

    def test_plain_read_preserves_external_batch_approval_and_accessor(self):
        with tempfile.TemporaryDirectory() as directory:
            calls = []
            def bao(args, token, stdin=None):
                if args[0] == "unwrap":
                    self.assertEqual((Path(directory) / (str(os.getpid()) + ".accessor")).read_text(), "accessor123\n")
                    calls.append("waiting")
                    if len(calls) == 1:
                        return subprocess.CompletedProcess([], 1, b"", b"pending outside approval")
                    return subprocess.CompletedProcess([], 0, json.dumps({"data": {"data": {"token": "synthetic-parent"}}}).encode())
                return subprocess.CompletedProcess([], 0)
            with patch.object(mint, "ACCESSOR_DIR", directory), patch.object(mint, "job_staff_login", side_effect=AssertionError("plain mint must not start device login")), \
                    patch.object(mint, "gateway_login", return_value="synthetic-gateway"), patch.object(mint, "bao_json", return_value={"wrap_info": {"token": "synthetic-wrap", "accessor": "accessor123"}}), \
                    patch.object(mint, "bao", side_effect=bao), patch.object(mint.time, "sleep"), patch("sys.stderr", new_callable=io.StringIO) as err:
                self.assertEqual(mint.master_from_openbao(wait=1, poll=0), "synthetic-parent")
                self.assertIn("staff-approve.sh accessor123", err.getvalue())
                self.assertEqual(calls, ["waiting", "waiting"])
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_pending_slowdown_and_memory_only_return(self):
        issuer = json.loads((ROOT / "scripts/openbao/staff-jwt.json").read_text())["bound_issuer"]
        link = issuer + "/device?user_code=SYNTHETIC"
        replies = [(200, {"verification_uri_complete": link, "device_code": "private-code", "expires_in": 60, "interval": 1}),
                   (400, {"error": "authorization_pending"}), (400, {"error": "slow_down"}),
                   (200, {"access_token": "synthetic-jwt"})]
        delivered = []
        with patch.dict(os.environ, {"BAO_ADDR": "https://synthetic.example"}),                 patch.object(staff, "post", side_effect=replies), patch.object(staff.time, "sleep") as sleep,                 patch.object(staff, "bao", return_value=json.dumps({"auth": {"client_token": "synthetic-staff"}}).encode()) as bao:
            self.assertEqual(staff.login(delivered.append), "synthetic-staff")
            self.assertEqual(delivered, [link])
            self.assertEqual([c.args[0] for c in sleep.call_args_list], [1, 1, 6])
            self.assertEqual(bao.call_count, 1)
            self.assertEqual(bao.call_args.args[0][0], "write")  # never bao login/token helper

    def test_bao_uses_gateway_tools_path_when_installed(self):
        # Under sudo PATH lacks /opt/platform-tools/bin (Deploy #988 job 2608407 failed here).
        for installed, expected in [(True, "/opt/platform-tools/bin/bao"), (False, "bao")]:
            with self.subTest(installed=installed), \
                    patch.object(staff.os, "access", side_effect=lambda path, mode: installed and path == staff.TOOLS_BAO), \
                    patch.object(staff.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"{}")) as run:
                staff.bao(["write", "auth/jwt-mint/login", "-"], b"{}", {})
                self.assertEqual(run.call_args.args[0][0], expected)

    def test_job_device_uses_dedicated_client_and_mount(self):
        issuer = json.loads((ROOT / "scripts/openbao/staff-jwt.json").read_text())["bound_issuer"]
        replies = [(200, {"verification_uri_complete": issuer + "/device?user_code=SYNTHETIC", "device_code": "private", "expires_in": 60, "interval": 1}), (200, {"access_token": "synthetic-jwt"})]
        with patch.dict(os.environ, {"BAO_ADDR": "https://synthetic.example"}), patch.object(staff, "post", side_effect=replies) as post, patch.object(staff.time, "sleep"), patch.object(staff, "bao", return_value=b'{"auth":{"client_token":"synthetic-staff"}}') as bao:
            self.assertEqual(staff.login(lambda _: None, mint=True), "synthetic-staff")
            self.assertTrue(all(call.args[3]["client_id"] == "openbao-mint" for call in post.call_args_list))
            self.assertEqual(bao.call_args.args[0][2], "auth/jwt-mint/login")
            self.assertEqual(json.loads(bao.call_args.args[1])["role"], "mint-parent")

    def test_denial_expiry_and_foreign_link_never_login(self):
        issuer = json.loads((ROOT / "scripts/openbao/staff-jwt.json").read_text())["bound_issuer"]
        for link, error in [(issuer + "/device?user_code=SYNTHETIC", "access_denied"),
                            (issuer + "/device?user_code=SYNTHETIC", "expired_token"),
                            ("https://wrong.example/device?user_code=SYNTHETIC", "authorization_pending")]:
            with self.subTest(error=error, link=link), patch.dict(os.environ, {"BAO_ADDR": "https://synthetic.example"}),                     patch.object(staff, "post", side_effect=[(200, {"verification_uri_complete": link, "device_code": "x", "expires_in": 60, "interval": 1}), (400, {"error": error})]),                     patch.object(staff.time, "sleep"), patch.object(staff, "bao") as bao:
                with self.assertRaises(SystemExit):
                    staff.login(lambda _: None)
                bao.assert_not_called()

    def test_mint_authorization_exact_path_and_cleanup_on_failure(self):
        with patch.object(mint, "job_staff_login", return_value="synthetic-staff"),                 patch.object(mint, "gateway_login", return_value="synthetic-gateway"),                 patch.object(mint, "bao_json", side_effect=[{"wrap_info": {"token": "synthetic-wrap", "accessor": "accessor123"}},
                                                          {"data": {"request_path": "kv-admin/data/wrong", "approved": False}}]) as api,                 patch.object(mint, "bao", return_value=subprocess.CompletedProcess([], 0)),                 patch.object(mint.os, "makedirs"), patch("builtins.open", side_effect=OSError("synthetic no disk")):
            with self.assertRaises(SystemExit):
                mint.master_from_openbao(job_approval=True)
            self.assertEqual(api.call_count, 2)  # wrong read is never authorized/unwrapped
            revoked = [call.args[1] for call in mint.bao.call_args_list if call.args[0] == ["token", "revoke", "-self"]]
            self.assertIn("synthetic-staff", revoked)
            self.assertIn("synthetic-gateway", revoked)

    def test_job_loader_rejects_unsafe_source_before_execution(self):
        original = os.lstat
        for mode, owner in [(stat.S_IFREG | 0o775, 0), (stat.S_IFREG | 0o644, 99999), (stat.S_IFLNK | 0o644, 0)]:
            def metadata(path, *args, **kwargs):
                if str(path).endswith("staff-login.py"):
                    return os.stat_result((mode, 0, 0, 1, owner, 0, 0, 0, 0, 0))
                return original(path, *args, **kwargs)
            with self.subTest(mode=mode, owner=owner), patch.dict(os.environ, {"BAO_ADDR": "https://synthetic.example"}), \
                    patch.object(mint.os, "geteuid", return_value=1000), patch.object(mint.os, "lstat", side_effect=metadata), \
                    patch.object(importlib.machinery.SourceFileLoader, "exec_module") as execute:
                with self.assertRaises(SystemExit):
                    mint.job_staff_login("kv-admin/data/cloudflare/master")
                execute.assert_not_called()

    def test_real_job_pickup_is_private_and_removed_on_success_or_cancellation(self):
        import importlib.machinery
        real_lstat = os.lstat
        for cancel in [False, True]:
            with self.subTest(cancel=cancel), tempfile.TemporaryDirectory() as directory:
                def root_owned(path, *args, **kwargs):
                    values = list(real_lstat(path, *args, **kwargs))
                    values[4] = 0  # Synthetic trusted metadata; no production ownership/mode bypass.
                    values[0] &= ~0o022
                    return os.stat_result(values)

                def login(deliver, *, mint=False):
                    deliver("https://synthetic.example/device?user_code=SYNTHETIC")
                    files = list(Path(directory).glob("device-*/signin.json"))
                    self.assertEqual(len(files), 1)
                    self.assertEqual(stat.S_IMODE(files[0].stat().st_mode), 0o600)
                    self.assertEqual(stat.S_IMODE(files[0].parent.stat().st_mode), 0o700)
                    self.assertEqual(json.loads(files[0].read_text())["pid"], os.getpid())
                    if cancel:
                        raise SystemExit("cancelled")
                    return "synthetic-memory-only-staff"

                def module_setup(module):
                    module.login = login  # Replace only external device sign-in, execute pickup owner.

                with patch.object(mint.os, "geteuid", return_value=1000), patch.object(mint, "ACCESSOR_DIR", directory), patch.object(mint.os, "lstat", side_effect=root_owned), patch.dict(os.environ, {"BAO_ADDR": "https://synthetic.example"}), patch.object(importlib.machinery.SourceFileLoader, "exec_module", side_effect=module_setup):
                    if cancel:
                        with self.assertRaises(SystemExit):
                            mint.job_staff_login("kv-admin/data/cloudflare/master")
                    else:
                        self.assertEqual(mint.job_staff_login("kv-admin/data/cloudflare/master"), "synthetic-memory-only-staff")
                self.assertEqual(list(Path(directory).iterdir()), [])

    def test_approval_test_runs_device_flow_only_and_revokes(self):
        for parent, path in [("cloudflare", "kv-admin/data/cloudflare/master"), ("linode", "kv-admin/data/linode/parent")]:
            with self.subTest(parent=parent), patch.object(mint, "job_staff_login", return_value="synthetic-staff") as login, \
                    patch.object(mint, "gateway_login") as gateway, patch.object(mint, "bao_json") as api, \
                    patch.object(mint, "Api") as provider, \
                    patch.object(mint, "bao", return_value=subprocess.CompletedProcess([], 0)) as bao, \
                    patch("sys.stdout", new_callable=io.StringIO) as out:
                mint.main(["--job-approval", "approval-test", "--parent", parent])
                login.assert_called_once_with(path)
                gateway.assert_not_called()
                api.assert_not_called()
                provider.assert_not_called()
                self.assertEqual(bao.call_args_list[-1].args, (["token", "revoke", "-self"], "synthetic-staff"))
                self.assertEqual(json.loads(out.getvalue()), {"approval_test": "granted", "request_path": path, "parent_read": False})

    def test_approval_test_denial_and_plain_mode_release_nothing(self):
        with patch.object(mint, "job_staff_login", side_effect=SystemExit("denied")), patch.object(mint, "bao") as bao:
            with self.assertRaises(SystemExit):
                mint.main(["--job-approval", "approval-test"])
            bao.assert_not_called()
        with patch.object(mint, "job_staff_login") as login, patch("sys.stderr", new_callable=io.StringIO):
            with self.assertRaises(SystemExit):
                mint.main(["approval-test"])
            login.assert_not_called()

    def test_auth_denial_precedes_parent_read(self):
        with patch.object(mint, "job_staff_login", side_effect=SystemExit("denied")),                 patch.object(mint, "gateway_login") as gateway, patch.object(mint, "bao_json") as api:
            with self.assertRaises(SystemExit):
                mint.master_from_openbao(job_approval=True)
            gateway.assert_not_called()
            api.assert_not_called()


if __name__ == "__main__":
    unittest.main()
