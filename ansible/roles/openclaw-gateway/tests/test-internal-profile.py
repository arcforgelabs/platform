#!/usr/bin/env python3
"""Prove the internal profile through Ansible and the rendered stock config.

No remote host, service, package install or real credential is used.
The real identity tasks reject wrong hosts before any host mutation.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar

ROLE = Path(__file__).resolve().parents[1]


class InternalProfile(unittest.TestCase):
    def test_rendered_beta_profile_and_unchanged_customer_policy(self):
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        customer = yaml.safe_load((ROLE / 'tests/golden-vars.yml').read_text())
        template = (ROLE / 'templates/golden.json.j2').read_text()
        for profile, key in [('customer', False), ('customer', True), ('maintenance', False), ('maintenance', True)]:
            with self.subTest(profile=profile, memory_key=key):
                values = defaults | customer | {
                    'openclaw_gateway_profile': profile,
                    'openclaw_gateway_has_openai_key': key,
                    'openclaw_gateway_update_channel': 'beta' if profile == 'maintenance' else '',
                }
                if profile == 'maintenance':
                    values['openclaw_gateway_agent_id'] = 'aegis'
                    values['openclaw_gateway_identity'] = {
                        'agent_id': 'aegis', 'agent_name': 'Aegis',
                        'staff': {'emails': ['staff@example.com']}, 'support_email': 'staff@example.com',
                    }
                config = json.loads(Templar(loader=DataLoader(), variables=values).template(template))
                self.assertEqual(config['agents']['defaults']['sandbox']['mode'], 'all')
                self.assertFalse(config['tools']['elevated']['enabled'])
                if profile == 'maintenance':
                    self.assertEqual(config['update']['channel'], 'beta')
                    self.assertEqual(config['memory']['search']['sources'], ['memory'])
                    self.assertFalse(config['memory']['search']['rememberAcrossConversations'])
                    self.assertEqual(config['gateway']['roles']['definitions']['member']['agents'], ['aegis'])
                else:
                    self.assertNotIn('update', config)
                    if key:
                        self.assertEqual(config['memory']['search']['sources'], ['memory', 'sessions'])
                    else:
                        self.assertNotIn('memory', config)

    def test_identity_guard_before_mutation(self):
        ansible = shutil.which('ansible-playbook')
        self.assertIsNotNone(ansible)
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        identity = {
            'agent_id': 'aegis', 'agent_name': 'Aegis',
            'hostname': 'synthetic-maint.arcforge.au',
            'widget_hostname': 'synthetic-maint-widgets.arcforge.au',
            'backup_bucket': 'arcforge-aegis-backups',
            'staff': {'emails': ['staff@example.com']}, 'support_email': 'staff@example.com',
        }
        cases = [
            ('maintenance', 'prod-arc-maint-01', 'beta', True),
            ('maintenance', 'prod-arc-haven', 'beta', False),
            ('maintenance', 'prod-arc-maint-01', 'stable', False),
            ('unrecognized', 'prod-arc-maint-01', 'beta', False),
        ]
        plays = []
        for profile, host, channel, accepted in cases:
            values = defaults | {
                'ansible_distribution': 'Ubuntu', 'ansible_distribution_release': 'resolute',
                'inventory_hostname': host, 'openclaw_gateway_profile': profile,
                'openclaw_gateway_internal': identity, 'openclaw_gateway_version': '2026.11.5-beta.1',
                'openclaw_gateway_update_channel': channel,
                'profile_refused': False,
            }
            plays.append({'hosts': 'localhost', 'gather_facts': False, 'connection': 'local',
                          'vars': values, 'tasks': [
                              {'block': [{'ansible.builtin.include_tasks': str(ROLE / 'tasks/identity.yml')}],
                               'rescue': [
                                   {'ansible.builtin.assert': {'that': [
                                       "ansible_failed_task.name in ['Check the operating system and profile', 'Check the maintenance identity']",
                                       "'Assertion failed' in ansible_failed_result.msg",
                                   ]}},
                                   {'ansible.builtin.set_fact': {'profile_refused': True}},
                               ]},
                              {'ansible.builtin.assert': {'that': ['profile_refused == ' + ('false' if accepted else 'true')]}},
                          ]})
        with tempfile.TemporaryDirectory(prefix='internal-profile-') as tmp:
            playbook = Path(tmp) / 'profile.json'
            playbook.write_text(json.dumps(plays))
            result = subprocess.run([ansible, '-i', 'localhost,', str(playbook)],
                                    env=dict(os.environ, ANSIBLE_NOCOLOR='1'),
                                    text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertIn('Check the maintenance identity', result.stdout)


if __name__ == '__main__':
    unittest.main()
