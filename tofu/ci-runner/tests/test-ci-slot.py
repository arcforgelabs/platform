#!/usr/bin/env python3
"""Offline tests for files/ci-slot: python3 -I tofu/ci-runner/tests/test-ci-slot.py

A fake GitHub answers each call. No network, no Docker, no key.
"""
import importlib.machinery
import importlib.util
import os
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("ci_slot", os.path.join(HERE, "..", "files", "ci-slot"))
spec = importlib.util.spec_from_loader("ci_slot", loader)
cs = importlib.util.module_from_spec(spec)
loader.exec_module(cs)

CFG = {"org": "arcforgelabs", "repository": "platform", "group": "platform-ci", "host": "ci-runner-1",
       "labels": ["self-hosted", "linux", "x64", "arcforge-ci"], "app_id": "1", "image": "img",
       "cpus": 4, "memory": "6g", "job_hours": 6}
REPO = {"id": 42, "private": True, "visibility": "private", "allow_forking": False}
GROUP = {"id": 7, "name": "platform-ci", "visibility": "selected", "allows_public_repositories": False}


class FakeGitHub(cs.GitHub):
    def __init__(self, answers):
        super().__init__(CFG)
        self.answers, self.calls = answers, []

    def installation_token(self):
        return "token"

    def api(self, method, path, body=None):
        self.calls.append((method, path, body))
        return self.answers[(method, path.split("?")[0])]


def answers(repo=REPO, groups=(GROUP,), members=(42,)):
    return {
        ("GET", "/repos/arcforgelabs/platform"): (200, repo),
        ("GET", "/orgs/arcforgelabs/actions/runner-groups"): (200, {"runner_groups": list(groups)}),
        ("GET", "/orgs/arcforgelabs/actions/runner-groups/7/repositories"): (200, {"repositories": [{"id": i} for i in members]}),
        ("POST", "/orgs/arcforgelabs/actions/runner-groups"): (201, GROUP),
        ("POST", "/orgs/arcforgelabs/actions/runners/generate-jitconfig"): (201, {"runner": {"id": 99}, "encoded_jit_config": "c2VjcmV0"}),
        ("DELETE", "/orgs/arcforgelabs/actions/runners/99"): (204, None),
    }


class Group(unittest.TestCase):
    def test_a_group_for_this_repository_only_is_used(self):
        gh = FakeGitHub(answers())
        self.assertEqual(gh.group(), 7)
        self.assertNotIn("POST", [c[0] for c in gh.calls])

    def test_a_missing_group_is_made_for_this_repository_only_and_never_public(self):
        gh = FakeGitHub(answers(groups=()))
        self.assertEqual(gh.group(), 7)
        made = [c for c in gh.calls if c[0] == "POST"]
        self.assertEqual(made[0][2], {"name": "platform-ci", "visibility": "selected",
                                      "selected_repository_ids": [42], "allows_public_repositories": False})

    def test_a_wider_group_starts_no_runner(self):
        for group, members in (({**GROUP, "visibility": "all"}, (42,)),
                               ({**GROUP, "allows_public_repositories": True}, (42,)),
                               (GROUP, (42, 43)), (GROUP, ())):
            with self.subTest(group=group, members=members):
                with self.assertRaises(cs.Stop):
                    FakeGitHub(answers(groups=(group,), members=members)).group()

    def test_a_public_repository_starts_no_runner(self):
        with self.assertRaises(cs.Stop):
            FakeGitHub(answers(repo={**REPO, "private": False, "visibility": "public"})).group()

    def test_a_repository_that_allows_forks_starts_no_runner(self):
        # A fork pull request runs its own ci.yml, so only the box can refuse it.
        no_field = {k: v for k, v in REPO.items() if k != "allow_forking"}
        for repo in ({**REPO, "allow_forking": True}, no_field, {**REPO, "allow_forking": None}):
            with self.subTest(repo=repo):
                gh = FakeGitHub(answers(repo=repo))
                with self.assertRaises(cs.Stop):
                    gh.group()
                self.assertEqual(gh.calls, [("GET", "/repos/arcforgelabs/platform", None)])


class OneJob(unittest.TestCase):
    def test_each_job_gets_a_new_sysbox_container_and_the_config_file_is_gone(self):
        gh = FakeGitHub(answers())
        ran = []
        seen = {}

        def docker(*args, check=True):
            ran.append(args)
            if args[0] == "create":
                env_file = args[args.index("--env-file") + 1]
                with open(env_file) as f:
                    seen["env"] = f.read()
                seen["path"] = env_file
            return mock.Mock(returncode=0, stdout="", stderr="")

        with mock.patch.object(cs, "docker", side_effect=docker), \
             mock.patch.object(cs, "RUN", os.path.join(self.tmp, "run")), \
             mock.patch.object(cs.subprocess, "run", return_value=mock.Mock(returncode=0)), \
             mock.patch.object(cs, "log"):
            cs.one_job(gh, CFG, 2, 7)
        create = [a for a in ran if a[0] == "create"][0]
        self.assertEqual(create[create.index("--runtime") + 1], "sysbox-runc")
        self.assertNotIn("--privileged", create)
        self.assertEqual(seen["env"], "CI_JIT_CONFIG=c2VjcmV0\n")
        self.assertFalse(os.path.exists(seen["path"]))
        self.assertEqual(ran[-1], ("rm", "-f", "ci-slot-2"))
        jit = [c for c in gh.calls if c[1].endswith("generate-jitconfig")][0][2]
        self.assertEqual(jit["runner_group_id"], 7)
        self.assertEqual(jit["labels"], CFG["labels"])
        self.assertIn(("DELETE", "/orgs/arcforgelabs/actions/runners/99", None), gh.calls)

    def test_a_runner_is_removed_when_its_container_cannot_be_made(self):
        gh = FakeGitHub(answers())

        def docker(*args, check=True):
            if args[0] == "create":
                raise cs.subprocess.CalledProcessError(1, "docker create")
            return mock.Mock(returncode=0, stdout="", stderr="")

        with mock.patch.object(cs, "docker", side_effect=docker), \
             mock.patch.object(cs, "RUN", os.path.join(self.tmp, "run")), \
             mock.patch.object(cs, "log"):
            with self.assertRaises(cs.subprocess.CalledProcessError):
                cs.one_job(gh, CFG, 1, 7)
        self.assertIn(("DELETE", "/orgs/arcforgelabs/actions/runners/99", None), gh.calls)
        self.assertEqual(os.listdir(os.path.join(self.tmp, "run")), [])

    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
