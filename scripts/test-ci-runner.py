"""Exercise the operator command without changing GitHub settings."""
import contextlib
import importlib.util
import io
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("selector", Path(__file__).with_name("ci-runner.py"))
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)


class Settings(unittest.TestCase):
    def test_repository_override_on_later_page(self):
        pages = ['[{"total_count":1,"variables":[{"name":"PLATFORM_CI_RUNNER","value":"boat"}]}]',
                 '[{"total_count":2,"variables":[{"name":"OTHER","value":"off"}]},'
                 '{"total_count":2,"variables":[{"name":"PLATFORM_CI_RUNNER","value":"off"}]}]']
        with patch.object(ci, "gh", side_effect=pages) as api:
            self.assertEqual(ci.settings(), ("off", "off"))
            for call in api.call_args_list:
                self.assertIn("--paginate", call.args)


class Selector(unittest.TestCase):
    def setUp(self):
        self.state = {ci.BOX: "off", ci.RUNNER: "off"}
        self.writes = []
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.enterContext(contextlib.redirect_stderr(io.StringIO()))
        self.enterContext(patch.object(ci, "settings", lambda: tuple(self.state.values())))
        self.enterContext(patch.object(ci, "gh", self.write))

    def write(self, *args):
        self.assertEqual(args[:2], ("variable", "set"))
        self.state[args[2]] = args[-1]
        self.writes.append(tuple(self.state.values()))

    def test_clear_hidden_paid_choice_before_box(self):
        self.state.update({ci.BOX: "on", ci.RUNNER: "blacksmith"})
        ci.switch("native", False)
        self.assertEqual(self.writes, [("on", "off"), ("off", "off")])

    def test_paid_opt_in_and_rollback(self):
        for mode in ci.PAID:
            with self.assertRaises(ValueError):
                ci.switch(mode, False)
            self.assertEqual(self.state[ci.RUNNER], "off")
            ci.switch(mode, True)
            self.assertEqual(self.state[ci.RUNNER], mode)
            ci.switch("native", False)
            self.assertEqual(self.state[ci.RUNNER], "off")

    def test_slot_requires_a_passing_job_on_current_main(self):
        slot = "a" * 32
        run = dict(status="completed", conclusion="success", run_attempt=1,
                   path=".github/workflows/workstation-runner.yml",
                   event="workflow_dispatch", actor={"id": 7961255},
                   head_branch="main", display_title=f"Workstation ready {slot}", head_sha="new")
        job = dict(name="manage", conclusion="skipped")
        def read(path):
            if path.endswith("/commits/main"):
                return dict(sha="new")
            if "/jobs?" in path:
                return dict(total_count=1, jobs=[job])
            return run

        with patch.object(ci, "require_repository"), patch.object(ci, "read", read), patch.object(
                ci, "gh", return_value='{"workflow_run_id":1}'):
            with self.assertRaises(ValueError):
                ci.require_local(slot)
            job["conclusion"] = "success"
            ci.require_local(slot)
            for field, value in [("head_sha", "old"), ("run_attempt", 2), ("conclusion", "failure"),
                                 ("display_title", "other"), ("actor", {"id": 2})]:
                with patch.dict(run, {field:value}), self.assertRaises(ValueError):
                    ci.require_local(slot)

    def test_workstation_admission(self):
        repo = dict(id=1, private=True, allow_forking=True, default_branch="main")
        branch = dict(protected=True)
        policy = dict(run_workflows_from_fork_pull_requests=False)
        group = dict(name="platform-workstation-ci", id=2, visibility="selected",
                     default=False, inherited=False, allows_public_repositories=False,
                     restricted_to_workflows=True,
                     selected_workflows=[ci.REPO + "/.github/workflows/ci.yml@refs/heads/main"])
        runner = dict(id=3, busy=False, ephemeral=True, status="offline",
                      labels=[dict(name=x) for x in ("self-hosted", "linux", "x64", "platform-workstation")])
        def read(path):
            if path == ci.API:
                return repo
            if path == ci.API + "/branches/main":
                return branch
            if "fork-pr-workflows" in path:
                return policy
            if "repositories?" in path:
                return dict(total_count=1, repositories=[dict(id=1)])
            if "runner-groups?" in path:
                return dict(total_count=1, runner_groups=[group])
            self.assertEqual(path, ci.ORG + "/2/runners?per_page=100")
            return dict(total_count=1, runners=[runner])

        with patch.object(ci, "read", read):
            with self.assertRaises(ValueError):
                ci.switch("local", False)
            runner["status"] = "online"
            runner["labels"].append(dict(name="arcforge-ci"))
            with self.assertRaises(ValueError):
                ci.switch("local", False)
            self.assertFalse(self.writes)
            runner["labels"].pop()
            for obj, field, value in [
                (repo, "private", False), (repo, "default_branch", "dev"),
                (branch, "protected", False),
                (policy, "run_workflows_from_fork_pull_requests", True),
                (group, "name", "platform-ci"), (group, "visibility", "all"),
                (group, "default", True), (group, "inherited", True),
                (group, "allows_public_repositories", True),
                (group, "restricted_to_workflows", False),
                (group, "selected_workflows", [ci.REPO + "/.github/workflows/ci.yml@refs/heads/dev"]),
                (group, "selected_workflows", group["selected_workflows"] + ["other"]),
                (runner, "busy", True), (runner, "ephemeral", False),
            ]:
                with self.subTest(field=field), patch.dict(obj, {field: value}):
                    with self.assertRaises(ValueError):
                        ci.switch("local", False)
                    self.assertFalse(self.writes)
            ci.switch("local", False)
            ci.switch("native", False)
            self.assertEqual(self.writes, [("off", "local"), ("off", "off")])


if __name__ == "__main__":
    unittest.main()
