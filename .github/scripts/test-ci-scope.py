#!/usr/bin/env python3
"""Offline tests for ci-scope.py: which pushes and pull requests pick which lanes."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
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
    def test_core_drift_blocks_pr_before_any_lane_outputs(self):
        Path("scripts").mkdir()
        Path("scripts/platform-core.py").write_text(
            "import os, sys\n"
            f"assert sys.argv[1:] == ['check', '--base', '{self.one}']\n"
            "assert 'GH_TOKEN' not in os.environ and 'GITHUB_TOKEN' not in os.environ\n"
            "sys.exit('fixture: Core drift')\n")
        result = subprocess.run([sys.executable, "-I", str(HERE / "ci-scope.py")],
                                env=dict(os.environ, EVENT="pull_request", BASE=self.one, HEAD=self.two,
                                         SCOPES="{}", REUSE="off", GH_TOKEN="", GITHUB_TOKEN=""),
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("fixture: Core drift", result.stderr)
        self.assertEqual(result.stdout, "")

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

    def run_main(self, head_repo, refs, reuse="", repo="o/r", event="pull_request", native=False):
        env = {"SCOPES": '{"checks-roles": ["ansible/**"], "check-shard": ["ansible/**"]}', "REUSE_LANES": "checks-roles",
               "EVENT": event, "BASE": self.two, "HEAD": git("rev-parse", "HEAD"),
               "GH_TOKEN": "t", "REPO": repo, "PR_REF": "refs/pull/7/merge", "HEAD_REPO": head_repo, "REUSE": reuse}
        out = io.StringIO()
        if native:
            env["SCOPES"] = '{"checks-c0test-native": ["scripts/c0test-native/**"]}'
            env["REUSE_LANES"] = "checks-c0test-native"
        lookup = mock.Mock(return_value=refs)
        with mock.patch.dict(os.environ, {"RUNNER_NAME": "", **env}), mock.patch.object(s, "cache_refs", lookup), \
                contextlib.redirect_stdout(out):
            s.main()
        if reuse == "off":
            lookup.assert_not_called()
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

    def run_push(self, refs, pr_ref, reuse="", green=None, before=None, ref="refs/heads/main", runner=""):
        env = {"SCOPES": '{"checks-roles": ["ansible/**"], "check-docs": ["docs/**"]}', "REUSE_LANES": "checks-roles",
               "RUNNER_NAME": runner, "EVENT": "push", "REF": ref, "BASE": before or self.two, "HEAD": git("rev-parse", "HEAD"),
               "GH_TOKEN": "t", "REPO": "o/r", "PR_REF": "", "HEAD_REPO": "", "REUSE": reuse}
        prs = pr_ref if callable(pr_ref) else (lambda repo, token, sha: pr_ref)
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"RUNNER_NAME": "", **env}), mock.patch.object(s, "cache_refs", lambda *a: refs), \
                mock.patch.object(s, "last_green", lambda *a: self.two if green is None else green), \
                mock.patch.object(s, "merged_pr_ref", prs), contextlib.redirect_stdout(out):
            s.main()
        return out.getvalue()

    def commit(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(path + "\n")
        git("add", ".")
        git("commit", "-q", "-m", path)
        return git("rev-parse", "HEAD")

    def test_main_push_compares_with_the_last_green_commit(self):
        # The run of "three" did not pass: the run of "four" tests both.
        three = self.commit("ansible/x.yml")
        four = self.commit("docs/c.md")
        out = self.run_push(set(), "", before=three)
        self.assertIn("checks_roles=true\n", out)
        self.assertIn("check_docs=true\n", out)
        out = self.run_push(set(), "", green=three, before=three)
        self.assertIn("checks_roles=false\n", out)
        self.assertIn("check_docs=true\n", out)
        # A re-run of the green commit itself compares with the commit before it.
        out = self.run_push(set(), "", green=four, before=three)
        self.assertIn("checks_roles=false\n", out)
        self.assertIn("check_docs=true\n", out)

    def test_disposable_pr_does_not_read_pass_markers(self):
        self.commit(".github/scripts/test-ci-scope.py")
        output = self.run_main("o/r", {"refs/pull/7/merge"}, reuse="off")
        self.assertIn("checks_roles=true\n", output)
        self.assertIn("check_shard=true\n", output)
        self.assertIn("reused=\n", output)

    def test_disposable_pr_requires_fresh_native_builds(self):
        self.commit("scripts/c0test-native/build.py")
        with mock.patch.object(s, "native_pass", return_value="22/1/1") as proof:
            out = self.run_main("o/r", {"refs/pull/7/merge"}, reuse="off", native=True)
        proof.assert_not_called()
        self.assertIn("checks_c0test_native=true\n", out)
        self.assertIn("reused=\n", out)

    def test_google_main_uses_same_selector_as_hosted(self):
        self.commit("docs/c.md")
        refs = {"refs/heads/main"}
        hosted = self.run_push(refs, "", green=self.two)
        self.assertIn("checks_roles=false\n", hosted)
        out = self.run_push(refs, "", green=self.two, runner="platform-gce-main-" + "a" * 32)
        self.assertEqual(out, hosted)
        self.assertIn("check_docs=true\n", out)

    def test_worker_inputs_only_for_modifications(self):
        path = "ui/worker/example.ts"
        self.commit(path)
        self.assertEqual(s.worker_changes([path], self.two, "HEAD"), [])
        Path(path).write_text("export const changed = true")
        git("commit", "-qam", "modify")
        self.assertEqual(s.worker_changes([path], "HEAD^", "HEAD"), ["worker/example.ts"])
        self.assertEqual(s.worker_changes(["ui/worker/pg/setup.ts"], self.two, "HEAD"), [])
        self.assertEqual(s.worker_changes(["ui/vite.config.ts"], self.two, "HEAD"), [])

    def test_timing_order_preserves_unknown_and_tied_parts(self):
        with mock.patch.object(s, "read", return_value='{"seconds":{"x (a)":3,"x (b)":9,"x (c)":9}}'):
            self.assertEqual(s.longest_first("x", "abcd"), list("dbca"))

    def test_a_release_branch_push_runs_every_lane_and_reuses_nothing(self):
        self.commit("docs/c.md")
        own = {"refs/heads/main"}
        out = self.run_push(own, "", green=self.two, before=self.two, ref="refs/heads/release/2026.11.4")
        self.assertIn("checks_roles=true\n", out)
        self.assertIn("reused=\n", out)
        self.assertIn("checks_roles=false\n", self.run_push(own, "", green=self.two, before=self.two))

    def test_main_push_on_doubt_runs_every_lane(self):
        self.commit("docs/c.md")
        git("checkout", "-q", "-b", "side", self.one)
        side = self.commit("docs/side.md")
        git("checkout", "-q", "main")
        for green in ("", side, "f" * 40):
            out = self.run_push(set(), "", green=green, before=self.two)
            self.assertIn("checks_roles=true\n", out, green)
        with mock.patch.object(s, "MAX_GREEN_GAP", 0):
            self.assertIn("checks_roles=true\n", self.run_push(set(), "", green=self.two, before=self.two))
        self.assertIn("checks_roles=false\n", self.run_push(set(), "", green=self.two, before=self.two))

    def test_main_push_reuses_pull_requests_merged_since_the_last_green_commit(self):
        three = self.commit("ansible/x.yml")
        self.commit("docs/c.md")
        prs = lambda repo, token, sha: {three: "refs/pull/7/merge"}.get(sha, "")
        self.assertIn("checks_roles=false\n", self.run_push({"refs/pull/7/merge"}, prs, before=three))
        self.assertIn("checks_roles=true\n", self.run_push({"refs/pull/8/merge"}, prs, before=three))
        with mock.patch.object(s, "MAX_PR_LOOKUPS", 1):
            self.assertIn("checks_roles=true\n", self.run_push({"refs/pull/7/merge"}, prs, before=three))

    def test_last_green_needs_a_passed_main_push_run(self):
        good = {"event": "push", "head_branch": "main", "conclusion": "success", "head_sha": "a" * 40}

        def answer(data):
            body = io.BytesIO(json.dumps(data).encode())
            body.__enter__ = lambda *a: body
            body.__exit__ = lambda *a: False
            return mock.patch.object(s.urllib.request, "urlopen", lambda *a, **k: body)

        with answer({"workflow_runs": [good]}):
            self.assertEqual(s.last_green("o/r", "t"), "a" * 40)
        for bad in ({**good, "event": "workflow_dispatch"}, {**good, "head_branch": "x"},
                    {**good, "conclusion": "failure"}, {**good, "head_sha": "a" * 39}, {**good, "head_sha": None}):
            with answer({"workflow_runs": [bad]}):
                self.assertEqual(s.last_green("o/r", "t"), "", bad)
        with answer({"workflow_runs": []}):
            self.assertEqual(s.last_green("o/r", "t"), "")

        def boom(*a, **k):
            raise OSError("no network")
        with mock.patch.object(s.urllib.request, "urlopen", boom):
            self.assertEqual(s.last_green("o/r", "t"), "")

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


WF = """name: CI
on:
  push:
jobs:
  preflight:
    outputs:
      fingerprints: ${{ steps.scope.outputs.fingerprints }}
      checks_roles: ${{ steps.scope.outputs.checks_roles }}
      check_shard: ${{ steps.scope.outputs.check_shard }}
    steps:
    - name: Select lanes from changed paths
      env:
        SCOPES: '{"checks-roles": ["ansible/**"], "check-shard":
          ["tofu/**"], "it''s": []}'
      run: python3 pick
  check-additional:
    if: needs.preflight.outputs.check_shard == 'true'
    steps:
    - run: shard
  checks-roles:
    if: needs.preflight.outputs.checks_roles == 'true'
    steps:
    - run: roles
  ci-gate:
    steps:
    - run: gate
"""


class Workflow(unittest.TestCase):
    def test_policy_proof_must_run_with_security_fast(self):
        text = (HERE.parent / "workflows/ci.yml").read_text()
        _, jobs, scopes, _ = s.split_workflow(text)
        selected = s.selected_jobs(text, scopes, {"security-fast"})
        for job in ("security-fast", "security-policy"):
            self.assertIn(job, selected)
            self.assertIn(f"    - {job}\n", jobs["ci-gate"])
        fast = jobs["security-fast"]
        self.assertIn("needs: [preflight, security-policy]", fast)
        self.assertIn("POLICY_RESULT: ${{ needs.security-policy.result }}", fast)
        self.assertIn('run: test "$POLICY_RESULT" = success', fast)
        policy = jobs["security-policy"]
        self.assertIn("permissions:\n      contents: read", policy)
        for forbidden in ("secrets.", ": write", "download-artifact", "pull_request_target"):
            self.assertNotIn(forbidden, policy)

    def lanes(self, new, old=WF):
        return s.workflow_lanes(old, new)

    def test_reads_the_lane_path_lists(self):
        w = s.split_workflow(WF)
        self.assertEqual(w[2], {"checks-roles": ["ansible/**"], "check-shard": ["tofu/**"], "it's": []})
        self.assertEqual(w[3], {"checks-roles", "check-shard"})

    def test_a_lane_step_change_starts_only_that_lane(self):
        self.assertEqual(self.lanes(WF.replace("run: roles", "run: roles --more")), {"checks-roles"})
        self.assertEqual(self.lanes(WF.replace("run: shard", "run: shard2")), {"check-shard"})
        self.assertEqual(self.lanes(WF), set())

    def test_a_path_list_change_starts_only_its_lane(self):
        self.assertEqual(self.lanes(WF.replace('["tofu/**"]', '["tofu/**", "x/**"]')), {"check-shard"})

    def test_a_new_lane_starts_only_itself(self):
        new = WF.replace('"it\'\'s": []}', '"it\'\'s": [], "checks-new": ["n/**"]}').replace(
            "      check_shard: ${{ steps.scope.outputs.check_shard }}\n",
            "      check_shard: ${{ steps.scope.outputs.check_shard }}\n      checks_new: ${{ steps.scope.outputs.checks_new }}\n"
        ).replace("  ci-gate:\n", "  checks-new:\n    if: needs.preflight.outputs.checks_new == 'true'\n    steps:\n    - run: new\n  ci-gate:\n")
        self.assertEqual(self.lanes(new), {"checks-new"})

    def test_shared_or_unknown_changes_start_every_lane(self):
        for new in (WF.replace("on:\n  push:", "on:\n  pull_request:"),          # triggers
                    WF.replace("run: gate", "run: gate2"),                         # the gate
                    WF.replace("run: python3 pick", "run: python3 pick2"),         # preflight, not a lane part
                    WF.replace("fingerprints: ${{ steps.scope.outputs.fingerprints }}", "fingerprints: x"),
                    WF.replace("  checks-roles:\n    if: needs.preflight.outputs.checks_roles == 'true'\n    steps:\n    - run: roles\n", ""),
                    WF.replace("run: roles", "run: roles\n  other:\n    steps:\n    - run: x"),   # a job with no lane
                    WF.replace("SCOPES: '", "SCOPES: "),                           # does not read
                    WF.replace("SCOPES: '{", "SCOPES: '[").replace("[]}'", "[]]'"),
                    WF.replace("  check-additional:", "  checks-roles:"),        # a job name twice
                    WF.replace("    - run: roles\n", "    - &r run: roles\n"),     # an anchor
                    WF.replace("    - run: roles\n", "    - <<: {run: roles}\n"),  # a merge key
                    WF.replace("    - run: gate\n", "    - run: gate\npermissions: {}\n"),  # a key after the jobs
                    "", None):
            self.assertIsNone(self.lanes(new), new)
        self.assertIsNone(self.lanes(WF, old=None))

    def test_each_lane_fingerprint_holds_only_its_own_part(self):
        files = [("a1", "ansible/x.yml"), ("c1", ".github/workflows/ci.yml"), ("s1", ".github/scripts/ci-scope.py")]
        lanes = ["checks-roles", "check-shard"]

        def prints(text, rows=files):
            parts = s.lane_parts(text, lanes)
            return {lane: s.fingerprint(["ansible/**"], rows, parts[lane]) for lane in lanes}
        base = prints(WF)
        # The ci.yml blob itself no longer counts once its parts are read.
        self.assertEqual(prints(WF, [r if r[1] != ".github/workflows/ci.yml" else ("c2", r[1]) for r in files]), base)
        step = prints(WF.replace("run: roles", "run: roles --more"))
        self.assertNotEqual(step["checks-roles"], base["checks-roles"])
        self.assertEqual(step["check-shard"], base["check-shard"])
        for shared in (WF.replace("run: gate", "run: gate2"), WF.replace("on:\n  push:", "on:\n  pull_request:")):
            self.assertTrue(all(prints(shared)[lane] != base[lane] for lane in lanes))
        self.assertNotEqual(prints(WF, [r if r[1] != ".github/scripts/ci-scope.py" else ("s2", r[1]) for r in files])["checks-roles"],
                            base["checks-roles"])
        self.assertIsNone(s.lane_parts("not a workflow", lanes))


class WorkflowRun(Repo):
    def run_change(self, edit, more=None):
        Path(".github/workflows").mkdir(parents=True)
        Path(".github/workflows/ci.yml").write_text(WF)
        git("add", ".")
        git("commit", "-q", "-m", "workflow")
        base = git("rev-parse", "HEAD")
        Path(".github/workflows/ci.yml").write_text(edit(WF))
        for path, text in (more or {}).items():
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_text(text)
        git("add", ".")
        git("commit", "-q", "-m", "change")
        env = {"SCOPES": '{"checks-roles": ["ansible/**"], "check-shard": ["tofu/**"]}', "REUSE_LANES": "checks-roles",
               "EVENT": "pull_request", "BASE": base, "HEAD": git("rev-parse", "HEAD"), "GH_TOKEN": "", "REPO": "o/r",
               "PR_REF": "refs/pull/7/merge", "HEAD_REPO": "o/r", "REUSE": ""}
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"RUNNER_NAME": "", **env}), contextlib.redirect_stdout(out):
            s.main()
        return out.getvalue()

    def test_a_lane_step_change_runs_only_that_lane(self):
        out = self.run_change(lambda w: w.replace("run: roles", "run: roles --more"))
        self.assertIn("checks_roles=true\n", out)
        self.assertIn("check_shard=false\n", out)

    def test_a_shared_change_runs_every_lane(self):
        out = self.run_change(lambda w: w.replace("run: gate", "run: gate2"))
        self.assertIn("checks_roles=true\n", out)
        self.assertIn("check_shard=true\n", out)

    def test_a_scope_script_change_runs_every_lane(self):
        out = self.run_change(lambda w: w, {".github/scripts/ci-scope.py": "x\n"})
        self.assertIn("checks_roles=true\n", out)
        self.assertIn("check_shard=true\n", out)


class ReuseAcrossJobs(Repo):
    """A reused lane runs after all when its job also reads a lane that runs."""
    def run_pr(self, workflow):
        Path(".github/workflows").mkdir(parents=True, exist_ok=True)
        Path(".github/workflows/ci.yml").write_text(workflow)
        git("add", ".")
        git("commit", "-q", "-m", "workflow")
        base = git("rev-parse", "HEAD")
        for path in ("ansible/x.yml", "tofu/x.tf"):
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_text("x\n")
        git("add", ".")
        git("commit", "-q", "-m", "change")
        env = {"SCOPES": '{"checks-roles": ["ansible/**"], "check-shard": ["tofu/**"]}', "REUSE_LANES": "checks-roles",
               "EVENT": "pull_request", "BASE": base, "HEAD": git("rev-parse", "HEAD"), "GH_TOKEN": "t", "REPO": "o/r",
               "PR_REF": "refs/pull/7/merge", "HEAD_REPO": "o/r", "REUSE": ""}
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"RUNNER_NAME": "", **env}), mock.patch.object(s, "cache_refs", lambda *a: {"refs/heads/main"}), \
                contextlib.redirect_stdout(out):
            s.main()
        return out.getvalue()

    def test_a_chain_of_jobs_takes_back_each_linked_lane(self):
        jobs = {"one": {"a", "b"}, "two": {"b", "c"}, "three": {"d"}}
        self.assertEqual(s.unreuse(jobs, ["a", "b", "d"], {"c"}), {"a", "b"})
        self.assertEqual(s.unreuse(jobs, ["a", "b", "d"], set()), set())
        self.assertEqual(s.unreuse(None, ["a"], {"c"}), set())

    def test_a_reused_lane_alone_in_its_job_stays_reused(self):
        out = self.run_pr(WF)
        self.assertIn("checks_roles=false\n", out)
        self.assertIn("reused=checks-roles\n", out)
        self.assertIn('selected_jobs=["check-additional"]\n', out)

    def test_a_reused_lane_whose_job_reads_a_running_lane_runs(self):
        # Like checks-roles, whose OpenBao step reads roles_openbao.
        wf = WF.replace("    - run: roles\n", "    - run: roles\n    - if: needs.preflight.outputs.check_shard == 'true'\n      run: more\n")
        out = self.run_pr(wf)
        self.assertIn("checks_roles=true\n", out)
        self.assertIn("reused=\n", out)
        self.assertIn('selected_jobs=["check-additional","checks-roles"]\n', out)


class SelectedJobs(unittest.TestCase):
    def test_lists_each_job_that_reads_a_selected_lane(self):
        lanes = {"checks-roles": [], "check-shard": []}
        self.assertEqual(s.selected_jobs(WF, lanes, {"checks-roles"}), ["checks-roles"])
        self.assertEqual(s.selected_jobs(WF, lanes, set(lanes)), ["check-additional", "checks-roles"])
        self.assertEqual(s.selected_jobs(WF, lanes, set()), [])
        self.assertIsNone(s.selected_jobs("name: CI\n", lanes, set(lanes)))
        self.assertIsNone(s.selected_jobs(None, lanes, set(lanes)))


class RealWorkflow(unittest.TestCase):
    """The checked-in ci.yml reads, and its gate fails a skipped selected job."""
    text = (HERE.parent / "workflows" / "ci.yml").read_text(encoding="utf-8")

    def test_grouped_steps_require_reviewed_job_and_single_reader(self):
        _, blocks, scopes, _ = s.split_workflow(self.text)
        jobs = s.lane_jobs(self.text, scopes)
        for name, lane, other in (("check-additional", "check-shard", "check-docs"),
                                  ("checks-services", "checks-console", "checks-website"),
                                  ("checks-edge", "checks-edge-rules", "checks-edge-logs")):
            self.assertEqual(s.independent_steps(self.text, jobs, {lane}), {lane})
            self.assertIn(name, s.selected_jobs(self.text, scopes, {other}))
            self.assertEqual(s.independent_steps(self.text, jobs, set()), set())
            self.assertFalse(s.independent_steps(self.text, dict(jobs, extra={lane}), {lane}))
            edited = self.text.replace(blocks[name], blocks[name] + "    # new step\n")
            self.assertFalse(s.independent_steps(edited, jobs, {lane}))
            self.assertEqual(s.unreuse(jobs, [lane], {other}), {lane})

    def test_only_completed_unique_main_parent_covers_unchanged_lanes(self):
        head, parent = "a" * 40, "b" * 40
        repo = dict(full_name="arcforgelabs/platform")
        run = dict(id=2, run_attempt=1, head_sha=parent, repository=repo, head_repository=repo,
                   event="push", head_branch="main", path=s.WORKFLOW, status="completed", conclusion="success")
        page = dict(total_count=1, workflow_runs=[run])
        scopes = {"check-docs": ["docs/**"], "check-shard": ["tools/**"], "security-fast": []}
        jobs = {"check-additional": {"check-docs", "check-shard"}, "security-fast": {"security-fast"}}
        def eligible(path="docs/change"):
            with mock.patch.object(s, "changed", return_value=[path]):
                return s.late_green_lanes([head, parent], scopes, jobs, set(scopes))
        with mock.patch.dict(os.environ, dict(HEAD=head, REPO=repo["full_name"], EVENT="push",
                                              REF=s.TRUSTED_REF, GITHUB_RUN_ATTEMPT="1")),              mock.patch.object(s, "role_api", return_value=page):
            self.assertEqual(eligible(), {"check-shard"})
            for path in (s.WORKFLOW, *s.SCRIPT_FILES):
                self.assertFalse(eligible(path))
            for override in (dict(status="in_progress"), dict(conclusion="failure"), dict(path="other"),
                             dict(head_repository={}), dict(head_sha=head), dict(event="pull_request")):
                with mock.patch.dict(run, override):
                    self.assertFalse(eligible())
            with mock.patch.dict(page, total_count=2):
                self.assertFalse(eligible())
            with mock.patch.dict(os.environ, GITHUB_RUN_ATTEMPT="2"):
                self.assertFalse(eligible())

    def test_additional_jobs_follow_maps_register_and_policy_inputs(self):
        _, jobs, scopes, _ = s.split_workflow(self.text)
        lanes = s.job_lanes(jobs["check-additional"], scopes)

        def checks(path):
            return {lane for lane in lanes if any(s.regex(g).match(path) for g in scopes[lane])}

        for path in ("docs/ci-runners.md", "docs/architecture/notes.md", "docs/secrets/notes.md"):
            self.assertEqual(checks(path), set(), path)
        for path in ("docs/architecture/maps/new/theme.js", "docs/architecture/maps/build.js",
                     "docs/secrets/register.toml", "scripts/secrets/expiry-watch",
                     "docs/architecture/package.json", "docs/secrets/.gitattributes"):
            self.assertIn("check-docs", checks(path), path)
        self.assertIn("check-shard", checks("docs/ssh-exceptions.md"))
        self.assertIn("check-shard", checks("docs/tag-exceptions.md"))
        self.assertIn("checks-box-policy", checks("docs/box-exceptions.md"))

    def test_gateway_test_edits_keep_their_owning_jobs(self):
        _, _, scopes, _ = s.split_workflow(self.text)
        env = dict(SCOPES=json.dumps(scopes), EVENT="pull_request", REUSE_LANES="", GH_TOKEN="")
        role = "ansible/roles/openclaw-gateway/"
        setup = role + "tests/test-box-settings.py"
        for paths, stack, matrix in [
            ([role + "README.md"], False, False),
            ([setup], False, True),
            ([role + "tests/agent-maintenance.test.mjs"], False, True),
            ([role + "tests/test-isolation-test.py"], True, False),
            ([role + "tests/test-restore-test.py"], True, True),
            ([setup, role + "tests/test-new.py"], True, True),
            ([setup, "tofu/customers/main.tf"], True, True),
            ([setup, role + "tasks/main.yml"], True, True),
            (None, True, True),
        ]:
            with self.subTest(paths=paths), mock.patch.dict(os.environ, **env), \
                    mock.patch.object(s, "changed", return_value=paths), mock.patch.object(s, "tracked", return_value=[]), \
                    contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                s.main()
                selected = json.loads(dict(line.split("=", 1) for line in out.getvalue().splitlines())["selected_jobs"])
                self.assertEqual("checks-customer-stacks" in selected, stack)
                self.assertEqual("checks-customers-recommended-setup" in selected, matrix)
                self.assertIn("check-additional", selected)  # box policy and retired address

    def test_workspace_and_upload_proofs_have_a_single_owner(self):
        _, jobs, _, _ = s.split_workflow(self.text)
        roles = jobs["checks-roles"]
        for command in ("ansible/roles/openbao/tests/test-r2-audit.py",
                        "unittest discover -s scripts/openbao/workspace"):
            self.assertEqual(roles.count(command), 1)
            step = roles.split(command)[0].rsplit("    - name:", 1)[1]
            self.assertIn("if: matrix.part == 'snapshots'", step)
        self.assertNotIn(".test-shelf-1607", roles)

    def test_only_confirmed_newer_head_stops_pr_fanout(self):
        ref = "refs/pull/42/merge"
        get = mock.Mock(return_value={"head": {"sha": "a" * 40}})
        self.assertFalse(s.superseded(ref, "a" * 40, get))
        get.assert_called_once_with("pulls/42")
        self.assertTrue(s.superseded(ref, "b" * 40, get))
        self.assertFalse(s.superseded("refs/heads/main", "b" * 40, get))
        get.return_value = {"head": {"sha": "bad"}}
        self.assertFalse(s.superseded(ref, "a" * 40, get))
        get.side_effect = OSError()
        self.assertFalse(s.superseded(ref, "a" * 40, get))

    def test_role_selection_at_the_gate(self):
        _, _, scopes, _ = s.split_workflow(self.text)
        env = dict(SCOPES=json.dumps(scopes), EVENT="pull_request", REUSE_LANES="", GH_TOKEN="")
        base = ["gateway", "reset", "plans", "guards", "deployment", "snapshots", "contracts"]
        shelf = ["tool-shelf-1", "tool-shelf-2", "tool-shelf-3"]
        bao = ["openbao-server", "openbao-agent", "openbao-runner"]
        canary = "scripts/runner-canary/test-enroll.py"
        billing = "scripts/billing/prepaid_wallet.py"
        role = "ansible/roles/gateway-runner/"
        for paths, expected in [
            ([billing, "docs/README.md"], ["plans", "deployment"]),
            ([canary], ["openbao-runner"]),
            ([canary, s.WORKFLOW], base + ["openbao-runner"]),
            ([canary, billing], ["plans", "deployment", "openbao-runner"]),
            ([canary, "scripts/new/component"], base + ["openbao-runner"]),
            (["scripts/pr-lib/github.mjs"], ["contracts"]),
            (["scripts/support-lab/lab"], []),
            ([role + "files/platform-role-direct", role + "tests/test-role-self.py"],
             base[:5] + ["tool-shelf-list"]),
            ([role + "files/platform-role-direct", role + "tasks/shelf.yml"], base + shelf),
            ([role + "tests/test-role-self.py"], base[:5]),
            ([role + "tests/test-tool-shelf.py"], base + shelf),
            ([role + "templates/sudoers-operators.j2"], base + shelf),
            (["scripts/install-ansible"], base + shelf),
            (["scripts/openbao/test-raft-check.py"], ["snapshots"]),
            (["ansible/roles/openbao/tests/test-r2-audit.py"], ["snapshots"]),
            (["scripts/openbao/test-raft-check.py", "versions.yaml"], base + shelf + bao),
            (["scripts/openbao/workspace/workspace_owner.py",
              "scripts/openbao/workspace/test_workspace_owner.py"], base + bao),
            (["scripts/openbao/workspace/test_withdraw2847.py",
              "scripts/openbao/workspace/withdraw2847.py"], base + bao),
            (["scripts/openbao/workspace/private2847.py", "scripts/openbao/staff-login.py"], base + shelf + bao),
            (["scripts/openbao/workspace/new.py"], base + shelf + bao),
            (["scripts/openbao/test-reef-support-approval.py"], base + shelf + bao),
            ([".github/scripts/ci-scope.py"], base + shelf + bao),
            (None, base + shelf + bao),
        ]:
            with self.subTest(paths=paths), mock.patch.dict(os.environ, {"RUNNER_NAME": "", **env}), \
                    mock.patch.object(s, "changed", return_value=paths), \
                    mock.patch.object(s, "merge_base", return_value="before"), \
                    mock.patch.object(s, "show", return_value=self.text), \
                    mock.patch.object(s, "tracked", return_value=[]), \
                    contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                s.main()
                outputs = dict(line.split("=", 1) for line in out.getvalue().splitlines())
                self.assertCountEqual(json.loads(outputs["role_parts"]), expected)
                jobs = json.loads(outputs["selected_jobs"])
                self.assertEqual("checks-roles" in jobs, bool(expected))
                if paths == ["scripts/support-lab/lab"]:
                    self.assertIn("checks-extensions", jobs)

    def test_partial_worker_selection_never_proves_the_full_lane(self):
        _, _, scopes, _ = s.split_workflow(self.text)
        env = dict(SCOPES=json.dumps(scopes), EVENT="pull_request", REUSE_LANES="", GH_TOKEN="")
        with (mock.patch.dict(os.environ, env),
              mock.patch.object(s, "changed", return_value=["ui/worker/access.ts"]),
              mock.patch.object(s, "worker_changes", return_value=["worker/access.ts"]),
              mock.patch.object(s, "tracked", return_value=[]),
              contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO())):
            s.main()
        outputs = dict(line.split("=", 1) for line in out.getvalue().splitlines())
        self.assertCountEqual(json.loads(outputs["ui_parts"]), s.UI_PARTS)
        self.assertEqual(json.loads(outputs["worker_inputs"]), ["worker/access.ts"])
        self.assertEqual(outputs["ui_full"], "false")
        self.assertIn("needs.checks-ui.result == 'success' && needs.preflight.outputs.ui_full == 'true'", self.text)

    def test_core_coverage_preserves_private_jobs_and_never_saves_partial_pass(self):
        _, jobs, scopes, _ = s.split_workflow(self.text)
        lanes = {"checks-ui", "checks-ui-sign-in", "checks-customers-recommended-setup"}
        repo = "arcforgelabs/platform"
        env = dict(SCOPES=json.dumps({k: scopes[k] for k in lanes}), EVENT="pull_request",
                   REUSE_LANES="", REPO=repo, HEAD_REPO=repo, GH_TOKEN="test", PR_REF="")
        for enabled, matched in ((True, True), (True, False), (False, True)):
            use = enabled and matched
            with self.subTest(enabled=enabled, matched=matched), \
                    mock.patch.dict(os.environ, **env, REUSE="on" if enabled else "off"), \
                    mock.patch.object(s, "changed", return_value=None), \
                    mock.patch.object(s, "core_allowed", return_value=True), \
                    mock.patch.object(s, "fixture_proven", return_value=matched) as proof, \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                s.main({"console-browser", "console-signin"} if matched else set())
                result = dict(line.split("=", 1) for line in out.getvalue().splitlines())
                self.assertEqual(proof.call_count, int(enabled))
                self.assertEqual(result["core_gateway"], str(use).lower())
                for key, full, drop in (("ui", s.UI_PARTS, "browser"), ("customer", s.CUSTOMER_PARTS, "settings")):
                    self.assertCountEqual(json.loads(result[key + "_parts"]), [p for p in full if not use or p != drop])
                    self.assertEqual(result[key + "_full"], str(not use).lower())
                self.assertEqual(result["checks_ui_sign_in"], str(not use).lower())
                self.assertCountEqual(json.loads(result["selected_jobs"]), lanes - ({"checks-ui-sign-in"} if use else set()))
        self.assertIn("matrix.part == 'internal' && env.CORE_GATEWAY == 'true'", jobs["checks-customers-recommended-setup"])
        self.assertIn("node --test e2e/*.test.mjs e2e/fixtures/*.test.mjs", jobs["checks-ui"])

    def test_private_remainder_cache_requires_fresh_public_proof(self):
        _, _, scopes, _ = s.split_workflow(self.text)
        lanes = ("checks-ui", "checks-customers-recommended-setup")
        repo = "arcforgelabs/platform"
        env = dict(SCOPES=json.dumps({k: scopes[k] for k in lanes}), EVENT="pull_request", REUSE="on",
                   REUSE_LANES=",".join(lanes), REPO=repo, HEAD_REPO=repo, GH_TOKEN="test", PR_REF="")
        saved = set()
        for proof, restore in ((True, False), (False, False), (True, True)):
            with mock.patch.dict(os.environ, **env), mock.patch.object(s, "tracked", return_value=[]), \
                    mock.patch.object(s, "changed", return_value=None), \
                    mock.patch.object(s, "core_allowed", return_value=True), \
                    mock.patch.object(s, "fixture_proven", return_value=proof), \
                    mock.patch.object(s, "cache_refs", side_effect=lambda r,t,k: {s.TRUSTED_REF} if k in saved else set()), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                s.main({"console-browser"} if proof else set())
                result = dict(line.split("=", 1) for line in out.getvalue().splitlines())
                self.assertCountEqual(json.loads(result["selected_jobs"]), [] if restore else lanes)
                if not saved:
                    self.assertEqual((result["ui_full"], result["customer_full"]), ("true", "true"))
                    for lane, fp in json.loads(result["fingerprints"]).items():
                        saved.add(f"{s.KEY_PREFIX}-{lane}-{fp}")

    def test_changes_to_private_commands_restore_affected_checks(self):
        console = {"console-browser", "console-signin"}
        for lane, part in (("checks-ui", "browser"), ("checks-ui-sign-in", "signin"),
                           ("checks-customers-recommended-setup", "gateway")):
            changed = self.text.replace(f"  {lane}:\n", f"  {lane}:\n    name: changed\n")
            with mock.patch.object(s, "fixture_proven", return_value=True):
                self.assertEqual(s.core_parts(self.text, {lane}, console), {part})
                self.assertEqual(s.core_parts(changed, {lane}, console), set())

    def test_matrix_leaf_inputs_and_marker_safety(self):
        _, jobs, scopes, _ = s.split_workflow(self.text)
        env = dict(SCOPES=json.dumps(scopes), EVENT="pull_request", REUSE_LANES="", GH_TOKEN="")
        customer = "ansible/roles/openclaw-gateway/tests/test-"
        css = "ui/src/styles/theme.css"
        ui = ["worker-1", "worker-2", "worker-3", "browser", "build"]
        setup = ["setup", "profiles", "config", "settings", "internal", "sandbox", "beta", "octopool"]
        for paths, key, expected, full in [
            (["ui/src/features/claws/index.tsx"], "ui", ["browser", "build"], ui),
            (["ui/src/components/mascots.json"], "ui", ui, ui),
            (["tofu/customers/main.tf"], "customer", ["profiles", "config"], setup),
            (["tofu/customers/main.tf", "ansible/roles/openclaw-gateway/defaults/main.yml"],
             "customer", setup, setup),
            ([css], "ui", ["browser", "build"], ui),
            ([css, "ui/worker/access.ts"], "ui", ui, ui),
            (["ansible/roles/openclaw-gateway/tests/agent-maintenance.test.mjs"], "customer", ["settings"], setup),
            ([customer + "memory-scope.py"], "customer", ["setup", "sandbox"], setup),
            ([customer + "audit-repair.py", customer + "hubspot.py"], "customer",
             ["profiles", "internal", "sandbox"], setup),
            ([customer + "new.py"], "customer", setup, setup),
            ([customer + "team-layout.py", "versions.yaml"], "customer", setup, setup),
            ([css, ".github/scripts/ci-scope.py"], "ui", ui, ui),
            (None, "customer", setup, setup),
        ]:
            with self.subTest(paths=paths), mock.patch.dict(os.environ, {"RUNNER_NAME": "", **env}), \
                    mock.patch.object(s, "changed", return_value=paths), \
                    mock.patch.object(s, "tracked", return_value=[]), \
                    contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                s.main()
                outputs = dict(line.split("=", 1) for line in out.getvalue().splitlines())
                self.assertCountEqual(json.loads(outputs[key + "_parts"]), expected)
                self.assertEqual(outputs[key + "_full"], str(expected == full).lower())
                lane = "checks-ui" if key == "ui" else "checks-customers-recommended-setup"
                self.assertIn(lane, json.loads(outputs["selected_jobs"]))
                self.assertIn("fromJSON(needs.preflight.outputs." + key + "_parts)", jobs[lane])
                guard = f"- if: needs.{lane}.result == 'success' && needs.preflight.outputs.{key}_full == 'true'"
                self.assertIn(guard, jobs["lane-pass-markers"])

    def gate_needs(self):
        job = self.text.split("\n  ci-gate:\n", 1)[1].split("\n    if:", 1)[0]
        return {line.strip()[2:] for line in job.split("\n") if line.startswith("    - ")}

    def test_every_lane_has_an_output_line_a_job_and_a_place_in_the_gate(self):
        w = s.split_workflow(self.text)
        self.assertIsNotNone(w)
        _, jobs, scopes, outputs = w
        self.assertEqual(outputs, set(scopes))
        selected = s.selected_jobs(self.text, scopes, set(scopes))
        for lane in scopes:
            self.assertTrue(s.selected_jobs(self.text, scopes, {lane}), lane)
        self.assertLessEqual(set(selected), self.gate_needs())

    def test_native_pr_sources_select_and_invalidate_the_role_proof(self):
        root = HERE.parents[1]
        inventory = json.loads((root / "docs/github-alignment/pr-tooling-source.json").read_text())
        _, _, scopes, _ = s.split_workflow(self.text)
        globs = scopes["checks-roles"]
        sources = [row["path"] for row in inventory["files"]
                   if not row["path"].startswith(".agents/")]
        sources += inventory["platformOnly"] + ["docs/github-alignment/pr-tooling-source.json",
                                                 "docs/github-alignment/pr-tooling-platform.patch"]
        for path in sources:
            with self.subTest(path=path):
                self.assertTrue(any(s.regex(glob).match(path) for glob in globs), path)
                self.assertNotEqual(s.fingerprint(globs, [("before", path)], part="roles"),
                                    s.fingerprint(globs, [("after", path)], part="roles"))

    def test_replacement_state_inputs_independently_select_and_invalidate_roles(self):
        _, _, scopes, _ = s.split_workflow(self.text)
        globs = scopes["checks-roles"]
        for path in ("tofu/prod-forge-gateway/replacement/main.tf",
                     "tofu/prod-forge-gateway/replacement/state-backend.tf.example",
                     "tofu/prod-forge-gateway/replacement/state-owner.py",
                     "tofu/prod-forge-gateway/versions.tf"):
            with self.subTest(path=path):
                self.assertNotIn(path, s.SCRIPT_FILES)
                self.assertTrue(any(s.regex(glob).match(path) for glob in globs))
                self.assertNotEqual(s.fingerprint(globs, [("before", path)], part="roles"),
                                    s.fingerprint(globs, [("after", path)], part="roles"))
        env = dict(SCOPES=json.dumps(scopes), EVENT="pull_request", REUSE_LANES="", GH_TOKEN="")
        for path in ("tofu/prod-forge-gateway/replacement/main.tf",
                     "tofu/prod-forge-gateway/replacement/state-backend.tf.example"):
            with self.subTest(selection=path), mock.patch.dict(os.environ, {"RUNNER_NAME": "", **env}), \
                    mock.patch.object(s, "changed", return_value=[path]), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                s.main()
                self.assertIn("checks_roles=true\n", out.getvalue())

    def test_reset_manifest_sources_select_and_invalidate_roles(self):
        root = HERE.parents[1]
        manifest = json.loads((root / "ansible/roles/gateway-runner/files/c0test-check-projection.json").read_text())
        _, _, scopes, _ = s.split_workflow(self.text)
        globs = scopes["checks-roles"]
        sources = list(manifest["files"]) + list(manifest["test_files"]) + ["tofu/customers/.terraform.lock.hcl"]
        sources += ["tofu/customers/new.tftest.hcl", "tofu/customers/tests/new.tftest.json",
                    "tofu/customers/tests/state/box-synthetic/own-state.tftest.hcl",
                    "tofu/customers/tests/fixtures/synthetic/c0test.yaml"]
        for directory in {str(Path(path).parent) for path in sources}:
            sources.append(directory + "/new-override.tf.json")
        for path in sources:
            with self.subTest(path=path):
                self.assertTrue(any(s.regex(g).match(path) for g in globs), path)
                self.assertNotEqual(s.fingerprint(globs, [("before", path)], part="roles"),
                                    s.fingerprint(globs, [("after", path)], part="roles"))

    def gate(self, needs):
        code = self.text.split("- name: Every selected lane passed", 1)[1].split("python3 -I -c '", 1)[1].split("\n        '\n", 1)[0]
        return subprocess.run([sys.executable, "-I", "-c", textwrap.dedent(code)], env={"NEEDS": json.dumps(needs)},
                              capture_output=True, text=True)

    def test_gate_fails_a_selected_job_that_was_skipped(self):
        def needs(roles, ui, selected='["checks-roles"]'):
            return {"preflight": {"result": "success", "outputs": {"selected_jobs": selected}},
                    "checks-roles": {"result": roles, "outputs": {}}, "checks-ui": {"result": ui, "outputs": {}},
                    "pr-failure-report": {"result": "skipped", "outputs": {}}}
        self.assertEqual(self.gate(needs("success", "skipped")).returncode, 0)
        for bad in (needs("skipped", "success"), needs("failure", "skipped"),
                    needs("success", "skipped", selected="null"), needs("success", "skipped", selected=""),
                    needs("success", "skipped", selected='["checks-roles", "checks-new"]')):
            self.assertNotEqual(self.gate(bad).returncode, 0, bad)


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
        self.assertFalse(set(sources) & (s.WORKSPACE_FILES | s.SNAPSHOT_TESTS))
        for src in sources + ["ansible/playbooks/gateway-runner.yml",
                              "ansible/roles/gateway-runner/tests/test-tool-shelf.py",
                              "ansible/roles/gateway-runner/tasks/shelf.yml"]:
            with self.subTest(src=src):
                self.assertTrue(any(p.match(src) for p in pats), src)


class RoleParts(unittest.TestCase):
    def setUp(self):
        self.repo = "o/r"
        self.head = "a" * 40
        self.merge = "b" * 40
        self.ref = "refs/pull/7/merge"
        self.parts = [*s.BASE_PARTS, *s.SHELF_PARTS]
        self.keys = {part: "1" * 40 for part in self.parts}
        self.pr = dict(number=7, merge_commit_sha=self.merge, merged_at="now",
                       head=dict(sha=self.head, repo=dict(full_name=self.repo)),
                       base=dict(ref="main", repo=dict(full_name=self.repo)))
        self.run = dict(id=22, run_attempt=1, event="pull_request", path=s.WORKFLOW,
                        head_sha=self.head, repository=dict(full_name=self.repo),
                        head_repository=dict(full_name=self.repo), status="completed",
                        conclusion="success", pull_requests=[self.pr])
        self.jobs = [dict(id=i, name=f"checks-roles ({p})", run_id=22, run_attempt=1,
                          head_sha=self.head, labels=["ubuntu-latest"], status="completed",
                          conclusion="success", steps=[dict(conclusion="success",
                          name=f"Role inputs v1 {self.ref} {self.keys[p]} {p}")])
                     for i, p in enumerate(self.parts, 1)]
        self.api = {f"commits/{sha}/pulls": [self.pr] for sha in (self.head, self.merge)}
        self.api[f"actions/workflows/ci.yml/runs?event=pull_request&head_sha={self.head}&per_page=100"] = dict(
            total_count=1, workflow_runs=[self.run])
        self.api["actions/runs/22/attempts/1"] = self.run
        self.api["actions/runs/22/attempts/1/jobs?per_page=100"] = dict(total_count=len(self.jobs), jobs=self.jobs)
        env = mock.patch.dict(os.environ, dict(REPO=self.repo, EVENT="push", HEAD=self.merge, REF=s.TRUSTED_REF,
                              ROLE_RUNNER="ubuntu-latest", GITHUB_RUN_ID="23", GITHUB_RUN_ATTEMPT="1"), clear=True)
        env.start()
        self.addCleanup(env.stop)

    def test_gate_requires_exact_tree_complete_attempt_and_requested_work(self):
        tree = "d" * 40
        scopes = {"check-docs": [], "check-shard": [], s.UI: [], "security-fast": []}
        lanes = {"check-additional": {"check-docs", "check-shard"}, s.UI: {s.UI},
                 "security-fast": {"security-fast"}}
        self.run["run_started_at"] = s.datetime.datetime.now(s.datetime.timezone.utc).isoformat()
        code = s.tested_lanes(scopes, set(scopes) - {"check-shard"}, set(), {s.UI})
        stamp = dict(name=f"PR coverage v1 {tree} {code}", conclusion="success")
        gate = dict(self.jobs[0], name="platform/ci-gate",
                    steps=[dict(name="Every selected lane passed", conclusion="success"), stamp])
        names = ["check-additional", "preflight", "security-fast",
                 *(f"checks-ui ({p})" for p in s.UI_PARTS if p != "browser")]
        self.jobs[:] = [gate, *(dict(self.jobs[0], name=n) for n in names)]
        source = self.run, self.jobs, self.ref
        def proof(sha=tree, covered=("browser",)):
            return s.verified_lanes(source, sha, scopes, lanes, covered)
        self.assertEqual(proof(), {"check-docs", s.UI})
        self.assertEqual(proof(covered=()), {"check-docs"})
        self.assertEqual(proof("e" * 40), set())
        with mock.patch.dict(self.run, run_started_at="2020-01-01T00:00:00Z"):
            self.assertEqual(proof(), set())
        for change in (dict(run_attempt=2), dict(head_sha=self.merge), dict(conclusion="skipped")):
            with mock.patch.dict(self.jobs[-1], change):
                self.assertEqual(proof(), {"check-docs"})
        for change in (dict(name=stamp["name"] + "p"), dict(conclusion="failure")):
            with mock.patch.dict(stamp, change):
                self.assertEqual(proof(), set())
        with mock.patch.dict(self.run, run_started_at=None):
            self.assertEqual(proof(), set())
        for job in self.jobs:
            job["name"] = "disposable / " + job["name"]
        self.assertEqual(proof(), {"check-docs", s.UI})
        self.jobs[-1]["name"] = self.jobs[-1]["name"].removeprefix("disposable / ")
        self.assertEqual(proof(), {"check-docs"})
        self.jobs.append(gate)
        self.assertEqual(proof(), set())

    def test_partial_workers_and_private_vault_fallback(self):
        self.assertEqual(s.tested_lanes({s.UI: []}, {s.UI}, {s.UI}, {s.UI}), "-")
        text = (HERE.parent / "workflows" / "ci.yml").read_text()
        lane = {"checks-bitwarden-e2e"}
        self.assertEqual(s.core_parts(text, lane, ["vault-e2e"]), {"vault"})
        self.assertFalse(s.core_parts(text, lane, ["bitwarden"]))
        self.assertFalse(s.core_parts(text.replace("extensions/bitwarden/e2e/run.sh", "other.sh"),
                                      lane, ["vault-e2e"]))

    def pending(self, reuse=True):
        with mock.patch.object(s, "role_api", self.api.__getitem__), contextlib.redirect_stderr(io.StringIO()):
            return s.role_matrix({"checks-roles", "roles-tool-shelf"}, reuse, self.keys)

    def test_overlap_accepts_scoped_roles_only_for_proven_tip_tree_and_jobs(self):
        tree = "d" * 40
        scopes = {lane: ["roles/**"] for lane in s.ROLE_LANES}
        files = [("blob", "elsewhere")]
        scoped = s.role_keys(scopes, files)
        keys = s.role_keys(scopes, files, whole_tree=True)
        for part, job in zip(self.parts, self.jobs):
            job["steps"][0]["name"] = f"Role inputs v1 {self.ref} {scoped[part]} {part}"
        self.run["run_started_at"] = s.datetime.datetime.now(s.datetime.timezone.utc).isoformat()
        stamp = dict(name=f"PR coverage v1 {tree} p--", conclusion="success")
        gate = dict(self.jobs[0], name="platform/ci-gate",
                    steps=[dict(name="Every selected lane passed", conclusion="success"), stamp])
        self.jobs.extend([gate, dict(self.jobs[0], name="preflight")])
        self.api["actions/runs/22/attempts/1/jobs?per_page=100"]["total_count"] = len(self.jobs)

        def proven(sha=tree, **kwargs):
            with mock.patch.object(s.subprocess, "check_output", return_value=sha):
                return set(s.job_passes(self.parts, keys, "ubuntu-latest", self.api.__getitem__,
                                        overlap=(scopes, files), **kwargs)[0])

        self.assertEqual(proven(), set(s.BASE_PARTS))
        self.assertFalse(proven("e" * 40))
        self.assertFalse(proven(merge_sha=self.merge))
        with mock.patch.dict(stamp, conclusion="failure"):
            self.assertFalse(proven())
        for change in (dict(labels=["boat"]), dict(run_attempt=2), dict(steps=[])):
            with mock.patch.dict(self.jobs[0], change):
                self.assertEqual(proven(), set(s.BASE_PARTS[1:]))

    def test_push_can_use_an_earlier_green_merge_only_for_exact_inputs(self):
        newest = "c" * 40
        os.environ["HEAD"] = newest
        self.api[f"commits/{newest}/pulls"] = []
        self.keys["reset"] = "2" * 40
        with mock.patch.object(s, "role_api", self.api.__getitem__), contextlib.redirect_stderr(io.StringIO()):
            def pending():
                return s.role_matrix({"checks-roles"}, True, self.keys, commits=[newest, self.merge])
            self.assertEqual(pending(), ["reset"])
            self.run["conclusion"] = "failure"
            self.assertEqual(pending(), list(s.BASE_PARTS))
            self.run["conclusion"] = "success"
            os.environ["GITHUB_RUN_ATTEMPT"] = "2"
            self.assertEqual(pending(), list(s.BASE_PARTS))

    def test_boat_roles_reuse_only_matching_boat_passes(self):
        os.environ["ROLE_RUNNER"] = "boat"
        self.assertEqual(self.pending(), self.parts)
        for job in self.jobs:
            job["labels"] = ["boat"]
        self.assertEqual(self.pending(), [])
        os.environ["ROLE_RUNNER"] = "blacksmith-2vcpu-ubuntu-2604"
        self.assertEqual(self.pending(), self.parts)

    def test_merged_pr_with_cleared_run_links_requires_unique_reverse_link(self):
        self.run["pull_requests"] = []
        self.assertEqual(self.pending(), [])
        self.api[f"commits/{self.head}/pulls"] = []
        self.assertEqual(self.pending(), self.parts)

    def test_reverse_link_can_include_a_stacked_pull_but_not_ambiguous_proof(self):
        self.run["pull_requests"] = []
        path = f"commits/{self.head}/pulls"
        stacked = dict(self.pr, number=8, merge_commit_sha=None, merged_at=None,
                       head=dict(self.pr["head"], sha="c" * 40), base=dict(self.pr["base"], ref="stack"))
        self.api[path] = [stacked, self.pr]
        self.assertEqual(self.pending(), [])
        with mock.patch.dict(self.api, {f"commits/{self.merge}/pulls": [self.pr] + [stacked] * 29}):
            self.assertEqual(self.pending(), self.parts)
        with mock.patch.dict(self.jobs[0]["steps"][0], name="changed"):
            self.assertEqual(self.pending(), [self.parts[0]])
        for links in ([stacked], [self.pr, self.pr], [self.pr, dict(self.pr, number=8)],
                      [self.pr, dict(stacked, number=7)], [stacked, dict(self.pr, merged_at=None)],
                      [stacked, dict(self.pr, head=dict(self.pr["head"], repo=dict(full_name="fork/r")))],
                      [stacked, dict(self.pr, base=dict(self.pr["base"], repo=dict(full_name="fork/r")))],
                      [stacked, dict(self.pr, head=stacked["head"])], [self.pr] + [stacked] * 29):
            self.api[path] = links
            self.assertEqual(self.pending(), self.parts, links)

    def test_only_skipped_draft_sibling_can_be_ignored(self):
        draft = dict(self.run, id=21, conclusion="failure")
        key = f"actions/workflows/ci.yml/runs?event=pull_request&head_sha={self.head}&per_page=100"
        self.api[key] = dict(total_count=2, workflow_runs=[draft, self.run])
        base = dict(run_id=21, run_attempt=1, head_sha=self.head, status="completed")
        jobs = [dict(base, name="platform/ci-gate", conclusion="failure"),
                dict(base, name="preflight", conclusion="skipped"),
                dict(base, name="checks-roles", conclusion="skipped")]
        listing = dict(total_count=len(jobs), jobs=jobs)
        self.api["actions/runs/21/attempts/1/jobs?per_page=100"] = listing
        for result in ("failure", "cancelled"):
            with self.subTest(result=result), mock.patch.dict(draft, conclusion=result):
                self.assertEqual(self.pending(), [])
                for row in jobs[1:]:
                    with mock.patch.dict(row, conclusion="success"):
                        self.assertEqual(self.pending(), self.parts)
                with mock.patch.dict(jobs[0], conclusion="cancelled"):
                    self.assertEqual(self.pending(), self.parts)
                with mock.patch.dict(listing, total_count=len(jobs) + 1):
                    self.assertEqual(self.pending(), self.parts)
                with mock.patch.dict(draft, run_attempt=2):
                    self.assertEqual(self.pending(), self.parts)
                with mock.patch.dict(self.run, conclusion="cancelled"):
                    self.assertEqual(self.pending(), self.parts)
        draft["conclusion"] = "success"
        self.assertEqual(self.pending(), self.parts)

    def native_fixture(self):
        key = "f" * 40
        receipt = f"Native inputs v1 {self.ref} {key}"
        builds = [receipt, "Test CI owner at its source boundaries", "Test binary-safe package verification",
                  "Build and test offline with freshly verified inputs", "Verify this package against source pins",
                  "Stage verified bytes for comparison"]
        steps = [receipt, "Download both verified builds from this run", "Compare every file and the complete packages",
                 "Verify reproduced package against source pins", "Retain the verified native package and proof"]
        job = self.jobs[0]
        job.update(name=s.NATIVE, steps=[dict(name=name, conclusion="success") for name in steps])
        for i, label in enumerate(("a", "b"), 1):
            self.jobs[i].update(name=f"native-build ({label})",
                                steps=[dict(name=name, conclusion="success") for name in builds])
        self.run["pull_requests"] = []
        return key, job

    def test_native_overlap_rechecks_only_the_verified_parent_builds_on_main(self):
        self.ref = s.TRUSTED_REF
        key, job = self.native_fixture()
        for j in self.jobs[:3]:
            j["runner_group_name"] = "GitHub Actions"
        commits = [self.merge, self.head]
        self.run.update(event="push", status="in_progress", conclusion=None)
        page = self.api["actions/runs/22/attempts/1/jobs?per_page=100"]
        with mock.patch.object(s, "prior_main_run", create=True, return_value=self.run) as lookup, \
                mock.patch.object(s, "job_passes", return_value=({}, "")), \
                mock.patch.object(s, "role_api", self.api.__getitem__), mock.patch.object(s.time, "sleep") as wait:
            for env in (dict(EVENT="pull_request"), dict(EVENT="workflow_dispatch"),
                        dict(GITHUB_RUN_ATTEMPT="2"), dict(REF="refs/heads/release/test")):
                with mock.patch.dict(os.environ, env):
                    self.assertIsNone(s.native_pass(key, commits))
            self.assertIsNone(s.native_pass(key, commits[:1]))
            lookup.assert_not_called()
            self.assertEqual(s.native_pass(key, commits), "22/1/1")
            lookup.assert_called_once_with(self.head, s.role_api)
            self.assertIsNone(s.native_pass("e" * 40, commits))
            for item, override in ((self.jobs[1], dict(runner_group_name="other")), (job, dict(run_attempt=2)),
                                   (page, dict(total_count=99)), (self.run, dict(status="completed", conclusion="failure")),
                                   (job["steps"][-1], dict(conclusion="skipped")), (job, dict(conclusion="failure"))):
                with mock.patch.dict(item, override):
                    self.assertIsNone(s.native_pass(key, commits))
            wait.assert_not_called()
            with mock.patch.dict(job, status="in_progress", conclusion=None):
                self.assertIsNone(s.native_pass(key, commits))
                wait.assert_called_once_with(15)
                wait.reset_mock()
                wait.side_effect = lambda _: job.update(status="completed", conclusion="success")
                self.assertEqual(s.native_pass(key, commits), "22/1/1")
                wait.assert_called_once_with(15)

    def test_native_proof_requires_the_exact_successful_build_and_upload(self):
        key, job = self.native_fixture()
        with mock.patch.object(s, "role_api", self.api.__getitem__):
            self.assertEqual(s.native_pass(key, [self.merge]), "22/1/1")
            self.assertIsNone(s.native_pass("e" * 40, [self.merge]))
            for step in [step for j in self.jobs[:3] for step in j["steps"]]:
                with mock.patch.dict(step, conclusion="skipped"):
                    self.assertIsNone(s.native_pass(key, [self.merge]))
            for field, value in (("labels", ["self-hosted"]), ("head_sha", self.merge),
                                 ("run_attempt", 2), ("conclusion", "failure")):
                with mock.patch.dict(job, {field: value}):
                    self.assertIsNone(s.native_pass(key, [self.merge]))
            with mock.patch.dict(os.environ, REF="refs/heads/release/test"):
                self.assertIsNone(s.native_pass(key, [self.merge]))
            with mock.patch.dict(os.environ, EVENT="workflow_dispatch"):
                self.assertIsNone(s.native_pass(key, [self.merge]))
            with mock.patch.dict(os.environ, HEAD="c" * 40):
                self.assertEqual(s.native_pass(key, [self.merge]), "22/1/1")
            self.api.clear()
            self.assertIsNone(s.native_pass(key, [self.merge]))

    def test_all_base_parts_have_independent_evidence(self):
        self.assertEqual(set(s.BASE_PARTS), {"gateway", "reset", "plans", "guards",
                                             "deployment", "snapshots", "contracts"})
        self.assertEqual(s.role_matrix({"checks-roles"}, False, self.keys), list(s.BASE_PARTS))
        for job, part in zip(self.jobs, self.parts):
            with self.subTest(part=part), mock.patch.dict(job, conclusion="failure"):
                self.assertEqual(self.pending(), [part])

    def test_retry_keeps_passed_sibling_only(self):
        os.environ.update(EVENT="pull_request", HEAD_REPO=self.repo, HEAD=self.head, PR_REF=self.ref,
                          GITHUB_RUN_ID="22", GITHUB_RUN_ATTEMPT="2")
        self.run["conclusion"] = "failure"
        self.jobs[0]["conclusion"] = "failure"
        self.assertEqual(self.pending(), ["gateway"])
        os.environ["HEAD_REPO"] = "fork/r"
        self.assertEqual(self.pending(), self.parts)

    def test_missing_or_wrong_evidence_runs_the_part(self):
        self.assertEqual(self.pending(False), self.parts)
        for field, value in (("run_id", 21), ("run_attempt", 2), ("head_sha", self.merge),
                             ("labels", ["self-hosted"]), ("conclusion", "skipped"), ("steps", [])):
            with self.subTest(field=field), mock.patch.dict(self.jobs[0], {field: value}):
                self.assertEqual(self.pending(), ["gateway"])
        for field, value in (("path", "other"), ("event", "pull_request_target"),
                             ("pull_requests", [dict(self.pr, number=8)]),
                             ("head_repository", dict(full_name="fork/r"))):
            with self.subTest(field=field), mock.patch.dict(self.run, {field: value}):
                self.assertEqual(self.pending(), self.parts)
        self.keys["gateway"] = "3" * 40
        self.assertEqual(self.pending(), ["gateway"])
        self.api.clear()
        self.assertEqual(self.pending(), self.parts)

    def test_selector_edit_binds_all_parts_to_the_entire_tree(self):
        scopes = s.split_workflow(RealWorkflow.text)[2]
        keys = s.role_keys(scopes, [], whole_tree=True)
        self.assertEqual(set(keys), set(s.BASE_PARTS + s.SHELF_PARTS + s.BAO_PARTS))
        changed = s.role_keys(scopes, [("blob", "docs/unrelated.md")], whole_tree=True)
        for part in keys:
            self.assertNotEqual(changed[part], keys[part])
        self.assertEqual(s.role_matrix(s.ROLE_LANES, False, keys),
                         list(s.BASE_PARTS + s.SHELF_PARTS + s.BAO_PARTS))

    def test_actual_inputs_include_shared_dependencies_and_exclude_unrelated_docs(self):
        scopes = s.split_workflow(RealWorkflow.text)[2]
        empty = s.role_keys(scopes, [])
        for path in ("scripts/install-ansible", "scripts/runner-canary/test-install-service.py",
                     "scripts/cloudflare/test-bao-cas-cli", "ansible/roles/gateway-runner/files/platform-stack-keys",
                     ".github/scripts/ci-scope.py", ".github/workflows/ci.yml"):
            changed = s.role_keys(scopes, [("100755 blob", path)])
            self.assertNotEqual(changed["openbao-server"], empty["openbao-server"], path)
        self.assertEqual(s.role_keys(scopes, [("blob", "docs/unrelated.md")]), empty)
        changed = s.role_keys(scopes, [("blob", "package.json")])
        self.assertNotEqual(changed["gateway"], empty["gateway"])
        for part in s.SHELF_PARTS:
            self.assertEqual(changed[part], empty[part])


if __name__ == "__main__":
    unittest.main()
