#!/usr/bin/env python3
"""Prove package drift refuses before installs. Synthetic CLI; no packages change."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROLE = Path(__file__).resolve().parents[1]


class PluginDrift(unittest.TestCase):
    def test_refuses_drift_and_installs_only_missing_reviewed_packages(self):
        lossless = {'id': 'lossless-claw', 'version': '1.2.0'}
        otel = {'id': 'diagnostics-otel', 'version': '2026.11.5'}
        # inventory, check mode, installed package specs, failure message
        cases = [
            ([lossless | {'version': '1.3.0'}], False, [], ('Lossless', '1.3.0', '1.2.0')),
            ([otel | {'version': '2026.11.2'}], False, [], ('diagnostics-otel', '2026.11.2', '2026.11.5')),
            ([lossless, otel, otel], False, [], ('diagnostics-otel', '2026.11.5', '2026.11.5')),
            ([lossless, otel], False, [], None),
            ([lossless], False, ['npm:@openclaw/diagnostics-otel@2026.11.5'], None),
            ([], False, ['npm:@martian-engineering/lossless-claw@1.2.0', 'npm:@openclaw/diagnostics-otel@2026.11.5'], None),
            ([], True, [], None),
        ]
        cases = [('2026.11.5', *case) for case in cases]
        cases.append(('2026.11.5-beta.1', [lossless, otel | {'version': '2026.11.5-beta.1'}], False, [], None))
        for core_version, inventory, check, packages, failure in cases:
            with self.subTest(inventory=inventory, check=check), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                calls = root / 'calls.jsonl'
                cli = root / 'cli.py'
                private = [p | {'source': 'SYNTHETIC-PRIVATE-PATH'} for p in inventory]
                cli.write_text(
                    "import json,sys\n"
                    f"with open({str(calls)!r}, 'a') as f: f.write(json.dumps(sys.argv[1:]) + '\\n')\n"
                    f"print(json.dumps({{'plugins': {private!r}}}))\n"
                )
                play = root / 'play.json'
                play.write_text(json.dumps([{
                    'hosts': 'localhost', 'connection': 'local', 'gather_facts': False,
                    'vars': {
                        'openclaw_gateway_cli': [shutil.which('python3'), str(cli)],
                        'openclaw_gateway_user': os.environ['USER'],
                        'openclaw_gateway_env': {}, 'ansible_become': False,
                        'openclaw_gateway_lossless_version': '1.2.0',
                        'openclaw_gateway_version': core_version,
                    },
                    'tasks': [{'ansible.builtin.include_role': {
                        'name': str(ROLE), 'tasks_from': 'plugins',
                    }}],
                }]))
                command = [shutil.which('ansible-playbook'), '-i', 'localhost,', str(play)]
                if check:
                    command.append('--check')
                result = subprocess.run(
                    command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30,
                    env=dict(os.environ, ANSIBLE_ROLES_PATH=str(ROLE.parent)),
                )
                expected = [['plugins', 'list', '--json']] + [
                    ['plugins', 'install', spec, '--force', '--pin', '--no-enable', '--accept-capabilities']
                    for spec in packages]
                self.assertEqual([json.loads(line) for line in calls.read_text().splitlines()], expected, result.stdout)
                self.assertNotIn('SYNTHETIC-PRIVATE-PATH', result.stdout)
                self.assertEqual(result.returncode, 2 if failure else 0, result.stdout)
                if failure:
                    name, installed, reviewed = failure
                    self.assertIn(name, result.stdout)
                    self.assertIn('installed=' + installed, result.stdout)
                    self.assertIn('reviewed=' + reviewed, result.stdout)


if __name__ == '__main__':
    unittest.main()
