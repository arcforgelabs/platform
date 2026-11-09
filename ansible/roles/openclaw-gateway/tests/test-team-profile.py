#!/usr/bin/env python3
"""Actual Ansible 2.17 admission and mount refusal; no host mutation or service."""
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
from ansible.template import Templar

ROLE = Path(__file__).resolve().parents[1]
IDENTITY = {'agent_id': 'roboforge', 'agent_name': 'RoboForge',
            'hostname': 'team.arcforge.space', 'widget_hostname': 'synthetic-team-widgets.arcforge.space',
            'backup_bucket': 'arcforge-team-backups', 'staff': {'emails': ['admin@arcforge.au']},
            'support_email': 'admin@arcforge.au'}


class TeamProfile(unittest.TestCase):
    def test_team_render_uses_stock_worktree_root_and_notes_only_internal_policy(self):
        values = yaml.safe_load((ROLE / 'defaults/main.yml').read_text()) | yaml.safe_load((ROLE / 'tests/golden-vars.yml').read_text()) | {
            'openclaw_gateway_profile': 'team', 'openclaw_gateway_identity': IDENTITY,
            'openclaw_gateway_hostname': IDENTITY['hostname'],
            'openclaw_gateway_widget_hostname': IDENTITY['widget_hostname'],
            'openclaw_gateway_agent_id': 'roboforge', 'openclaw_gateway_update_channel': 'dev',
            'openclaw_gateway_has_openai_key': True,
        }
        config = json.loads(Templar(loader=DataLoader(), variables=values).template((ROLE / 'templates/golden.json.j2').read_text()))
        self.assertEqual(config['gateway']['publicOrigin'], 'https://team.arcforge.space')
        self.assertEqual(config['mcp']['apps']['sandboxOrigin'], 'https://synthetic-team-widgets.arcforge.space')
        self.assertEqual(config['worktreeRoot'], '/srv/openclaw-worktrees')
        self.assertEqual(config['update']['channel'], 'dev')
        self.assertEqual(config['plugins']['slots'], {'contextEngine': 'lossless-claw', 'memory': 'knowledge'})
        self.assertEqual(config['memory']['search'], {'sources': ['memory'], 'rememberAcrossConversations': False})
        self.assertEqual(config['gateway']['roles']['default'], 'unassigned')
        self.assertEqual(config['gateway']['roles']['definitions']['member']['agents'], ['roboforge'])
        self.assertNotIn('assignments', config['gateway']['roles'])
        self.assertEqual(config['agents']['defaults']['sandbox']['docker']['network'], 'none')

    def test_startup_guard_is_root_owned_and_has_no_home_fallback(self):
        import configparser
        tasks = yaml.safe_load((ROLE/'tasks/team-service.yml').read_text())
        copy = next(task['ansible.builtin.copy'] for task in tasks if 'ansible.builtin.copy' in task)
        unit = configparser.ConfigParser();unit.read_string(Templar(loader=DataLoader(), variables={'openclaw_gateway_home': '/home/openclaw'}).template(copy['content']))
        self.assertEqual(unit['Service']['MemoryHigh'], '20G')
        self.assertEqual(unit['Service']['MemoryMax'], '24G')
        self.assertEqual(unit['Service']['MemorySwapMax'], '1G')
        self.assertEqual(unit['Service']['Environment'], '"TMPDIR=/home/openclaw/tmp"')
        self.assertEqual(copy['owner'], 'root')
        self.assertEqual(copy['mode'], '0644')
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


if __name__ == '__main__':
    unittest.main()
