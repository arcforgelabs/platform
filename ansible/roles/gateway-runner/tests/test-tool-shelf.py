#!/usr/bin/env python3
"""Private tool list, callers, and role integration. Core tests synthetic installs."""
from importlib.machinery import SourceFileLoader
from importlib.util import cache_from_source
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import unittest

import yaml

ROLE = Path(__file__).resolve().parents[1]
REPO = ROLE.parents[2]
DEFAULTS = yaml.safe_load((ROLE / "defaults/main.yml").read_text())
DECLARED_SHELF = DEFAULTS["platform_shelf_tools"] + [
    dict(item, dir="sbin", mode="0755") for item in DEFAULTS["platform_mint_scripts"]]
SHELF = [item for item in DECLARED_SHELF if item["dest"] != "platform-keycloak-rehearsal"]
PLAIN = set(DEFAULTS["platform_shelf_plain"])
A = "a" * 40
NO_SKIP = os.environ.get("PLATFORM_TEST_NO_SKIP") == "1"


def skip(reason):
    if NO_SKIP:
        raise AssertionError(f"would skip: {reason}")
    raise unittest.SkipTest(reason)


def sub(item):
    return "sbin" if item["dir"] == "sbin" else "libexec/platform-runner"


class ShelfList(unittest.TestCase):
    def test_every_shelf_tool_is_in_the_repo(self):
        for item in SHELF:
            with self.subTest(tool=item["dest"]):
                self.assertTrue((REPO / item["src"]).is_file())
                self.assertIn(item["dir"], ("sbin", "libexec"))
        self.assertEqual(len({item["dest"] for item in SHELF}), len(SHELF))
        self.assertLessEqual(PLAIN, {item["dest"] for item in SHELF})

    def test_only_the_shelf_installs_a_tool_at_a_fixed_path(self):
        # Kept out of the shelf on purpose: the certificate operator's command
        # and pickup (their own route) and the secret register reader, which
        # calls no other tool.
        allowed = {"platform-operator-command", "platform-device-pickup", "platform-secret-register"}
        fixed = re.compile(r"dest: \"?(/usr/local/sbin/|\{\{ platform_libexec_dir \}\}/|/usr/local/libexec/platform-runner/)([\w.-]+)")
        for tasks in sorted((ROLE / "tasks").glob("*.yml")):
            if tasks.name == "shelf.yml":
                continue
            for match in fixed.finditer(tasks.read_text()):
                with self.subTest(tasks=tasks.name, tool=match.group(2)):
                    self.assertIn(match.group(2), allowed)

    def test_every_tool_a_caller_names_is_on_the_shelf(self):
        # A script's own-shelf paths, the unit files and the sudo rules. A tool
        # missing from the list would leave a link that points at nothing.
        on_shelf = {(sub(item), item["dest"]) for item in DECLARED_SHELF}
        plain = {("libexec/platform-runner", "platform-operator-command"), ("sbin", "platform-device-pickup"),
                 ("libexec/platform-runner", "platform-secret-register")}
        sources = [p for p in (ROLE / "files").glob("platform-*") if p.is_file()]
        sources += [REPO / item["src"] for item in DEFAULTS["platform_mint_scripts"]]
        named = set()
        for path in sources:
            text = path.read_text()
            named |= {("sbin", n) for n in re.findall(r"(?:\{TOOLS\}|\$TOOLS)/sbin/([\w.-]+)", text)}
            named |= {("libexec/platform-runner", n) for n in re.findall(
                r"(?:(?:\{TOOLS\}|\$TOOLS)/libexec/platform-runner|\{LIBEXEC\}|\$LIBEXEC)/([\w.-]+)", text)}
        for path in [*(ROLE / "files").glob("*.service"), *(ROLE / "templates").glob("*.j2"),
                     ROLE / "files/platform-operator-command"]:
            named |= set(re.findall(r"/usr/local/(sbin|libexec/platform-runner)/([\w.-]+)", path.read_text()))
        self.assertGreater(len(named), 15)
        for place in sorted(named):
            with self.subTest(tool="/".join(place)):
                self.assertIn(place, on_shelf | plain)

    def test_a_job_finds_bare_tool_names_on_its_own_shelf_first(self):
        source = (ROLE / "files/platform-role-self").read_text()
        for where, first in [(f"/opt/platform-tools/releases/{A}/sbin/platform-role-self", f"/opt/platform-tools/releases/{A}/sbin"),
                             ("/usr/local/sbin/platform-role-self", "/usr/local/sbin")]:
            with self.subTest(where=where):
                names = {"__file__": where, "__name__": "platform_role_self_test"}
                exec(compile(source, where, "exec"), names)
                self.assertEqual(names["PATH"].split(":")[:2], ["/opt/platform-tools/bin", first])
                self.assertIn("/usr/local/sbin", names["PATH"].split(":"))

    def test_main_includes_the_shelf_with_its_tag_and_nothing_else_has_it(self):
        # A tools-only role run checks every task but the shelf, then runs only
        # tag shelf: a task tagged shelf or always anywhere else would run unchecked.
        def tasks_in(items):
            for task in items or []:
                yield task
                for key in ("block", "rescue", "always"):
                    yield from tasks_in(task.get(key))

        def tags(task):
            value = task.get("tags", [])
            return {value} if isinstance(value, str) else set(value)

        found = []
        for path in sorted((ROLE / "tasks").glob("*.yml")):
            for task in tasks_in(yaml.safe_load(path.read_text())):
                if tags(task) & {"shelf", "always", "never"}:
                    found.append((path.name, task))
        self.assertEqual(len(found), 1, [name for name, _ in found])
        name, task = found[0]
        include = task["ansible.builtin.include_tasks"]
        self.assertEqual((name, tags(task), include["file"], include["apply"]["tags"]),
                         ("main.yml", {"shelf"}, "shelf.yml", ["shelf"]))

    def test_check_mode_reads_what_it_needs_and_shows_skipped_changes(self):
        # In check mode a command or shell task is skipped unless it says
        # check_mode: false (a read) or has creates or removes. A skipped read
        # breaks the tasks that use its result; a skipped change looks clean,
        # so a debug task after it must report it in check mode.
        def tasks_in(items):
            for task in items or []:
                yield task
                for key in ("block", "rescue", "always"):
                    yield from tasks_in(task.get(key))

        for path in sorted((ROLE / "tasks").glob("*.yml")):
            tasks = list(tasks_in(yaml.safe_load(path.read_text())))
            for n, task in enumerate(tasks):
                module = next((k for k in task if k in ("ansible.builtin.command", "ansible.builtin.shell")), None)
                if module is None:
                    continue
                args = task[module] if isinstance(task[module], dict) else {}
                if "creates" in args or "removes" in args or "not ansible_check_mode" in str(task.get("when", "")):
                    continue
                with self.subTest(tasks=path.name, task=task["name"]):
                    if task.get("changed_when") is False:
                        # A read whose result a later task uses must run in check
                        # mode too. One with no result (a step that never reports
                        # a change, such as systemd-tmpfiles --create) may skip.
                        if "register" in task:
                            self.assertIs(task.get("check_mode"), False, "a read must run in check mode too")
                    else:
                        guard = tasks[n + 1] if n + 1 < len(tasks) else {}
                        self.assertIn("ansible.builtin.debug", guard)
                        self.assertIs(guard.get("changed_when"), True)
                        self.assertIn("ansible_check_mode", str(guard.get("when")))

    def test_cleanup_runs_only_for_the_full_production_role_and_checks_headroom(self):
        ansible = shutil.which("ansible-playbook")
        if ansible is None:
            skip("ansible-playbook is required")
        tasks = yaml.safe_load((ROLE / "tasks/preflight.yml").read_text())
        cleanup = next(task for task in tasks if task["name"].startswith("Reclaim the measured check copies"))
        command = next(task["ansible.builtin.command"] for task in cleanup["block"]
                       if "ansible.builtin.command" in task)
        marker = "fixture-cleanup-invoked"
        fixture = {"status": "complete", "removed": [], "marker": marker}
        with tempfile.TemporaryDirectory() as directory:
            playbook = Path(directory) / "cleanup.yml"
            env = dict(os.environ, ANSIBLE_NOCOLOR="1", ANSIBLE_LOCAL_TEMP=str(Path(directory) / "local"),
                       ANSIBLE_REMOTE_TEMP=str(Path(directory) / "remote"))
            for name, facts_hostname, args, free, expected_exit, invoked in (
                ("shelf apply", "prod-forge-gateway", ["--tags", "shelf"], 0, 0, False),
                ("full role", "prod-forge-gateway", [], 1610612736, 0, True),
                ("check mode", "prod-forge-gateway", ["--check"], 0, 0, False),
                ("wrong machine", "test-gateway", [], 0, 2, False),
                ("insufficient headroom", "prod-forge-gateway", [], 1610612735, 2, True),
            ):
                with self.subTest(name=name):
                    command["argv"] = [
                        "/usr/bin/printf", "%s",
                        json.dumps(dict(fixture, root_available_after=free)),
                    ]
                    playbook.write_text(yaml.safe_dump([{
                        "hosts": "all", "gather_facts": False,
                        "vars": {"ansible_facts": {"hostname": facts_hostname}}, "tasks": [cleanup],
                    }]))
                    result = subprocess.run(
                        [ansible, str(playbook), "-i", "prod-forge-gateway,", "-c", "local", *args],
                        cwd=directory, env=env, capture_output=True, text=True, timeout=60,
                    )
                    self.assertEqual(result.returncode, expected_exit, result.stdout + result.stderr)
                    self.assertEqual(marker in result.stdout, invoked, result.stdout)

    def test_authentication_floor_check_mode_reports_without_stamping(self):
        tasks = yaml.safe_load((ROLE / "tasks/operators.yml").read_text())
        by_name = {task["name"]: task for task in tasks}
        probe = by_name["Inspect the ordinary authentication-floor metadata"]
        report = by_name["Report the ordinary authentication-floor refresh in check mode"]
        stamp = by_name["Require a fresh SSH authentication after ordinary trust changes"]
        self.assertIs(probe["check_mode"], False)
        self.assertEqual(probe["changed_when"], "platform_ordinary_native_floor.rc == 3")
        self.assertIn("fresh SSH authentication", report["ansible.builtin.debug"]["msg"])
        self.assertIs(report["changed_when"], True)
        self.assertIn("not ansible_check_mode", stamp["when"])
        # Evaluate actual task conditions across both mode and metadata states;
        # this is condition proof, not an execution of the root-only xattr write.
        import jinja2
        env = jinja2.Environment()
        env.tests["changed"] = lambda result: result.get("changed", False)
        for check in (False, True):
            for native in (False, True):
                for changed in (False, True):
                    for rc in (0, 3):
                        values = dict(ansible_check_mode=check, platform_ordinary_has_native=native,
                                      platform_ordinary_native_policy=dict(changed=changed),
                                      platform_ordinary_native_floor=dict(rc=rc))
                        needed = native and (changed or rc == 3)
                        self.assertEqual(bool(env.compile_expression(report["when"])(**values)), check and needed)
                        self.assertEqual(bool(env.compile_expression(stamp["when"])(**values)), not check and needed)

    def test_current_moves_only_after_every_tool_is_on_the_shelf(self):
        names = [task["name"] for task in yaml.safe_load((ROLE / "tasks/shelf.yml").read_text())]
        self.assertLess(names.index("Put each gateway tool on this run's shelf"), names.index("Point current at this shelf"))
        self.assertLess(names.index("Point current at this shelf"), names.index("Link each fixed tool path through current"))


if __name__ == "__main__":
    unittest.main()
