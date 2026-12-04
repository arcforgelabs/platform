#!/usr/bin/env python3
"""Unauthorised candidate rejection; positive child flows have real socket tests."""
import importlib.machinery
import importlib.util
from pathlib import Path
import subprocess
import unittest

FILES = Path(__file__).resolve().parents[1] / "files"


class Holds(unittest.TestCase):
    def test_root_provider_dispatch_has_no_environment_or_read_mode_exception(self):
        source = (FILES / "platform-tofu").read_text()
        start = source.index("\njob_check() {")
        checker = source[start:source.index("\n}\n", start) + 3]
        block = checker + source[source.index("# Provider execution needs the live installed owner/child contract"):source.rindex('case "$mode" in')]
        for mode in ("tofu", "output", "roboforge-binding-input", "roboforge-provider-id", "roboforge-build-transport", "c0test-health-inputs", "apply", "destroy-target", "leak-guard-environment-plan", "leak-guard-environment-apply", "leak-guard-environment-reconcile"):
            run = subprocess.run(["bash", "-c", 'die() { exit 7; }; trusted() { :; }; LIBEXEC="$2"; mode="$1"; ' + block + '\necho reached', "test", mode, str(FILES)],
                env={"PATH": "/usr/bin:/bin", "PLATFORM_TOFU_JOB": "order-runner", "job_context_ok": "1"}, capture_output=True, text=True)
            self.assertEqual((run.returncode, run.stdout), (7, ""), mode)
        for mode in ("plan", "list-outputs", "retire-state"):
            run = subprocess.run(["bash", "-c", 'die() { exit 7; }; mode="$1"; ' + block + '\necho reached', "test", mode], capture_output=True, text=True)
            self.assertEqual((run.returncode, run.stdout), (0, "reached\n"), mode)

    def test_paid_order_candidate_import_cannot_execute_payload(self):
        loader = importlib.machinery.SourceFileLoader("held_order", str(FILES / "platform-order-runner"))
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(module)
        with self.assertRaisesRegex(module.Refused, "unattended candidate"):
            module.source_module("payload", "/untrusted/candidate.py")


if __name__ == "__main__":
    unittest.main()
