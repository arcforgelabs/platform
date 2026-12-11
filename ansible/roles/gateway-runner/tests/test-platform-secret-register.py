#!/usr/bin/env python3
"""Offline tests for the secret register timer (tasks/secret-register.yml).

Gate: the timer runs the register reader once a day with the role's own
register copy; the output is a .prom file in Alloy's text file folder; no
file watch pages when the daily run rewrites it; no operator can run it.

    python3 -I ansible/roles/gateway-runner/tests/test-platform-secret-register.py
"""
from pathlib import Path
import re
import shlex
import unittest

import yaml

ROLE = Path(__file__).resolve().parent.parent
FILES = ROLE / "files"
REPO = ROLE.parents[2]
AGENT = REPO / "ansible" / "roles" / "security-agent"

SERVICE = (FILES / "platform-secret-register.service").read_text()
TIMER = (FILES / "platform-secret-register.timer").read_text()
TASKS = (ROLE / "tasks" / "secret-register.yml").read_text()


def setting(unit, key):
    found = [line.split("=", 1)[1] for line in unit.splitlines() if line.startswith(key + "=")]
    assert len(found) == 1, f"{key} is set {len(found)} times"
    return found[0]


def watched():
    """Every path that a Wazuh agent watches: the base and every role file.

    All role files, not only the gateway's (docker and gateway today), so a
    role added to the gateway later is also covered.
    """
    paths = []
    roles = sorted((AGENT / "files" / "ossec-roles").glob("*.xml"))
    assert any(f.name == "gateway.xml" for f in roles), "gateway.xml is missing"
    for f in (AGENT / "templates" / "ossec.conf.j2", *roles):
        for body in re.findall(r"<directories[^>]*>([^<]+)</directories>", f.read_text()):
            paths += [p.strip() for p in body.split(",")]
    return paths


class Units(unittest.TestCase):
    def test_service_runs_the_installed_reader_on_the_installed_copy(self):
        argv = shlex.split(setting(SERVICE, "ExecStart"))
        self.assertEqual(argv[:3], ["/usr/bin/python3", "-I", "/usr/local/libexec/platform-runner/platform-secret-register"])
        self.assertEqual(argv[3:], ["--register", "/etc/arcforge/platform/secret-register.toml",
                                    "--textfile", "/var/lib/arcforge/metrics/secret_register.prom"])
        self.assertIn('dest: "{{ platform_libexec_dir }}/platform-secret-register"', TASKS)
        self.assertIn('dest: "{{ platform_config_dir }}/secret-register.toml"', TASKS)
        self.assertIn('src: "{{ platform_repo_root }}/scripts/secrets/expiry-watch"', TASKS)
        self.assertIn('src: "{{ platform_repo_root }}/docs/secrets/register.toml"', TASKS)

    def test_output_is_a_prom_file_in_the_alloy_text_file_folder(self):
        alloy = (AGENT / "files" / "alloy" / "base.alloy").read_text()
        folder = re.search(r'textfile\s*\{\s*directory\s*=\s*"([^"]+)"', alloy).group(1)
        out = Path(shlex.split(setting(SERVICE, "ExecStart"))[-1])
        self.assertEqual(str(out.parent), folder)
        self.assertEqual(out.suffix, ".prom")
        self.assertEqual(setting(SERVICE, "ConditionPathIsDirectory"), folder)
        self.assertEqual(setting(SERVICE, "ReadWritePaths"), folder)

    def test_least_privilege(self):
        self.assertEqual(setting(SERVICE, "Type"), "oneshot")
        self.assertNotIn("\nUser=", SERVICE)
        for key, value in (("DynamicUser", "yes"), ("SupplementaryGroups", "alloy"),
                           ("CapabilityBoundingSet", ""), ("AmbientCapabilities", ""),
                           ("NoNewPrivileges", "yes"), ("ProtectSystem", "strict"),
                           ("PrivateNetwork", "yes"), ("ProtectHome", "yes"), ("ProtectProc", "invisible")):
            self.assertEqual(setting(SERVICE, key), value, key)
        hidden = setting(SERVICE, "InaccessiblePaths").split()
        for path in ("-/etc/arcforge/secrets", "-/etc/arcforge/platform/tofu-state"):
            self.assertIn(path, hidden)

    def test_the_alloy_folder_lets_the_group_write(self):
        tasks = (AGENT / "tasks" / "alloy.yml").read_text()
        self.assertIn('{ path: /var/lib/arcforge/metrics, owner: alloy, mode: "0775" }', tasks)
        # The reader and Alloy reach the folder through its parent as group alloy.
        parent = next(t for t in yaml.safe_load(tasks) if t.get("name") == "Alloy can pass through the arcforge folder")
        self.assertEqual(parent["ansible.builtin.file"],
                         {"path": "/var/lib/arcforge", "state": "directory", "owner": "root", "group": "alloy", "mode": "0710"})

    def test_timer_refreshes_at_utc_midnight_and_after_register_rollout(self):
        self.assertEqual(setting(TIMER, "OnCalendar"), "*-*-* 00:00:00 UTC")
        self.assertEqual(setting(TIMER, "Persistent"), "true")
        self.assertEqual(setting(TIMER, "RandomizedDelaySec"), "1min")
        self.assertEqual(setting(TIMER, "OnActiveSec"), "1min")
        self.assertIn("WantedBy=timers.target", TIMER)


class Install(unittest.TestCase):
    def test_the_role_installs_it_and_no_operator_can_run_it(self):
        self.assertIn("secret-register.yml", (ROLE / "tasks" / "main.yml").read_text())
        self.assertIn("platform-secret-register.timer", TASKS)
        # A role run after Alloy's folder came reads soon, not up to a day later.
        self.assertIn("path: /var/lib/arcforge/metrics/secret_register.prom", TASKS)
        self.assertIn("not platform_secret_register_output.stat.exists", TASKS)
        self.assertIn("platform_secret_register_enabled: true", (ROLE / "defaults" / "main.yml").read_text())
        for t in ("openclaw-operator-sudoers.j2", "sudoers-operators.j2"):
            self.assertNotIn("secret-register", (ROLE / "templates" / t).read_text())

    def test_no_file_watch_covers_the_daily_output(self):
        out = shlex.split(setting(SERVICE, "ExecStart"))[-1]
        paths = watched()
        self.assertIn("/etc/arcforge/platform", paths)  # the parse found the gateway watch
        for p in paths:
            with self.subTest(watched=p):
                self.assertFalse(out == p or out.startswith(p.rstrip("/") + "/"))


if __name__ == "__main__":
    unittest.main()
