#!/usr/bin/env python3
"""Offline tests for ci-scope.py: which pushes and pull requests pick which lanes."""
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

HERE = Path(__file__).resolve().parent


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


s = load("ci_scope", HERE / "ci-scope.py")


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout.strip()


class Repo(unittest.TestCase):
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


class Changed(Repo):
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


class Reuse(Repo):
    FILES = [("a1", "ansible/x.yml"), ("d1", "docs/a.md"), ("c1", ".github/workflows/ci.yml")]

    def test_fingerprint_follows_only_lane_inputs_and_ci_files(self):
        base = s.fingerprint(["ansible/**"], self.FILES)
        docs = [r if r[1] != "docs/a.md" else ("d2", r[1]) for r in self.FILES]
        self.assertEqual(s.fingerprint(["ansible/**"], docs), base)
        lane = [r if r[1] != "ansible/x.yml" else ("a2", r[1]) for r in self.FILES]
        self.assertNotEqual(s.fingerprint(["ansible/**"], lane), base)
        ci = [r if r[1] != ".github/workflows/ci.yml" else ("c2", r[1]) for r in self.FILES]
        self.assertNotEqual(s.fingerprint(["ansible/**"], ci), base)

    def test_only_an_allowed_ref_counts(self):
        allowed = {"refs/heads/main", "refs/pull/7/merge"}
        self.assertTrue(s.reusable("x", "f", lambda k: {"refs/heads/main"}, allowed))
        self.assertTrue(s.reusable("x", "f", lambda k: {"refs/pull/7/merge"}, allowed))
        self.assertFalse(s.reusable("x", "f", lambda k: {"refs/pull/8/merge"}, allowed))
        self.assertFalse(s.reusable("x", "f", lambda k: set(), allowed))

    def run_main(self, head_repo, refs, reuse="", repo="o/r", draft="false", event="pull_request"):
        env = {"SCOPES": '{"checks-roles": ["ansible/**"], "check-shard": ["ansible/**"]}', "REUSE_LANES": "checks-roles",
               "EVENT": event, "BASE": self.two, "HEAD": git("rev-parse", "HEAD"),
               "GH_TOKEN": "t", "REPO": repo, "PR_REF": "refs/pull/7/merge", "HEAD_REPO": head_repo, "REUSE": reuse,
               "DRAFT": draft}
        out = io.StringIO()
        with mock.patch.dict(os.environ, env), mock.patch.object(s, "cache_refs", lambda *a: refs), \
                contextlib.redirect_stdout(out):
            s.main()
        return out.getvalue()

    def test_fork_entry_on_its_own_ref_runs_the_lane(self):
        # A pull request run can save any key under its own ref. For a branch
        # in this repository the author is trusted; for a fork it proves nothing.
        Path("ansible").mkdir()
        Path("ansible/x.yml").write_text("x\n")
        git("add", ".")
        git("commit", "-q", "-m", "three")
        own = {"refs/pull/7/merge"}
        self.assertIn("checks_roles=true\n", self.run_main("stranger/r", own))
        self.assertIn("checks_roles=true\n", self.run_main("", own))
        self.assertIn("checks_roles=false\n", self.run_main("o/r", own))
        self.assertIn("checks_roles=false\n", self.run_main("stranger/r", {"refs/heads/main"}))
        # An empty repository name on both sides is not "the same repository".
        self.assertIn("checks_roles=true\n", self.run_main("", own, repo=""))
        # The kill switch wins over a good entry.
        self.assertIn("checks_roles=true\n", self.run_main("o/r", own, reuse="off"))

    def test_draft_defers_only_the_heavy_lanes(self):
        Path("ansible").mkdir()
        Path("ansible/x.yml").write_text("x\n")
        git("add", ".")
        git("commit", "-q", "-m", "three")
        out = self.run_main("o/r", set(), draft="true")
        self.assertIn("checks_roles=false\n", out)
        self.assertIn("check_shard=true\n", out)
        self.assertIn("deferred=checks-roles\n", out)
        for ready in (self.run_main("o/r", set()), self.run_main("o/r", set(), draft="")):
            self.assertIn("checks_roles=true\n", ready)
            self.assertIn("deferred=\n", ready)
        # A lane that a passed entry already covers is reused, not deferred.
        out = self.run_main("o/r", {"refs/heads/main"}, draft="true")
        self.assertIn("reused=checks-roles\n", out)
        self.assertIn("deferred=\n", out)
        # Only a pull request can be a draft.
        out = self.run_main("o/r", set(), draft="true", event="workflow_dispatch")
        self.assertIn("checks_roles=true\n", out)
        self.assertIn("deferred=\n", out)

    def run_push(self, refs, pr_ref, reuse=""):
        env = {"SCOPES": '{"checks-roles": ["ansible/**"]}', "REUSE_LANES": "checks-roles",
               "EVENT": "push", "BASE": self.two, "HEAD": git("rev-parse", "HEAD"),
               "GH_TOKEN": "t", "REPO": "o/r", "PR_REF": "", "HEAD_REPO": "", "REUSE": reuse}
        out = io.StringIO()
        with mock.patch.dict(os.environ, env), mock.patch.object(s, "cache_refs", lambda *a: refs), \
                mock.patch.object(s, "merged_pr_ref", lambda *a: pr_ref), contextlib.redirect_stdout(out):
            s.main()
        return out.getvalue()

    def test_main_push_reuses_only_its_merged_pull_request_or_main(self):
        Path("ansible").mkdir()
        Path("ansible/x.yml").write_text("x\n")
        git("add", ".")
        git("commit", "-q", "-m", "three")
        own = {"refs/pull/7/merge"}
        self.assertIn("checks_roles=false\n", self.run_push(own, "refs/pull/7/merge"))
        self.assertIn("checks_roles=false\n", self.run_push({"refs/heads/main"}, ""))
        # Another pull request's entry, or no merged pull request found, proves nothing.
        self.assertIn("checks_roles=true\n", self.run_push({"refs/pull/8/merge"}, "refs/pull/7/merge"))
        self.assertIn("checks_roles=true\n", self.run_push(own, ""))
        self.assertIn("checks_roles=true\n", self.run_push(own, "refs/pull/7/merge", reuse="off"))

    def test_merged_pr_ref_needs_one_same_repository_pull_request_merged_as_the_commit(self):
        sha = "a" * 40
        good = {"number": 7, "merge_commit_sha": sha, "merged_at": "2026-11-15T00:00:00Z",
                "head": {"repo": {"full_name": "o/r"}}, "base": {"ref": "main"}}

        def answer(pulls):
            body = io.BytesIO(__import__("json").dumps(pulls).encode())
            body.__enter__ = lambda *a: body
            body.__exit__ = lambda *a: False
            return mock.patch.object(s.urllib.request, "urlopen", lambda *a, **k: body)

        with answer([good]):
            self.assertEqual(s.merged_pr_ref("o/r", "t", sha), "refs/pull/7/merge")
        for bad in ({**good, "head": {"repo": {"full_name": "stranger/r"}}}, {**good, "head": {"repo": None}},
                    {**good, "merge_commit_sha": "b" * 40}, {**good, "merged_at": None},
                    {**good, "base": {"ref": "other"}}, {**good, "number": "7"}):
            with answer([bad]):
                self.assertEqual(s.merged_pr_ref("o/r", "t", sha), "", bad)
        with answer([good, {**good, "number": 8}]):
            self.assertEqual(s.merged_pr_ref("o/r", "t", sha), "")

        def boom(*a, **k):
            raise OSError("no network")
        with mock.patch.object(s.urllib.request, "urlopen", boom), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(s.merged_pr_ref("o/r", "t", sha), "")

    def test_mode_change_changes_the_fingerprint(self):
        Path("ansible").mkdir()
        Path("ansible/run").write_text("x\n")
        git("add", ".")
        before = s.fingerprint(["ansible/**"], s.tracked())
        git("update-index", "--chmod=+x", "ansible/run")
        self.assertNotEqual(s.fingerprint(["ansible/**"], s.tracked()), before)

    def test_rename_and_odd_names_still_select_the_lane(self):
        Path("ansible").mkdir()
        Path("ansible/x.yml").write_text("one long line of content to rename\n")
        Path("ansible/é b.yml").write_text("y\n")
        git("add", ".")
        git("commit", "-q", "-m", "three")
        three = git("rev-parse", "HEAD")
        git("mv", "ansible/x.yml", "moved.yml")
        git("commit", "-q", "-m", "four")
        self.assertIn("ansible/x.yml", s.changed("pull_request", three, git("rev-parse", "HEAD")))
        self.assertIn("ansible/é b.yml", s.changed("pull_request", self.two, three))

    def test_lookup_error_runs_the_lane(self):
        def boom(key):
            raise OSError("no network")
        self.assertFalse(s.reusable("x", "f", boom, {"refs/heads/main"}))


class Globs(unittest.TestCase):
    def test_globs(self):
        self.assertTrue(s.regex("docs/**").match("docs/a/b.md"))
        self.assertFalse(s.regex("docs/*").match("docs/a/b.md"))
        self.assertTrue(s.regex("**").match("x/y"))
        # A newline in a name must not hide a file from its lane.
        self.assertTrue(s.regex("**").match("x/ev\nil.yaml"))
        self.assertTrue(s.regex("ansible/**").match("ansible/t\n.yml"))
        self.assertTrue(s.regex("docs/*").match("docs/a\nb.md"))


class ToolShelfInputs(unittest.TestCase):
    """The tool shelf test runs only on its own inputs (roles-tool-shelf in
    ci.yml). Every shelf source in the role defaults must select it, or a
    change to that source would skip the test."""

    def test_every_shelf_source_selects_the_tool_shelf_test(self):
        import json
        import re
        root = HERE.parents[1]
        ci = (root / ".github/workflows/ci.yml").read_text()
        raw = re.search(r"SCOPES: '(.*?)'\n", ci, re.S).group(1)
        scopes = json.loads(re.sub(r"\s*\n\s*", " ", raw))
        pats = [s.regex(g) for g in scopes["roles-tool-shelf"]]
        defaults = (root / "ansible/roles/gateway-runner/defaults/main.yml").read_text()
        sources = re.findall(r"src: ([^,}\s]+)", defaults)
        self.assertGreater(len(sources), 10)
        for src in sources + ["ansible/roles/gateway-runner/tests/test-tool-shelf.py",
                              "ansible/roles/gateway-runner/tasks/shelf.yml"]:
            with self.subTest(src=src):
                self.assertTrue(any(p.match(src) for p in pats), src)


if __name__ == "__main__":
    unittest.main()
