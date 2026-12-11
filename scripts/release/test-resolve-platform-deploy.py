#!/usr/bin/env python3
import runpy
import unittest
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
        self.assertEqual("stable", tool["configured_channel"]("console-production"))
        with self.assertRaisesRegex(ValueError, "unknown deployment destination"):
            tool["configured_channel"]("gateway")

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
