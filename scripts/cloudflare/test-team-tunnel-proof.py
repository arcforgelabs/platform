#!/usr/bin/python3 -I
"""Offline safety/orchestration tests. These NEVER prove Cloudflare acceptance."""
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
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

    def synthetic_connector(self, directory, label, program):
        # Replace only the executable; retain the real Connector pipe and selector.
        popen = subprocess.Popen
        with mock.patch.object(p.subprocess, "Popen", side_effect=lambda *args, **kwargs:
                               popen([sys.executable, "-I", "-c", program], **kwargs)):
            return p.Connector(directory, label, "synthetic-token-only")

    def test_terminal_diagnostics_at_pipe_boundary(self):
        private = "synthetic-private-payload-192.0.2.1"
        lines = (private + "\n[]\n" + json.dumps({"private": private}) + "\n" +
                 json.dumps({"message": "Register tunnel error from server side", "error": private}) + "\n" +
                 json.dumps({"message": "Registered tunnel connection", "connection": TUNNEL}))
        registered = json.dumps({"message": "Registered tunnel connection", "connection": TUNNEL}) + "\n"
        denied = json.dumps({"message": "Register tunnel error from server side", "error": "Unauthorized"}) + "\n"
        # EOF does not prove child exit. An unterminated would-be verdict is not
        # classified. No sleeps, live connector or production-only test seam.
        cases = [
            ("exit", "import os; os.write(1, " + repr(lines.encode()) + "); raise SystemExit(7)",
             True, 1, "inconclusive", ("eof", 7, True, True, True, True)),
            ("closed-output", "import os, signal; os.close(1); os.close(2); signal.pause()",
             False, 1, "inconclusive", ("eof", None, False, False, False, False)),
            ("buffer", "import os, signal; data=b'x'*(1024*1024+1); "
             "\nwhile data: data=data[os.write(1, data):]\nsignal.pause()",
             False, 1, "inconclusive", ("buffer-limit", None, False, False, False, True)),
            ("deadline", "import signal; signal.pause()",
             False, 0, "inconclusive", ("deadline", None, False, False, False, False)),
            ("registered", "import os; os.write(1, " + repr(registered.encode()) + ")",
             True, 1, "registered", None),
            ("denied", "import os; os.write(1, " + repr(denied.encode()) + ")",
             True, 1, "denied", None),
        ]
        with tempfile.TemporaryDirectory() as temp:
            for label, program, wait, seconds, outcome, expected in cases:
                with self.subTest(label=label):
                    connector = self.synthetic_connector(Path(temp), label, program)
                    try:
                        if wait:
                            connector.process.wait(timeout=2)
                        self.assertEqual(connector.observe(seconds), outcome)
                        if expected is None:
                            self.assertIsNone(connector.diagnostics)
                        else:
                            reason, code, obj, bad, error, tail = expected
                            # Exact serialized allowlist, including types: no raw input.
                            self.assertEqual(json.dumps(connector.diagnostics, sort_keys=True), json.dumps({
                                "reason": reason, "child_returncode_before_close": code,
                                "output_shape": {"saw_json_object": obj, "saw_unparseable_line": bad,
                                                 "saw_server_registration_error": error,
                                                 "has_unterminated_tail": tail}}, sort_keys=True))
                    finally:
                        connector.close()
                    self.assertFalse(connector.path.exists())
                    if expected is not None:
                        self.assertEqual(connector.diagnostics["child_returncode_before_close"], expected[1])

    def test_inconclusive_negative_cleans_up_but_never_passes(self):
        calls, connectors = [], []
        def request(method, suffix="", body=None, **_):
            calls.append(method)
            return [] if suffix.startswith("?") else dict(ROW)
        constructor = p.Connector
        def Connector(directory, label, value):
            registered = json.dumps({"message": "Registered tunnel connection", "connection": TUNNEL}) + "\n"
            program = "import os; os.write(1, " + repr(registered.encode()) + ")" if label == "intended" else "raise SystemExit(7)"
            with mock.patch.object(p, "Connector", constructor):
                connector = self.synthetic_connector(directory, label, program)
            if label != "intended":
                connector.process.wait(timeout=2)
            connectors.append((label, connector))
            return connector
        with self.isolated(types.SimpleNamespace(request=request)) as work, mock.patch.object(p, "Connector", Connector):
            with self.assertRaises(p.Refused): p.run("run")
            receipt = json.loads((work / "receipt.json").read_text())
            self.assertNotIn("proof", receipt)
            self.assertEqual(receipt["cleanup"], "confirmed")
            self.assertEqual(receipt["observations"], {"intended": "registered", "wrong-account": "inconclusive"})
            self.assertEqual(receipt["diagnostics"], {"wrong-account": {
                "reason": "eof", "child_returncode_before_close": 7,
                "output_shape": {"saw_json_object": False, "saw_unparseable_line": False,
                                 "saw_server_registration_error": False, "has_unterminated_tail": False}}})
            self.assertEqual(calls[-2:], ["GET", "DELETE"])
            self.assertEqual([label for label, _ in connectors], ["intended", "wrong-account"])
            for _, connector in connectors:
                self.assertIsNotNone(connector.process.poll())
                self.assertFalse(connector.path.exists())
                self.assertTrue(connector.process.stdout.closed)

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
