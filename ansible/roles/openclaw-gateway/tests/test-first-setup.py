#!/usr/bin/env python3
"""First setup of a box versus an existing box (Reef review, 26 Nov 2026).

Runs the real tasks on synthetic state, with no Gateway, network or keys:
1. recommended-setup.yml: a first setup turns Browser Relay legacy auth off;
   an existing box keeps its own setting, set or unset;
2. checks.yml: a first setup must start at boot and have its enabled
   Proactive check; an existing box gets a note and the run carries on;
3. base.yml: the service user's manager gets upstream's 330 s stop timeout
   and io delegation, each drop-in written once.
Run: python3 -I tests/test-first-setup.py (Ansible on PATH).
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml

ROLE = Path(__file__).resolve().parents[1]
RELAY = 'An existing box keeps its own Browser Relay auth setting'
DEFAULTS = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
BOX_SETTINGS = ('openclaw_gateway_enforced_settings', 'openclaw_gateway_seed_whole', 'openclaw_gateway_removed_settings',
                'openclaw_gateway_profile')
TOKEN = {'gateway': {'auth': {'mode': 'token'}}}
PROXY = {'gateway': {'auth': {'mode': 'trusted-proxy'}}}


def play(work, tasks, extra_vars, env=None):
    path = work / 'play.yml'
    path.write_text(yaml.safe_dump([{
        'hosts': 'localhost', 'gather_facts': False,
        'vars_files': [str(ROLE / 'tests/recommended-setup-vars.yml')],
        'vars': {**{k: DEFAULTS[k] for k in BOX_SETTINGS}, **extra_vars}, 'tasks': tasks}]))
    run_env = {**os.environ, 'ANSIBLE_LOCALHOST_WARNING': 'false', 'ANSIBLE_NOCOLOR': '1',
               'ANSIBLE_FILTER_PLUGINS': str(ROLE / 'filter_plugins'), **(env or {})}
    return subprocess.run(['ansible-playbook', '-i', 'localhost,', '-c', 'local', str(path)],
                          env=run_env, text=True, capture_output=True, timeout=120)


class RelayAuth(unittest.TestCase):
    def want(self, saved, new_box=False):
        tasks = yaml.safe_load((ROLE / 'tasks/recommended-setup.yml').read_text())
        names = [t.get('name') for t in tasks]
        work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, work)
        (work / '.openclaw').mkdir()
        (work / '.openclaw/openclaw.json').write_text(json.dumps(saved))
        tasks = tasks[:names.index(RELAY) + 1]
        fact = tasks[0]['ansible.builtin.set_fact']
        fact['openclaw_gateway_recommended_setup'] = fact['openclaw_gateway_recommended_setup'].replace(
            "'recommended-setup.json.j2'", repr(str(ROLE / 'templates/recommended-setup.json.j2')))
        out = work / 'want.json'
        tasks.append({'ansible.builtin.copy': {'dest': str(out), 'content': '{{ openclaw_gateway_config_want | to_json }}'}})
        run = play(work, tasks, {'openclaw_gateway_home': str(work), 'openclaw_gateway_new_box': new_box})
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        return json.loads(out.read_text())

    def relay(self, want):
        return want.get('browser', {}).get('extensionRelay', {})

    def test_a_first_setup_takes_v2_only(self):
        # Onboarded in this run, or a first build that stopped after onboarding.
        self.assertEqual(self.relay(self.want(PROXY, new_box=True)), {'allowLegacyAuth': False})
        self.assertEqual(self.relay(self.want(TOKEN)), {'allowLegacyAuth': False})

    def test_an_existing_box_keeps_its_own_setting(self):
        self.assertEqual(self.relay(self.want(PROXY)), {})
        for choice in (True, False):
            with self.subTest(choice=choice):
                saved = {**PROXY, 'browser': {'extensionRelay': {'allowLegacyAuth': choice}}}
                self.assertEqual(self.relay(self.want(saved)), {'allowLegacyAuth': choice})
        # A person's own choice stays even on a first setup.
        saved = {**TOKEN, 'browser': {'extensionRelay': {'allowLegacyAuth': True}}}
        self.assertEqual(self.relay(self.want(saved)), {'allowLegacyAuth': True})


FAKE = '''#!{python}
import json, os, sys
args = sys.argv[1:]
if args[:2] == ['--user', 'is-enabled']:
    print(os.environ['FAKE_ENABLED'])
    sys.exit(0 if os.environ['FAKE_ENABLED'] == 'enabled' else 1)
assert args == ['automations', 'list', '--all', '--agent', 'test', '--json'], args
print(os.environ['FAKE_JOBS'])
'''


class FirstSetupChecks(unittest.TestCase):
    def run_checks(self, first, enabled='enabled', jobs=None):
        tasks = yaml.safe_load((ROLE / 'tasks/checks.yml').read_text())
        names = [t.get('name') for t in tasks]
        tasks = tasks[names.index("Read the Gateway's boot-start policy"):names.index('Security audit')]
        work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, work)
        bin_dir = work / 'bin'
        bin_dir.mkdir()
        for name in ('systemctl', 'openclaw'):
            (bin_dir / name).write_text(FAKE.format(python=sys.executable))
            (bin_dir / name).chmod(0o755)
        for task in tasks:
            for key in ('become', 'become_user', 'environment'):
                task.pop(key, None)
        if jobs is None:
            jobs = [{'name': 'Proactive check (test)', 'agentId': 'test', 'enabled': True, 'status': 'idle'}]
        run = play(work, tasks, {'openclaw_gateway_first_setup': first, 'openclaw_gateway_user': 'openclaw',
                                 'openclaw_gateway_cli': [str(bin_dir / 'openclaw')]},
                   env={'PATH': f"{bin_dir}:{os.environ['PATH']}", 'FAKE_ENABLED': enabled,
                        'FAKE_JOBS': 'Gateway unavailable' if jobs == 'unreadable' else json.dumps({'jobs': jobs})})
        return run.returncode, run.stdout + run.stderr

    def test_a_good_first_setup_passes_without_notes(self):
        rc, out = self.run_checks(first=True)
        self.assertEqual(rc, 0, out)
        self.assertNotIn('Noted, not blocking', out)

    def test_a_first_setup_must_start_at_boot(self):
        rc, out = self.run_checks(first=True, enabled='disabled')
        self.assertNotEqual(rc, 0, out)
        self.assertIn("is 'disabled', not enabled", out)

    def test_a_first_setup_must_have_its_proactive_check_on(self):
        for jobs in ([], [{'name': 'Proactive check (test)', 'enabled': False, 'status': 'disabled'}]):
            with self.subTest(jobs=jobs):
                rc, out = self.run_checks(first=True, jobs=jobs)
                self.assertNotEqual(rc, 0, out)
                self.assertIn("one enabled 'Proactive check (test)'", out)

    def test_an_existing_box_gets_notes_and_carries_on(self):
        # Reef on cw42km, 26 Nov 2026: active but disabled, Proactive check off after ten failures.
        jobs = [{'name': 'Proactive check (test)', 'enabled': False, 'status': 'disabled',
                 'state': {'lastError': 'cron: automation has no recorded inference account'}}]
        rc, out = self.run_checks(first=False, enabled='disabled', jobs=jobs)
        self.assertEqual(rc, 0, out)
        self.assertIn("Noted, not blocking: the Gateway unit is 'disabled'", out)
        self.assertIn('status disabled, last error: cron: automation has no recorded inference account', out)

    def test_an_unreadable_list_is_noted_not_held_against_a_new_box(self):
        rc, out = self.run_checks(first=True, jobs='unreadable')
        self.assertEqual(rc, 0, out)
        self.assertIn('Proactive check (test): could not be read', out)


class ManagerDropIns(unittest.TestCase):
    def test_upstream_timeout_and_io_delegation_written_once(self):
        tasks = yaml.safe_load((ROLE / 'tasks/base.yml').read_text())
        names = [t.get('name') for t in tasks]
        write = tasks[names.index("Give the service user's manager the Gateway's full stop time and io delegation")]
        # Before linger starts the manager.
        self.assertLess(names.index(write['name']),
                        names.index("Keep the service user's systemd manager running with nobody signed in"))
        copy = write['ansible.builtin.copy']
        self.assertIs(copy['force'], False)
        self.assertEqual(copy['dest'], '/etc/systemd/system/user@{{ openclaw_gateway_account.uid }}.service.d/{{ item.name }}')
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        self.assertEqual(defaults['openclaw_gateway_user_manager_stop_timeout_sec'], 330)
        self.assertEqual(set(defaults['openclaw_gateway_user_manager_delegate']) & {'cpu', 'io', 'memory'},
                         {'cpu', 'io', 'memory'})
        files = {item['name']: item['content'] for item in write['loop']}
        # The upstream name sorts after Ubuntu's timeout.conf.
        self.assertGreater('zz-openclaw-stop-timeout.conf', 'timeout.conf')
        self.assertIn('TimeoutStopSec={{ openclaw_gateway_user_manager_stop_timeout_sec }}', files['zz-openclaw-stop-timeout.conf'])
        self.assertIn("Delegate={{ openclaw_gateway_user_manager_delegate | join(' ') }}", files['zz-openclaw-delegate.conf'])


if __name__ == '__main__':
    unittest.main()
