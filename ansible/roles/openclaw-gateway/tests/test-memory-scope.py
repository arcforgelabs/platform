#!/usr/bin/env python3
"""Exercise the real read-only acceptance guard on synthetic saved configurations.

Uses Ansible rather than reimplementing its inheritance/template semantics.
No Gateway, package install, network, credentials or production file access.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROLE = Path(__file__).resolve().parents[1]
ROOT = ROLE.parents[2]


class MemoryScope(unittest.TestCase):
    def test_notes_only_patch_and_cold_storage_guard(self):
        patch = json.loads((ROOT / 'hosts/prod-arc-haven/memory/config.patch.json').read_text())
        self.assertEqual(patch, {'memory': {'search': {'sources': ['memory']}}},
                         'Haven patch may only replace memory.search.sources')
        cases = [
            ('notes with cold storage', True, ['memory'], {}, True),
            ('session memory without cold storage', False, ['memory', 'sessions'], {}, True),
            ('stock sources with cold storage', True, None, {}, True),
            ('session memory with cold storage', True, ['memory', 'sessions'], {}, False),
            ('agent override with cold storage', True, ['memory'],
             {'arc': {'memory': {'search': {'sources': ['sessions']}}}}, False),
        ]
        ansible = shutil.which('ansible-playbook')
        self.assertIsNotNone(ansible, 'ansible-playbook is required')
        with tempfile.TemporaryDirectory(prefix='memory-scope-') as tmp:
            home = Path(tmp)
            (home / '.openclaw').mkdir()
            playbook = home / 'check.json'
            playbook.write_text(json.dumps([{
                'hosts': 'localhost', 'gather_facts': False,
                'vars': {'openclaw_gateway_home': str(home),
                         'openclaw_gateway_user': 'synthetic', 'ansible_become': False},
                'tasks': [{'ansible.builtin.import_tasks': str(ROLE / 'tasks/checks.yml')}],
            }]))
            for name, cold, sources, agents, accepted in cases:
                with self.subTest(name=name):
                    config = {'session': {'maintenance': {'coldStorage': {'enabled': cold}}},
                              'agents': {'entries': agents},
                              'gateway': {'auth': {'token': 'SYNTHETIC-MUST-NOT-APPEAR'}}}
                    if sources is not None:
                        config['memory'] = {'search': {'sources': sources}}
                    saved = json.dumps(config)
                    config_file = home / '.openclaw/openclaw.json'
                    config_file.write_text(saved)
                    env = dict(os.environ, ANSIBLE_NOCOLOR='1', ANSIBLE_LOCALHOST_WARNING='false')
                    run = subprocess.run([ansible, '-i', 'localhost,', '-c', 'local', str(playbook),
                                          '--tags', 'memory-scope'], env=env, text=True,
                                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=40)
                    self.assertNotIn('SYNTHETIC-MUST-NOT-APPEAR', run.stdout)
                    self.assertEqual(config_file.read_text(), saved, 'Guard must be read-only')
                    if accepted:
                        self.assertEqual(run.returncode, 0, run.stdout)
                    else:
                        self.assertNotEqual(run.returncode, 0, 'Unsafe combination was accepted: ' + name)
                        self.assertIn('Reject session memory with transcript cold storage', run.stdout,
                                      'Must fail at the policy assertion, not setup')


if __name__ == '__main__':
    unittest.main()
