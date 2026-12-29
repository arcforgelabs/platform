#!/usr/bin/env python3
"""The short box jobs run the tasks their area needs (side-by-side step C).

platform-customer-gateway runs backup-now, update and the backup jobs
with --tags (MODE_TAGS); users selects its own playbook.
This lists the real customer playbook's tasks for each tag set and checks that
the facts every area needs, the config write and the checks are in, and that
the areas a short job must not touch are out. No host, network or credentials.
Run: python3 -I tests/test-short-jobs.py (Ansible on PATH).
"""
import ast
from pathlib import Path
import shutil
import subprocess
import unittest

ROLE = Path(__file__).resolve().parents[1]
ANSIBLE = ROLE.parents[1]
RUNNER = ANSIBLE / "roles/gateway-runner/files/platform-customer-gateway"


def mode_tags() -> dict:
    tree = ast.parse(RUNNER.read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "MODE_TAGS" for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError("MODE_TAGS not found in platform-customer-gateway")


def tasks(tags: str, skip: str = "", playbook: str = "openclaw-gateway.yml") -> str:
    ansible = shutil.which("ansible-playbook")
    if ansible is None:
        raise unittest.SkipTest("ansible-playbook is required")
    out = subprocess.run([ansible, "playbooks/" + playbook, "--list-tasks", "--tags", tags, *( ["--skip-tags", skip] if skip else [])],
                         cwd=ANSIBLE, capture_output=True, text=True)
    if out.returncode:
        raise AssertionError(out.stdout + out.stderr)
    return out.stdout


# Facts every area reads: the host list, the identity and the service user.
ALWAYS = ("Add one host for each box", "Check the customer identity",
          "Make the OpenClaw service user", "Set the service user's environment")
CONFIG = ("Write ~/.arcforge/secrets.json", "Write the recommended setup in one write", "Validate the config")
BACKUPS = ("Initialise and test the R2 location",)
CHECKS = ("Stop if anything else listens",)
NEVER = ("Install the cloudflared service", "Leave the tailnet", "Install Node", "Install the GitHub CLI", "Install Homebrew, first time only")


class ShortJobs(unittest.TestCase):
    def test_support_writes_the_principals_without_runtime_or_base_mutations(self):
        listed = tasks(mode_tags()["support"], "base")
        support_tasks = (
            "Add one host for each box",
            "Check the support target and legacy identity",
            "Allow only the support address's name as arcforge, until the grant ends",
            "Install the box lookup credential and grant expiry",
            "Verify the full SSH configuration",
            "Reload the configured SSH listener",
            "Verify the SSH origin after reload",
            "Record the loaded SSH configuration",
        )
        for name in support_tasks:
            self.assertIn(name, listed)
        self.assertEqual(sorted(support_tasks, key=listed.index), list(support_tasks))
        for name in CONFIG + BACKUPS + CHECKS + NEVER + ("Make the OpenClaw service user", "Make the team worktree filesystem on a catalogue team server"):
            self.assertNotIn(name, listed)

    def test_users_entry_points_run_only_access_data_tasks(self):
        # Import the bounded merge/execution owner below so existing CI runs it.
        for playbook in ('customer-gateway-users.yml', 'team-gateway-users.yml'):
            listed = tasks("all", playbook=playbook)
            for name in ("Merge only user access data", "Validate user access data with installed OpenClaw",
                         "Write only the user access config", "Require an already installed root-owned role reconciler"):
                self.assertIn(name, listed)
            for name in CONFIG + BACKUPS + CHECKS + NEVER + (
                    "Make the OpenClaw service user", "Repair a config this OpenClaw rejects only for the old Workshop key",
                    "Memory plugins", "Repair plugin pins", "Start the box role timer and watch",
                    "Make the team worktree filesystem on a catalogue team server", "Box status (Alloy, status only)"):
                self.assertNotIn(name, listed)

    def test_backup_now_puts_the_current_keys_in_place_first(self):
        # A rotated storage key or a new backup folder reaches the host before the backup.
        listed = tasks(mode_tags()["backup-now"])
        for name in ALWAYS + CONFIG + BACKUPS + CHECKS:
            self.assertIn(name, listed)
        self.assertLess(listed.index("Write ~/.arcforge/secrets.json"), listed.index(BACKUPS[0]))

    def test_a_backup_job_runs_its_own_tasks_and_a_restore_writes_our_settings_after(self):
        # platform#1052: the jobs only on their own tag; a full apply never runs them.
        job = ("The backup job is one the role knows", "List the box's backups")
        self.assertNotIn(job[0], tasks("all"))
        for mode in ("backup-on", "backup-off", "export", "backup-list"):
            listed = tasks(mode_tags()[mode])
            for name in ALWAYS + job:
                self.assertIn(name, listed)
            for name in CONFIG + BACKUPS:
                self.assertNotIn(name, listed)
        imported = tasks(mode_tags()["import"])
        self.assertLess(imported.index("Prepare the destination for the import safety backup"),
                        imported.index("Check the archive and switch to it"))
        listed = tasks(mode_tags()["restore"])
        for name in ALWAYS + job + CONFIG + CHECKS:
            self.assertIn(name, listed)
        self.assertLess(listed.index("Restore the named backup and switch to it"), listed.index(CONFIG[0]))

    def test_update_runs_stock_update_before_our_settings_and_only_in_its_job(self):
        self.assertNotIn("Update OpenClaw", tasks("all"))
        listed = tasks(mode_tags()["update"])
        for name in ALWAYS + ("Update OpenClaw",) + CONFIG + CHECKS:
            self.assertIn(name, listed)
        self.assertLess(listed.index("Update OpenClaw"), listed.index(CONFIG[0]))
        for name in BACKUPS:
            self.assertNotIn(name, listed)

    def test_a_device_job_runs_only_stock_pairing_calls_and_only_in_its_job(self):
        # platform#1729: no setting, backup or check task; never in a full apply.
        self.assertNotIn("Run the device job with stock pairing calls", tasks("all"))
        for mode in ("device-list", "device-approve", "device-reject", "device-remove"):
            listed = tasks(mode_tags()[mode])
            for name in ALWAYS + ("The device job is one the role knows", "Run the device job with stock pairing calls"):
                self.assertIn(name, listed)
            for name in CONFIG + BACKUPS:
                self.assertNotIn(name, listed)

    def test_each_console_job_runs_after_the_service_user_environment_is_set(self):
        # The jobs read openclaw_gateway_env, which base.yml sets (always tag).
        first = {"backup-on": "Refuse new agent backup schedules", "update": "Read the version before the update",
                 "device-list": "The device job is one the role knows"}
        for mode, name in first.items():
            listed = tasks(mode_tags()[mode])
            env = listed.index("Set the service user's environment")
            job = listed.index(name)
            self.assertLess(env, job, mode)

    def test_no_short_job_touches_the_tunnel_or_the_runtime(self):
        for mode, tags in mode_tags().items():
            listed = tasks(tags)
            with self.subTest(mode=mode):
                for name in NEVER:
                    self.assertNotIn(name, listed)


def load_tests(loader, tests, pattern):
    import importlib.util
    path = ROLE / 'tests/test-users-only.py'
    spec = importlib.util.spec_from_file_location('users_only_cases', path)
    cases = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cases)
    tests.addTests(loader.loadTestsFromModule(cases))
    return tests


if __name__ == "__main__":
    unittest.main()
