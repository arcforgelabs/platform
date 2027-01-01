#!/usr/bin/env python3
"""First setup of a box versus an existing box (Reef review, 26 Nov 2026).

Runs the real tasks on synthetic state, with no Gateway, network or keys:
1. recommended-setup.yml: a first setup turns Browser Relay legacy auth off;
   an existing box keeps its own setting, set or unset;
2. checks.yml: a first setup must start at boot and have its enabled
   Proactive check; an existing box gets a note and the run carries on;
3. service-account.yml: the service user's manager gets upstream's 330 s stop timeout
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


class InventoryProfiles(unittest.TestCase):
    def test_playbook_profiles_have_host_precedence(self):
        # Local inventory only. Compare the stock host_vars loader with the
        # replacement on conflicting inventory and an unrelated instance.
        import ast
        from hashlib import sha256

        source = ROLE.parents[1] / 'playbooks/vars_plugins'
        plugin = (source / 'inventory_profiles.py').read_text()
        mapping = ast.literal_eval(next(n.value for n in ast.parse(plugin).body
                                       if isinstance(n, ast.Assign) and n.targets[0].id == 'PROFILES'))
        self.assertEqual(sorted(mapping.values()), ['profile_01.yml', 'profile_02.yml'])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            play = root / 'playbooks'
            stock = play / 'host_vars'
            stock.mkdir(parents=True)
            hosts = {'prod-gw-sample-03': {'other': True}}
            for key, name in mapping.items():
                host = 'prod-gw-sample-' + name[-6:-4]
                plugin = plugin.replace(key, sha256(host.encode()).hexdigest())
                shutil.copyfile(source / name, stock / (host + '.yml'))
                hosts[host] = {k: 'override' for k in yaml.safe_load((source / name).read_text())}
            inventory = root / 'inventory.json'
            inventory.write_text(json.dumps({'all': {'hosts': hosts}}))
            cfg = root / 'ansible.cfg'
            cfg.write_text('[defaults]\n')

            def read():
                result = subprocess.run(
                    ['ansible-inventory', '--playbook-dir', str(play), '-i', str(inventory), '--list'],
                    env=dict(os.environ, ANSIBLE_CONFIG=str(cfg)), cwd=root, capture_output=True, timeout=30)
                self.assertEqual(result.returncode, 0, 'local inventory failed')
                return json.loads(result.stdout)['_meta']['hostvars']

            before = read()
            self.assertNotIn('override', json.dumps(before))
            shutil.rmtree(stock)
            shutil.copytree(source, play / 'vars_plugins')
            (play / 'vars_plugins/inventory_profiles.py').write_text(plugin)
            self.assertTrue(read() == before, 'profile settings or precedence changed')


class SupportCutoff(unittest.TestCase):
    def test_stage_inactive_package_on_selected_customer_builds(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            activation = (ROLE / 'tasks/activate.yml').read_text()
            self.assertLess(activation.index('register: openclaw_gateway_existing_config'),
                            activation.index('import_tasks: support-cutoff.yml'))
            self.assertLess(activation.index('import_tasks: support-cutoff.yml'), activation.index("'onboard'"))
            tasks = yaml.safe_load((ROLE / 'tasks/support-cutoff.yml').read_text())
            target = work / 'package'
            source = ROLE.parents[2] / 'components/support-session'
            block = tasks[0]
            block['vars'].update(cutoff_source=str(source), cutoff_dir=str(target))
            for task in block['block']:
                module = next(value for key, value in task.items() if key.startswith('ansible.builtin.'))
                self.assertEqual((module.pop('owner'), module.pop('group')), ('root', 'root'))
            def install(host='prod-gw-c00001-01', new=False, **extra):
                block['when'][-1] = original.replace('inventory_hostname', 'test_inventory_name')
                result = play(work, tasks, {'test_inventory_name': host,
                                           'openclaw_gateway_existing_config': {'stat': {'exists': not new}}, 'openclaw_gateway_profile': 'customer',
                                           'openclaw_gateway_customer': {'id': 'c00001'}, **extra})
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                return result.stdout
            original = block['when'][-1]
            install()
            install(openclaw_gateway_profile='team', new=True)
            install(openclaw_gateway_customer={'id': 'brtnrg'})
            install(new=True, openclaw_gateway_archive_action='archive-restore')
            self.assertFalse(target.exists())
            install(new=True)
            self.assertEqual(sorted(f.name for f in target.iterdir()),
                             ['arc-staff-terminal@.service', 'arc-support-lease.py', 'arc-support-lease@.service', 'host_manager.py', 'staff_terminal.py', 'supervisor.py'])
            for path in target.iterdir():
                self.assertEqual(path.read_bytes(), (source / path.name).read_bytes())
                self.assertEqual(path.stat().st_mode & 0o777, 0o644)
            self.assertEqual([next(k for k in task if k.startswith('ansible.builtin.')) for task in block['block']],
                             ['ansible.builtin.file', 'ansible.builtin.copy'])
            (target / 'arc-support-lease@.service').unlink()
            install(new=True)
            self.assertTrue((target / 'arc-support-lease@.service').exists())
            self.assertIn('changed=0', install(new=True))
            (target / 'arc-support-lease.py').unlink()
            install('prod-gw-brtnrg-01', openclaw_gateway_customer={'id': 'brtnrg'})
            self.assertTrue((target / 'arc-support-lease.py').exists())


class ModelNotes(unittest.TestCase):
    def test_customer_defaults_and_preservation(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            dest = work / 'model-notes'
            tasks = yaml.safe_load((ROLE / 'tasks/model-notes.yml').read_text())
            # Exercise the real copy and config tasks with a temporary, unprivileged owner.
            block = tasks[0]
            block['vars']['notes_dir'] = str(dest)
            import hashlib
            import tarfile
            archive = work / 'fixture.tgz'
            payload = work / 'package'
            payload.mkdir()
            for name in ('index.mjs', 'picker.mjs', 'cli-input.mjs', 'README.md', 'LICENSE'):
                (payload / name).write_text(name)
            (payload / 'openclaw.plugin.json').write_text('{"id":"model-instructions"}')
            with tarfile.open(archive, 'w:gz') as tar:
                tar.add(payload, arcname='package')
            block['vars']['notes_url'] = archive.as_uri()
            block['vars']['notes_sha'] = hashlib.sha256(archive.read_bytes()).hexdigest()
            for task in block['block']:
                unpack = task.get('ansible.builtin.unarchive')
                if unpack:
                    self.assertEqual((unpack.pop('owner'), unpack.pop('group')), ('root', 'root'))
                copy = task.get('ansible.builtin.copy')
                if copy:
                    self.assertEqual((copy.pop('owner'), copy.pop('group')), ('root', 'root'))
                    if copy.get('src') == 'model-notes/':
                        copy['src'] = str(ROLE / 'files/model-notes') + '/'
            out = work / 'wanted.json'
            tasks.append({'ansible.builtin.copy': {
                'dest': str(out), 'content': '{{ openclaw_gateway_config_want | to_json }}'}})

            def render(plugins, **overrides):
                result = play(work, tasks, {
                    'openclaw_gateway_running_version': {'stdout': 'OpenClaw 2026.12.17'},
                    'openclaw_gateway_profile': 'customer', 'openclaw_gateway_new_box': True,
                    'openclaw_gateway_config_want': {'plugins': plugins}, **overrides})
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                return json.loads(out.read_text())['plugins']

            plugin = 'model-instructions'
            old = {'allow': ['other'], 'load': {'paths': ['/other']}, 'entries': {'other': {'enabled': True}}}
            disabled = {'entries': {plugin: {'enabled': False, 'config': {'agentId': 'mine'}}}}
            for plugins, overrides in [
                (old, {'openclaw_gateway_new_box': False}),
                (old, {'openclaw_gateway_profile': 'team'}),
                (old, {'openclaw_gateway_archive_action': 'archive-restore'}),
                (old, {'openclaw_gateway_imported_agent': {'content': 'bWFpbg=='}}),
                (old, {'openclaw_gateway_running_version': {'stdout': 'OpenClaw 2026.12.16'}}),
                (disabled, {}), ({'deny': [plugin]}, {}),
            ]:
                self.assertEqual(render(plugins, **overrides), plugins)
                self.assertFalse(dest.exists())
            got = render(old)
            self.assertEqual(got['allow'], ['other', plugin])
            self.assertEqual(got['load']['paths'], ['/other', str(dest)])
            self.assertEqual(got['entries']['other'], old['entries']['other'])
            self.assertEqual(got['entries'][plugin], {
                'enabled': True, 'config': {'agentId': 'test', 'profiles': []},
                'hooks': {'allowConversationAccess': True, 'allowPromptModification': True}})
            self.assertEqual(render(got), got)
            self.assertEqual(json.loads((dest / 'openclaw.plugin.json').read_text())['skills'], ['./skills'])
            self.assertTrue((dest / 'skills/model-notes/SKILL.md').is_file())
            for name in ('index.mjs', 'picker.mjs', 'cli-input.mjs'):
                self.assertEqual((dest / name).read_bytes(), (payload / name).read_bytes())
            retry = render({}, openclaw_gateway_new_box=False,
                           openclaw_gateway_name_pending={'stat': {'exists': True}})
            self.assertNotIn('allow', retry)
            self.assertEqual(retry['entries'], {plugin: got['entries'][plugin]})


class RelayAuth(unittest.TestCase):
    def want(self, saved, new_box=False, pending=False, **extra):
        tasks = yaml.safe_load((ROLE / 'tasks/recommended-setup.yml').read_text())
        names = [t.get('name') for t in tasks]
        work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, work)
        (work / '.openclaw').mkdir()
        (work / '.openclaw/openclaw.json').write_text(json.dumps(saved))
        if pending:
            (work / '.arcforge-name-pending').touch()
        tasks = tasks[:names.index(RELAY) + 1]
        fact = tasks[0]['ansible.builtin.set_fact']
        fact['openclaw_gateway_recommended_setup'] = fact['openclaw_gateway_recommended_setup'].replace(
            "'recommended-setup.json.j2'", repr(str(ROLE / 'templates/recommended-setup.json.j2')))
        out = work / 'want.json'
        tasks.append({'ansible.builtin.copy': {'dest': str(out), 'content': '{{ openclaw_gateway_config_want | to_json }}'}})
        run = play(work, tasks, {'openclaw_gateway_home': str(work), 'openclaw_gateway_new_box': new_box, **extra})
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        return json.loads(out.read_text())

    def relay(self, want):
        return want.get('browser', {}).get('extensionRelay', {})

    def test_native_updates_default_only_at_customer_onboarding(self):
        expected = {'checkOnStart': True, 'auto': {'enabled': True}}
        self.assertEqual(self.want(TOKEN, new_box=True)['update'], expected)
        self.assertEqual(self.want(TOKEN, pending=True)['update'], expected)
        for saved in (TOKEN, PROXY):
            self.assertNotIn('update', self.want(saved))
        for profile in ('team', 'maintenance'):
            self.assertNotIn('update', self.want(TOKEN, new_box=True, openclaw_gateway_profile=profile))
        self.assertNotIn('update', self.want(TOKEN, pending=True, openclaw_gateway_archive_action='archive-restore'))
        self.assertNotIn('update', self.want(TOKEN, pending=True, openclaw_gateway_imported_agent={'content': 'bWFpbg=='}))

    def test_native_updates_keep_customer_preferences(self):
        choices = {'checkOnStart': False, 'auto': {'enabled': False}, 'channel': 'beta'}
        self.assertEqual(self.want({**TOKEN, 'update': choices}, pending=True)['update'], choices)
        self.assertEqual(self.want({**PROXY, 'update': choices})['update'], choices)
        configured = self.want(TOKEN, new_box=True, openclaw_gateway_update_channel='beta')
        self.assertEqual(configured['update']['channel'], 'beta')
        self.assertIs(configured['update']['auto']['enabled'], True)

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
        # Reef, 26 Nov 2026: active but disabled, Proactive check off after ten failures.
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
        tasks = yaml.safe_load((ROLE / 'tasks/service-account.yml').read_text())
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


class FirstInstallVersion(unittest.TestCase):
    def run_selection(self, *, existing=False, include_override=True):
        root = Path(tempfile.mkdtemp(prefix='first-version-'))
        self.addCleanup(shutil.rmtree, root)
        repo = ROLE.parents[2]
        plays = root / 'ansible/playbooks'
        plays.mkdir(parents=True)
        (root / 'customers').mkdir()
        ids = ('c0test', 'c11111', 'c0tesx')
        for box in ids:
            (root / 'customers' / (box + '.yaml')).write_text(yaml.safe_dump({'id': box, 'login': 'arcforge'}))
        if include_override:
            (plays / 'host_vars').mkdir()
            shutil.copyfile(repo / 'ansible/playbooks/host_vars/prod-gw-c0test-01.yml',
                            plays / 'host_vars/prod-gw-c0test-01.yml')
        # Only the process/privilege boundary is replaced. Production argv and
        # the installed-runtime guard remain unchanged.
        install = next(t for t in yaml.safe_load((ROLE / 'tasks/openclaw.yml').read_text())
                       if t.get('name') == 'Install OpenClaw, first time only')
        install.pop('become')
        install.pop('become_user')
        cache = root / 'cache'
        cache.mkdir()
        (cache / 'install.sh').write_text('printf "%s\\n" "$@" > "$RECORD"\n')
        probe = root / 'roles/probe'
        (probe / 'defaults').mkdir(parents=True)
        (probe / 'tasks').mkdir()
        shutil.copyfile(ROLE / 'defaults/main.yml', probe / 'defaults/main.yml')
        (probe / 'tasks/main.yml').write_text(yaml.safe_dump([install]))
        playbook = plays / 'proof.yml'
        playbook.write_text(yaml.safe_dump([
            {'hosts': 'localhost', 'connection': 'local', 'gather_facts': False,
             'tasks': [{'ansible.builtin.import_tasks': str(repo / 'ansible/playbooks/tasks/customer-gateway-hosts.yml')}]},
            {'hosts': 'customer_gateways', 'connection': 'local', 'gather_facts': False,
             'vars': {'ansible_become': False, 'ansible_connection': 'local',
                      'openclaw_gateway_found': {'rc': 0 if existing else 1},
                      'openclaw_gateway_home': str(root), 'openclaw_gateway_cache_dir': str(cache),
                      'openclaw_gateway_env': {'RECORD': str(root) + '/{{ inventory_hostname }}.args'}},
             'roles': ['probe']}]))
        config = root / 'ansible.cfg'
        config.write_text('[defaults]\n')
        env = {**os.environ, 'ANSIBLE_CONFIG': str(config), 'ANSIBLE_ROLES_PATH': str(root / 'roles'),
               'ANSIBLE_HOME': str(root / 'ansible-home'), 'ANSIBLE_LOG_PATH': str(root / 'ansible.log'),
               'ANSIBLE_LOCAL_TEMP': str(root / 'controller-tmp'),
               'ANSIBLE_REMOTE_TEMP': str(root / 'remote-tmp'), 'ANSIBLE_REMOTE_TMP': str(root / 'remote-tmp'),
               'ANSIBLE_NOCOLOR': '1', 'ANSIBLE_LOCALHOST_WARNING': 'false'}
        run = subprocess.run(['ansible-playbook', '-i', 'localhost,', str(playbook)],
                             env=env, text=True, capture_output=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        return {box: (root / ('prod-gw-' + box + '-01.args')).read_text().splitlines()
                for box in ids if (root / ('prod-gw-' + box + '-01.args')).exists()}

    def test_only_c0test_selects_the_verified_stock_release(self):
        selected = self.run_selection()
        for box, argv in selected.items():
            self.assertEqual(argv, ['--no-onboard', '--no-prompt', '--version',
                                    '2026.12.2' if box == 'c0test' else DEFAULTS['openclaw_gateway_version'],
                                    '--verify'])
        self.assertEqual(set(selected), {'c0test', 'c11111', 'c0tesx'})

    def test_without_the_host_setting_c0test_uses_the_shared_pin(self):
        selected = self.run_selection(include_override=False)
        self.assertEqual(selected['c0test'][3], DEFAULTS['openclaw_gateway_version'])

    def test_an_existing_runtime_never_calls_the_installer(self):
        self.assertEqual(self.run_selection(existing=True), {})


if __name__ == '__main__':
    unittest.main()
