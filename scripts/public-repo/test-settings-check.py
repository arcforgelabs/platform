#!/usr/bin/env python3
"""Tests of scripts/public-repo/settings-check against a made-up GitHub API.

    python3 -I scripts/public-repo/test-settings-check.py
"""
import importlib.machinery
import importlib.util
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
loader = importlib.machinery.SourceFileLoader("settings_check", str(HERE / "settings-check"))
sc = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(sc)

R = "/repos/arcforgelabs/pub"
O = "/orgs/arcforgelabs"


def good():
    return {
        ("GET", R): (200, {"id": 7, "visibility": "public", "has_issues": False}),
        ("GET", f"{R}/actions/permissions/fork-pr-contributor-approval"):
            (200, {"approval_policy": "all_external_contributors"}),
        ("GET", f"{R}/private-vulnerability-reporting"): (200, {"enabled": True}),
        ("GET", f"{O}/actions/runner-groups?per_page=100"): (200, {"runner_groups": [
            {"id": 1, "name": "Default", "visibility": "all", "allows_public_repositories": False},
            {"id": 2, "name": "platform-ci", "visibility": "selected", "allows_public_repositories": False}]}),
        ("GET", f"{O}/actions/runner-groups/2/repositories?per_page=100"): (200, {"repositories": [{"id": 42}]}),
        ("GET", f"{O}/installations?per_page=100"): (200, {"installations": [
            {"id": 555, "app_slug": "pub-app", "repository_selection": "selected"},
            {"id": 556, "app_slug": "other", "repository_selection": "selected"}]}),
        ("GET", f"{R}/collaborators?affiliation=direct&per_page=100"): (200, []),
        ("GET", f"{R}/teams?per_page=100"): (200, [{"slug": "arcforgelabs-secops", "permission": "push"}]),
    }


class Fake:
    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def __call__(self, method, path, token, body=None):
        self.calls.append((method, path, body))
        return self.answers.get((method, path), (404, None))


def run(answers):
    return sc.Check("pub", "t", Fake(answers), app_installation="555").run()


class Tests(unittest.TestCase):
    def test_good_is_clean(self):
        self.assertEqual(run(good()), [])

    def change(self, key, value):
        a = good()
        a[key] = value
        return run(a)

    def test_issues_on(self):
        self.assertIn("issues are on", self.change(("GET", R), (200, {"id": 7, "visibility": "public", "has_issues": True})))

    def test_first_time_only_approval_blocks(self):
        b = self.change(("GET", f"{R}/actions/permissions/fork-pr-contributor-approval"),
                        (200, {"approval_policy": "first_time_contributors"}))
        self.assertTrue(any("wait for approval" in x for x in b))

    def test_org_approval_fallback(self):
        a = good()
        del a[("GET", f"{R}/actions/permissions/fork-pr-contributor-approval")]
        a[("GET", f"{O}/actions/permissions/fork-pr-contributor-approval")] = (200, {"approval_policy": "all_external_contributors"})
        self.assertEqual(run(a), [])

    def test_runner_group_open_to_public_blocks(self):
        b = self.change(("GET", f"{O}/actions/runner-groups?per_page=100"), (200, {"runner_groups": [
            {"id": 1, "name": "Default", "visibility": "all", "allows_public_repositories": True}]}))
        self.assertIn("runner group Default allows public repositories", b)

    def test_runner_group_listing_public_repo_blocks(self):
        b = self.change(("GET", f"{O}/actions/runner-groups/2/repositories?per_page=100"),
                        (200, {"repositories": [{"id": 42}, {"id": 7}]}))
        self.assertIn("runner group platform-ci lists the public repo", b)

    def test_all_repo_app_blocks(self):
        b = self.change(("GET", f"{O}/installations?per_page=100"), (200, {"installations": [
            {"id": 555, "app_slug": "pub-app", "repository_selection": "selected"},
            {"id": 9, "app_slug": "cursor", "repository_selection": "all"}]}))
        self.assertTrue(any("cursor is installed on all" in x for x in b))

    def test_missing_public_app_blocks(self):
        self.assertIn("the public-only App installation is not found",
                      sc.Check("pub", "t", Fake(good()), app_installation="1").run())

    def test_roster(self):
        b = self.change(("GET", f"{R}/collaborators?affiliation=direct&per_page=100"), (200, [{"login": "bot"}]))
        self.assertTrue(any("direct collaborator bot" in x for x in b))
        b = self.change(("GET", f"{R}/teams?per_page=100"), (200, [{"slug": "arcforgelabs-secops", "permission": "admin"},
                                                                   {"slug": "devs", "permission": "push"}]))
        self.assertIn("team devs has access; only arcforgelabs-secops may", b)
        self.assertIn("team arcforgelabs-secops has admin, not push", b)
        b = self.change(("GET", f"{R}/teams?per_page=100"), (200, []))
        self.assertTrue(any("no code owner can review" in x for x in b))

    def test_unreadable_is_a_blocker_not_a_pass(self):
        b = self.change(("GET", f"{O}/installations?per_page=100"), (403, None))
        self.assertIn("cannot read App installations (HTTP 403)", b)

    def test_set_writes_only_the_two_settings(self):
        f = Fake({("PUT", f"{R}/actions/permissions/fork-pr-contributor-approval"): (204, None),
                  ("PUT", f"{R}/private-vulnerability-reporting"): (204, None)})
        self.assertEqual(sc.Check("pub", "t", f).set(), [])
        self.assertEqual([c[0] for c in f.calls], ["PUT", "PUT"])
        self.assertEqual(f.calls[0][2], {"approval_policy": "all_external_contributors"})

    def test_refuses_the_private_repo_name(self):
        self.assertEqual(sc.main(["check", "platform"]), 2)


if __name__ == "__main__":
    unittest.main()
