#!/usr/bin/env python3
"""Run the repo-shipped CLI with real Git and a credential-free GitHub fixture."""
import json
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "pr"
ORIGIN = "https://github.com/arcforgelabs/platform"
GATE = "platform/ci-gate"

BACKEND = r"""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
root = Path(os.environ["HOME"])
config = json.loads((root / "fixture.json").read_text())
args = sys.argv[1:]
if args[:3] == ["gh", "pr", "merge"]:
    assert os.environ.get("OCTOPOOL_NO_FALLBACK") == "1"
    (root / "dispatch.json").write_text(json.dumps(args))
elif args[:2] == ["gh", "api"]:
    assert args[2:4] == ["--method", "GET"]
    endpoint = args[-1]
    strict = os.environ.get("OCTOPOOL_NO_FALLBACK") == "1"
    if endpoint != "user" and endpoint != "repos/arcforgelabs/platform":
        assert not strict, "private reads require caller-authenticated fallback"
    if endpoint == "user":
        if strict and not config.get("writerAuth", True):
            sys.exit("not logged in")
        print(json.dumps({"login": "fixture-writer",
                          "id": config.get("writerId", 123) if strict else 123}))
    elif endpoint == "repos/arcforgelabs/platform":
        assert not strict, "private repository metadata is a caller-authenticated read"
        print(json.dumps({"id": 1409878220, "full_name": "arcforgelabs/platform",
                          "permissions": config.get("writerPermissions", {"push": True})}))
    elif endpoint.endswith("/pulls/1"):
        pr = config["pr"]
        pr.update(merged=(root / "dispatch.json").exists(), merge_commit_sha="c" * 40)
        print(json.dumps(pr))
    elif "/actions/workflows/ci.yml/runs?" in endpoint:
        runs = config["runs"]
        print(json.dumps({"total_count": len(runs), "workflow_runs": runs}))
    elif endpoint.endswith("/actions/runs/201/attempts/1/jobs?per_page=100"):
        print(json.dumps(config["draftJobs"]))
    elif "/actions/jobs/" in endpoint:
        print(json.dumps(config["jobs"][endpoint.split("/")[-1]]))
    elif "/rules/" in endpoint:
        for page in config["rules"]:
            print(json.dumps(page))
    elif f'/commits/{config["pr"]["head"]["sha"]}/check-runs?' in endpoint:
        print(json.dumps({"check_runs": []}))
        print(json.dumps({"check_runs": config["checks"]}))
    else:
        sys.exit(f"unexpected endpoint: {endpoint}")
else:
    sys.exit(f"unexpected arguments: {args}")
"""


class Workflow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = {"PATH": f"{self.root}:{os.defpath}", "HOME": temp.name,
                    "GIT_CONFIG_NOSYSTEM": "1", "OCTOPOOL_NO_FALLBACK": "1"}
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        (self.root / "tracked.txt").write_text("tracked content")
        self.git("add", "tracked.txt")
        self.git("commit", "-m", "base")
        base = self.git("rev-parse", "HEAD")
        self.git("commit", "--allow-empty", "-m", "reviewed")
        self.head = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/pull/1/head", self.head)
        self.git("reset", "--hard", base)
        self.git("remote", "add", "origin", ORIGIN)
        # Send only fetches back to this fixture's Git objects. Origin checking
        # still uses real Git and evaluates the actual configured URL.
        real_git = shutil.which("git")
        git_shim = self.root / "git"
        git_shim.write_text(f"""#!/usr/bin/env python3
import os, sys
args = sys.argv[1:]
if "fetch" in args:
    args[args.index("origin")] = os.environ["HOME"]
os.execv({real_git!r}, ["git", *args])
""")
        git_shim.chmod(0o700)
        backend = self.root / "octopool"
        backend.write_text(BACKEND)
        backend.chmod(0o700)
        self.artifacts = self.root / ".git/platform-pr/1"
        self.dispatch = self.root / "dispatch.json"
        self.config = {
            "writerAuth": True,
            "pr": {"number": 1, "html_url": ORIGIN + "/pull/1", "draft": False,
                   "state": "open", "user": {"login": "pr-author"}, "head": {"sha": self.head},
                   "base": {"sha": base, "ref": "main",
                            "repo": {"id": 1409878220, "full_name": "arcforgelabs/platform"}}},
            "rules": [[{"type": "required_status_checks", "parameters": {
                "required_status_checks": [{"context": GATE, "integration_id": 15368}]}}]],

        }
        (self.root / "body.md").write_text("Reviewed fixture")
        self.gate_history([(2, "success")])

    def save_config(self):
        (self.root / "fixture.json").write_text(json.dumps(self.config))

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True,
                                       env=self.env, stderr=subprocess.PIPE).strip()

    def call(self, *args):
        return subprocess.run([str(SCRIPT), *args], cwd=self.root, env=self.env, text=True,
                              capture_output=True, timeout=15)

    def prepare(self):
        result = self.call("workspace", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.artifacts.exists())
        result = self.call("review-init", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        binding = json.loads(result.stdout)
        evidence = {"reviewedHead": self.head, "mergeBase": binding["mergeBase"],
                    "reviewer": "independent-reviewer", "reviewedAt": "2026-11-20T00:00:00Z",
                    "verdict": "approve", "summary": "Reviewed exact fixture range.", "findings": []}
        (self.root / "review.json").write_text(json.dumps(evidence))
        result = self.call("prepare-run", "1", "--expected-head", self.head,
                           "--review-evidence", "review.json")
        self.assertEqual(result.returncode, 0, result.stderr)

    def advance_head(self):
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "--allow-empty", "-m", "advanced")
        head = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/pull/1/head", head)
        self.config["pr"]["head"]["sha"] = head
        self.save_config()
        return head

    def merge(self):
        return self.call("merge-run", "1", "--expected-head", self.head,
                         "--subject", "Reviewed fixture", "--body-file", "body.md")

    def refused(self, message):
        result = self.merge()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)
        self.assertFalse(self.dispatch.exists())
        self.assertFalse((self.artifacts / "merge-intent.json").exists())

    def gate_history(self, history):
        self.config["checks"] = []
        self.config["runs"] = []
        self.config["jobs"] = {}
        for number, result in history:
            ready = result == "success"
            common = {"head_sha": self.head, "status": "completed", "conclusion": result}
            suite = number + 100
            run = number + 200
            self.config["checks"].append(dict(common, id=number, name=GATE,
                                              app={"id": 15368}, check_suite={"id": suite}))
            self.config["runs"].append(dict(common, id=run, run_number=number, run_attempt=1,
                                            check_suite_id=suite, repository={"id": 1409878220},
                                            path=".github/workflows/ci.yml", event="pull_request",
                                            pull_requests=[{"number": 1}]))
            self.config["jobs"][str(number)] = dict(common, id=number, run_id=run, run_attempt=1,
                name=GATE, steps=[
                    {"name": "Every selected lane passed", "conclusion": "success" if ready else "skipped"},
                    {"name": "A draft pull request starts its test run when it is marked ready",
                     "conclusion": "skipped" if ready else "failure"}])
        self.save_config()

    def test_superseded_draft(self):
        self.gate_history([(1559, "failure"), (1560, "success")])
        self.prepare()
        result = self.merge()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["checkRunIds"], [1560])

    def cancelled_history(self):
        self.gate_history([(1, "failure"), (2, "success")])
        self.config["runs"][0]["conclusion"] = "cancelled"
        gate = self.config["jobs"]["1"]
        names = ("preflight checks-roles checks-security-monitoring checks-ui pr-failure-report "
                 "checks-extensions lane-pass-markers checks-ui-sign-in check-additional "
                 "checks-workstation security-fast checks-customers-recommended-setup").split()
        jobs = [gate] + [dict(gate, name=name, id=i, conclusion="skipped", steps=[])
                         for i, name in enumerate(names, 10)]
        self.config["draftJobs"] = {"total_count": len(jobs), "jobs": jobs}
        self.save_config()
        return jobs

    def test_cancelled_draft(self):
        self.cancelled_history()
        self.prepare()
        result = self.merge()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["checkRunIds"], [2])

    def test_cancelled_draft_requires_complete_skipped_siblings(self):
        self.prepare()
        for override in ({"name": "unknown"}, {"name": GATE}, {"conclusion": "failure"},
                         {"conclusion": "cancelled"}, {"status": "queued"}, {"run_attempt": 2},
                         {"id": 1}, {"steps": [{"conclusion": "success"}]}):
            with self.subTest(override=override):
                self.cancelled_history()[1].update(override)
                self.save_config()
                self.refused("cancelled draft")
        self.cancelled_history().pop()
        self.save_config()
        self.refused("cancelled draft")
        self.cancelled_history()
        self.config["runs"][1]["conclusion"] = "cancelled"
        self.save_config()
        self.refused("not a proven draft/ready")

    def test_two_ready_successes_after_draft(self):
        self.gate_history([(1559, "failure"), (1560, "success"), (1561, "success")])
        self.prepare()
        result = self.merge()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["checkRunIds"], [1561])

    def test_green_job_before_new_run_or_attempt(self):
        self.prepare()
        green = self.config["runs"][0]
        queued = dict(green, id=999, run_number=3, check_suite_id=1010,
                      status="queued", conclusion=None)
        self.config["runs"].append(queued)
        self.save_config()
        self.refused("incomplete or ambiguous")
        self.config["runs"].pop()
        green["run_attempt"] += 1
        self.save_config()
        self.refused("job identity mismatch")

    def test_unproven_draft_transition(self):
        self.prepare()
        for scenario in ("newer failure", "pending", "missing", "wrong PR", "other failure"):
            with self.subTest(scenario=scenario):
                self.gate_history([(1559, "failure"), (1560, "success")])
                if scenario == "newer failure":
                    self.config["runs"][0]["run_number"] = 1561
                elif scenario == "pending":
                    self.config["runs"][1]["status"] = "queued"
                elif scenario == "missing":
                    self.config["runs"].append(dict(self.config["runs"][1], run_number=1561))
                elif scenario == "wrong PR":
                    self.config["runs"][0]["pull_requests"] = [{"number": 2}]
                else:
                    self.config["jobs"]["1559"]["steps"].append({"name": "Other", "conclusion": "failure"})
                self.save_config()
                self.assertNotEqual(self.merge().returncode, 0)
                self.assertFalse(self.dispatch.exists())
                self.assertFalse((self.artifacts / "merge-intent.json").exists())

    def test_linked_worktree_shares_merge_intent(self):
        self.prepare()
        self.assertEqual(self.merge().returncode, 0)
        linked = self.root / "linked"
        self.git("worktree", "add", "--detach", str(linked), "main")
        result = subprocess.run(
            [str(SCRIPT), "merge-run", "1", "--expected-head", self.head,
             "--subject", "Reviewed fixture", "--body-file", str(self.root / "body.md")],
            cwd=linked, env=self.env, text=True, capture_output=True, timeout=15)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("merge intent already exists", result.stderr)

    def test_review_init_retains_distinct_merge_bases(self):
        self.prepare_review_only()
        self.config["pr"]["base"]["sha"] = self.head
        self.save_config()
        result = self.call("review-init", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["mergeBase"], self.head)
        self.assertEqual(len(list(self.artifacts.glob(f"review-{self.head}-*.json"))), 2)

    def test_wrong_origin(self):
        self.prepare()
        self.git("remote", "set-url", "origin", "https://github.com/example/wrong")
        self.refused("untrusted Platform origin")

    def test_review_ref_collision_is_not_overwritten(self):
        target = f"refs/platform/pr-review/1/{self.head}"
        self.git("checkout", "--detach", self.git("rev-parse", "HEAD"))
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "--allow-empty", "-m", "unrelated")
        unrelated = self.git("rev-parse", "HEAD")
        self.git("update-ref", target, unrelated)
        self.git("checkout", "main")
        result = self.call("review-init", "1")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.git("rev-parse", target), unrelated)
        self.assertFalse((self.root / ".worktrees/pr-1").exists())

    def test_preflight_rejects_escaping_worktree_symlink(self):
        outside = self.root.parent / (self.root.name + "-outside")
        outside.mkdir()
        self.addCleanup(shutil.rmtree, outside)
        (self.root / ".worktrees").symlink_to(outside, target_is_directory=True)
        result = self.call("workspace", "1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("escapes the canonical repository", result.stderr)
        self.assertFalse(self.artifacts.exists())

    def test_review_init_refreshes_empty_worktree_without_checkout(self):
        self.prepare()
        worktree = self.root / ".worktrees/pr-1"
        self.assertEqual(self.git("-C", str(worktree), "status", "--porcelain"), "D  tracked.txt")
        receipts = {path: path.read_bytes() for path in self.artifacts.glob("*.json")}
        self.assertEqual(len(receipts), 2)
        new_head = self.advance_head()
        result = self.call("review-init", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git("-C", str(worktree), "rev-parse", "HEAD"), new_head)
        self.assertEqual({path.name for path in worktree.iterdir()}, {".git"})
        self.assertTrue(list(self.artifacts.glob(f"review-{new_head}-*.json")))
        self.assertFalse(list(self.artifacts.glob(f"prepared-{new_head}-*.json")))
        for path, before in receipts.items():
            self.assertEqual(path.read_bytes(), before)
        self.refused("PR head changed")

    def prepare_review_only(self):
        result = self.call("workspace", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.call("review-init", "1")
        self.assertEqual(result.returncode, 0, result.stderr)

    def assert_stale_worktree_refused(self, worktree, message):
        new_head = self.advance_head()
        result = self.call("review-init", "1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)
        self.assertEqual(self.git("-C", str(worktree), "rev-parse", "HEAD"), self.head)
        self.assertFalse(list(self.artifacts.glob(f"review-{new_head}-*.json")))

    def test_review_init_preserves_changed_stale_worktree(self):
        self.prepare_review_only()
        worktree = self.root / ".worktrees/pr-1"
        notes = worktree / "reviewer-notes.txt"
        notes.write_text("keep")
        self.assert_stale_worktree_refused(worktree, "contains local changes")
        self.assertEqual(notes.read_text(), "keep")

    def test_review_init_preserves_ignored_stale_worktree_file(self):
        self.prepare_review_only()
        worktree = self.root / ".worktrees/pr-1"
        notes = worktree / "reviewer-notes.txt"
        (self.root / ".git/info/exclude").write_text("reviewer-notes.txt\n")
        notes.write_text("keep")
        self.assert_stale_worktree_refused(worktree, "contains local changes")
        self.assertEqual(notes.read_text(), "keep")

    def test_review_init_preserves_locked_stale_worktree(self):
        self.prepare_review_only()
        worktree = self.root / ".worktrees/pr-1"
        self.git("worktree", "lock", "--reason", "fixture owner at work", str(worktree))
        self.assert_stale_worktree_refused(worktree, "not pristine")
        self.assertIn("fixture owner at work", self.git("worktree", "list", "--porcelain"))

    def test_review_init_preserves_staged_deletions_with_empty_index(self):
        self.prepare_review_only()
        worktree = self.root / ".worktrees/pr-1"
        self.git("-C", str(worktree), "restore", "--source=HEAD", "--staged", "--worktree", ".")
        self.git("-C", str(worktree), "rm", "tracked.txt")
        self.assertEqual({path.name for path in worktree.iterdir()}, {".git"})
        self.assertEqual(self.git("-C", str(worktree), "ls-files"), "")
        self.assert_stale_worktree_refused(worktree, "contains local changes")
        self.assertEqual(self.git("-C", str(worktree), "diff", "--cached", "--name-status"),
                         "D\ttracked.txt")

    def test_review_init_refuses_replacement_worktree_even_with_old_receipt(self):
        self.prepare_review_only()
        worktree = self.root / ".worktrees/pr-1"
        # This no-checkout fixture contains only .git. Replace that registration
        # by hand; the shared receipt still describes the old head and PR.
        self.git("worktree", "remove", "--force", str(worktree))
        self.git("worktree", "add", "--detach", "--no-checkout", str(worktree), self.head)
        self.assert_stale_worktree_refused(worktree, "unknown ownership")

    def test_prepare_rejects_pr_author_as_reviewer(self):
        result = self.call("workspace", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.call("review-init", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        binding = json.loads(result.stdout)
        evidence = {"reviewedHead": self.head, "mergeBase": binding["mergeBase"],
                    "reviewer": "pr-author", "reviewedAt": "2026-11-20T00:00:00Z",
                    "verdict": "approve", "summary": "Self-review.", "findings": []}
        (self.root / "review.json").write_text(json.dumps(evidence))
        result = self.call("prepare-run", "1", "--expected-head", self.head,
                           "--review-evidence", "review.json")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("review evidence", result.stderr)
        self.assertFalse(list(self.artifacts.glob(f"prepared-{self.head}-*.json")))

    def test_prepare_rejects_report_for_different_head(self):
        result = self.call("workspace", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.call("review-init", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        binding = json.loads(result.stdout)
        evidence = {"reviewedHead": "e" * 40, "mergeBase": binding["mergeBase"],
                    "reviewer": "independent-reviewer", "reviewedAt": "2026-11-20T00:00:00Z",
                    "verdict": "approve", "summary": "Wrong revision.", "findings": []}
        (self.root / "review.json").write_text(json.dumps(evidence))
        result = self.call("prepare-run", "1", "--expected-head", self.head,
                           "--review-evidence", "review.json")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(list(self.artifacts.glob(f"prepared-{self.head}-*.json")))

    def test_changed_head(self):
        self.prepare()
        self.config["pr"]["head"]["sha"] = "d" * 40
        self.save_config()
        self.refused("PR head changed")

    def test_missing_required_check(self):
        self.prepare()
        self.config["checks"] = []
        self.save_config()
        self.refused("platform/ci-gate is missing")

    def test_matching_name_from_wrong_app(self):
        self.prepare()
        self.config["checks"][0]["app"]["id"] = 987
        self.save_config()
        self.refused("platform/ci-gate is missing")

    def test_matching_name_with_failed_conclusion(self):
        self.prepare()
        self.config["checks"][0]["conclusion"] = "failure"
        self.save_config()
        self.refused("not successful")

    def test_missing_protected_writer_refuses_before_intent(self):
        self.prepare()
        self.config["writerAuth"] = False
        self.save_config()
        result = self.merge()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.dispatch.exists())
        self.assertFalse((self.artifacts / "merge-intent.json").exists())

    def test_read_only_writer_refuses_before_intent(self):
        self.prepare()
        self.config["writerPermissions"] = {"pull": True, "push": False}
        self.save_config()
        self.refused("protected Octopool writer lacks Platform repository write capability")
        self.assertFalse((self.artifacts / "merge-intent.json").exists())

    def test_mismatched_writer_identity_refuses_before_intent(self):
        self.prepare()
        self.config["writerId"] = 456
        self.save_config()
        self.refused("protected Octopool writer lacks Platform repository write capability")
        self.assertFalse((self.artifacts / "merge-intent.json").exists())

    def test_exact_head_dispatch(self):
        self.prepare()
        result = self.merge()
        self.assertEqual(result.returncode, 0, result.stderr)
        args = json.loads(self.dispatch.read_text())
        self.assertEqual(args[:8], ["gh", "pr", "merge", "1", "-R", "arcforgelabs/platform",
                                   "--squash", "--match-head-commit"])
        self.assertEqual(args[8], self.head)
        self.assertEqual(json.loads(result.stdout)["reviewedHead"], self.head)
        intent = json.loads((self.artifacts / "merge-intent.json").read_text())
        self.assertEqual(intent["writer"], "fixture-writer")
        result = self.merge()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("merge intent already exists", result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
