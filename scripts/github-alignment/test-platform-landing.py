#!/usr/bin/env python3
"""Qualify an installed protected client, not a replacement landing engine.

Run explicitly with --octopool /absolute/path/to/octopool. All GitHub responses
are synthetic. A private HOME and a capture-only native backend prevent use of
the operator's credentials. No repository, relay or provider write is made.
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


HEAD = "a" * 40
BODY = "Reviewed private-marker fix.\n\nCo-authored-by: Example <example@example.invalid>\n"
BACKEND = r'''#!/usr/bin/env python3
import json, os, pathlib, sys
args = sys.argv[1:]
files = {}
inputs = {}
for arg in args:
    if arg.startswith("--body-file=") or arg.startswith("--input="):
        path = pathlib.Path(arg.split("=", 1)[1])
        files[str(path)] = {"body": path.read_text(),
                            "mode": path.stat().st_mode & 0o777}
        if arg.startswith("--input="):
            inputs[str(path)] = path.read_text()
with open(os.environ["CAPTURE"], "a") as out:
    out.write(json.dumps({"args": args, "files": files, "inputs": inputs,
                          "stdin": sys.stdin.read()}) + "\n")
# This is a capture boundary, not a simulated GitHub state machine.
print("synthetic child response", file=sys.stderr)
sys.exit(int(os.environ["CHILD_EXIT"]))
'''


class InstalledClient(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="platform-landing-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        backend = self.root / "gh"
        backend.write_text(BACKEND)
        backend.chmod(0o700)
        policy = self.root / "policy.json"
        policy.write_text(json.dumps({"schema_version": 1, "rules": [
            {"pattern": "private-marker", "replacement": "public-marker"}]}))
        self.body = self.root / "body.md"
        self.body.write_text(BODY)
        self.capture = self.root / "capture.jsonl"
        # Deliberately do not inherit tokens, proxy settings, auth or CLI flags.
        self.env = {"PATH": os.defpath, "HOME": str(self.root),
                    "XDG_CONFIG_HOME": str(self.root / "config"),
                    "XDG_CACHE_HOME": str(self.root / "cache"),
                    "GH_CONFIG_DIR": str(self.root / "gh-config"),
                    "OCTOPOOL_GH_PATH": str(backend),
                    "OCTOPOOL_STRING_REWRITE_FILE": str(policy),
                    "OCTOPOOL_DIAGNOSTICS": "1",
                    "CAPTURE": str(self.capture), "CHILD_EXIT": "0"}

    def merge(self, *flags):
        return subprocess.run(
            [str(CLIENT), "gh", "pr", "merge", "123",
             "--repo=arcforgelabs/platform", "--squash", *flags],
            cwd=self.root, env=self.env, input="", text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)

    def auto(self, *extra):
        return self.merge("--match-head-commit=" + HEAD, "--auto",
                          "--subject=fix: private-marker",
                          "--body-file=" + str(self.body), *extra)

    def captures(self):
        if not self.capture.exists():
            return []
        records = [json.loads(line) for line in self.capture.read_text().splitlines()]
        # Octopool can inspect quota before dispatch. Permit only this read.
        for record in records:
            if record["args"][:2] == ["api", "rate_limit"]:
                self.assertEqual(record["args"],
                                 ["api", "rate_limit", "--hostname=github.com", "--cache=60s"])
            else:
                self.assertIn(record["args"][:2], [["pr", "merge"], ["api", "repos/arcforgelabs/platform/pulls/123/merge"]])
        return [record for record in records if record["args"][:2] != ["api", "rate_limit"]]

    def test_explicit_auto_preserves_head_and_protects_text(self):
        result = self.auto()
        self.assertEqual(result.returncode, 0, result.stderr)
        captures = self.captures()
        self.assertEqual(len(captures), 1, captures)
        capture = captures[0]
        self.assertIn("--match-head-commit=" + HEAD, capture["args"])
        self.assertIn("--auto", capture["args"])
        self.assertIn("--subject=fix: public-marker", capture["args"])
        self.assertEqual(capture["stdin"], "")
        self.assertEqual(len(capture["files"]), 1)
        for path, snapshot in capture["files"].items():
            self.assertEqual(snapshot["body"], BODY.replace("private-marker", "public-marker"))
            self.assertEqual(snapshot["mode"], 0o600)
            self.assertNotEqual(path, str(self.body))
            self.assertFalse(Path(path).exists())
        self.assertEqual(self.body.read_text(), BODY)
        # A child success is not proof of a completed merge.
        self.assertIn("child_started=true", result.stderr)

    def test_explicit_immediate_preserves_head_and_protected_text(self):
        result = self.merge("--match-head-commit=" + HEAD,
                            "--subject=fix: private-marker",
                            "--body-file=" + str(self.body))
        self.assertEqual(result.returncode, 0, result.stderr)
        captures = self.captures()
        self.assertEqual(len(captures), 1, captures)
        capture = captures[0]
        self.assertEqual(capture["args"][0:3], ["api", "repos/arcforgelabs/platform/pulls/123/merge", "--method=PUT"])
        self.assertNotIn("--auto", capture["args"])
        self.assertEqual(capture["stdin"], "")
        self.assertEqual(len(capture["inputs"]), 1)
        path, body = next(iter(capture["inputs"].items()))
        self.assertEqual(json.loads(body), {"commit_message": BODY.replace("private-marker", "public-marker"),
                                           "merge_method": "squash", "sha": HEAD,
                                           "commit_title": "fix: public-marker"})
        self.assertEqual(capture["files"][path]["mode"], 0o600)
        self.assertFalse(Path(path).exists())
        self.assertEqual(self.body.read_text(), BODY)

    def test_unsafe_shapes_refuse_before_native_child(self):
        cases = [[], ["--match-head-commit=short"],
                 ["--match-head-commit=" + HEAD, "--auto"],
                 ["--match-head-commit=" + HEAD, "--admin"],
                 ["--match-head-commit=" + HEAD, "--disable-auto"]]
        for flags in cases:
            with self.subTest(flags=flags):
                result = self.merge(*flags)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.captures(), [])
                self.assertIn("child_started=false", result.stderr)

    def test_no_fallback_without_login_does_not_dispatch(self):
        self.env["OCTOPOOL_NO_FALLBACK"] = "1"
        result = self.merge("--match-head-commit=" + HEAD,
                            "--subject=fix: fixture", "--body-file=" + str(self.body))
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.captures(), [])

    def test_policy_failure_refuses_before_native_child(self):
        Path(self.env["OCTOPOOL_STRING_REWRITE_FILE"]).write_text("invalid")
        result = self.auto()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.captures(), [])

    def test_lost_response_is_one_attempt_not_replayed(self):
        self.env["CHILD_EXIT"] = "19"
        result = self.auto()
        self.assertEqual(result.returncode, 19, result.stderr)
        self.assertEqual(len(self.captures()), 1, self.captures())
        self.assertIn("child_started=true", result.stderr)
        self.assertIn("exit_code=19", result.stderr)
        # The test observes only local dispatch. The runbook owns reconciliation.


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--octopool", type=Path, required=True)
    args = parser.parse_args()
    if not args.octopool.is_absolute() or not args.octopool.is_file():
        parser.error("--octopool must name an installed absolute executable")
    CLIENT = args.octopool.resolve()
    unittest.main(argv=[sys.argv[0]], verbosity=2)
