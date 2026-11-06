#!/usr/bin/env python3
"""Synthetic protocol/lifecycle proof; no Keycloak, OpenBao or provider connection."""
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


class DeviceTests(unittest.TestCase):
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

    def test_real_job_pickup_is_private_and_removed_on_success_or_cancellation(self):
        import importlib.machinery
        real_lstat = os.lstat
        for cancel in [False, True]:
            with self.subTest(cancel=cancel), tempfile.TemporaryDirectory() as directory:
                def root_owned(path, *args, **kwargs):
                    values = list(real_lstat(path, *args, **kwargs))
                    values[4] = 0  # Synthetic owner observation; no production ownership bypass.
                    return os.stat_result(values)

                def login(deliver):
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

                with patch.object(mint, "ACCESSOR_DIR", directory), patch.object(mint.os, "lstat", side_effect=root_owned), patch.dict(os.environ, {"BAO_ADDR": "https://synthetic.example"}), patch.object(importlib.machinery.SourceFileLoader, "exec_module", side_effect=module_setup):
                    if cancel:
                        with self.assertRaises(SystemExit):
                            mint.job_staff_login()
                    else:
                        self.assertEqual(mint.job_staff_login(), "synthetic-memory-only-staff")
                self.assertEqual(list(Path(directory).iterdir()), [])

    def test_default_mint_waits_for_outside_approval(self):
        # The batch sign-in (staff-approve.sh --count N --expect, #690/#693) approves
        # accessors from outside: a plain call must not start its own device flow.
        def bao(args, token, *rest, **kw):
            out = json.dumps({"data": {"data": {"token": "synthetic-master"}}}).encode() if args[0] == "unwrap" else b""
            return subprocess.CompletedProcess(args, 0, out, b"")
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(mint, "ACCESSOR_DIR", directory), \
                patch.object(mint, "job_staff_login") as job, \
                patch.object(mint, "gateway_login", return_value="synthetic-gateway"), \
                patch.object(mint, "bao_json", return_value={"wrap_info": {"token": "synthetic-wrap", "accessor": "accessor123"}}) as api, \
                patch.object(mint, "bao", side_effect=bao), \
                patch("sys.stderr", new_callable=io.StringIO) as err:
            self.assertEqual(mint.master_from_openbao(), "synthetic-master")
        job.assert_not_called()
        self.assertEqual(api.call_count, 1)  # only the guarded read; no control-group authorize
        self.assertIn("staff-approve.sh accessor123", err.getvalue())

    def test_auth_denial_precedes_parent_read(self):
        with patch.object(mint, "job_staff_login", side_effect=SystemExit("denied")),                 patch.object(mint, "gateway_login") as gateway, patch.object(mint, "bao_json") as api:
            with self.assertRaises(SystemExit):
                mint.master_from_openbao(job_approval=True)
            gateway.assert_not_called()
            api.assert_not_called()


if __name__ == "__main__":
    unittest.main()
