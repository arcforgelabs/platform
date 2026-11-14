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


class Reuse(unittest.TestCase):
    FILES = [("a1", "ansible/x.yml"), ("d1", "docs/a.md"), ("c1", ".github/workflows/ci.yml")]

    def test_fingerprint_follows_only_lane_inputs_and_ci_files(self):
        base = s.fingerprint(["ansible/**"], self.FILES)
        docs = [r if r[1] != "docs/a.md" else ("d2", r[1]) for r in self.FILES]
        self.assertEqual(s.fingerprint(["ansible/**"], docs), base)
        lane = [r if r[1] != "ansible/x.yml" else ("a2", r[1]) for r in self.FILES]
        self.assertNotEqual(s.fingerprint(["ansible/**"], lane), base)
        ci = [r if r[1] != ".github/workflows/ci.yml" else ("c2", r[1]) for r in self.FILES]
        self.assertNotEqual(s.fingerprint(["ansible/**"], ci), base)

    def test_only_main_or_this_pull_request_counts(self):
        allowed = {"refs/heads/main", "refs/pull/7/merge"}
        self.assertTrue(s.reusable("x", "f", lambda k: {"refs/pull/7/merge"}, allowed))
        self.assertTrue(s.reusable("x", "f", lambda k: {"refs/heads/main"}, allowed))
        self.assertFalse(s.reusable("x", "f", lambda k: {"refs/pull/8/merge"}, allowed))
        self.assertFalse(s.reusable("x", "f", lambda k: set(), allowed))

    def test_lookup_error_runs_the_lane(self):
        def boom(key):
            raise OSError("no network")
        self.assertFalse(s.reusable("x", "f", boom, {"refs/heads/main"}))


class Globs(unittest.TestCase):
    def test_globs(self):
        self.assertTrue(s.regex("docs/**").match("docs/a/b.md"))
        self.assertFalse(s.regex("docs/*").match("docs/a/b.md"))
        self.assertTrue(s.regex("**").match("x/y"))


if __name__ == "__main__":
    unittest.main()
