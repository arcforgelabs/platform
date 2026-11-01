#!/usr/bin/env python3
"""Offline entry-boundary proof; never execute host audit commands."""
import contextlib
import importlib.machinery
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

PATH = Path(__file__).resolve().parents[1] / "files" / "platform-gateway-audit"
loader = importlib.machinery.SourceFileLoader("gateway_audit", str(PATH))
audit = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(audit)

# Synthetic command output, not live host evidence. An unrelated sshd field
# and passwd metadata must not leak through the public entry point.
SSH = "port 2222\nlistenaddress [::]:2222\nlistenaddress 0.0.0.0:2222\npermitrootlogin no\npasswordauthentication no\nauthorizedkeyscommand PRIVATE-CONFIG\n"
READS = {
    ("/usr/bin/passwd", "-S", "root"): "root L 2026-10-27 0 99999 7 -1\n",
    ("/usr/sbin/sshd", "-T"): SSH,
    ("/usr/sbin/sshd", "-T", "-C", "user=root,host=check,addr=100.64.0.1"): SSH,
    ("/usr/sbin/nft", "list", "ruleset"): "table inet filter { }\n",
}


class GatewayAuditTests(unittest.TestCase):
    def invoke(self, outputs, uid=0, argv=()):
        calls = []

        def run(command, **kwargs):
            calls.append(tuple(command))
            self.assertEqual(kwargs["env"], {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"})
            self.assertEqual(kwargs["cwd"], "/")
            self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
            self.assertTrue(kwargs["check"])
            self.assertEqual(kwargs["timeout"], 15)
            value = outputs[tuple(command)]  # Any additional command fails the test.
            if isinstance(value, Exception):
                raise value
            return subprocess.CompletedProcess(command, 0, value, "PRIVATE-STDERR")

        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(audit.os, "geteuid", return_value=uid), \
                mock.patch.object(audit.subprocess, "run", side_effect=run), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = audit.main(list(argv))
        return status, out.getvalue(), err.getvalue(), calls

    def test_bounded_reads_filter_output(self):
        for status in ("L", "P", "NP"):
            with self.subTest(status=status):
                outputs = dict(READS)
                outputs[("/usr/bin/passwd", "-S", "root")] = f"root {status} 2026-10-27 0 99999 7 -1\n"
                rc, out, err, calls = self.invoke(outputs)
                self.assertEqual(rc, 0)
                self.assertEqual(set(calls), set(READS))
                self.assertIn(f"root {status}\n", out)
                self.assertIn("permitrootlogin no\n", out)
                self.assertIn("listenaddress [::]:2222\nlistenaddress 0.0.0.0:2222", out)
                self.assertIn("table inet filter { }", out)
                self.assertNotIn("2026-10-27", out)
                self.assertNotIn("PRIVATE", out + err)
                self.assertEqual(err, "")

    def test_failed_or_incomplete_reads_continue_and_exit_nonzero(self):
        cases = [
            subprocess.CalledProcessError(1, "synthetic", output="PRIVATE", stderr="PRIVATE"),
            FileNotFoundError("PRIVATE"),
            subprocess.TimeoutExpired("synthetic", 15, output="PRIVATE"),
            "", "root unexpected PRIVATE", "PRIVATE",
        ]
        for value in cases:
            with self.subTest(value=type(value).__name__):
                outputs = dict(READS)
                outputs[("/usr/bin/passwd", "-S", "root")] = value
                outputs[("/usr/sbin/sshd", "-T")] = "port 2222\n"
                rc, out, err, calls = self.invoke(outputs)
                self.assertEqual(rc, 1)
                self.assertEqual(set(calls), set(READS))
                self.assertIn("FAILED", err)
                self.assertIn("table inet filter { }", out)
                self.assertNotIn("PRIVATE", out + err)
        # Empty nft output is a valid empty ruleset, not a failed read.
        outputs = dict(READS)
        outputs[("/usr/sbin/nft", "list", "ruleset")] = ""
        rc, out, _, _ = self.invoke(outputs)
        self.assertEqual(rc, 0)
        self.assertIn("(empty ruleset)", out)

    def test_executable_ignores_caller_python_modules(self):
        # Exercise the installed shebang, not an import with mocked isolation.
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as work:
            Path(work, "subprocess.py").write_text('raise RuntimeError("PRIVATE-INJECTION")')
            result = subprocess.run(
                [str(PATH), "/etc/shadow"], cwd=work,
                env={**os.environ, "PYTHONPATH": work, "PYTHONHOME": work},
                capture_output=True, text=True, timeout=5,
            )
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("platform-gateway-audit:", result.stderr)
        self.assertNotIn("PRIVATE", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_no_privilege_or_arguments_never_runs_a_child(self):
        for uid, argv in ((1000, ()), (0, ("--help",)), (0, ("/etc/shadow",)), (0, (";id",))):
            rc, _, err, calls = self.invoke({}, uid=uid, argv=argv)
            self.assertEqual(rc, 1)
            self.assertTrue(err)
            self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
