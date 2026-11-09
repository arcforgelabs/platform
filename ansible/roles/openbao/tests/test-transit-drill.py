#!/usr/bin/env python3
"""Exercise the real role admission and HCL template without host or secret access."""
import copy
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import yaml

ROLE = Path(__file__).resolve().parents[1]
ANSIBLE = ROLE.parents[1]


class TransitDrillTest(unittest.TestCase):
    def test_drill_uses_transit_and_rejects_the_main_token_input(self):
        executable = shutil.which("ansible-playbook")
        self.assertIsNotNone(executable, "put the pinned ansible-playbook on PATH")
        defaults = yaml.safe_load((ROLE / "defaults/main.yml").read_text())
        inventory = yaml.safe_load((ANSIBLE / "inventory/drill.yml").read_text())
        drill = inventory["all"]["children"]["openbao"]["hosts"]["prod-forge-openbao-drill"]
        admission = yaml.safe_load((ROLE / "tasks/main.yml").read_text())[0]
        # Execute the role admission and tailnet assertions without host effects.
        identity_checks = [task for task in yaml.safe_load((ROLE / "tasks/main.yml").read_text())
            if "ansible.builtin.assert" in task and
            "openbao_tailscale_status" in str(task)]
        self.assertIn("ansible.builtin.assert", admission)
        cases = [
            ("prod-forge-openbao-drill", drill, True),
            ("prod-forge-openbao-drill", {**drill, "openbao_transit_sops_file": "{{ openbao_secrets_dir }}/transit-token.sops.yaml"}, False),
            ("prod-forge-openbao-drill", {**drill, "openbao_seal": "static"}, False),
            ("prod-forge-openbao-drill", {**drill, "openbao_tailscale_status": {"stdout":
                '{"Self":{"HostName":"prod-forge-openbao-drill","DNSName":"prod-forge-openbao-drill.example.invalid.","Tags":["tag:openbao"]}}'}}, False),
            ("prod-forge-openbao-drill", {**drill, "openbao_tailscale_status": {"stdout":
                '{"Self":{"HostName":"prod-forge-openbao","DNSName":"prod-forge-openbao.example.invalid.","Tags":["tag:openbao-drill"]}}'}}, False),
            ("prod-forge-openbao-drill", {**drill, "openbao_tailscale_status": {"stdout":
                '{"Self":{"HostName":"prod-forge-openbao-drill","DNSName":"prod-forge-openbao-drill.example.invalid.","Tags":["tag:openbao-drill","tag:openbao"]}}'}}, False),
            ("prod-forge-openbao", {"openbao_seal": "transit"}, True),
            ("prod-forge-openbao", {"openbao_seal": "migrate"}, True),
            ("prod-forge-openbao-unseal", {"openbao_seal": "shamir"}, True),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for index, (host, overrides, accepted) in enumerate(cases):
                with self.subTest(host=host, overrides=overrides):
                    output = work / f"{index}.hcl"
                    variables = {**defaults, "openbao_tailscale_status": {"stdout":
                        '{"Self":{"HostName":"prod-forge-openbao-drill","DNSName":"prod-forge-openbao-drill.example.invalid.","Tags":["tag:openbao-drill"]}}'}, **overrides,
                        "ansible_distribution": "Ubuntu", "ansible_distribution_release": "resolute",
                        "ansible_architecture": "x86_64", "openbao_fqdn": f"{host}.example.invalid",
                        "openbao_seal_key_id": "synthetic-static-key",
                    }
                    play = [{"hosts": "all", "gather_facts": False, "vars": variables,
                        "tasks": [admission, *identity_checks, {"ansible.builtin.template": {
                            "src": str(ROLE / "templates/openbao.hcl.j2"), "dest": str(output)},
                            "check_mode": False}]}]
                    playbook = work / "proof.yml"
                    playbook.write_text(yaml.safe_dump(play))
                    result = subprocess.run([executable, "-i", f"{host},", "-c", "local", str(playbook)],
                        env={**os.environ, "ANSIBLE_LOCAL_TEMP": str(work / "local"),
                             "ANSIBLE_REMOTE_TEMP": str(work / "remote"), "ANSIBLE_NOCOLOR": "1"},
                        capture_output=True, text=True, timeout=45)
                    if accepted:
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        rendered = output.read_text()
                        if host.endswith("-drill"):
                            self.assertIn('seal "transit"', rendered)
                            self.assertNotIn('seal "static"', rendered)
                            self.assertIn('key_name   = "openbao-autounseal"', rendered)
                            self.assertIn('https://prod-forge-openbao-unseal.example.invalid:8200', rendered)
                    else:
                        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                        refusal = ("The drill needs its separate tailnet identity"
                            if "openbao_tailscale_status" in overrides else "Assertion failed")
                        self.assertIn(refusal, result.stdout)
                        self.assertFalse(output.exists(), "refusal must precede configuration output")


    def test_drill_skips_upload_credentials_and_jobs(self):
        executable = shutil.which("ansible-playbook")
        self.assertIsNotNone(executable)
        tasks = yaml.safe_load((ROLE / "tasks/main.yml").read_text())

        def backup_task(task):
            if "block" in task:
                return any(backup_task(child) for child in task["block"])
            # Select external backup resources, not task names. Keep enclosing conditions.
            return any(resource in str(task) for resource in (
                "/etc/openbao/backup", "/etc/openbao/client", "openbao-snapshot", "openbao-audit-ship"))

        selected = copy.deepcopy([task for task in tasks if backup_task(task)])
        for task in selected:
            loop = task.get("loop", [])
            if loop and all(isinstance(item, dict) and "path" in item for item in loop):
                task["loop"] = [item for item in loop if item["path"].startswith(
                    ("/etc/openbao/backup", "/etc/openbao/client"))]
        self.assertTrue(selected, "the proof must exercise the role's backup resources")
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            # Record attempted secret lookup. This command supplies no behavior.
            attempted = work / "secret-lookup-attempted"
            sops = work / "sops"
            sops.write_text(f"#!/bin/sh\ntouch '{attempted}'\nexit 88\n")
            sops.chmod(0o755)
            playbook = work / "proof.yml"
            playbook.write_text(yaml.safe_dump([{"hosts": "all", "gather_facts": False,
                "vars": {**yaml.safe_load((ROLE / "defaults/main.yml").read_text()),
                    "openbao_seal": "transit", "openbao_secrets_dir": "/synthetic/no-secrets"},
                "tasks": selected}]))
            result = subprocess.run([executable, "--check", "-i", "prod-forge-openbao-drill,",
                "-c", "local", str(playbook)], env={**os.environ, "PATH": f"{work}:{os.environ['PATH']}",
                "ANSIBLE_LOCAL_TEMP": str(work / "local"), "ANSIBLE_REMOTE_TEMP": str(work / "remote")},
                capture_output=True, text=True, timeout=45)
            self.assertFalse(attempted.exists(), "the drill attempted to decrypt backup credentials")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_drill_refuses_existing_backup_material_without_removal(self):
        executable = shutil.which("ansible-playbook")
        self.assertIsNotNone(executable)
        guard_path = ROLE / "tasks/drill-backup-guard.yml"
        self.assertTrue(guard_path.exists(), "a reused drill needs a backup-material guard")
        guard = yaml.safe_load(guard_path.read_text())
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            # Only the fixture root changes. Native stat/assert modules run unchanged.
            tasks = copy.deepcopy(guard)
            tasks[0]["loop"] = [str(work / path.lstrip("/")) for path in tasks[0]["loop"]]
            playbook = work / "proof.yml"
            playbook.write_text(yaml.safe_dump([{"hosts": "all", "gather_facts": False, "tasks": tasks}]))
            command = [executable, "-i", "prod-forge-openbao-drill,", "-c", "local", str(playbook)]
            env = {**os.environ, "ANSIBLE_LOCAL_TEMP": str(work / "local"),
                "ANSIBLE_REMOTE_TEMP": str(work / "remote")}
            clean = subprocess.run(command, env=env, capture_output=True, text=True, timeout=45)
            self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
            # A dangling timer symlink must be refused, not followed or erased.
            artifact = work / "etc/systemd/system/openbao-snapshot.timer"
            artifact.parent.mkdir(parents=True)
            artifact.symlink_to(work / "absent-timer-target")
            dirty = subprocess.run(command, env=env, capture_output=True, text=True, timeout=45)
            self.assertNotEqual(dirty.returncode, 0, dirty.stdout + dirty.stderr)
            self.assertIn("Rebuild the owned drill", dirty.stdout)
            self.assertTrue(artifact.is_symlink(), "the guard must not erase unknown material")


if __name__ == "__main__":
    unittest.main()
