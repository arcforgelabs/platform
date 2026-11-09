#!/usr/bin/env python3
"""Exercise the real role admission and HCL template without host or secret access."""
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
        # This is the actual first role task. No service, package or secret task runs.
        self.assertIn("ansible.builtin.assert", admission)
        cases = [
            ("prod-forge-openbao-drill", drill, True),
            ("prod-forge-openbao-drill", {**drill, "openbao_transit_sops_file": "{{ openbao_secrets_dir }}/transit-token.sops.yaml"}, False),
            ("prod-forge-openbao-drill", {**drill, "openbao_seal": "static"}, False),
            ("prod-forge-openbao", {"openbao_seal": "transit"}, True),
            ("prod-forge-openbao", {"openbao_seal": "migrate"}, True),
            ("prod-forge-openbao-unseal", {"openbao_seal": "shamir"}, True),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for index, (host, overrides, accepted) in enumerate(cases):
                with self.subTest(host=host, overrides=overrides):
                    output = work / f"{index}.hcl"
                    variables = {**defaults, **overrides,
                        "ansible_distribution": "Ubuntu", "ansible_distribution_release": "resolute",
                        "ansible_architecture": "x86_64", "openbao_fqdn": f"{host}.example.invalid",
                        "openbao_seal_key_id": "synthetic-static-key",
                    }
                    play = [{"hosts": "all", "gather_facts": False, "vars": variables,
                        "tasks": [admission, {"ansible.builtin.template": {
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
                        self.assertIn("Assertion failed", result.stdout)
                        self.assertFalse(output.exists(), "refusal must precede configuration output")


if __name__ == "__main__":
    unittest.main()
