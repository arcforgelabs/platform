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
    def test_scopes_catalog_release_to_migration_box(self):
        for box, installed, source, selector, refusal, runtime, desktop_browser in (
            ("c235hc", "1.3.0", None, None, "reviewed=1.2.0", "2026.12.1", False),
            ("c235hc", "1.2.0", None, None, None, "2026.12.1", False),
            ("c235hc", None, None, "npm:@martian-engineering/lossless-claw@1.2.0", None, "2026.12.4", False),
            ("b2ka0z", "1.3.0", "clawhub", None, None, "2026.12.8", True),
            ("cw42km", "1.3.0", "clawhub", None, None, "2026.12.8", True),
            ("b2ka0z", "1.3.0", "npm", None, "ClawHub provenance does not match", "2026.12.8", False),
            ("cw42km", "1.3.0", "npm", None, "ClawHub provenance does not match", "2026.12.8", False),
            ("b2ka0z", "1.2.0", None, None, None, "2026.12.4-beta.1", False),
            ("b2ka0z", "1.2.0", None, None, None, "2026.12.4-1", False),
            ("b2ka0z", None, None, "clawhub:@martian-engineering/lossless-claw@1.3.0", None, "2026.12.8", False),
            ("cw42km", None, None, "clawhub:@martian-engineering/lossless-claw@1.3.0", None, "2026.12.8", False),
        ):
            with self.subTest(box=box, installed=installed, source=source), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                calls = root / "calls.jsonl"
                cli = root / "cli.py"
                plugins = [] if installed is None else [
                    {"id": "lossless-claw", "version": installed, "source": "SYNTHETIC-PRIVATE-PATH"}
                ]
                if desktop_browser:
                    plugins.append({"id": "arcforgelabs-robo-local-browser", "version": "0.3.6"})
                catalog = {"source": source, "version": installed, "clawhubPackage": "@martian-engineering/lossless-claw"}
                cli.write_text(
                    "import json,sys\n"
                    f"with open({str(calls)!r}, 'a') as f: f.write(json.dumps(sys.argv[1:]) + '\\n')\n"
                    f"print('OpenClaw {runtime}' if sys.argv[1]=='--version' else json.dumps({{'install': {catalog!r}}} if sys.argv[2]=='inspect' else {{'plugins': {plugins!r}}}))\n"
                )
                play = root / "play.json"
                play.write_text(json.dumps([{
                    "hosts": "localhost", "connection": "local", "gather_facts": False,
                    "vars": {
                        "openclaw_gateway_cli": [shutil.which("python3"), str(cli)],
                        "openclaw_gateway_user": os.environ["USER"],
                        "openclaw_gateway_env": {}, "ansible_become": False,
                        "openclaw_gateway_lossless_version": "1.2.0",
                        "openclaw_gateway_customer": {"id": box},
                        "openclaw_gateway_box_stats": False,
                        "openclaw_gateway_stock_plugins": [],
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
                expected_calls = [["plugins", "list", "--json"]]
                if source:
                    expected_calls.append(["plugins", "inspect", "lossless-claw", "--json"])
                if selector:
                    pin = ["--pin"] if selector.startswith("npm:") else []
                    expected_calls.append(
                        ["plugins", "install", selector, "--force"] + pin + ["--no-enable", "--accept-capabilities"]
                    )
                self.assertNotIn("SYNTHETIC-PRIVATE-PATH", result.stdout)
                if refusal:
                    self.assertEqual(result.returncode, 2, result.stdout)
                    self.assertIn(refusal, result.stdout)
                else:
                    expected_calls.append(["--version"])
                    if runtime in ("2026.12.4", "2026.12.4-1", "2026.12.8") and not desktop_browser:
                        expected_calls.append([
                            "plugins", "install", "clawhub:@arcforgelabs/openclaw-robo-local-browser@0.3.6",
                            "--no-enable", "--accept-capabilities",
                        ])
                    self.assertEqual(result.returncode, 0, result.stdout)
                self.assertEqual([json.loads(line) for line in calls.read_text().splitlines()], expected_calls)


if __name__ == "__main__":
    unittest.main()
