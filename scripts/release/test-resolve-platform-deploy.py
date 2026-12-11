#!/usr/bin/env python3
import json
import runpy
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from pathlib import Path


tool = runpy.run_path(str(Path(__file__).with_name("resolve-platform-deploy.py")))


def release(tag, *, draft=False, prerelease=False):
    return {"tag_name": tag, "draft": draft, "prerelease": prerelease,
            "published_at": "2026-12-11T00:00:00Z"}


class ReleaseCutTests(unittest.TestCase):
    def test_stable_uses_numeric_order_and_ignores_other_releases(self):
        listed = [release("v2026.12.9"), release("v2026.12.10"), release("v2026.12.11-beta.3", prerelease=True),
                  release("v2026.12.12", draft=True), release("accounts-theme-v2026.12.99")]
        self.assertEqual("v2026.12.10", tool["latest_release"](listed, "stable")["tag_name"])

    def test_beta_selects_a_newer_stable_or_the_latest_beta(self):
        stable = release("v2026.12.10")
        older = release("v2026.12.9-beta.22", prerelease=True)
        newer = release("v2026.12.11-beta.2", prerelease=True)
        self.assertEqual(stable, tool["latest_release"]([older, stable], "beta"))
        self.assertEqual(newer, tool["latest_release"]([newer, stable], "beta"))

    def test_no_beta_fallback_from_stable(self):
        with self.assertRaisesRegex(ValueError, "no published"):
            tool["latest_release"]([release("v2026.12.9-beta.2", prerelease=True)], "stable")

    def test_release_metadata_must_agree_with_the_selected_tag(self):
        with self.assertRaisesRegex(ValueError, "metadata disagrees"):
            tool["latest_release"]([release("v2026.12.10", prerelease=True)], "stable")

    def test_only_the_configured_console_is_admitted(self):
        self.assertIn(tool["configured_channel"]("console-production"), {"dev", "beta", "stable"})
        with TemporaryDirectory() as directory:
            config = Path(directory) / "channels.json"
            for channel in ("dev", "beta", "stable"):
                config.write_text(f'{{"console-production":"{channel}"}}', encoding="utf-8")
                self.assertEqual(channel, tool["configured_channel"]("console-production", config))
        with self.assertRaisesRegex(ValueError, "unknown deployment destination"):
            tool["configured_channel"]("gateway")

    def test_dev_uses_the_dispatch_commit_or_an_explicit_reviewed_main_sha(self):
        resolve = tool["resolve"]
        dispatch, earlier = "a" * 40, "b" * 40
        verify = Mock()
        with patch.dict(resolve.__globals__["os"].environ, {"GITHUB_SHA": dispatch}), patch.dict(resolve.__globals__, {
            "configured_channel": lambda _: "stable",
            "bundle_digest": lambda sha: f"bundle:{sha}",
            "verify_source": verify,
        }):
            for explicit, expected in [("", dispatch), (earlier, earlier)]:
                record = resolve("console-production", "dev", explicit)
                self.assertEqual({"target": "console-production", "channel": "dev", "tag": None,
                                  "source_sha": expected, "bundle_sha256": f"bundle:{expected}",
                                  "publication_run": None}, record)
                verify.assert_called_with(expected, "main", tool["github"])
                self.assertEqual(record, resolve("console-production", "dev", explicit, prepared=record))
            with self.assertRaisesRegex(ValueError, "only for dev"):
                resolve("console-production", "configured", earlier)
            with self.assertRaisesRegex(ValueError, "requested target and channel"):
                resolve("console-production", "stable", "", prepared=record)

    def test_channel_override_keeps_the_exact_published_tag_during_confirmation(self):
        resolve = tool["resolve"]
        stable = release("v2026.12.10")
        beta = release("v2026.12.11-beta.1", prerelease=True)
        sha = "a" * 40
        with patch.dict(resolve.__globals__, {
            "configured_channel": lambda _: "stable",
            "verify_release": lambda *_: (sha, 123),
            "bundle_digest": lambda _: "bundle",
        }):
            listed = lambda _, **kwargs: [[stable, beta]]
            self.assertEqual(stable["tag_name"], resolve("console-production", "configured", "", get=listed)["tag"])
            record = resolve("console-production", "beta", "", get=listed)
            self.assertEqual(beta["tag_name"], record["tag"])
            exact = {f"releases/tags/{beta['tag_name']}": beta}.__getitem__
            self.assertEqual(record, resolve("console-production", "beta", "", prepared=record, get=exact))

    def test_required_actions_ci_rejects_conflicting_results(self):
        sha = "a" * 40
        good = {"head_sha": sha, "status": "completed", "conclusion": "success",
                "app": {"slug": "github-actions"}, "id": 20, "check_suite": {"id": 10}}

        def result(*checks):
            return lambda _, **kwargs: [{"check_runs": [check]} for check in checks]

        tool["verify_ci"](sha, result(good, {**good, "id": 19, "conclusion": "failure"}))
        for other in [{"conclusion": "failure"}, {"status": "in_progress"}]:
            with self.subTest(other=other), self.assertRaisesRegex(ValueError, "missing, incomplete or failed"):
                tool["verify_ci"](sha, result(good, {**good, "check_suite": {"id": 11}, **other}))
        with self.assertRaisesRegex(ValueError, "incomplete suite evidence"):
            tool["verify_ci"](sha, result({**good, "head_sha": "b" * 40}))

    def test_last_published_beta_ignores_other_trains_and_drafts(self):
        most_recent = release("v2026.12.10-beta.2", prerelease=True)
        entries = [most_recent, release("v2026.12.10-beta.3", draft=True, prerelease=True),
                   release("v2026.12.11-beta.5", prerelease=True)]
        self.assertEqual(most_recent["tag_name"], tool["published_beta"](
            "2026.12.10", lambda _, **kwargs: [entries]))

    def test_release_branch_rejects_a_commit_without_a_reviewed_main_pick(self):
        sha = "a" * 40
        branch = "release/2026.12.10"
        endpoints = {
            f"compare/{sha}...main?per_page=1": {"status": "diverged"},
            f"compare/main...{branch}?per_page=100": {
                "commits": [{"sha": sha, "commit": {"message": "Unreviewed branch commit"}}],
                "ahead_by": 1, "merge_base_commit": {"sha": "b" * 40},
            },
        }
        check = tool["verify_source"]
        with patch.dict(check.__globals__, {"run": lambda *args: b""}):
            with self.assertRaisesRegex(ValueError, "not a `git cherry-pick -x`"):
                check(sha, branch, endpoints.__getitem__)

    def test_attested_publication_requires_the_matching_successful_attempt(self):
        tag = "v2026.12.10"
        sha = "a" * 40
        branch = "release/2026.12.10"
        scanner = tool["attested_publication"]
        attempt = {"path": tool["PUBLISHER"], "head_branch": "main", "event": "workflow_dispatch",
                   "status": "completed", "conclusion": "success",
                   "head_repository": {"full_name": tool["REPO"]}}

        def run(*args):
            if args[1:3] == ("release", "download"):
                directory = Path(args[args.index("--dir") + 1])
                manifest = {"tag": tag, "source_sha": sha, "branch": branch, "run_id": 123, "attempt": 2}
                (directory / tool["PUBLICATION_RECORD"]).write_text(json.dumps(manifest), encoding="utf-8")
            else:
                self.assertEqual(args[1:3], ("attestation", "verify"))
                self.assertIn(f"{tool['REPO']}/{tool['PUBLISHER']}", args)
            return b""

        def get(url):
            self.assertEqual("actions/runs/123/attempts/2", url)
            return attempt

        with patch.dict(scanner.__globals__, {"run": run}):
            self.assertEqual(123, scanner(tag, sha, branch, get))
            attempt["conclusion"] = "failure"
            with self.assertRaisesRegex(ValueError, "not successful"):
                scanner(tag, sha, branch, get)

    def test_protection_is_main_only_and_has_the_existing_deployment_team(self):
        environment = {
            "id": 42, "name": "production-release", "can_admins_bypass": False,
            "updated_at": "2026-12-11T00:00:00Z",
            "deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": True},
            "protection_rules": [{"type": "branch_policy"},
                                 {"type": "required_reviewers",
                                  "reviewers": [{"type": "Team", "reviewer": {"id": 17535378}}]}],
        }
        path = "environments/production-release"
        paths = {
            path: environment,
            path + "/deployment-branch-policies?per_page=100":
                {"total_count": 1, "branch_policies": [{"name": "main", "type": "branch"}]},
        }
        self.assertEqual((42, "2026-12-11T00:00:00Z"), tool["verify_environment"](paths.__getitem__))
        environment["can_admins_bypass"] = True
        with self.assertRaisesRegex(ValueError, "bypass"):
            tool["verify_environment"](paths.__getitem__)
        environment["can_admins_bypass"] = False
        environment["protection_rules"][1]["reviewers"][0]["reviewer"]["id"] = 41
        with self.assertRaisesRegex(ValueError, "production-deployers"):
            tool["verify_environment"](paths.__getitem__)

    def test_approval_must_bind_to_the_exact_environment(self):
        good = {"state": "approved", "environments": [{"id": 42, "name": "production-release"}],
                "user": {"login": "release-reviewer"}}
        other = {**good, "environments": [{"id": 43, "name": "production-release"}]}
        self.assertEqual("release-reviewer", tool["reviewer_for_run"]("123", 42, lambda _: [other, good]))
        for history in [[other], [good, good], [{**good, "state": "rejected"}]]:
            with self.subTest(history=history), self.assertRaisesRegex(ValueError, "missing, rejected or ambiguous"):
                tool["reviewer_for_run"]("123", 42, lambda _: history)


if __name__ == "__main__":
    unittest.main()
