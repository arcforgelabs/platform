#!/usr/bin/env python3
"""Team configuration boundary and real Ansible fail-closed admission, no host writes."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[4]
ROLE = ROOT / 'ansible/roles/security-agent'


class TeamMonitoring(unittest.TestCase):
    def test_actual_ansible_refuses_missing_inputs_without_leaking_token(self):
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        profile = yaml.safe_load((ROOT / 'hosts/prod-arc-haven-02/gateway.yml').read_text())
        token = 'SYNTHETIC-TEAM-PUSH-SECRET'
        env_text = ('GRAFANA_PROM_URL=https://metrics.example.invalid/push\n'
                    'GRAFANA_PROM_USER=1\nGRAFANA_LOKI_URL=https://logs.example.invalid/push\n'
                    'GRAFANA_LOKI_USER=2\nGRAFANA_TOKEN=' + token + '\n')
        cases = [
            ('valid', env_text, {}, True),
            ('unregistered', None, {}, False),
            ('empty-token', env_text.replace(token, ''), {}, False),
            ('missing-user', env_text.replace('GRAFANA_PROM_USER=1\n', ''), {}, False),
            ('wrong-manager', env_text, {'security_agent_manager_host': 'absent'}, False),
            ('unreachable', env_text, {'security_agent_manager_fqdn': '127.0.0.2'}, False),
        ]
        with tempfile.TemporaryDirectory(prefix='team-monitoring-') as tmp, socket.socket() as listener:
            # Production's fixed 1514 is exercised on loopback only. A bind
            # collision is a setup failure, never evidence about the product.
            listener.bind(('127.0.0.1', 1514))
            listener.listen()
            root = Path(tmp); bin_dir = root / 'bin'; bin_dir.mkdir()
            output = root / 'output.json'
            fake = bin_dir / 'platform-tofu'
            fake.write_text('#!/bin/sh\n[ "$*" = "output tofu/grafana" ] || exit 99\ncat "$TEAM_TEST_OUTPUT"\n')
            fake.chmod(0o700)
            inventory = root / 'inventory.yml'
            inventory.write_text(yaml.safe_dump({'all': {'hosts': {
                'prod-arc-haven-02': {'ansible_connection': 'local'}, 'wazuh-1': {}}}}))
            for label, content, overrides, accepted in cases:
                with self.subTest(label=label):
                    output.write_text(json.dumps({'alloy_env': {'value': {} if content is None else {
                        'prod-arc-haven-02': content}}}))
                    variables = defaults | profile | {
                        'security_agent_platform_repo': str(ROOT),
                        'security_agent_manager_fqdn': '127.0.0.1',
                        'ansible_python_interpreter': shutil.which('python3'),
                    } | overrides
                    play = root / 'play.yml'
                    play.write_text(yaml.safe_dump([{'hosts': 'prod-arc-haven-02',
                        'gather_facts': False, 'vars': variables, 'tasks': [
                            {'ansible.builtin.import_tasks': str(ROLE / 'tasks/team-preflight.yml')},
                            {'ansible.builtin.debug': {'msg': 'MONITORING_ADMITTED'}},
                        ]}]))
                    result = subprocess.run([shutil.which('ansible-playbook'), '-i', str(inventory), str(play),
                        '--check', '--diff'], capture_output=True, text=True, timeout=15,
                        env=dict(os.environ, PATH=str(bin_dir) + ':' + os.environ['PATH'],
                                 TEAM_TEST_OUTPUT=str(output), ANSIBLE_NOCOLOR='1'))
                    log = result.stdout + result.stderr
                    self.assertEqual(result.returncode == 0, accepted, log)
                    self.assertEqual('MONITORING_ADMITTED' in log, accepted, log)
                    self.assertNotIn(token, log)
                    if label in ['unregistered', 'empty-token', 'missing-user']:
                        self.assertIn('no hand-placed or shared token fallback', log)
                    if label == 'wrong-manager':
                        self.assertIn('do not bypass enrollment', log)
                    if label == 'unreachable':
                        self.assertIn('Team cannot reach wazuh-1 TCP 1514', log)


    def test_actual_team_orchestration_preserves_storage_check_and_handler_order(self):
        # Actual Team play and admission owners; only package/service/Gateway
        # effect boundaries are doubles. This is not live service health proof.
        with tempfile.TemporaryDirectory(prefix='team-flow-') as tmp, socket.socket() as listener:
            listener.bind(('127.0.0.1', 1514)); listener.listen()
            root = Path(tmp); ansible = root / 'ansible'; plays = ansible / 'playbooks'
            plays.mkdir(parents=True); bin_dir = root / 'bin'; bin_dir.mkdir()
            gateway = ansible / 'roles/openclaw-gateway'; security = ansible / 'roles/security-agent'
            for role in [gateway, security]:
                (role / 'tasks').mkdir(parents=True); (role / 'defaults').mkdir()
                shutil.copyfile(ROOT / 'ansible/roles' / role.name / 'defaults/main.yml', role / 'defaults/main.yml')
            (security / 'handlers').mkdir()
            def save(path, data):
                path.write_text(yaml.safe_dump(data))
            save(gateway / 'tasks/preflight.yml', [{'ansible.builtin.import_tasks': str(ROOT / 'ansible/roles/openclaw-gateway/tasks/preflight.yml')}])
            save(gateway / 'tasks/main.yml', [
                {'ansible.builtin.import_tasks': 'preflight.yml'},
                {'ansible.builtin.stat': {'path': str(root / 'started')}, 'register': 'monitor_started'},
                {'ansible.builtin.assert': {'that': ['monitor_started.stat.exists']}, 'when': 'not ansible_check_mode'},
                {'ansible.builtin.fail': {'msg': 'GATEWAY_FIXTURE_FAILURE'}, 'when': 'not ansible_check_mode'},
            ])
            save(security / 'tasks/main.yml', [
                {'ansible.builtin.fail': {'msg': 'APPLY_ROLE_REACHED_IN_CHECK'}, 'when': 'ansible_check_mode'},
                {'ansible.builtin.copy': {'content': 'configured', 'dest': str(root / 'configured'), 'mode': '0600'}, 'notify': 'Restart alloy'},
            ])
            save(security / 'handlers/main.yml', [{'name': 'Restart alloy', 'ansible.builtin.copy': {
                'content': 'applied', 'dest': str(root / 'applied'), 'mode': '0600'}}])
            shutil.copyfile(ROLE / 'tasks/team-preflight.yml', security / 'tasks/team-preflight.yml')
            profile = root / 'hosts/prod-arc-haven-02'; profile.mkdir(parents=True)
            shutil.copyfile(ROOT / 'hosts/prod-arc-haven-02/gateway.yml', profile / 'gateway.yml')
            play = yaml.safe_load((ROOT / 'ansible/playbooks/team-gateway.yml').read_text())
            play[0].update(gather_facts=False, become=False)
            play[0]['environment'] = {'PATH': str(bin_dir) + ':' + os.environ['PATH']}
            # Replace only systemd's external effect, retaining its position,
            # loop, condition and the actual play's handler flush.
            for task in play[0].get('pre_tasks', []):
                if 'ansible.builtin.systemd_service' in task:
                    del task['ansible.builtin.systemd_service']
                    task['ansible.builtin.command'] = {'argv': [shutil.which('python3'), str(bin_dir / 'start-monitor')]}
            save(plays / 'team-gateway.yml', play)
            (bin_dir / 'start-monitor').write_text('from pathlib import Path\np=Path(' + repr(str(root)) +
                ')\nassert (p/"applied").exists(), "handler did not apply config"\n(p/"started").touch()\n')
            (bin_dir / 'findmnt').write_text('#!' + shutil.which('python3') + '\n' +
                'import json,os,sys\nt=sys.argv[sys.argv.index("--mountpoint" if "--mountpoint" in sys.argv else "--target")+1]\n' +
                'root=t!="/srv/openclaw-worktrees"\nprint(json.dumps({"filesystems":[{"target":"/" if root else t,' +
                '"source":"/dev/md0" if root else "/dev/md1","fstype":"ext4" if root else "btrfs",' +
                '"options":"rw,noatime","maj:min":"9:0" if root else "9:1",' +
                '"avail":1 if root and os.environ["TEAM_FLOW_MODE"]=="bad-storage" else 68719476736}]}))\n')
            (bin_dir / 'findmnt').chmod(0o700)
            (bin_dir / 'platform-tofu').write_text('#!/bin/sh\ncat "$TEAM_TEST_OUTPUT"\n')
            (bin_dir / 'platform-tofu').chmod(0o700)
            output = root / 'output.json'
            output.write_text(json.dumps({'alloy_env': {'value': {'prod-arc-haven-02':
                'GRAFANA_PROM_URL=https://m.invalid\nGRAFANA_PROM_USER=1\nGRAFANA_LOKI_URL=https://l.invalid\nGRAFANA_LOKI_USER=2\nGRAFANA_TOKEN=SYNTHETIC-FLOW-SECRET\n'}}}))
            secret = root / 'secrets.json'; secret.write_text(json.dumps(dict(
                tunnel_token='SYNTHETIC', r2_access_key_id='SYNTHETIC', r2_secret_access_key='SYNTHETIC', backup_passphrase='SYNTHETIC')))
            inventory = root / 'inventory.yml'
            save(inventory, {'all': {'children': {'team_gateway': {'hosts': {
                'prod-arc-haven-02': {'ansible_connection': 'local'}}}}, 'hosts': {'wazuh-1': {}}}})
            values = {'ansible_distribution': 'Ubuntu', 'ansible_distribution_release': 'resolute',
                'ansible_python_interpreter': shutil.which('python3'), 'security_agent_manager_fqdn': '127.0.0.1',
                'security_agent_platform_repo': str(ROOT), 'openclaw_gateway_controller_secrets': str(secret),
                'openclaw_gateway_internal': {'agent_id': 'roboforge', 'agent_name': 'RoboForge',
                    'hostname': 'team.arcforge.space', 'widget_hostname': 'team-widgets.arcforge.space',
                    'backup_bucket': 'arcforge-team-backups', 'staff': {'emails': ['admin@arcforge.au']}, 'support_email': 'admin@arcforge.au'}}
            for mode, check in [('bad-storage', False), ('valid-check', True), ('later-gateway-failure', False)]:
                with self.subTest(mode=mode):
                    cmd = [shutil.which('ansible-playbook'), '-i', str(inventory), str(plays / 'team-gateway.yml'), '--extra-vars', json.dumps(values)]
                    if check: cmd += ['--check', '--diff']
                    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30,
                        env=dict(os.environ, PATH=str(bin_dir) + ':' + os.environ['PATH'], TEAM_FLOW_MODE=mode,
                            TEAM_TEST_OUTPUT=str(output), ANSIBLE_ROLES_PATH=str(ansible / 'roles'), ANSIBLE_NOCOLOR='1'))
                    log = result.stdout + result.stderr
                    self.assertIn('Require the approved separate team filesystems', log)
                    self.assertNotIn('SYNTHETIC-FLOW-SECRET', log)
                    self.assertEqual(result.returncode == 0, check, log)
                    if mode == 'bad-storage': self.assertIn('Team storage is not ready', log)
                    if mode == 'later-gateway-failure': self.assertIn('GATEWAY_FIXTURE_FAILURE', log)
                    for marker in ['configured', 'applied', 'started']:
                        self.assertEqual((root / marker).exists(), mode == 'later-gateway-failure', log)


if __name__ == '__main__':
    unittest.main()
