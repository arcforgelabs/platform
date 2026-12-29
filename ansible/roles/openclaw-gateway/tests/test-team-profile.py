#!/usr/bin/env python3
"""Pinned Ansible admission and mount refusal; no host mutation or service."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template

ROLE = Path(__file__).resolve().parents[1]
IDENTITY = {'agent_id': 'roboforge', 'agent_name': 'RoboForge',
            'hostname': 'team.arcforge.space', 'widget_hostname': 'synthetic-team-widgets.arcforge.space',
            'backup_bucket': 'arcforge-team-backups', 'staff': {'emails': ['admin@arcforge.au']},
            'support_email': 'admin@arcforge.au'}


class TeamProfile(unittest.TestCase):
    def test_team_render_uses_stock_worktree_root_and_notes_only_internal_policy(self):
        values = yaml.safe_load((ROLE / 'defaults/main.yml').read_text()) | yaml.safe_load((ROLE / 'tests/recommended-setup-vars.yml').read_text()) | {
            'openclaw_gateway_profile': 'team', 'openclaw_gateway_identity': IDENTITY,
            'openclaw_gateway_hostname': IDENTITY['hostname'],
            'openclaw_gateway_widget_hostname': IDENTITY['widget_hostname'],
            'openclaw_gateway_agent_id': 'roboforge', 'openclaw_gateway_update_channel': 'dev',
            'openclaw_gateway_has_openai_key': True,
        }
        config = json.loads(Templar(loader=DataLoader(), variables=values).template(trust_as_template((ROLE / 'templates/recommended-setup.json.j2').read_text())))
        self.assertEqual(config['gateway']['publicOrigin'], 'https://team.arcforge.space')
        self.assertEqual(config['mcp']['apps']['sandboxOrigin'], 'https://synthetic-team-widgets.arcforge.space')
        # The tunnel sends the widget name to 18790 (tofu/modules/gateway-edge).
        self.assertEqual(config['mcp']['apps']['sandboxPort'], 18790)
        self.assertEqual(config['worktreeRoot'], '/srv/openclaw-worktrees')
        self.assertEqual(config['update']['channel'], 'dev')
        self.assertEqual(config['plugins']['slots'], {'contextEngine': 'lossless-claw', 'memory': 'knowledge'})
        self.assertEqual(config['memory']['search'], {'sources': ['memory'], 'rememberAcrossConversations': False})
        self.assertEqual(config['gateway']['roles']['default'], 'unassigned')
        self.assertEqual(config['gateway']['roles']['definitions']['member']['agents'], ['roboforge'])
        self.assertNotIn('assignments', config['gateway']['roles'])
        self.assertEqual(config['agents']['defaults']['sandbox']['docker'], {
            'network': 'arc-sandbox-web', 'image': values['openclaw_gateway_sandbox_image'],
        })

    def test_image_check_uses_configured_image_and_refuses_missing_image(self):
        tasks = yaml.safe_load((ROLE / 'tasks/checks.yml').read_text())
        first = next(i for i, task in enumerate(tasks)
                     if task['name'] == 'Read the sandbox image the agent uses')
        checks = tasks[first:first + 2]
        with tempfile.TemporaryDirectory(prefix='sandbox-image-') as tmp:
            root = Path(tmp)
            cli = root / 'openclaw'
            cli.write_text('#!' + sys.executable + '\n' +
                "import sys\nassert sys.argv[1:] == ['config', 'get', 'agents.defaults.sandbox.docker.image']\n" +
                "print('  example/sandbox:configured  ')\n")
            docker = root / 'docker'
            docker.write_text('#!' + sys.executable + '\n' +
                "import os, sys\nfrom pathlib import Path\n" +
                "assert sys.argv[1:] == ['image', 'inspect', '--format', '{{.Id}}', 'example/sandbox:configured']\n" +
                "Path(os.environ['IMAGE_SEEN']).touch()\n" +
                "sys.exit(0 if os.environ['IMAGE_PRESENT'] == 'yes' else 1)\n")
            cli.chmod(0o700)
            docker.chmod(0o700)
            plays = []
            for present in ['yes', 'no']:
                seen = root / (present + '.seen')
                plays.append({'hosts': 'localhost', 'connection': 'local', 'gather_facts': False,
                    'vars': {'ansible_become': False, 'openclaw_gateway_user': os.environ.get('USER', 'deploy'),
                             'openclaw_gateway_cli': [str(cli)], 'openclaw_gateway_env': {}},
                    'environment': {'PATH': str(root) + ':' + os.environ['PATH'],
                                    'IMAGE_PRESENT': present, 'IMAGE_SEEN': str(seen)},
                    'tasks': [{'ansible.builtin.set_fact': {'refused': False}},
                              {'block': checks, 'rescue': [{'ansible.builtin.set_fact': {'refused': True}}]},
                              {'ansible.builtin.assert': {'that': 'refused == ' + ('false' if present == 'yes' else 'true')}}]})
            play = root / 'checks.json'
            play.write_text(json.dumps(plays))
            result = subprocess.run([shutil.which('ansible-playbook'), '-i', 'localhost,', str(play)],
                capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((root / 'yes.seen').exists())
            self.assertTrue((root / 'no.seen').exists())

    def test_startup_guard_waits_beside_the_stock_unit_and_has_no_home_fallback(self):
        import configparser
        tasks = yaml.safe_load((ROLE/'tasks/team-service.yml').read_text())
        copy = next(task['ansible.builtin.copy'] for task in tasks if 'ansible.builtin.copy' in task)
        unit = configparser.ConfigParser();unit.read_string(Templar(loader=DataLoader(), variables={'openclaw_gateway_home': '/home/openclaw'}).template(trust_as_template(copy['content'])))
        self.assertEqual(unit['Service']['MemoryHigh'], '20G')
        self.assertEqual(unit['Service']['MemoryMax'], '24G')
        self.assertEqual(unit['Service']['MemorySwapMax'], '1G')
        self.assertEqual(unit['Service']['Environment'], '"TMPDIR=/home/openclaw/tmp"')
        # platform#1739: stock OpenClaw admits only drop-ins it owns beside its unit
        # before the first service install; a root-owned /etc drop-in stops onboarding.
        self.assertEqual(copy['dest'], '{{ openclaw_gateway_home }}/.config/systemd/user/openclaw-gateway.service.d/20-team-storage.conf')
        self.assertEqual(copy['owner'], '{{ openclaw_gateway_user }}')
        self.assertEqual(copy['mode'], '0644')
        old = next(task['ansible.builtin.file'] for task in tasks
                   if task.get('ansible.builtin.file', {}).get('state') == 'absent')
        self.assertEqual(old['path'], '/etc/systemd/user/openclaw-gateway.service.d')
        names = [task['name'] for task in tasks]
        self.assertLess(names.index('Refuse service starts without the real Btrfs worktree mount'),
                        names.index('Remove the old root-owned team drop-in'))
        self.assertEqual(unit['Unit']['ConditionPathIsMountPoint'], '/srv/openclaw-worktrees')
        self.assertEqual(unit['Service']['ExecStartPre'], '/usr/bin/findmnt --noheadings --mountpoint /srv/openclaw-worktrees --types btrfs')

    def test_actual_preflight_refuses_wrong_identity_and_missing_or_wrong_mount_before_mutation(self):
        cases = [('valid', True), ('wrong-host', False), ('wrong-agent', False), ('missing', False),
                 ('same-device', False), ('wrong-fs', False), ('atime', False), ('low-space', False), ('root-low-space', False), ('tmp-other-fs', False),
                 ('beta-channel', False), ('moving-source', False), ('old-ui', False), ('old-widget', False), ('same-origin', False), ('malformed-widget', False)]
        with tempfile.TemporaryDirectory(prefix='team-preflight-') as tmp:
            root = Path(tmp);bin_dir = root/'bin';bin_dir.mkdir()
            secret = root/'secret.json';secret.write_text(json.dumps(dict(tunnel_token='SYNTHETIC', r2_access_key_id='SYNTHETIC', r2_secret_access_key='SYNTHETIC', backup_passphrase='SYNTHETIC')))
            fixture = bin_dir/'findmnt'
            fixture.write_text('#!' + sys.executable + '\n' + '''import json, os, sys
mode = os.environ['TEAM_FIXTURE']
target = sys.argv[sys.argv.index('--mountpoint' if '--mountpoint' in sys.argv else '--target') + 1]
is_root = target in ['/', '/home']
if not is_root and mode == 'missing': sys.exit(1)
fs = {'target': target, 'source': '/dev/md0' if is_root else '/dev/md1',
      'fstype': 'ext4' if is_root or mode == 'wrong-fs' else 'btrfs',
      'options': 'rw' if mode == 'atime' else 'rw,noatime',
      'maj:min': '9:2' if target == '/home' and mode == 'tmp-other-fs' else '9:0' if is_root or mode == 'same-device' else '9:1',
      'avail': 1 if mode == 'low-space' or (is_root and mode == 'root-low-space') else 68719476736}
print(json.dumps({'filesystems': [fs]}))
''')
            fixture.chmod(0o700)
            plays = []
            defaults = yaml.safe_load((ROLE/'defaults/main.yml').read_text())
            for mode, accepted in cases:
                changes = {'wrong-agent': {'agent_id': 'aegis'},
                           'old-ui': {'hostname': 'team.arcforge.au'},
                           'old-widget': {'widget_hostname': 'widgets.arcforge.au'},
                           'same-origin': {'widget_hostname': 'team.arcforge.space'},
                           'malformed-widget': {'widget_hostname': '-widgets.arcforge.space'}}
                identity = IDENTITY | changes.get(mode, {})
                values = defaults | {'ansible_distribution': 'Ubuntu', 'ansible_distribution_release': 'resolute',
                    'inventory_hostname': 'prod-arc-haven' if mode == 'wrong-host' else 'prod-arc-haven-02',
                    'openclaw_gateway_profile': 'team', 'openclaw_gateway_internal': identity,
                    'openclaw_gateway_version': '2026.11.1',
                    'openclaw_gateway_source_revision': 'main' if mode == 'moving-source' else 'a' * 40,
                    'openclaw_gateway_update_channel': 'beta' if mode == 'beta-channel' else 'dev',
                    'openclaw_gateway_controller_secrets': str(secret)}
                plays.append({'hosts': 'localhost', 'connection': 'local', 'gather_facts': False, 'vars': values,
                    'environment': {'PATH': str(bin_dir) + ':' + os.environ['PATH'], 'TEAM_FIXTURE': mode},
                    'tasks': [
                        {'ansible.builtin.set_fact': {'refused': False, 'mutation_reached': False}},
                        {'block': [{'ansible.builtin.include_tasks': str(ROLE/'tasks/preflight.yml')},
                                   {'ansible.builtin.set_fact': {'mutation_reached': True}}],
                         'rescue': [{'ansible.builtin.set_fact': {'refused': True}}]},
                        {'ansible.builtin.assert': {'that': ['refused == ' + ('false' if accepted else 'true'),
                                                            'mutation_reached == ' + ('true' if accepted else 'false')]}}
                    ]})
            play = root/'plays.json';play.write_text(json.dumps(plays))
            result = subprocess.run([shutil.which('ansible-playbook'), '-i', 'localhost,', str(play)],
                capture_output=True, text=True, timeout=60, env=dict(os.environ, ANSIBLE_NOCOLOR='1'))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertNotIn('SYNTHETIC', result.stdout + result.stderr)

    def test_source_mismatch_cannot_reach_runtime_or_onboarding(self):
        # Real Git + actual Ansible activation; never start a Gateway or use HOME state.
        with tempfile.TemporaryDirectory(prefix='team-source-') as tmp:
            root = Path(tmp); source = root/'openclaw'; source.mkdir()
            def git(*args):
                return subprocess.check_output(['git', '-C', str(source), *args], text=True).strip()
            git('init', '-q'); git('config', 'user.name', 'Synthetic'); git('config', 'user.email', 'test@example.invalid')
            git('remote', 'add', 'origin', 'https://github.com/openclaw/openclaw.git')
            tracked = source/'tracked'; tracked.write_text('original')
            git('add', '.'); git('commit', '-qm', 'synthetic source')
            revision = git('rev-parse', 'HEAD')
            runtime = root/'runtime.py'
            runtime.write_text("import os,sys\nfrom pathlib import Path\nPath(os.environ['RUNTIME_MARKER']).touch()\nif '--version' in sys.argv: print('OpenClaw 2026.11.1');sys.exit(0)\nsys.exit(1)\n")
            for mode in ['valid', 'wrong-head', 'wrong-origin', 'dirty', 'absent']:
                with self.subTest(mode=mode):
                    tracked.write_text('changed' if mode == 'dirty' else 'original')
                    git('remote', 'set-url', 'origin', 'https://example.invalid/fork.git' if mode == 'wrong-origin' else 'https://github.com/openclaw/openclaw.git')
                    marker = root/(mode + '.marker')
                    values = {'openclaw_gateway_profile': 'team', 'openclaw_gateway_version': '2026.11.1',
                        'openclaw_gateway_source_dir': str(root/'absent' if mode == 'absent' else source),
                        'openclaw_gateway_source_revision': '0'*40 if mode == 'wrong-head' else revision,
                        'openclaw_gateway_user': os.environ.get('USER', 'deploy'), 'ansible_become': False,
                        'openclaw_gateway_home': str(root), 'openclaw_gateway_identity': {'agent_name': 'RoboForge'},
                        'openclaw_gateway_cli': [sys.executable, str(runtime)],
                        'openclaw_gateway_env': {'HOME': str(root), 'RUNTIME_MARKER': str(marker)}}
                    play = root/'activation.json'
                    play.write_text(json.dumps([{'hosts': 'localhost', 'gather_facts': False, 'connection': 'local',
                        'vars': values, 'tasks': [{'ansible.builtin.import_tasks': str(ROLE/'tasks/activate.yml')}]}]))
                    result = subprocess.run([shutil.which('ansible-playbook'), '-i', 'localhost,', str(play)],
                        capture_output=True, text=True, timeout=20)
                    self.assertNotEqual(result.returncode, 0)  # valid fixture stops at onboarding, before Docker
                    self.assertEqual(marker.exists(), mode == 'valid', result.stdout + result.stderr)

    def test_all_team_consumers_use_pinned_source_with_conflicting_path_package(self):
        # Real Ansible + Git + Node/Python subprocesses, with only upstream CLI
        # responses simulated. No Gateway, credentials, R2 or host mutation.
        spec = importlib.util.spec_from_file_location('restore_fixture', ROLE/'tests/test-restore-test.py')
        fixture = importlib.util.module_from_spec(spec); spec.loader.exec_module(fixture)
        with tempfile.TemporaryDirectory(prefix='team-runtime-') as tmp:
            root = Path(tmp); home = root/'home'; state = home/'.openclaw'; state.mkdir(parents=True)
            source = home/'openclaw'; (source/'dist').mkdir(parents=True)
            seen = root/'seen'; seen.mkdir(); bin_dir = root/'bin'; bin_dir.mkdir()
            profiles = [{'id': 'gateway-owner', 'emails': []},
                        {'id': 'samuel', 'emails': IDENTITY['staff']['emails'], 'role': 'unassigned'}]
            (seen/'profiles.json').write_text(json.dumps(profiles))
            (state/'openclaw.json').write_text(json.dumps({'agents': {'entries': {'roboforge': {}}},
                'gateway': {'mode': 'local', 'bind': 'loopback', 'roles': {'default': 'unassigned'},
                'auth': {'trustedProxy': {'allowUsers': IDENTITY['staff']['emails']}}}}))
            keys = home/'.arcforge'; keys.mkdir(); (keys/'secrets.json').write_text(json.dumps({'gateway': {'password': 'SYNTHETIC'}}))
            program = fixture.FAKE.replace('sys.exit(9)', """
if a == ['--version']:
    print('OpenClaw 2026.11.1'); sys.exit(0)
if a[:1] == ['storage'] or a[:2] in (['backup', 'enable'], ['backup', 'disable']):
    log(*a); sys.exit(0)
if a[:2] == ['gateway', 'call']:
    log(*a[:3]); path = seen + '/profiles.json'; profiles = json.load(open(path))
    if a[2] == 'users.setRole':
        params = json.loads(a[a.index('--params') + 1])
        person = next(p for p in profiles if p['id'] == params['profileId'])
        person['role'] = params['role']; json.dump(profiles, open(path, 'w'))
        print(json.dumps({'profile': person}))
    else: print(json.dumps({'profiles': profiles}))
    sys.exit(0)
sys.exit(9)
""")
            runtime = source/'runtime.py'; runtime.write_text(program)
            entry = source/'dist/entry.js'
            entry.write_text("const {spawnSync}=require('node:child_process');" +
                "const r=spawnSync(" + json.dumps(sys.executable) + ",[" + json.dumps(str(runtime)) +
                ",...process.argv.slice(2)],{stdio:'inherit'});process.exit(r.status??1);")
            def git(*args):
                return subprocess.check_output(['git', '-C', str(source), *args], text=True).strip()
            git('init', '-q'); git('config', 'user.name', 'Synthetic'); git('config', 'user.email', 'test@example.invalid')
            git('remote', 'add', 'origin', 'https://github.com/openclaw/openclaw.git')
            git('add', '.'); git('commit', '-qm', 'synthetic pinned source')
            # A controlled login-shell boundary prevents reading the real user's
            # shell profiles, while executing the original shell command unchanged.
            shell = bin_dir/'bash'; shell.write_text('#!/bin/sh\nif [ "$1" = -lc ]; then shift; exec /bin/bash --noprofile --norc -c "$@"; fi\nexec /bin/bash --noprofile --norc "$@"\n'); shell.chmod(0o755)
            systemctl = bin_dir/'systemctl'
            systemctl.write_text('#!/bin/sh\ncase "$2" in *LoadState*) echo not-found;; *) echo inactive;; esac\n')
            systemctl.chmod(0o755)
            stale = bin_dir/'openclaw'
            stale.write_text('#!' + sys.executable + '\nfrom pathlib import Path\nPath(' + repr(str(seen/'stale-package')) + ').touch()\nraise SystemExit(93)\n'); stale.chmod(0o755)
            env = {'HOME': str(home), 'PATH': str(bin_dir)+':'+os.environ['PATH'],
                   'FAKE_HOME': str(home), 'FAKE_SEEN': str(seen), 'FAKE_AGENTS': '{"roboforge":{}}'}
            values = yaml.safe_load((ROLE/'defaults/main.yml').read_text()) | {
                'openclaw_gateway_profile': 'team', 'inventory_hostname': 'prod-arc-haven-02',
                'openclaw_gateway_internal': IDENTITY, 'openclaw_gateway_update_channel': 'dev',
                'openclaw_gateway_source_revision': git('rev-parse', 'HEAD'),
                'openclaw_gateway_home': str(home), 'openclaw_gateway_user': os.environ.get('USER', 'deploy'),
                'openclaw_gateway_env': env, 'ansible_become': False,
                'openclaw_gateway_restore_test': True, 'ansible_distribution': 'Ubuntu',
                'ansible_distribution_release': 'resolute'}
            staff = yaml.safe_load((ROLE/'tasks/staff-roles.yml').read_text())[-1]
            staff['ansible.builtin.command']['argv'][1] = str(ROLE/'files/provision-staff-roles.py')
            staff.pop('no_log', None)  # synthetic identity/credential only
            restore = next(t for t in yaml.safe_load((ROLE/'tasks/checks.yml').read_text())
                           if t['name'] == 'Restore the newest backup into a throwaway Gateway and check it')
            restore['ansible.builtin.command']['argv'][:1] = [sys.executable, str(ROLE/'files/restore-test.py')]
            restore['failed_when'] = 'openclaw_gateway_restore.rc != 0'
            operation = [{'ansible.builtin.import_tasks': str(ROLE/'tasks/backups.yml')}, staff, restore]
            wrapper = next(t for t in yaml.safe_load((ROLE/'tasks/activate.yml').read_text())
                           if t['name'] == 'Bind the team operator command to the checked source')
            wrapper['ansible.builtin.copy'].update(dest=str(root/'team-cli'))
            for key in ['owner', 'group']: wrapper['ansible.builtin.copy'].pop(key)
            tasks = [{'ansible.builtin.import_tasks': str(ROLE/'tasks/identity.yml')},
                     {'ansible.builtin.import_tasks': str(ROLE/'tasks/source-check.yml')}, wrapper,
                     {'ansible.builtin.command': {'argv': [str(root/'team-cli'), '--version']},
                      'environment': env}] + operation + operation
            play = root/'runtime.json'; play.write_text(json.dumps([{'hosts': 'localhost', 'gather_facts': False,
                'connection': 'local', 'vars': values, 'tasks': tasks}]))
            result = subprocess.run([shutil.which('ansible-playbook'), '-i', 'localhost,', str(play)],
                env={**os.environ, 'PATH': env['PATH']}, capture_output=True, text=True, timeout=75)
            self.assertFalse((seen/'stale-package').exists(), result.stdout + result.stderr)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            calls = (seen/'calls').read_text().splitlines()
            self.assertEqual(sum(c.startswith('backup enable ') for c in calls), 0)
            self.assertEqual(sum(c.startswith('backup create ') for c in calls), 2)
            self.assertEqual(sum(c.startswith('backup restore ') for c in calls), 2)
            self.assertEqual(sum(c.startswith('gateway call users.setRole') for c in calls), 1)
            self.assertFalse((state/'.arcforge-backup-enabled').exists())
            self.assertTrue((state/'.arcforge-backup-off').is_file())
            self.assertEqual(calls.count('backup disable --offsite'), 2)
            self.assertEqual(json.loads((seen/'profiles.json').read_text())[1]['role'], 'administrator')


if __name__ == '__main__':
    unittest.main()
