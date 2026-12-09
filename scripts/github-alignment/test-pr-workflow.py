#!/usr/bin/env python3
"""Prove the native entrypoint and Platform service boundaries with isolated Git."""
import json
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class SourceInventory(unittest.TestCase):
    def test_copied_source_matches_the_recorded_inventory(self):
        inventory = json.loads((ROOT / "docs/github-alignment/pr-tooling-source.json").read_text())
        self.assertEqual(inventory["upstreamCommit"], "7433a587a800e8089a93f202eeaa844afbadc373")
        for row in inventory["files"]:
            with self.subTest(path=row["path"]):
                self.assertEqual(hashlib.sha256((ROOT / row["path"]).read_bytes()).hexdigest(), row["localSha256"])
        review = next(row for row in inventory["files"] if row["path"] == "scripts/pr-lib/review-artifacts.mjs")
        self.assertEqual(review["difference"], "exact")


    def test_the_export_covers_all_runtime_source_components(self):
        inventory = json.loads((ROOT / "docs/github-alignment/pr-tooling-source.json").read_text())
        components = set((ROOT / "scripts/pr-lib/wrapper-components.txt").read_text().splitlines())
        components.add("scripts/pr")
        components.update(str(path.relative_to(ROOT)) for path in (ROOT / "scripts/pr-lib").rglob("*") if path.is_file())
        for row in inventory["files"]:
            if row["path"].startswith(("scripts/", "src/", "packages/")):
                self.assertIn(row["path"], components)


class NativeWorkflow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="platform-native-pr-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.owner = self.root / "owner"
        self.owner.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.calls = self.root / "calls"
        self.env = {"PATH": str(self.bin) + os.pathsep + os.environ["PATH"],
                    "HOME": temp.name, "XDG_CACHE_HOME": str(self.root / "cache"),
                    "GIT_CONFIG_NOSYSTEM": "1", "TMPDIR": temp.name,
                    "OPENCLAW_PR_DEFER_CACHE_COLLECTION": "1"}
        for name in ("gh", "octopool", "rg", "pnpm"):
            path = self.bin / name
            path.write_text("#!/bin/sh\nprintf '%s\\n' 'unexpected " + name + "' >> '" +
                            str(self.calls) + "'\nexit 99\n")
            path.chmod(0o755)
        scripts = self.owner / "scripts"
        scripts.mkdir()
        shutil.copy2(ROOT / "scripts/pr", scripts / "pr")
        for directory in ("pr-lib", "lib"):
            shutil.copytree(ROOT / "scripts" / directory, scripts / directory,
                            ignore=shutil.ignore_patterns("node_modules", "__pycache__"))
        for name in ("windows-cmd-helpers.mjs",):
            shutil.copy2(ROOT / "scripts" / name, scripts / name)
        inventory = (ROOT / "scripts/pr-lib/wrapper-components.txt").read_text().splitlines()
        for name in inventory:
            source = ROOT / name
            if source.is_file():
                target = self.owner / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
        (self.owner / "node_modules").symlink_to(ROOT / "node_modules", target_is_directory=True)
        (self.owner / ".gitignore").write_text(".env\n.local/\n.worktrees/\nnode_modules\n")
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("add", ".")
        self.git("commit", "-qm", "trusted fixture")
        self.git("remote", "add", "origin", "https://github.com/arcforgelabs/platform.git")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.owner), *args],
                                       env=self.env, text=True, stderr=subprocess.PIPE).strip()

    def run_cli(self, *args, caller=None, extra=None):
        caller = caller or self.owner
        return subprocess.run([str(caller / "scripts/pr"), *args], cwd=caller,
                              env={**self.env, **(extra or {})}, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15)

    def assert_no_provider(self):
        self.assertFalse(self.calls.exists(), self.calls.read_text() if self.calls.exists() else "")

    def test_current_workflow_completion_refuses_an_uncommented_receipt(self):
        head = self.git("rev-parse", "HEAD")
        url = "https://github.com/arcforgelabs/platform"

        def record_commit(name, record):
            file = self.root / name
            file.write_text(json.dumps(record))
            blob = self.git("hash-object", "-w", str(file))
            tree = subprocess.check_output(["git", "-C", str(self.owner), "mktree"],
                                           input=f"100644 blob {blob}\t{name}\n", env=self.env, text=True).strip()
            return self.git("commit-tree", tree, "-p", head, "-m", "Fixture record")

        binding = record_commit("binding.json", {"version": 1, "repository": url + ".git",
                                                   "owner": str(self.owner / ".git"), "pr": "42", "source": head})
        outcome = record_commit("outcome.json", {"version": 1, "pr": 42, "repo": {"url": url},
                                                   "base": "main", "phase": "merged", "accepted": True, "landed": head})
        self.git("update-ref", "refs/openclaw/pr-workflow-bindings/42", binding)
        self.git("update-ref", "refs/openclaw/pr-merge-outcomes/42", outcome)
        result = self.run_cli("merge-complete", "42", outcome, "--confirmed-operator-completion",
                              "--current-workflow", "--comment-id", "123")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("requires an exact commented Platform merge receipt", result.stderr)
        self.assertEqual(self.git("rev-parse", "refs/openclaw/pr-merge-outcomes/42"), outcome)
        self.assertEqual(self.git("for-each-ref", "refs/openclaw/pr-operation-locks"), "")
        self.assert_no_provider()

    def test_workspace_resolves_canonical_paths_without_provider_or_locks(self):
        result = self.run_cli("workspace", "42")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["canonicalRoot"], str(self.owner))
        self.assertEqual(data["worktree"], str(self.owner / ".worktrees/pr-42"))
        self.assertEqual(data["reviewJson"], str(self.owner / ".worktrees/pr-42/.local/review.json"))
        self.assertEqual(self.git("for-each-ref", "refs/openclaw"), "")
        self.assertFalse((self.owner / ".worktrees").exists())
        self.assert_no_provider()

    def test_workspace_resolves_an_existing_operator_symlink_without_replacing_it(self):
        target = self.root / "worktrees"
        target.mkdir()
        (self.owner / ".worktrees").symlink_to(target, target_is_directory=True)
        result = self.run_cli("workspace", "42")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["worktree"], str(target / "pr-42"))
        self.assertTrue((self.owner / ".worktrees").is_symlink())
        self.assert_no_provider()

    def test_legacy_records_stop_new_operations_without_conversion_or_new_refs(self):
        legacy = self.owner / ".git/platform-pr/42"
        legacy.mkdir(parents=True)
        intent = legacy / "merge-intent.json"
        intent.write_text('{"uncertain":true}\n')
        before = intent.read_bytes()
        for command in ("review-init", "prepare-run", "merge-run", "merge-recover"):
            result = self.run_cli(command, "42")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Legacy Platform PR records", result.stderr)
            self.assertEqual(intent.read_bytes(), before)
            self.assertEqual(self.git("for-each-ref", "refs/openclaw"), "")
        self.assert_no_provider()

    def test_uncommitted_linked_wrapper_cannot_supply_landing_code(self):
        caller = self.root / "caller"
        self.git("worktree", "add", "-qb", "caller", str(caller), "HEAD")
        with (caller / "scripts/pr").open("a") as handle:
            handle.write("\n# unreviewed change\n")
        result = self.run_cli("review-init", "42", caller=caller)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("uncommitted changes", result.stderr)
        self.assertEqual(self.git("for-each-ref", "refs/openclaw"), "")
        self.assert_no_provider()

    def test_ambiguous_legacy_parent_never_looks_absent(self):
        parent = self.owner / ".git/platform-pr"
        for kind in ("file", "dangling symlink", "unreadable directory"):
            with self.subTest(kind=kind):
                try:
                    if kind == "file":
                        parent.write_text("preserve legacy fixture\n")
                    elif kind == "dangling symlink":
                        parent.symlink_to(self.root / "absent-legacy-owner", target_is_directory=True)
                    else:
                        parent.mkdir()
                        parent.chmod(0)
                    result = self.run_cli("review-init", "7")
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("metadata is ambiguous or unreadable", result.stderr)
                    self.assert_no_provider()
                finally:
                    if kind == "unreadable directory":
                        parent.chmod(0o700)
                        parent.rmdir()
                    else:
                        parent.unlink()

    def test_gitlink_pin_transitions_preserve_clean_and_dirty_state(self):
        sub = self.owner / "vendor/example"
        sub.mkdir(parents=True)
        def sg(*args):
            return subprocess.check_output(["git", "-C", str(sub), *args], env=self.env,
                                           text=True, stderr=subprocess.PIPE).strip()
        sg("init", "-b", "main")
        sg("config", "user.name", "Fixture")
        sg("config", "user.email", "fixture@example.invalid")
        (sub / "file").write_text("first\n")
        sg("add", ".")
        sg("commit", "-qm", "first")
        old = sg("rev-parse", "HEAD")
        self.git("add", "vendor/example")
        self.git("commit", "-qm", "old pin")
        source = self.git("rev-parse", "HEAD")
        (sub / "file").write_text("second\n")
        sg("commit", "-qam", "second")
        new = sg("rev-parse", "HEAD")
        self.git("add", "vendor/example")
        self.git("commit", "-qm", "new pin")
        target = self.git("rev-parse", "HEAD")
        helper = ROOT / "scripts/pr-lib/review-transition-state.mjs"
        def validate(ok):
            result = subprocess.run(["node", str(helper), source, target], cwd=self.owner,
                                    env=self.env, text=True, capture_output=True)
            self.assertEqual(result.returncode == 0, ok, result.stderr)
        validate(True)
        sg("checkout", "-q", old)
        validate(True)
        (sub / "local").write_text("preserve\n")
        validate(False)
        self.assertEqual((sub / "local").read_text(), "preserve\n")
        (sub / "local").unlink()
        (sub / "file").write_text("dirty\n")
        validate(False)
        sg("checkout", "--", "file")
        (sub / "file").write_text("third\n")
        sg("commit", "-qam", "unowned pin")
        validate(False)
        sg("checkout", "-q", new)
        shutil.rmtree(sub)
        validate(True)
        sub.mkdir()
        validate(True)
        (sub / "local").write_text("unowned contents\n")
        validate(False)

    def test_blob_to_gitlink_transition_accepts_actual_source_type(self):
        (self.owner / "entry").write_text("blob\n")
        self.git("add", "entry")
        self.git("commit", "-qm", "blob")
        source = self.git("rev-parse", "HEAD")
        self.git("update-index", "--cacheinfo", "160000," + source + ",entry")
        self.git("commit", "-qm", "gitlink")
        target = self.git("rev-parse", "HEAD")
        helper = ROOT / "scripts/pr-lib/review-transition-state.mjs"
        for left, right in [(source, target), (target, source)]:
            result = subprocess.run(["node", str(helper), left, right], cwd=self.owner,
                                    env=self.env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
        (self.owner / "entry").write_text("unowned\n")
        result = subprocess.run(["node", str(helper), source, target], cwd=self.owner,
                                env=self.env, text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)

    def test_graphql_type_change_refuses_before_dispatch(self):
        path = self.owner / "entry"
        path.write_text("blob\n")
        self.git("add", "entry")
        self.git("commit", "-qm", "blob")
        source = self.git("rev-parse", "HEAD")
        path.unlink()
        path.symlink_to("other")
        (self.owner / "ordinary").write_text("ordinary change\n")
        self.git("add", ".")
        self.git("commit", "-qm", "type change and ordinary edit")
        result = subprocess.run(["bash", "-c",
            'source "$1"; pr_git() { git "$@"; }; verify_prep_head_extends_hosted_head() { :; }; '
            'revalidate_pr_publication() { echo unexpected >&2; return 99; }; '
            'graphql_push_to_fork arcforgelabs/platform branch "$2" 42 observation HEAD',
            "fixture", str(ROOT / "scripts/pr-lib/push.sh"), source], cwd=self.owner,
            env=self.env, text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("cannot preserve file-type", result.stderr)
        self.assertNotIn("unexpected", result.stderr)
        self.assert_no_provider()

    def test_graphql_new_modes_refuse_before_dispatch(self):
        source = self.git("rev-parse", "HEAD")
        for mode in ("executable", "symlink"):
            with self.subTest(mode=mode):
                path = self.owner / mode
                if mode == "executable":
                    path.write_text("#!/bin/sh\n")
                    path.chmod(0o755)
                else:
                    path.symlink_to("target")
                self.git("add", mode)
                self.git("commit", "-qm", mode)
                result = subprocess.run(["bash", "-c",
                    'source "$1"; pr_git() { git "$@"; }; verify_prep_head_extends_hosted_head() { :; }; '
                    'revalidate_pr_publication() { echo unexpected >&2; return 99; }; '
                    'graphql_push_to_fork arcforgelabs/platform branch "$2" 42 observation HEAD',
                    "fixture", str(ROOT / "scripts/pr-lib/push.sh"), source], cwd=self.owner,
                    env=self.env, text=True, capture_output=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("only supports regular non-executable", result.stderr)
                self.assertNotIn("unexpected", result.stderr)
                self.assert_no_provider()

    def test_graphql_mode_changes_refuse_before_dispatch(self):
        path = self.owner / "entry"
        path.write_text("file\n")
        self.git("add", "entry")
        self.git("commit", "-qm", "plain file")
        for mode in (0o755, 0o644):
            source = self.git("rev-parse", "HEAD")
            path.chmod(mode)
            self.git("add", "entry")
            self.git("commit", "-qm", "change mode")
            result = subprocess.run(["bash", "-c",
                'source "$1"; pr_git() { git "$@"; }; verify_prep_head_extends_hosted_head() { :; }; '
                'graphql_push_to_fork arcforgelabs/platform branch "$2" 42 observation HEAD',
                "fixture", str(ROOT / "scripts/pr-lib/push.sh"), source], cwd=self.owner,
                env=self.env, text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("cannot preserve file-type", result.stderr)
            self.assert_no_provider()

    def test_graphql_payload_preserves_literal_names_and_bytes(self):
        import base64
        names = ["café.md", "tab\tname", "line\nname", 'quote"name', " space ", "[glob]*", ":(glob)*"]
        deleted = ["old-" + name for name in names]
        for name in deleted:
            (self.owner / name).write_text("old")
        self.git("add", ".")
        self.git("commit", "-qm", "old files")
        source = self.git("rev-parse", "HEAD")
        for name in deleted:
            (self.owner / name).unlink()
        for name in names:
            (self.owner / name).write_bytes(b"binary\x00bytes\n")
        self.git("add", ".")
        self.git("commit", "-qm", "literal files")
        payload = self.root / "publication.json"
        result = subprocess.run(["bash", "-c",
            'set -eu; source "$1"; pr_git() { git "$@"; }; '
            'verify_prep_head_extends_hosted_head() { :; }; revalidate_pr_publication() { :; }; '
            'pr_gh_plain() { cp "$4" "$CAPTURE"; echo \'{"data":{"createCommitOnBranch":{"commit":{"oid":"fixture"}}}}\'; }; '
            'graphql_push_to_fork arcforgelabs/platform branch "$2" 42 observation HEAD',
            "fixture", str(ROOT / "scripts/pr-lib/push.sh"), source], cwd=self.owner,
            env={**self.env, "CAPTURE": str(payload)}, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        changes = json.loads(payload.read_text())["variables"]["input"]["fileChanges"]
        self.assertEqual({v["path"] for v in changes["additions"]}, set(names))
        self.assertEqual({v["path"] for v in changes["deletions"]}, set(deleted))
        for entry in changes["additions"]:
            self.assertEqual(base64.b64decode(entry["contents"]), b"binary\x00bytes\n")
        self.assert_no_provider()

    def test_graphql_blob_read_failure_refuses_inside_conditional(self):
        source = self.git("rev-parse", "HEAD")
        (self.owner / "entry").write_text("contents\n")
        self.git("add", "entry")
        self.git("commit", "-qm", "new file")
        result = subprocess.run(["bash", "-c",
            'source "$1"; pr_git() { if [ "$1" = cat-file ]; then printf partial; return 9; fi; git "$@"; }; '
            'verify_prep_head_extends_hosted_head() { :; }; '
            'revalidate_pr_publication() { echo unexpected >&2; return 99; }; '
            'if output=$(graphql_push_to_fork arcforgelabs/platform branch "$2" 42 observation HEAD); '
            'then echo unexpected >&2; exit 99; else exit 1; fi',
            "fixture", str(ROOT / "scripts/pr-lib/push.sh"), source], cwd=self.owner,
            env=self.env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("could not read blob", result.stderr)
        self.assertNotIn("unexpected", result.stderr)
        self.assert_no_provider()

    def test_unsigned_merge_publication_keeps_writer_and_lease_guards(self):
        source = self.git("rev-parse", "HEAD")
        self.git("checkout", "-qb", "side")
        (self.owner / "side").write_text("side\n")
        self.git("add", "side")
        self.git("commit", "-qm", "side")
        self.git("checkout", "main")
        (self.owner / "main").write_text("main\n")
        self.git("add", "main")
        self.git("commit", "-qm", "main")
        self.git("merge", "--no-ff", "-qm", "merge", "side")
        head = self.git("rev-parse", "HEAD")
        script = r'''source "$1"
pr_git() {
  if [ "$1" = push ]; then printf '%s\n' "$*" > "$DISPATCH"; else git "$@"; fi
}
run_prepared_correction_review() { printf '%s\n' "$BASELINE"; }
require_proof_publication_review() { printf '%s\n' "$BASELINE"; }
revalidate_pr_publication() { [ "$SCENARIO" != stale ]; }
verify_correction_publication_authority() { [ "$SCENARIO" != revoked ]; }
PREP_PUBLICATION_REVIEW_SNAPSHOT=reviewed
PREP_PUBLICATION_PURPOSE=qualified
[ "$SCENARIO" != proof ] || PREP_PUBLICATION_PURPOSE=proof
PR_HEAD_OWNER=arcforgelabs PR_HEAD_REPO_NAME=platform PRHEAD_REMOTE_URL=fixture
push_prep_head_once branch "$2" "$3" 42 observation
'''
        dispatch = self.root / "dispatch"
        for scenario in ("ordinary", "proof", "stale", "revoked"):
            with self.subTest(scenario=scenario):
                dispatch.unlink(missing_ok=True)
                result = subprocess.run(["bash", "-c", script, "fixture",
                                         str(ROOT / "scripts/pr-lib/push.sh"), source, head],
                                        cwd=self.owner, env={**self.env, "SCENARIO": scenario,
                                        "BASELINE": source, "DISPATCH": str(dispatch)}, text=True, capture_output=True)
                self.assertEqual(result.returncode == 0, scenario == "ordinary", result.stdout + result.stderr)
                self.assertEqual(dispatch.exists(), scenario == "ordinary")
                if scenario == "ordinary":
                    self.assertEqual(dispatch.read_text().strip(),
                                     f"push --force-with-lease=refs/heads/branch:{source} fixture {head}:refs/heads/branch")
        self.assert_no_provider()

    def test_correction_continuation_keeps_receipts_and_proof_signatures(self):
        old = self.git("rev-parse", "HEAD")
        local = self.owner / ".local"
        local.mkdir()
        archive = local / "prep-evidence.fixture"
        archive.mkdir()
        helper = str(ROOT / "scripts/pr-lib/review-artifacts.mjs")
        def review(sha):
            value = json.loads(subprocess.check_output(["node", helper, "template", "42", sha], text=True))
            value["recommendation"] = "NEEDS WORK"
            value["findings"] = [{"id": "PIN-1", "severity": "IMPORTANT", "title": "Wrong pin",
                                  "area": "worker", "fix": "Retain target pin."}]
            return json.dumps(value) + "\n"
        old_path = archive / "correction-incoming-review.json"
        old_path.write_text(review(old))
        old_review = self.git("hash-object", str(old_path))
        self.git("commit", "--allow-empty", "-qm", "published correction")
        incoming = self.git("rev-parse", "HEAD")
        self.git("commit", "--allow-empty", "-qm", "retained candidate")
        head = self.git("rev-parse", "HEAD")
        tree = self.git("rev-parse", "HEAD^{tree}")
        (local / "pr-meta.json").write_text(json.dumps({"number": 42, "headRefOid": incoming,
                                                       "headRefName": "branch", "files": []}))
        (local / "pr-meta.env").write_text(f"PR_NUMBER=42\nPR_HEAD=branch\nPR_HEAD_SHA={incoming}\n")
        fresh_review = local / "review.json"
        fresh_review.write_text(review(incoming))
        review_oid = self.git("hash-object", str(fresh_review))
        (archive / "prep-context.env").write_text(f"PR_NUMBER=42\nPR_HEAD=branch\nPR_HEAD_SHA_BEFORE={old}\nPREP_BRANCH=pr-42-prep\nPREP_REVIEW_MODE=correction\nPREP_INCOMING_JSON_OID={old_review}\n")
        receipt = archive / "prepare-push-result.env"
        receipt.write_text(f"PUSH_PREP_HEAD_SHA={incoming}\nPUSH_LOCAL_PREP_HEAD_SHA={incoming}\nPUSHED_FROM_SHA={old}\nPUSH_REPLACED_HOSTED_ANCESTRY=false\nPR_HEAD_SHA_AFTER_PUSH={incoming}\n")
        receipt_oid = self.git("hash-object", str(receipt))
        for name in ("pr-meta.json", "pr-meta.env", "review.json"):
            shutil.copy2(local / name, archive / name)
        script = '''import { baselineProofContinuationRequest as request, baselineProofContinuation as validate } from "./scripts/pr-lib/correction-continuation.mjs";
const [head, tree, incoming, review, receiptOid, main] = process.argv.slice(1);
const value = request(42, head, tree, incoming, review, "prepare-push-result.env", receiptOid, ".local/prep-evidence.fixture");
if (process.env.SCENARIO === "tampered") value.receiptOid = "b".repeat(40);
if (process.env.SCENARIO === "wrong_tree") value.tree = "b".repeat(40);
process.stdout.write(validate(value, main, process.env.SCENARIO === "proof" ? main : null));
'''
        for scenario in ("ordinary", "proof", "tampered", "wrong_tree"):
            with self.subTest(scenario=scenario):
                result = subprocess.run(["node", "--input-type=module", "-e", script, head, tree,
                                         incoming, review_oid, receipt_oid, old], cwd=self.owner,
                                        env={**self.env, "SCENARIO": scenario}, text=True, capture_output=True)
                self.assertEqual(result.returncode == 0, scenario == "ordinary", result.stdout + result.stderr)
                if scenario == "ordinary":
                    self.assertIn("PREP_REVIEW_MODE='correction'", result.stdout)
        self.assert_no_provider()

    def cleanup_fixture(self, name=None):
        worktree = self.owner / ".worktrees/pr-42"
        self.git("worktree", "add", "-qb", "temp/pr-42", str(worktree), "HEAD")
        if name:
            target = worktree / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("preserve fixture data\n")
        lsof = self.bin / "lsof"
        lsof.write_text("#!/bin/sh\nprintf 'p1\\0n/fixture-other\\0'\n")
        lsof.chmod(0o755)
        result = subprocess.run(["bash", "-c", 'source "$1"; source "${1%/*}/operation-lock.sh"; source "${1%/*}/worktree.sh"; remove_worktree_if_present "$2" false "" 42',
                                 "cleanup-fixture", str(self.owner / "scripts/pr-lib/common.sh"), str(worktree)],
                                cwd=self.owner, env=self.env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15)
        return worktree, result

    def assert_cleanup_preserves(self, name):
        worktree, result = self.cleanup_fixture(name)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ignored contents", result.stderr)
        self.assertEqual((worktree / name).read_text(), "preserve fixture data\n")
        self.assertIn(str(worktree), self.git("worktree", "list", "--porcelain"))
        self.assert_no_provider()

    def test_ordinary_cleanup_preserves_ignored_user_data_and_workflow_artifacts(self):
        self.assert_cleanup_preserves(".local/user-config")

    def test_ordinary_cleanup_preserves_an_ignored_root_file(self):
        self.assert_cleanup_preserves(".env")

    def test_ordinary_cleanup_removes_a_clean_owned_worktree(self):
        worktree, result = self.cleanup_fixture()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(worktree.exists())
        self.assertNotIn(str(worktree), self.git("worktree", "list", "--porcelain"))
        self.assert_no_provider()

    def test_unsupported_product_gates_fail_before_provider_calls_or_pr_locks(self):
        for mode in ("local", "boat", "testbox", "crabbox-aws", "unknown"):
            result = self.run_cli("prepare-run", "42", extra={"OPENCLAW_PR_GATES_REMOTE": mode})
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Platform supports GitHub evidence only", result.stderr)
            self.assertEqual(self.git("for-each-ref", "refs/openclaw/pr-operation-locks"), "")
        self.assert_no_provider()



class ReadySuccessionPolicy(unittest.TestCase):
    def test_unsigned_ready_retains_exact_identity_and_review_gates(self):
        with tempfile.TemporaryDirectory(prefix="platform-ready-") as directory:
            root = Path(directory)
            def git(*args):
                return subprocess.check_output(["git", "-C", directory, *args], text=True).strip()
            git("init", "-q", "-b", "pr-42-prep")
            git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-qm", "unsigned candidate")
            head = git("rev-parse", "HEAD")
            tree = git("rev-parse", "HEAD^{tree}")
            self.assertNotEqual(subprocess.run(["git", "-C", directory, "verify-commit", head],
                                               capture_output=True).returncode, 0)
            local = root / ".local"
            local.mkdir()
            context = f"PR_NUMBER=42\nPR_HEAD=fixture\nPR_HEAD_SHA_BEFORE={head}\nPREP_BRANCH=pr-42-prep\nPREP_REVIEW_MODE=ready\n"
            metadata = f"PR_NUMBER=42\nPR_HEAD=fixture\nPR_HEAD_SHA={head}\n"
            preparation = context + f"PREP_HEAD_SHA={head}\nLOCAL_PREP_HEAD_SHA={head}\n"
            (local / "prep-context.env").write_text(context)
            (local / "pr-meta.env").write_text(metadata)
            (local / "review-mode.env").write_text("REVIEW_MODE=pr\n")
            (local / "prep.env").write_text(preparation)
            script = """source "$1"
pr_git() { git "$@"; }
validate_review_artifact_data() { [ "$SCENARIO" != bad-review ]; }
require_ready_review_recommendation() { [ "$SCENARIO" != not-ready ]; }
pr_batch_wrapper_git() { printf 'snapshot\n'; }
ready_workflow_review_snapshot 42 "$2" "$3" review
"""
            for scenario in ("unsigned", "wrong-head", "wrong-prepared-head", "bad-review", "not-ready"):
                with self.subTest(scenario=scenario):
                    (local / "pr-meta.env").write_text(metadata.replace(head, "b" * 40) if scenario == "wrong-head" else metadata)
                    (local / "prep.env").write_text(preparation.replace(f"PREP_HEAD_SHA={head}", "PREP_HEAD_SHA=" + "b" * 40) if scenario == "wrong-prepared-head" else preparation)
                    result = subprocess.run(["bash", "-c", script, "fixture", str(ROOT / "scripts/pr-lib/review.sh"), head, tree],
                                            cwd=root, env={**os.environ, "SCENARIO": scenario}, capture_output=True, text=True)
                    self.assertEqual(result.returncode == 0, scenario == "unsigned", result.stdout + result.stderr)

if __name__ == "__main__":
    unittest.main()
