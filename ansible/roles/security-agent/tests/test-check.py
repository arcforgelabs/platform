#!/usr/bin/env python3
"""Prove safe Grafana diagnostics with real Ansible and synthetic output only."""
import json
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

ROLE = Path(__file__).resolve().parents[1]
ROOT = ROLE.parents[2]
loader = importlib.machinery.SourceFileLoader("platform_wazuh", str(ROOT / "ansible/roles/gateway-runner/files/platform-wazuh"))
wrapper = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(wrapper)


class CheckTests(unittest.TestCase):
    def test_grafana_read_runs_in_check_mode_and_hides_secret_output(self):
        tasks = [task for task in yaml.safe_load((ROLE / 'tasks/main.yml').read_text())
                 if 'Grafana' in task.get('name', '') and any(
                     action in task for action in ('ansible.builtin.command', 'ansible.builtin.assert', 'ansible.builtin.set_fact'))]
        argv = ['manager', 'a' * 40, '--check']
        wrapper.parse(argv)
        sentinel = 'SYNTHETIC_NEVER_LOG_THIS'
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / 'ansible.cfg'
            config.write_text('[defaults]\ninventory = ' + str(root / 'inventory') + '\n')
            tool = root / 'platform-tofu'
            data = json.dumps({'alloy_env': {'value': {'wazuh-1': 'GRAFANA_TOKEN=' + sentinel}}})
            tool.write_text('#!/usr/bin/python3\nimport os, sys\n'
                            'assert sys.argv[1:] == ["output", "tofu/grafana"]\n'
                            f'print({data!r})\n'
                            'sys.exit(int(os.environ.get("SYNTHETIC_EXIT", "0")))\n')
            tool.chmod(0o755)
            (root / 'playbooks').mkdir()
            play = root / 'playbooks/security-monitoring.yml'
            play.write_text(yaml.safe_dump([{'hosts': 'wazuh-1', 'gather_facts': False,
                'vars': {'security_agent_platform_repo': directory, 'security_agent_grafana_token_from_tofu': True},
                'tasks': tasks}]))
            inventory = root / 'inventory'
            inventory.write_text('wazuh-1 ansible_connection=local\n')
            for code in (0, 7):
                env = {**os.environ, 'PATH': directory + ':' + os.environ['PATH'], 'SYNTHETIC_EXIT': str(code),
                       'ANSIBLE_CONFIG': str(config), 'ANSIBLE_NOCOLOR': '1'}
                run = subprocess.run(wrapper.playbook(argv), cwd=root,
                                     env=env, capture_output=True, text=True)
                output = run.stdout + run.stderr
                self.assertNotIn(sentinel, output)
                if code == 0:
                    self.assertEqual(run.returncode, 0, output)
                else:
                    self.assertNotEqual(run.returncode, 0, output)
                    self.assertRegex(output, r'(returned|exit) 7')


if __name__ == '__main__':
    unittest.main()
