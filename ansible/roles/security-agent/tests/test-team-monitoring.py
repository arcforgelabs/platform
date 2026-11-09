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
    def test_team_entrypoint_uses_existing_owner_before_gateway(self):
        # Static configuration is the public interface here: a play can be
        # valid YAML and still omit all security monitoring, as the base did.
        play = yaml.safe_load((ROOT / 'ansible/playbooks/team-gateway.yml').read_text())[0]
        self.assertEqual(play['hosts'], 'team_gateway')
        self.assertIn('security-agent', play['roles'])
        self.assertLess(play['roles'].index('security-agent'), play['roles'].index('openclaw-gateway'))
        imports = [task.get('ansible.builtin.import_tasks') for task in play['pre_tasks']]
        self.assertIn('../roles/security-agent/tasks/team-preflight.yml', imports)
        preflight = yaml.safe_load((ROLE / 'tasks/team-preflight.yml').read_text())
        route = next(task for task in preflight if 'ansible.builtin.wait_for' in task)
        self.assertIs(route['check_mode'], False)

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


if __name__ == '__main__':
    unittest.main()
