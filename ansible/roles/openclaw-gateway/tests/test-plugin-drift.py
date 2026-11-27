#!/usr/bin/env python3
"""Prove the drift refusal reports versions without changing plugin packages."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROLE = Path(__file__).resolve().parents[1]


class PluginDrift(unittest.TestCase):
    def test_reports_drift_and_leaves_existing_packages_unchanged(self):
        for installed in ("1.3.0", "1.2.0"):
            with self.subTest(installed=installed), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                calls = root / "calls.jsonl"
                cli = root / "cli.py"
                cli.write_text(
                    "import json,sys\n"
                    f"with open({str(calls)!r}, 'a') as f: f.write(json.dumps(sys.argv[1:]) + '\\n')\n"
                    f"print(json.dumps({{'plugins': [{{'id': 'lossless-claw', 'version': {installed!r}, 'source': 'SYNTHETIC-PRIVATE-PATH'}}]}}))\n"
                )
                play = root / "play.json"
                play.write_text(json.dumps([{
                    "hosts": "localhost", "connection": "local", "gather_facts": False,
                    "vars": {
                        "openclaw_gateway_cli": [shutil.which("python3"), str(cli)],
                        "openclaw_gateway_user": os.environ["USER"],
                        "openclaw_gateway_env": {}, "ansible_become": False,
                        "openclaw_gateway_lossless_version": "1.2.0",
                        "openclaw_gateway_box_stats": False,
                    },
                    "tasks": [{"ansible.builtin.include_role": {
                        "name": str(ROLE), "tasks_from": "plugins",
                    }}],
                }]))
                result = subprocess.run(
                    [shutil.which("ansible-playbook"), "-i", "localhost,", str(play)],
                    text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30,
                    env=dict(os.environ, ANSIBLE_ROLES_PATH=str(ROLE.parent)),
                )
                self.assertEqual(calls.read_text().splitlines(), [json.dumps(["plugins", "list", "--json"])])
                self.assertNotIn("SYNTHETIC-PRIVATE-PATH", result.stdout)
                if installed == "1.2.0":
                    self.assertEqual(result.returncode, 0, result.stdout)
                else:
                    self.assertEqual(result.returncode, 2, result.stdout)
                    self.assertIn("installed=1.3.0", result.stdout)
                    self.assertIn("reviewed=1.2.0", result.stdout)


if __name__ == "__main__":
    unittest.main()
