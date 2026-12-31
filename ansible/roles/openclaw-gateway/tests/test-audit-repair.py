#!/usr/bin/env python3
"""Audit drift repairs and the audit gate, against the original finding shapes."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import yaml

ROLE = Path(__file__).resolve().parents[1]
TRUSTED = [
    {"checkId": "summary.attack_surface", "severity": "info", "detail": "summary"},
    {"checkId": "gateway.trusted_proxy_auth", "severity": "critical", "detail": "proxy"},
    {"checkId": "gateway.trusted_proxy_allow_loopback", "severity": "warn", "detail": "loopback"},
    {"checkId": "gateway.trusted_proxy_device_auto_approve", "severity": "warn", "detail": "pairing"},
]
DOCKER_OFF = {"checkId": "sandbox.docker_config_mode_off", "severity": "warn", "detail":
              "These docker settings will not take effect until sandbox mode is enabled:\n"
              "- agents.entries.ultra.sandbox.docker"}
UNPINNED = {"checkId": "plugins.installs_unpinned_npm_specs", "severity": "warn", "detail":
            "Unpinned plugin index install records:\n- codex (@openclaw/codex)\n- lobster (@openclaw/lobster)"}


def lossless(extensions=("lossless-claw",)):
    return [
        {"checkId": "plugins.extensions_no_allowlist", "severity": "warn", "detail":
         f"Found {len(extensions)} extension(s) under /state/extensions. Without plugins.allow, any plugin may load."},
        {"checkId": "plugins.tools_reachable_permissive_policy", "severity": "warn", "detail":
         f"Enabled extension plugins: {', '.join(extensions)}.\nPermissive tool policy contexts:\n- default"},
    ]


def run(tasks, findings, check=False, extra=None, audit_rc=0):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        calls = root / "calls.jsonl"
        cli = root / "cli.py"
        cli.write_text(
            "import json,sys\n"
            f"with open({str(calls)!r}, 'a') as f: f.write(json.dumps(sys.argv[1:]) + '\\n')\n"
            "if sys.argv[1:] == ['--version']: print('OpenClaw 2026.11.2 (abc1234)')\n"
            f"elif sys.argv[1:3] == ['security', 'audit']:\n"
            f"    print(json.dumps({{'findings': {findings!r}}}) if {audit_rc} == 0 else 'no config yet')\n"
            f"    sys.exit({audit_rc})\n"
            "elif sys.argv[1:3] == ['plugins', 'list']: print(json.dumps({'plugins': [{'id': 'lossless-claw', 'version': '1.2.0'}]}))\n"
            "elif sys.argv[1:3] == ['plugins', 'inspect']: print(json.dumps({'install': {'source': 'npm', 'resolvedName': '@martian-engineering/lossless-claw', 'version': '1.2.0'}}))\n"
        )
        play = root / "play.yml"
        play.write_text(yaml.safe_dump([{
            "hosts": "localhost", "connection": "local", "gather_facts": False,
            "vars": {
                "openclaw_gateway_cli": [shutil.which("python3"), str(cli)],
                "openclaw_gateway_user": os.environ["USER"], "openclaw_gateway_env": {},
                "ansible_become": False, "openclaw_gateway_audit_max_warnings": 3, **(extra or {}),
            },
            "tasks": tasks,
        }]))
        result = subprocess.run(
            [shutil.which("ansible-playbook"), "-i", "localhost,", *(["-C"] if check else []), str(play)],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60,
            env=dict(os.environ, ANSIBLE_ROLES_PATH=str(ROLE.parent)),
        )
        lines = calls.read_text().splitlines() if calls.exists() else []
        return result, [json.loads(line) for line in lines]


def gate_tasks():
    checks = yaml.safe_load((ROLE / "tasks/checks.yml").read_text())
    audit = next(t for t in checks if t["name"] == "Security audit")
    gate = next(t for t in checks if t["name"] == "Only the expected trusted-proxy warnings remain")
    note = next(t for t in checks if t["name"].startswith("Note audit warnings over the limit"))
    return [audit, gate, note]


REPAIR = [{"ansible.builtin.include_role": {"name": str(ROLE), "tasks_from": "audit-repair"}}]


class AuditRepair(unittest.TestCase):
    def test_apply_pins_official_plugins_and_drops_unused_docker(self):
        result, calls = run(REPAIR, TRUSTED + [DOCKER_OFF, UNPINNED])
        self.assertEqual(result.returncode, 0, result.stdout)
        for pkg in ("codex", "lobster"):
            self.assertIn(["plugins", "install", f"npm:@openclaw/{pkg}@2026.11.2",
                           "--force", "--pin", "--no-enable", "--accept-capabilities"], calls)
        self.assertIn(["config", "unset", "agents.entries.ultra.sandbox.docker"], calls)

    def test_check_run_changes_nothing(self):
        result, calls = run(REPAIR, TRUSTED + [DOCKER_OFF, UNPINNED], check=True)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual([c for c in calls if c[:2] in (["plugins", "install"], ["config", "unset"])], [])

    def test_clean_box_needs_no_repair(self):
        result, calls = run(REPAIR, TRUSTED)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(calls, [["security", "audit", "--json"]])

    def test_first_install_without_an_audit_repairs_nothing(self):
        result, calls = run(REPAIR, TRUSTED + [DOCKER_OFF, UNPINNED], audit_rc=1)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(calls, [["security", "audit", "--json"]])

    def test_other_unpinned_packages_are_left_alone(self):
        other = dict(UNPINNED, detail="Unpinned plugin index install records:\n- foo (some-pkg)")
        result, calls = run(REPAIR, TRUSTED + [other])
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertFalse([c for c in calls if c[:2] == ["plugins", "install"]])


class MeetingPluginPins(unittest.TestCase):
    def test_meeting_plugins_install_at_the_running_version(self):
        tasks = [{"ansible.builtin.include_role": {"name": str(ROLE), "tasks_from": "plugins"}}]
        result, calls = run(tasks, [], extra={"openclaw_gateway_meeting_capture": True,
                                              "openclaw_gateway_lossless_version": "1.2.0"})
        self.assertEqual(result.returncode, 0, result.stdout)
        for pkg in ("zoom-meetings", "teams-meetings", "google-meet"):
            self.assertIn(["plugins", "install", f"npm:@openclaw/{pkg}@2026.11.2",
                           "--force", "--pin", "--no-enable", "--accept-capabilities"], calls)


class AuditGate(unittest.TestCase):
    def gate(self, findings, check=False, repairable=None, hubspot=None, limited=None, bitwarden=None):
        extra = {} if repairable is None else {"openclaw_gateway_audit_repairable": repairable}
        if hubspot is not None:
            extra["openclaw_gateway_hubspot"] = hubspot
        if limited is not None:
            extra["openclaw_gateway_limited_access"] = limited
        if bitwarden is not None:
            extra["openclaw_gateway_bitwarden"] = bitwarden
        result, _ = run(gate_tasks(), findings, check=check, extra=extra)
        return result

    def test_lossless_as_only_extension_is_accepted(self):
        self.assertEqual(self.gate(TRUSTED + lossless()).returncode, 0)

    def noted(self, result):
        """Samuel's rule (25 Nov 2026): warnings are noted and the run carries on."""
        self.assertEqual(result.returncode, 0, result.stdout)
        return "Noted, not blocking" in result.stdout

    def test_another_extension_is_noted_with_each_finding(self):
        result = self.gate(TRUSTED + lossless(("lossless-claw", "other")))
        self.assertTrue(self.noted(result))
        self.assertIn("[warn] plugins.extensions_no_allowlist: Found 2 extension(s)", result.stdout)

    def test_reviewed_bitwarden_is_accepted_only_on_a_bitwarden_box(self):
        extensions = ("arcforgelabs-bitwarden-autofill", "lossless-claw")
        self.assertFalse(self.noted(self.gate(TRUSTED + lossless(extensions), bitwarden=True)))
        self.assertTrue(self.noted(self.gate(TRUSTED + lossless(extensions), bitwarden=False)))

    def test_reviewed_hubspot_is_accepted_only_on_a_hubspot_box(self):
        for extensions in (("arcforgelabs-hubspot",), ("arcforgelabs-hubspot", "lossless-claw")):
            self.assertFalse(self.noted(self.gate(TRUSTED + lossless(extensions), hubspot=True)), extensions)
            self.assertTrue(self.noted(self.gate(TRUSTED + lossless(extensions), hubspot=False)), extensions)
        self.assertTrue(self.noted(self.gate(TRUSTED + lossless(("arcforgelabs-hubspot", "other")), hubspot=True)))

    def test_limited_access_keeps_the_default_docker_settings(self):
        defaults_off = {"checkId": "sandbox.docker_config_mode_off", "severity": "warn", "detail":
                        "These docker settings will not take effect until sandbox mode is enabled:\n- agents.defaults.sandbox.docker"}
        both = dict(defaults_off, detail=defaults_off["detail"] + "\n- agents.entries.ultra.sandbox.docker")
        extra = [dict(defaults_off, checkId="x.one"), dict(defaults_off, checkId="x.two")]
        self.assertFalse(self.noted(self.gate(TRUSTED + lossless() + [defaults_off] + extra[:1], limited=True)))
        self.assertTrue(self.noted(self.gate(TRUSTED + lossless() + [defaults_off] + extra[:1], limited=False)))
        self.assertTrue(self.noted(self.gate(TRUSTED + lossless() + [both] + extra[:1], limited=True)))

    def test_unrepaired_drift_is_noted_not_blocking(self):
        self.assertTrue(self.noted(self.gate(TRUSTED + lossless() + [DOCKER_OFF, UNPINNED])))

    def test_check_run_discounts_only_what_repair_covers(self):
        drift = TRUSTED + lossless() + [DOCKER_OFF, UNPINNED]
        repairable = ["plugins.installs_unpinned_npm_specs", "sandbox.docker_config_mode_off"]
        self.assertFalse(self.noted(self.gate(drift, check=True, repairable=repairable)))
        self.assertTrue(self.noted(self.gate(drift + [dict(DOCKER_OFF, checkId="x.one"), dict(DOCKER_OFF, checkId="x.two")],
                                             check=True, repairable=repairable)))

    def test_a_critical_finding_still_blocks(self):
        critical = {"checkId": "gateway.bind_public", "severity": "critical", "detail": "public bind"}
        self.assertNotEqual(self.gate(TRUSTED + lossless() + [critical]).returncode, 0)


if __name__ == "__main__":
    unittest.main()
