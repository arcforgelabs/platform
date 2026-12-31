"""Exercise the real CLI and Git index with two local repositories."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("platform-core.py").resolve()


class ImportTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.private = self.root / "private"
        self.core = self.root / "public"
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": str(self.root / "config"),
                    "GIT_CONFIG_NOSYSTEM": "1", "GIT_ALLOW_PROTOCOL": "file"}
        for repo in (self.private, self.core):
            repo.mkdir()
            self.git(repo, "init", "-q", "-b", "main")
            (repo / "ui").mkdir()
            (repo / "ui/app").write_text("old")
        self.git(self.core, "config", "--global",
                 f"url.{self.core.as_uri()}.insteadOf",
                 "https://github.com/arcforgelabs/platform-core.git")
        self.pin = self.commit(self.core)
        self.lock = self.private / "platform-core.lock"
        self.lock.write_text(f"{self.pin}\nui/app\n")
        (self.private / "ui/config").write_text("private")
        self.base = self.commit(self.private)

    def git(self, repo, *args):
        return subprocess.check_output(["git", *args], cwd=repo, env=self.env, text=True).strip()

    def commit(self, repo):
        self.git(repo, "add", ".")
        self.git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.org",
                 "commit", "-qm", "fixture")
        return self.git(repo, "rev-parse", "HEAD")

    def cli(self, *args, error=None):
        result = subprocess.run([sys.executable, "-BI", SCRIPT, *args], cwd=self.private,
                                env=self.env, capture_output=True, text=True)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)

        return result.stderr

    def test_private_addition_warns_without_import(self):
        (self.private / "ui/new").write_text("local")
        self.git(self.private, "add", ".")
        output = self.cli("check", "--base", self.base)
        self.assertIn("default to private", output)
        self.assertIn("ui/new", output)
        self.assertNotIn("ui/new", self.lock.read_text())

    def test_update_only_listed_paths_and_verify_new_pin(self):
        (self.core / "ui/app").write_text("new")
        (self.core / "ui/config").write_text("example")
        pin = self.commit(self.core)
        self.cli("update", pin)
        self.assertEqual(self.git(self.private, "show", ":ui/app"), "new")
        self.assertEqual((self.private / "ui/app").read_text(), "new")
        self.assertEqual((self.private / "ui/config").read_text(), "private")
        self.assertEqual(self.lock.read_text(), f"{pin}\nui/app\n")
        self.cli("check", "--base", self.base)
        self.lock.write_text(f"{self.pin}\nui/app\n")
        self.cli("check", error="Core mismatch")

    def test_rollback_restores_pin_and_shared_code_together(self):
        (self.core / "ui/app").write_text("fixed")
        self.cli("update", self.commit(self.core))
        self.commit(self.private)
        self.cli("update", self.pin)
        self.assertEqual(self.git(self.private, "show", ":ui/app"), "old")
        self.assertEqual(self.lock.read_text().splitlines()[0], self.pin)
        self.cli("check")

    def test_live_proof_is_required_even_for_unchanged_lock(self):
        (self.private / ".github/scripts").mkdir(parents=True)
        (self.private / ".github/scripts/core-proof.py").write_text(
            "def import_proof(*args): raise SystemExit('fixture: no public pass')\n")
        self.cli("check", "--base", self.base, "--ci", error="fixture: no public pass")

    def test_offline_guard_and_dirty_update(self):
        self.core.rename(self.root / "offline")
        self.cli("check", "--base", self.base)
        (self.private / "ui/app").write_text("local")
        self.cli("update", self.pin, error="clean tracked")
        self.git(self.private, "add", ".")
        self.cli("check", "--base", self.base, error="Core mismatch")
        self.git(self.private, "rm", "-qf", "ui/app")
        self.cli("check", "--base", self.base, error="Core mismatch")

    def test_removal_and_escape(self):
        self.git(self.core, "rm", "-q", "ui/app")
        self.cli("update", self.commit(self.core), error="missing path")
        self.lock.write_text(f"{self.pin}\nui/../outside\n")
        self.cli("check", error="Invalid Core path")


if __name__ == "__main__":
    unittest.main()
