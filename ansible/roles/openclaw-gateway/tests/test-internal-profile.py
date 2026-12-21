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
from ansible.template import Templar, trust_as_template

ROLE = Path(__file__).resolve().parents[1]


class InternalProfile(unittest.TestCase):
    def test_rendered_beta_profile_and_unchanged_customer_policy(self):
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        customer = yaml.safe_load((ROLE / 'tests/recommended-setup-vars.yml').read_text())
        template = trust_as_template((ROLE / 'templates/recommended-setup.json.j2').read_text())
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
                        'staff': {'emails': ['staff@arcforge.au', 'admin@arcforge.au']}, 'support_email': 'admin@arcforge.au',
                    }
                config = json.loads(Templar(loader=DataLoader(), variables=values).template(template))
                # Bound idle stdio MCP children across every supported profile.
                self.assertEqual(config['mcp']['sessionIdleTtlMs'], 600000)
                self.assertEqual(config['agents']['defaults']['sandbox']['mode'], 'all')
                self.assertFalse(config['tools']['elevated']['enabled'])
                # Knowledge and Lossless on every box (Samuel 17 Nov 2026, V1),
                # with or without an embedding key.
                self.assertEqual(config['plugins']['slots'], {'contextEngine': 'lossless-claw', 'memory': 'knowledge'})
                self.assertTrue(config['plugins']['entries']['lossless-claw']['enabled'])
                self.assertTrue(config['plugins']['entries']['lossless-claw']['hooks']['allowConversationAccess'])
                self.assertTrue(config['plugins']['entries']['knowledge']['enabled'])
                self.assertEqual(config['plugins']['entries']['knowledge']['config']['maintenance']['timezone'], 'Australia/Adelaide')
                self.assertFalse(config['plugins']['entries']['memory-core']['enabled'])
                self.assertEqual(config['memory']['search'], {'sources': ['memory'], 'rememberAcrossConversations': False})
                if profile == 'maintenance':
                    self.assertEqual(config['update']['channel'], 'beta')
                    roles = config['gateway']['roles']
                    self.assertEqual(roles['default'], 'unassigned')
                    self.assertEqual(roles['definitions']['unassigned'], {
                        'sessions': {'others': 'none'}, 'agents': [], 'scopes': [],
                    })
                    self.assertEqual(roles['definitions']['observer'], roles['definitions']['unassigned'])
                    self.assertEqual(roles['definitions']['member']['agents'], ['aegis'])
                    self.assertEqual(roles['definitions']['member']['sessions']['others'], 'none')
                    self.assertEqual(config['gateway']['auth']['trustedProxy']['allowUsers'],
                                     ['staff@arcforge.au', 'admin@arcforge.au'])
                    self.assertEqual(config['gateway']['auth']['identityScopes'], {
                        'staff@arcforge.au': ['operator.read', 'operator.write', 'operator.approvals', 'operator.questions'],
                        'admin@arcforge.au': ['operator.admin'],
                    })
                    self.assertNotIn('assignments', roles)  # Stock has no by-email role assignment.
                    # A box administrator from the console gets the same scope as support.
                    values['openclaw_gateway_identity'] = values['openclaw_gateway_identity'] | {'administrators': ['staff@arcforge.au']}
                    console = json.loads(Templar(loader=DataLoader(), variables=values).template(template))
                    self.assertEqual(console['gateway']['auth']['identityScopes'], {
                        'staff@arcforge.au': ['operator.admin'], 'admin@arcforge.au': ['operator.admin'],
                    })

                else:
                    self.assertEqual(config['gateway']['roles'], {
                        'default': 'observer',
                        'definitions': {
                            'observer': {'sessions': {'others': 'view'}, 'agents': [], 'scopes': ['operator.read']},
                            'member': {'sessions': {'others': 'write'}, 'agents': ['test'], 'scopes': ['operator.read', 'operator.write', 'operator.approvals', 'operator.questions']},
                            'administrator': {'sessions': {'others': 'write'}, 'agents': '*', 'scopes': ['operator.admin']},
                        },
                    })
                    self.assertEqual(config['gateway']['auth']['identityScopes'], {'support@example.com': ['operator.admin']})
                    self.assertNotIn('update', config)

    def test_internal_write_removes_legacy_embedding_key_and_keeps_other_plugins(self):
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        customer = yaml.safe_load((ROLE / 'tests/recommended-setup-vars.yml').read_text())
        with tempfile.TemporaryDirectory(prefix='knowledge-setup-') as tmp:
            root = Path(tmp);state = root / '.openclaw';state.mkdir()
            config = state / 'openclaw.json'
            config.write_text(json.dumps({
                'memory': {'search': {'sources': ['sessions'], 'remote': {'apiKey': 'SYNTHETIC-OLD-KEY'}}},
                'plugins': {'entries': {'unrelated-test-plugin': {'enabled': True}}},
                'gateway': {
                    'auth': {'mode': 'trusted-proxy', 'trustedProxy': {'allowUsers': ['old-guest@example.com']}},
                    'roles': {'default': 'observer', 'assignments': {'byGithubLogin': {'old-user': 'old-admin'}}, 'definitions': {
                        'observer': {'sessions': {'others': 'view'}, 'agents': [], 'scopes': ['operator.read']},
                        'old-admin': {'sessions': {'others': 'write'}, 'agents': '*', 'scopes': ['operator.admin']},
                    }},
                },
            }))
            cli = root / 'synthetic-cli.py'
            cli.write_text('import sys\nsys.exit(0)\n')
            values = defaults | customer | {
                'openclaw_gateway_profile': 'maintenance', 'openclaw_gateway_update_channel': 'beta',
                'openclaw_gateway_has_openai_key': True, 'openclaw_gateway_agent_id': 'aegis',
                'openclaw_gateway_user': os.environ['USER'], 'openclaw_gateway_home': str(root),
                'openclaw_gateway_env': {}, 'ansible_become': False,
                'openclaw_gateway_cli': [shutil.which('python3'), str(cli)],
                'openclaw_gateway_identity': {'agent_id': 'aegis', 'agent_name': 'Aegis',
                    'staff': {'emails': ['staff@arcforge.au']}, 'support_email': 'staff@arcforge.au'},
            }
            play = root / 'recommended-setup.json'
            play.write_text(json.dumps([{'hosts': 'localhost', 'connection': 'local', 'gather_facts': False,
                'vars': values, 'tasks': [{'ansible.builtin.include_role': {'name': str(ROLE), 'tasks_from': 'recommended-setup'}}]}]))
            result = subprocess.run([shutil.which('ansible-playbook'), '-i', 'localhost,', str(play)],
                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30,
                env=dict(os.environ, ANSIBLE_SKIP_TAGS='sandbox-host', ANSIBLE_ROLES_PATH=str(ROLE.parent)))
            self.assertEqual(result.returncode, 0, result.stdout)
            written = json.loads(config.read_text())
            self.assertEqual(written['memory']['search'], {'sources': ['memory'], 'rememberAcrossConversations': False})
            self.assertNotIn('SYNTHETIC-OLD-KEY', config.read_text())
            self.assertTrue(written['plugins']['entries']['unrelated-test-plugin']['enabled'])
            self.assertFalse(written['plugins']['entries']['memory-core']['enabled'])
            self.assertEqual(written['plugins']['slots']['memory'], 'knowledge')
            self.assertNotIn('assignments', written['gateway']['roles'])
            self.assertNotIn('old-admin', written['gateway']['roles']['definitions'])
            self.assertEqual(written['gateway']['roles']['default'], 'unassigned')
            self.assertEqual(written['gateway']['roles']['definitions']['observer'], {
                'sessions': {'others': 'none'}, 'agents': [], 'scopes': [],
            })
            self.assertEqual(written['gateway']['auth']['trustedProxy']['allowUsers'], ['staff@arcforge.au'])

    def test_customer_write_seeds_knowledge_and_lossless_and_keeps_own_memory(self):
        # A box built before V1 (memory-core with router embeddings) gets the
        # memory plugins it does not have on its next role run. Its own memory
        # search settings and plugin entries stay: memory is a safe default on
        # a customer box, not an enforced setting (box settings, 26 Nov 2026).
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        customer = yaml.safe_load((ROLE / 'tests/recommended-setup-vars.yml').read_text())
        with tempfile.TemporaryDirectory(prefix='customer-memory-') as tmp:
            root = Path(tmp);state = root / '.openclaw';state.mkdir()
            config = state / 'openclaw.json'
            config.write_text(json.dumps({
                'gateway': {'auth': {'mode': 'trusted-proxy'}},
                'memory': {'search': {'provider': 'openai-compatible', 'model': 'openai/text-embedding-3-large',
                    'sources': ['memory', 'sessions'], 'remote': {'apiKey': 'SYNTHETIC-OLD-KEY'}}},
                'plugins': {'entries': {
                    'memory-core': {'config': {'dreaming': {'timezone': 'Australia/Adelaide'}}},
                    'unrelated-test-plugin': {'enabled': True},
                }},
            }))
            cli = root / 'synthetic-cli.py'
            cli.write_text('import sys\nsys.exit(0)\n')
            values = defaults | customer | {
                'openclaw_gateway_profile': 'customer',
                'openclaw_gateway_user': os.environ['USER'], 'openclaw_gateway_home': str(root),
                'openclaw_gateway_env': {}, 'ansible_become': False,
                'openclaw_gateway_cli': [shutil.which('python3'), str(cli)],
            }
            play = root / 'recommended-setup.json'
            play.write_text(json.dumps([{'hosts': 'localhost', 'connection': 'local', 'gather_facts': False,
                'vars': values, 'tasks': [{'ansible.builtin.include_role': {'name': str(ROLE), 'tasks_from': 'recommended-setup'}}]}]))
            result = subprocess.run([shutil.which('ansible-playbook'), '-i', 'localhost,', str(play)],
                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30,
                env=dict(os.environ, ANSIBLE_SKIP_TAGS='sandbox-host', ANSIBLE_ROLES_PATH=str(ROLE.parent)))
            self.assertEqual(result.returncode, 0, result.stdout)
            written = json.loads(config.read_text())
            self.assertEqual(written['memory']['search'], {
                'provider': 'openai-compatible', 'model': 'openai/text-embedding-3-large',
                'sources': ['memory', 'sessions'], 'remote': {'apiKey': 'SYNTHETIC-OLD-KEY'},
                'rememberAcrossConversations': False})
            self.assertNotIn('SYNTHETIC-OLD-KEY', result.stdout)
            plugins = written['plugins']
            self.assertEqual(plugins['slots'], {'contextEngine': 'lossless-claw', 'memory': 'knowledge'})
            self.assertTrue(plugins['entries']['knowledge']['enabled'])
            self.assertTrue(plugins['entries']['lossless-claw']['enabled'])
            self.assertFalse(plugins['entries']['memory-core']['enabled'])
            self.assertTrue(plugins['entries']['unrelated-test-plugin']['enabled'])

    def test_preflight_before_mutation(self):
        ansible = shutil.which('ansible-playbook')
        self.assertIsNotNone(ansible)
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        identity = {
            'agent_id': 'aegis', 'agent_name': 'Aegis',
            'hostname': 'synthetic-maint.arcforge.au',
            'widget_hostname': 'synthetic-maint-widgets.arcforge.au',
            'backup_bucket': 'arcforge-aegis-backups',
            'staff': {'emails': ['staff@arcforge.au']}, 'support_email': 'staff@arcforge.au',
        }
        cases = [
            ('maintenance', 'prod-arc-maint-01', 'beta', 'valid', True),
            ('maintenance', 'prod-arc-maint-01', 'beta', '', False),
            ('maintenance', 'prod-arc-maint-01', 'beta', 'absent', False),
            ('maintenance', 'prod-arc-maint-01', 'beta', 'malformed', False),
            ('maintenance', 'prod-arc-maint-01', 'beta', 'missing-field', False),
            ('maintenance', 'prod-arc-maint-01', 'beta', 'missing-recovery', False),
            ('maintenance', 'prod-arc-haven', 'beta', 'valid', False),
            ('maintenance', 'prod-arc-maint-01', 'stable', 'valid', False),
            ('unrecognized', 'prod-arc-maint-01', 'beta', 'valid', False),
        ]
        with tempfile.TemporaryDirectory(prefix='provider-inputs-') as tmp:
            root = Path(tmp)
            secret = 'SYNTHETIC-MUST-NOT-APPEAR'
            (root / 'valid').write_text(json.dumps(dict(tunnel_token=secret, r2_access_key_id=secret, r2_secret_access_key=secret, backup_passphrase=secret)))
            (root / 'missing-recovery').write_text(json.dumps(dict(tunnel_token=secret, r2_access_key_id=secret, r2_secret_access_key=secret)))
            (root / 'malformed').write_text('{broken ' + secret)
            (root / 'missing-field').write_text(json.dumps(dict(tunnel_token=secret)))
            self.run_preflight_cases(ansible, defaults, identity, cases, root, secret)

    def run_preflight_cases(self, ansible, defaults, identity, cases, root, secret):
        plays = []
        for profile, host, channel, inputs, accepted in cases:
            values = defaults | {
                'ansible_distribution': 'Ubuntu', 'ansible_distribution_release': 'resolute',
                'inventory_hostname': host, 'openclaw_gateway_profile': profile,
                'openclaw_gateway_internal': identity, 'openclaw_gateway_version': '2026.11.5-beta.1',
                'openclaw_gateway_update_channel': channel,
                'profile_refused': False,
                'openclaw_gateway_controller_secrets': str(root / inputs) if inputs else '',
            }
            plays.append({'hosts': 'localhost', 'gather_facts': False, 'connection': 'local',
                          'vars': values, 'tasks': [
                              {'block': [{'ansible.builtin.include_tasks': str(ROLE / 'tasks/preflight.yml')}],
                               'rescue': [
                                   {'ansible.builtin.assert': {'that': [
                                       "ansible_failed_task.name in ['Check the operating system and profile', 'Check the maintenance identity', 'Check the controller secrets path', 'Read the provider secrets on the controller', 'Check the provider secrets have every field']",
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
            self.assertNotIn(secret, result.stdout)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertIn('Check the maintenance identity', result.stdout)

    def test_maintenance_requires_explicit_staff_allowlist(self):
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        identity = {
            'agent_id': 'aegis', 'agent_name': 'Aegis',
            'hostname': 'synthetic-maint.arcforge.au',
            'widget_hostname': 'synthetic-maint-widgets.arcforge.au',
            'backup_bucket': 'arcforge-aegis-backups',
            'support_email': 'staff@arcforge.au',
        }
        cases = [
            (['staff@arcforge.au'], True),
            ([], False),
            ('staff@arcforge.au', False),
            (['*@example.com'], False),
            (['staff@arcforge.au', 'staff@arcforge.au'], False),
            (['Staff@example.com'], False),
            (['other@example.com'], False),
        ]
        plays = []
        for emails, accepted in cases:
            values = defaults | {
                'ansible_distribution': 'Ubuntu', 'ansible_distribution_release': 'resolute',
                'inventory_hostname': 'prod-arc-maint-01', 'openclaw_gateway_profile': 'maintenance',
                'openclaw_gateway_internal': identity | {'staff': {'emails': emails}},
                'openclaw_gateway_version': '2026.11.5-beta.1', 'openclaw_gateway_update_channel': 'beta',
            }
            plays.append({'hosts': 'localhost', 'gather_facts': False, 'connection': 'local',
                          'vars': values, 'tasks': [
                              {'ansible.builtin.set_fact': {'allowlist_refused': False}},
                              {'block': [{'ansible.builtin.include_tasks': str(ROLE / 'tasks/identity.yml')}],
                               'rescue': [
                                   {'ansible.builtin.assert': {'that': [
                                       "ansible_failed_task.name == 'Check the explicit maintenance staff allowlist'",
                                   ]}},
                                   {'ansible.builtin.set_fact': {'allowlist_refused': True}},
                               ]},
                              {'ansible.builtin.assert': {'that': ['allowlist_refused == ' + ('false' if accepted else 'true')]}},
                          ]})
        with tempfile.TemporaryDirectory(prefix='maintenance-allowlist-') as tmp:
            playbook = Path(tmp) / 'identity.json'
            playbook.write_text(json.dumps(plays))
            result = subprocess.run([shutil.which('ansible-playbook'), '-i', 'localhost,', str(playbook)],
                                    text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout)

    def test_wrong_release_cannot_onboard(self):
        with tempfile.TemporaryDirectory(prefix='release-preflight-') as tmp:
            root = Path(tmp)
            fixture = root / 'runtime.py'
            fixture.write_text("import os,sys\nfrom pathlib import Path\nif '--version' in sys.argv: print('OpenClaw '+os.environ['FIXTURE_RELEASE']);sys.exit(0)\nPath(os.environ['ONBOARD_MARKER']).touch()\nsys.exit(1)\n")
            for version, reached in [('2026.10.9', False), ('2026.11.5-beta.10', False), ('2026.11.5-beta.1', True)]:
                with self.subTest(version=version):
                    marker = root / version
                    playbook = root / 'activate.json'
                    playbook.write_text(json.dumps([{
                        'hosts': 'localhost', 'gather_facts': False, 'connection': 'local',
                        'vars': {
                            'openclaw_gateway_profile': 'maintenance', 'openclaw_gateway_version': '2026.11.5-beta.1',
                            'openclaw_gateway_user': os.environ.get('USER', 'deploy'), 'ansible_become': False,
                            'openclaw_gateway_home': str(root), 'openclaw_gateway_identity': {'agent_name': 'Aegis'},
                            'openclaw_gateway_cli': [shutil.which('python3'), str(fixture)],
                            'openclaw_gateway_env': {'FIXTURE_RELEASE': version, 'ONBOARD_MARKER': str(marker)},
                        },
                        'tasks': [{'ansible.builtin.import_tasks': str(ROLE / 'tasks/activate.yml')}],
                    }]))
                    result = subprocess.run([shutil.which('ansible-playbook'), '-i', 'localhost,', str(playbook)],
                                            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=15)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(marker.exists(), reached, result.stdout)
                    if not reached:
                        self.assertIn('The installed release differs from this deployment', result.stdout)


if __name__ == '__main__':
    unittest.main()
