#!/usr/bin/env python3
"""Offline tests for test-lines-budget.py."""
import contextlib
import importlib.machinery
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
loader = importlib.machinery.SourceFileLoader("budget", str(HERE / "test-lines-budget.py"))
b = importlib.util.module_from_spec(importlib.util.spec_from_loader("budget", loader))
loader.exec_module(b)


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout.strip()


class Budget(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        git("init", "-q", "-b", "main")
        git("config", "user.email", "ci@example.invalid")
        git("config", "user.name", "ci")
        self.commit({"README.md": "x\n", "tests/old.py": "a\n" * 50})
        self.base = git("rev-parse", "HEAD")

    def tearDown(self):
        os.chdir(self.old)
        self.tmp.cleanup()

    def commit(self, files):
        for name, text in files.items():
            Path(name).parent.mkdir(parents=True, exist_ok=True)
            Path(name).write_text(text)
        git("add", ".")
        git("commit", "-q", "-m", "c")
        return git("rev-parse", "HEAD")

    def run_check(self, head):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(b.main(["x", self.base, head]), 0)
        return out.getvalue()

    def test_test_paths(self):
        for p in ["tests/a.py", "x/test-a.py", "x/test_a.py", "ui/a.test.ts", "ui/a.spec.mjs"]:
            self.assertTrue(b.is_test(p), p)
        for p in ["scripts/a.py", "docs/testing.md", "config/test-lines-allocations/x.txt"]:
            self.assertFalse(b.is_test(p), p)

    def test_under_the_allowance_is_quiet(self):
        head = self.commit({"tests/new.py": "a\n" * 400, "src.py": "b\n" * 900})
        self.assertNotIn("::warning", self.run_check(head))

    def test_deleted_lines_count_against_added(self):
        head = self.commit({"tests/new.py": "a\n" * 420, "tests/old.py": "a\n" * 20})
        self.assertNotIn("::warning", self.run_check(head))

    def test_over_the_allowance_warns_with_the_excess(self):
        head = self.commit({"tests/new.py": "a\n" * 450})
        out = self.run_check(head)
        self.assertIn("::warning", out)
        self.assertIn("50 over", out)

    def test_a_new_record_covers_the_excess(self):
        head = self.commit({"tests/new.py": "a\n" * 450,
                            "config/test-lines-allocations/c.txt": "# browser proof\n50\n"})
        self.assertNotIn("::warning", self.run_check(head))

    def test_an_old_record_gives_no_credit(self):
        self.commit({"config/test-lines-allocations/c.txt": "50\n"})
        self.base = git("rev-parse", "HEAD")
        head = self.commit({"tests/new.py": "a\n" * 450})
        self.assertIn("::warning", self.run_check(head))

    def test_a_bad_record_fails(self):
        with self.assertRaises(ValueError):
            b.record_value("12 13\n")


if __name__ == "__main__":
    unittest.main()
