#!/usr/bin/python3 -I
"""Main resolver/lock/dispatch contract; no provider effects."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / "files/platform-console"
loader = importlib.machinery.SourceFileLoader("console_job", str(PATH))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(m)


class Job(unittest.TestCase):
    def test_unsafe_inputs_and_nonroot_never_load_owner(self):
        with patch.object(m.importlib.machinery, "SourceFileLoader") as load:
            for argv in ([], ["migrate", "dev"], ["migrate", "main", "--sql"], ["apply", "main"], ["state-key", "main"], ["configure", "main"], ["stripe-values", "dev"], ["migrate", "a" * 40 + ";id"]):
                with self.assertRaises(SystemExit):
                    m.main(argv)
            with patch.object(m.os, "geteuid", return_value=1000), self.assertRaises(SystemExit):
                m.main(["migrate", "main"])
            load.assert_not_called()

    def test_main_ancestry_and_orphan_apply_gate_precede_fixed_dispatch(self):
        with tempfile.TemporaryDirectory() as work:
            config = Path(work) / "config.json"
            config.write_text(json.dumps({"repo": "arcforgelabs/platform"}))
            seen = []
            rs = types.SimpleNamespace(CONFIG=str(config), LIBEXEC="/installed", PATH="/fixed/bin", ROLE_LOCK="gateway-role")
            rs.host_lock = lambda name, shared=False: (seen.append((name, shared)) or 9)
            tt = types.SimpleNamespace(installation_token=lambda permissions: "private-token", github=object())
            ps = types.SimpleNamespace(tarball=lambda *args: contextlib.nullcontext(io.BytesIO()))
            rs.load = lambda name, path: tt if name == "platform_github_token" else ps
            rs.resolve = lambda *args: "b" * 40
            rs.unpack = lambda stream, dest, tops: Path(dest, "SOURCE").write_text(tops[0])
            fake_loader = types.SimpleNamespace(name="test_owner", exec_module=lambda module: module.__dict__.update(rs.__dict__))
            fake_spec = importlib.util.spec_from_loader("test_owner", loader=None)
            temporary_directory = tempfile.TemporaryDirectory
            def run(cmd, **kwargs):
                if cmd[0] == "/usr/bin/systemctl":
                    return types.SimpleNamespace(stdout="", returncode=0)
                self.assertEqual(cmd, ["/usr/bin/python3", "-I", "scripts/console/migrate.py"])
                self.assertIn("arcforgelabs-platform-" + "b" * 40, Path(kwargs["cwd"], "SOURCE").read_text())
                self.assertNotIn("private-token", str(kwargs))
                self.assertEqual(kwargs["pass_fds"], [9, 9])
                return types.SimpleNamespace(returncode=0)
            with patch.object(m.os, "geteuid", return_value=0), patch.object(m.importlib.machinery, "SourceFileLoader", return_value=fake_loader), patch.object(m.importlib.util, "spec_from_loader", return_value=fake_spec), patch.object(m.tempfile, "TemporaryDirectory", side_effect=lambda **kw: temporary_directory(dir=work)), patch.object(m.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(m.main(["migrate", "main"]), 0)
                self.assertIn(("console", False), seen)
                self.assertIn(("gateway-role", True), seen)
                # runner-token reads tofu/console: platform-tofu output takes that lock, not this job.
                seen.clear()
                with patch.object(m, "runner_token", return_value=0) as placed:
                    self.assertEqual(m.main(["runner-token", "main"]), 0)
                self.assertEqual(seen, [("gateway-role", True)])
                self.assertEqual(placed.call_args.args[1], {"PATH": "/fixed/bin", "HOME": "/root", "LANG": "C.UTF-8"})
                with patch.object(m.subprocess, "run", return_value=types.SimpleNamespace(stdout="platform-apply-console-1700000000-42.service loaded active running x")), self.assertRaises(ValueError):
                    m.main(["migrate", "main"])
                rs.resolve = lambda *args: (_ for _ in ()).throw(ValueError("off-main"))
                with self.assertRaisesRegex(ValueError, "off-main"):
                    m.main(["migrate", "c" * 40])



class StripeValues(unittest.TestCase):
    COUPONS = {"arcforge-team-server": {"coupon": "Zk3_xY-9", "products": ["team-server"]}}

    GST = {"exclusive": "txr_1AbCd", "inclusive": "txr_2AbCd"}

    def outputs(self, secret="whsec_" + "a1" * 20, prices=None, packs=None, coupons=COUPONS, gst=None):
        return json.dumps({"promotion_coupons": {"value": coupons}, "gst_tax_rates": {"value": gst}, "webhook_secret": {"sensitive": True, "value": secret},
                           "box_price_ids": {"value": prices if prices is not None else {"team-server": "price_2AbCdEfGh", "personal": "price_1AbCdEfGh"}},
                           "credit_packs": {"value": packs if packs is not None else [{"sku": "credits-20", "label": "A$20 credits", "price_id": "price_3AbCdEfGh", "price_cents": 2000, "commit_cents": 1818}]}}).encode()

    def test_places_the_secret_on_stdin_only_and_never_prints_it(self):
        calls = []
        def run(cmd, **kw):
            if cmd[0] == m.PLATFORM_TOFU:
                self.assertEqual(cmd[1:], ["output", "tofu/stripe"])
                return types.SimpleNamespace(returncode=0, stdout=self.outputs())
            self.assertEqual(cmd[0], m.PLACE_KEY)
            self.assertNotIn("whsec_", " ".join(cmd))
            calls.append((cmd[1], cmd[2], kw["input"].decode()))
            return types.SimpleNamespace(returncode=0)
        with patch.object(m.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(m.stripe_values("/trusted", {}), 0)
        self.assertNotIn("whsec_", out.getvalue())
        self.assertEqual([(t, n) for t, n, _ in calls], [("apply/console.env", "TF_VAR_stripe_webhook_secret"),
                                                         ("apply/console.env", "TF_VAR_checkout_price_ids"),
                                                         ("plan/console.env", "TF_VAR_checkout_price_ids"),
                                                         ("apply/console.env", "TF_VAR_credit_packs"),
                                                         ("plan/console.env", "TF_VAR_credit_packs"),
                                                         ("apply/console.env", "TF_VAR_checkout_coupons"),
                                                         ("plan/console.env", "TF_VAR_checkout_coupons")])
        self.assertEqual(calls[5][2], '{"arcforge-team-server":{"coupon":"Zk3_xY-9","products":["team-server"]}}')
        self.assertEqual(json.loads(calls[3][2])[0]["commit_cents"], 1818)
        self.assertEqual(calls[1][2], '{"personal":"price_1AbCdEfGh","team-server":"price_2AbCdEfGh"}')

    def test_places_the_gst_tax_rates_in_both_console_files_once_made(self):
        calls = []
        def run(cmd, **kw):
            if cmd[0] == m.PLATFORM_TOFU:
                return types.SimpleNamespace(returncode=0, stdout=self.outputs(gst=self.GST))
            calls.append((cmd[1], cmd[2], kw["input"].decode()))
            return types.SimpleNamespace(returncode=0)
        with patch.object(m.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(m.stripe_values("/trusted", {}), 0)
        self.assertEqual([c for c in calls if c[1] == "TF_VAR_gst_tax_rates"],
                         [("apply/console.env", "TF_VAR_gst_tax_rates", '{"exclusive":"txr_1AbCd","inclusive":"txr_2AbCd"}'),
                          ("plan/console.env", "TF_VAR_gst_tax_rates", '{"exclusive":"txr_1AbCd","inclusive":"txr_2AbCd"}')])
        self.assertIn("GST tax rates placed", out.getvalue())

    def test_refuses_missing_or_malformed_outputs_before_any_write(self):
        for data in (self.outputs(secret=None), self.outputs(secret="sk_test_x"), self.outputs(prices={}),
                     self.outputs(prices={"personal": "prod_1AbCdEfGh"}), self.outputs(prices={"Bad Key": "price_1AbCdEfGh"}), self.outputs(packs=[]),
                     self.outputs(coupons=None), self.outputs(coupons={"deal": {"coupon": "a b", "products": ["x"]}}),
                     self.outputs(coupons={"deal": {"coupon": "co_1", "products": []}}),
                     self.outputs(coupons={"deal": {"coupon": "co_1", "products": ["x"], "code": "GUESS"}}),
                     self.outputs(gst={"exclusive": "txr_1AbCd"}), self.outputs(gst={"exclusive": "10", "inclusive": "txr_2AbCd"})):
            def run(cmd, data=data, **kw):
                if cmd[0] == m.PLATFORM_TOFU:
                    return types.SimpleNamespace(returncode=0, stdout=data)
                raise AssertionError("no write on a bad output")
            with patch.object(m.subprocess, "run", side_effect=run), self.assertRaises(ValueError):
                m.stripe_values("/trusted", {})


class RunnerToken(unittest.TestCase):
    TOKEN = {"client_id": "0123456789abcdef0123456789abcdef.access", "client_secret": "5ec" * 20}

    def test_places_the_token_on_stdin_only_and_never_prints_it(self):
        calls = []
        def run(cmd, **kw):
            if cmd[0] == m.PLATFORM_TOFU:
                self.assertEqual(cmd[1:], ["output", "tofu/console"])
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(
                    {"order_runner_api_token": {"sensitive": True, "value": self.TOKEN}, "other": {"value": 1}}).encode())
            self.assertNotIn("5ec", " ".join(cmd))
            calls.append((cmd, json.loads(kw["input"])))
            return types.SimpleNamespace(returncode=0)
        with patch.object(m.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(m.runner_token("/trusted", {}), 0)
        self.assertNotIn("5ec", out.getvalue())
        self.assertEqual(calls, [([m.PLACE_KEY, "order-runner/runner-api-token.json", "--replace"], self.TOKEN)])

    def test_refuses_a_stack_with_no_runner_token_before_any_write(self):
        for value in (None, {}, {"client_id": "x"}, {**TOKEN_EXTRA, "more": "x"}, "text"):
            def run(cmd, value=value, **kw):
                if cmd[0] == m.PLATFORM_TOFU:
                    return types.SimpleNamespace(returncode=0, stdout=json.dumps({"order_runner_api_token": {"value": value}}).encode())
                raise AssertionError("no write on a bad output")
            with patch.object(m.subprocess, "run", side_effect=run), self.assertRaises(ValueError):
                m.runner_token("/trusted", {})


TOKEN_EXTRA = RunnerToken.TOKEN


if __name__ == "__main__":
    unittest.main()
