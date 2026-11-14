#!/usr/bin/env python3
"""Offline tests for ci-scope.py: which pushes and pull requests pick which lanes."""
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


s = load("ci_scope", HERE / "ci-scope.py")


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout.strip()


class Changed(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)
        git("init", "-q", "-b", "main")
        git("config", "user.email", "ci@example.invalid")
        git("config", "user.name", "ci")
        Path("a.txt").write_text("a\n")
        git("add", ".")
        git("commit", "-q", "-m", "one")
        self.one = git("rev-parse", "HEAD")
        Path("docs").mkdir()
        Path("docs/b.md").write_text("b\n")
        git("add", ".")
        git("commit", "-q", "-m", "two")
        self.two = git("rev-parse", "HEAD")

    def tearDown(self):
        os.chdir(self.old)
        self.tmp.cleanup()

    def test_push_selects_only_the_changed_paths(self):
        self.assertEqual(s.changed("push", self.one, self.two), ["docs/b.md"])

    def test_pull_request_selects_only_the_changed_paths(self):
        self.assertEqual(s.changed("pull_request", self.one, self.two), ["docs/b.md"])

    def test_new_branch_push_runs_every_lane(self):
        self.assertIsNone(s.changed("push", "0" * 40, self.two))
        self.assertIsNone(s.changed("push", "", self.two))

    def test_unknown_previous_commit_runs_every_lane(self):
        self.assertIsNone(s.changed("push", "f" * 40, self.two))

    def test_manual_run_runs_every_lane(self):
        self.assertIsNone(s.changed("workflow_dispatch", self.one, self.two))


class Globs(unittest.TestCase):
    def test_globs(self):
        self.assertTrue(s.regex("docs/**").match("docs/a/b.md"))
        self.assertFalse(s.regex("docs/*").match("docs/a/b.md"))
        self.assertTrue(s.regex("**").match("x/y"))


if __name__ == "__main__":
    unittest.main()
