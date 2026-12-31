#!/usr/bin/env python3
"""Offline proof of the actual users task closure and bounded data merge."""
import copy
import importlib.util
import json
import os
import runpy
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
import unittest

import yaml

ROLE = Path(__file__).resolve().parents[1]
ANSIBLE = ROLE.parents[1]
operator_host = runpy.run_path(str(ANSIBLE / "roles/gateway-runner/tests/fixtures/operator-host.py"))
ROBOFORGE_HOST = operator_host["roboforge_host"]()
TEAM_BOX = operator_host["roboforge_box"]()

spec = importlib.util.spec_from_file_location('user_access', ROLE / 'filter_plugins/user_access.py')
access = importlib.util.module_from_spec(spec)
spec.loader.exec_module(access)


def baseline():
    return {'gateway': {'mode': 'local', 'bind': 'loopback', 'port': 18789,
        'auth': {'mode': 'trusted-proxy', 'password': {'source': 'file', 'id': '/gateway/password'},
                 'trustedProxy': {'allowUsers': ['stale@example.com'], 'allowLoopback': True},
                 'identityScopes': {'stale@example.com': ['operator.admin']}},
        'roles': {'default': 'observer', 'definitions': {r: {'scopes': [r]} for r in
            ('unassigned', 'observer', 'member', 'administrator')}}},
        'plugins': {'entries': {'private-choice': {'enabled': True}}},
        'agents': {'defaults': {'model': 'private/model'}}, 'storage': {'private': True}}


CUSTOMER = {'login': 'arcforge', 'support_email': 'support@example.invalid'}
LISTS = {'users': ['member@example.com'], 'administrators': ['admin@example.com']}
# Staff policy requires the real domain. These local parts are fictional.
STAFF_DOMAIN = 'arcforge.au'
TEAM_SUPPORT = f'fixture-help@{STAFF_DOMAIN}'
TEAM_MEMBER = f'fixture-member@{STAFF_DOMAIN}'
TEAM_ADMIN = f'fixture-admin@{STAFF_DOMAIN}'
TEAM = {'support_email': TEAM_SUPPORT,
        'staff': {'emails': [TEAM_SUPPORT, TEAM_MEMBER, TEAM_ADMIN]},
        'administrators': [TEAM_ADMIN]}


class Merge(unittest.TestCase):
    def test_customer_writes_only_three_access_fields_and_preserves_source(self):
        now = baseline()
        original = copy.deepcopy(now)
        want = access.user_access_merge(now, 'customer', CUSTOMER, LISTS)
        self.assertEqual(now, original)
        expected = copy.deepcopy(original)
        expected['gateway']['auth']['trustedProxy']['allowUsers'] = ['admin@example.com', 'member@example.com']
        expected['gateway']['auth']['identityScopes'] = {
            'admin@example.com': ['operator.admin'], 'support@example.invalid': ['operator.admin']}
        expected['gateway']['roles']['default'] = 'member'
        self.assertEqual(want, expected)

    def test_empty_customer_lists_close_admission_and_remove_stale_grants(self):
        want = access.user_access_merge(baseline(), 'customer', CUSTOMER, {'users': [], 'administrators': []})
        self.assertEqual(want['gateway']['auth']['trustedProxy']['allowUsers'], ['no-box-user@closed.invalid'])
        self.assertNotIn('stale@example.com', want['gateway']['auth']['identityScopes'])
        self.assertEqual(want['gateway']['roles']['default'], 'member')

    def test_owner_only_customer_has_the_existing_owner_default(self):
        want = access.user_access_merge(baseline(), 'customer', CUSTOMER,
                                       {'users': [], 'administrators': ['admin@example.com']})
        self.assertEqual(want['gateway']['roles']['default'], 'administrator')

    def test_team_keeps_zero_privilege_default_and_exact_staff_scopes(self):
        now = baseline()
        want = access.user_access_merge(now, 'team', TEAM, {})
        self.assertEqual(want['gateway']['roles']['default'], 'unassigned')
        self.assertEqual(want['gateway']['roles']['definitions'], now['gateway']['roles']['definitions'])
        scopes = want['gateway']['auth']['identityScopes']
        self.assertEqual(scopes[TEAM_SUPPORT], ['operator.admin'])
        self.assertEqual(scopes[TEAM_ADMIN], ['operator.admin'])
        self.assertEqual(scopes[TEAM_MEMBER],
                         ['operator.read', 'operator.write', 'operator.approvals', 'operator.questions'])
        self.assertEqual(set(scopes), set(TEAM['staff']['emails']))

    def test_refuses_malformed_customer_lists_and_unprovisioned_config(self):
        for lists in ({}, {'users': 'everyone', 'administrators': []},
                      {'users': ['UPPER@example.com'], 'administrators': []},
                      {'users': ['a@example.com', 'a@example.com'], 'administrators': []},
                      dict(LISTS, executable='install')):
            with self.subTest(lists=lists), self.assertRaises((ValueError, KeyError)):
                access.user_access_merge(baseline(), 'customer', CUSTOMER, lists)
        for config in ({}, dict(baseline(), gateway={}),
                       dict(baseline(), gateway=dict(baseline()['gateway'], bind='lan'))):
            with self.assertRaises((ValueError, KeyError)):
                access.user_access_merge(config, 'customer', CUSTOMER, LISTS)
        with self.assertRaises(ValueError):
            access.user_access_merge(baseline(), 'customer', dict(CUSTOMER, login='email_code'), LISTS)

    def test_team_refuses_guest_service_and_missing_support_lists(self):
        # Check the filter against the service mailbox excluded by the role.
        rules = (ROLE / 'tasks/identity.yml').read_text()
        service, = re.findall(r"'([^']+@[^']+)' not in openclaw_gateway_internal[.]staff[.]emails", rules)
        for staff in ([], ['guest@example.com', TEAM_SUPPORT, TEAM_ADMIN],
                      [service, TEAM_SUPPORT, TEAM_ADMIN], [TEAM_MEMBER]):
            with self.subTest(size=len(staff), has_support=TEAM_SUPPORT in staff), self.assertRaises(ValueError):
                access.user_access_merge(baseline(), 'team', dict(TEAM, staff={'emails': staff}), {})
        with self.assertRaises(ValueError):
            access.user_access_merge(baseline(), 'maintenance', TEAM, {})


class ActualTaskBoundary(unittest.TestCase):
    def expand(self, path):
        out = []
        for task in yaml.safe_load(path.read_text()):
            out.append(task)
            if 'ansible.builtin.import_tasks' in task:
                out.extend(self.expand(path.parent / task['ansible.builtin.import_tasks']))
            for branch in ('block', 'always', 'rescue'):
                out.extend(task.get(branch, []))
        return out

    def test_users_task_closure_has_no_install_repair_secret_or_service_tasks(self):
        tasks = self.expand(ROLE / 'tasks/users.yml')
        modules = {k for task in tasks for k in task if k.startswith('ansible.builtin.')}
        self.assertEqual(modules, {'ansible.builtin.assert', 'ansible.builtin.import_tasks',
            'ansible.builtin.getent', 'ansible.builtin.set_fact', 'ansible.builtin.stat',
            'ansible.builtin.slurp', 'ansible.builtin.tempfile', 'ansible.builtin.copy',
            'ansible.builtin.command', 'ansible.builtin.file'})
        commands = [t['ansible.builtin.command']['argv'] for t in tasks if 'ansible.builtin.command' in t]
        self.assertEqual(len(commands), 3)
        self.assertIn("['config', 'validate', '--json']", commands[0])
        for command in commands[1:]:
            self.assertEqual(command[:2], ['python3', '/usr/local/libexec/openclaw-provision-staff-roles'])
        copies = [t['ansible.builtin.copy'] for t in tasks if 'ansible.builtin.copy' in t]
        self.assertEqual([t['dest'] for t in copies], [
            '{{ openclaw_gateway_users_candidate.path }}/openclaw.json',
            '{{ openclaw_gateway_home }}/.openclaw/openclaw.json', '/etc/openclaw-box-roles.json'])
        self.assertTrue(all('src' not in task for task in copies), 'no executable/helper installation')
        self.assertNotIn('notify', {k for t in tasks for k in t})



@unittest.skipUnless(shutil.which('ansible-playbook'), 'pinned Ansible is required for task execution')
class ConfigTaskExecution(unittest.TestCase):
    def run_tasks(self, reject=False, profile='customer'):
        tmp = tempfile.TemporaryDirectory(prefix='users-only-proof-')
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / '.openclaw').mkdir()
        config = root / '.openclaw/openclaw.json'
        original = baseline()
        config.write_text(json.dumps(original))
        cli = root / 'cli.py'
        cli.write_text("import json, os, sys\n"
                       "from pathlib import Path\n"
                       "p = Path(__file__).parent\n"
                       "with (p / 'calls').open('a') as f: f.write(' '.join(sys.argv[1:]) + '\\n')\n"
                       "assert sys.argv[1:] == ['config', 'validate', '--json']\n"
                       "json.loads(Path(os.environ['OPENCLAW_CONFIG_PATH']).read_text())\n"
                       + ('sys.exit(1)\n' if reject else 'sys.exit(0)\n'))
        tasks = yaml.safe_load((ROLE / 'tasks/users.yml').read_text())
        start = next(i for i, t in enumerate(tasks) if 'ansible.builtin.slurp' in t)
        end = next(i for i, t in enumerate(tasks) if 'block' in t)
        values = {'openclaw_gateway_profile': profile,
                  'openclaw_gateway_identity': CUSTOMER if profile == 'customer' else TEAM,
                  'openclaw_gateway_box_users': LISTS,
                  'openclaw_gateway_user': os.environ['USER'], 'openclaw_gateway_home': str(root),
                  'openclaw_gateway_env': {'HOME': str(root)},
                  'openclaw_gateway_cli': [shutil.which('python3'), str(cli)], 'ansible_become': False}
        play = root / 'play.json'
        play.write_text(json.dumps([{'hosts': 'localhost', 'connection': 'local',
                                    'gather_facts': False, 'vars': values, 'tasks': tasks[start:end + 1]}]))
        result = subprocess.run([shutil.which('ansible-playbook'), '-i', 'localhost,', str(play)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60,
            env=dict(os.environ, ANSIBLE_FILTER_PLUGINS=str(ROLE / 'filter_plugins'),
                     ANSIBLE_LOCAL_TEMP=str(root / 'controller-tmp')))
        calls = (root / 'calls').read_text().splitlines() if (root / 'calls').exists() else []
        return result, json.loads(config.read_text()), original, calls

    def test_shared_customer_inventory_refuses_both_scoped_team_box_markers(self):
        with tempfile.TemporaryDirectory(prefix='users-inventory-proof-') as tmp:
            root = Path(tmp)
            (root / 'ansible/playbooks/tasks').mkdir(parents=True)
            (root / 'customers').mkdir()
            host = root / f'hosts/{ROBOFORGE_HOST}'
            host.mkdir(parents=True)
            (root / f'customers/{TEAM_BOX}.yaml').write_text(
                f'id: {TEAM_BOX}\nlogin: arcforge\nagent_name: Fixture\nsupport_email: support@example.invalid\n')
            shutil.copy(ANSIBLE / 'playbooks/tasks/customer-gateway-hosts.yml',
                        root / 'ansible/playbooks/tasks/customer-gateway-hosts.yml')
            plays = yaml.safe_load((ANSIBLE / 'playbooks/customer-gateway-users.yml').read_text())
            plays[0]['tasks'].append({'ansible.builtin.assert': {'that': [
                f"groups['customer_gateways'] == ['{ROBOFORGE_HOST}']",
                f"hostvars['{ROBOFORGE_HOST}'].openclaw_gateway_customer.id == '{TEAM_BOX}'"]}})
            play = root / 'ansible/playbooks/inventory.json'
            play.write_text(json.dumps(plays[:1]))
            for marker in ('support-host-stage', 'octopool-only', None):
                if marker:
                    (host / marker).touch()
                result = subprocess.run([shutil.which('ansible-playbook'), '-i', 'localhost,', str(play),
                    '--extra-vars', f'customer={TEAM_BOX}'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, timeout=30, env=dict(os.environ, ANSIBLE_LOCAL_TEMP=str(root / 'tmp')))
                if marker:
                    self.assertNotEqual(result.returncode, 0, result.stdout)
                    self.assertIn(f'Refuse ordinary {TEAM_BOX} runs from scoped source', result.stdout)
                    self.assertNotIn('TASK [Add one host', result.stdout)
                    (host / marker).unlink()
                else:
                    self.assertEqual(result.returncode, 0, result.stdout)

    def test_customer_real_tasks_write_exactly_the_bounded_merge(self):
        result, written, original, calls = self.run_tasks()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(written, access.user_access_merge(original, 'customer', CUSTOMER, LISTS))
        self.assertEqual(calls, ['config validate --json'])

    def test_team_real_tasks_do_not_reapply_runtime_or_box_settings(self):
        result, written, original, calls = self.run_tasks(profile='team')
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(written, access.user_access_merge(original, 'team', TEAM, LISTS))
        self.assertEqual(calls, ['config validate --json'])

    def test_rejected_candidate_leaves_original_config_and_no_runtime_command(self):
        result, written, original, calls = self.run_tasks(reject=True)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual(written, original)
        self.assertEqual(calls, ['config validate --json'])


if __name__ == '__main__':
    unittest.main()
