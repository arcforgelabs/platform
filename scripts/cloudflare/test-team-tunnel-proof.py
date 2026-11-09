#!/usr/bin/python3 -I
"""Offline safety/orchestration tests. These NEVER prove Cloudflare acceptance."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import types
import unittest
from unittest import mock

spec = importlib.util.spec_from_file_location("proof", Path(__file__).with_name("team-tunnel-proof.py"))
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
TUNNEL = "11111111-2222-4333-8444-555555555555"
ROW = {"id": TUNNEL, "name": p.NAME, "account_tag": p.ACCOUNT, "config_src": "cloudflare", "deleted_at": None}


class ProofTests(unittest.TestCase):
    @contextlib.contextmanager
    def isolated(self, api):
        with tempfile.TemporaryDirectory() as temp, contextlib.ExitStack() as stack:
            work = Path(temp)
            for target, name, value in [(p, "WORK", work), (p.os, "geteuid", lambda: 0),
                                         (p, "credential", lambda: "synthetic-only"), (p, "API", lambda _: api)]:
                stack.enter_context(mock.patch.object(target, name, value))
            stack.enter_context(mock.patch.object(p.subprocess, "run", return_value=types.SimpleNamespace(
                returncode=0, stdout="cloudflared version 2026.8.2 (test)")))
            temporary = tempfile.TemporaryDirectory
            stack.enter_context(mock.patch.object(p.tempfile, "TemporaryDirectory",
                side_effect=lambda **kw: temporary(prefix=kw["prefix"], dir=work)))
            old_mask = os.umask(0o077)
            try:
                yield work
            finally:
                os.umask(old_mask)

    def test_uncertain_create_is_journaled_and_not_repeated_or_deleted(self):
        calls = []
        def request(method, suffix="", body=None, **_):
            calls.append((method, suffix))
            if method == "GET":
                return []
            raise p.Refused("response lost")
        with self.isolated(types.SimpleNamespace(request=request)) as work:
            with self.assertRaises(p.Refused): p.run("run")
            self.assertEqual(json.loads((work / "receipt.json").read_text())["creation"], "requested")
            with self.assertRaises(p.Refused): p.run("run")
            with self.assertRaises(p.Refused): p.run("cleanup")
            self.assertEqual(calls, [("GET", "?name=" + p.NAME + "&is_deleted=false"), ("POST", "")])

    def test_cleanup_refuses_other_target_and_confirms_already_missing(self):
        for row in [dict(ROW, name="customer-live"), None]:
            calls = []
            def request(method, suffix="", **_):
                calls.append(method)
                return row
            with self.isolated(types.SimpleNamespace(request=request)) as work:
                p.save(work / "receipt.json", {"tunnel_id": TUNNEL})
                if row is None:
                    with mock.patch.object(p.subprocess, "run", side_effect=FileNotFoundError):
                        self.assertEqual(p.run("cleanup")["cleanup"], "confirmed")
                else:
                    with self.assertRaises(p.Refused): p.run("cleanup")
                self.assertEqual(calls, ["GET"])

    def test_denial_requires_explicit_auth_rejection_not_network_failure(self):
        self.assertEqual(p.event(json.dumps({"message": "Register tunnel error from server side", "error": "Unauthorized"})), "denied")
        for row in [[], {"message": "Register tunnel error from server side", "error": "timeout"},
                    {"message": "Unauthorized"}, {"message": "Registered tunnel connection"}]:
            self.assertIsNone(p.event(json.dumps(row)))
        self.assertEqual(p.event(json.dumps({"message": "Registered tunnel connection", "connection": TUNNEL})), "registered")

    def test_inconclusive_negative_cleans_up_but_never_passes(self):
        calls, closed = [], []
        def request(method, suffix="", body=None, **_):
            calls.append(method)
            return [] if suffix.startswith("?") else dict(ROW)
        class Connector:
            def __init__(self, directory, label, value): self.label = label
            def observe(self): return "registered" if self.label == "intended" else "inconclusive"
            def close(self): closed.append(self.label)
        with self.isolated(types.SimpleNamespace(request=request)) as work, mock.patch.object(p, "Connector", Connector):
            with self.assertRaises(p.Refused): p.run("run")
            receipt = json.loads((work / "receipt.json").read_text())
            self.assertNotIn("proof", receipt)
            self.assertEqual(receipt["cleanup"], "confirmed")
            self.assertEqual(calls[-2:], ["GET", "DELETE"])
            self.assertCountEqual(closed, ["intended", "wrong-account"])

    def test_missing_binary_reports_actionable_prerequisite_without_a_receipt(self):
        with self.isolated(types.SimpleNamespace()) as work, mock.patch.object(p.subprocess, "run", side_effect=FileNotFoundError), contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(p.main(["run"]), 1)
            self.assertIn("cloudflared prerequisite unavailable", output.getvalue())
            self.assertFalse((work / "receipt.json").exists())

    def test_root_and_argument_guards_have_no_provider_effect(self):
        with mock.patch.object(p.os, "geteuid", return_value=1000), mock.patch.object(p, "credential") as key:
            with self.assertRaises(p.Refused): p.run("run")
            with self.assertRaises(p.Refused): p.run("other")
            key.assert_not_called()
        for argv in [[], ["run", "other"], ["../apply"], ["run;id"]]:
            with self.assertRaises(SystemExit): p.main(argv)


if __name__ == "__main__":
    unittest.main()
