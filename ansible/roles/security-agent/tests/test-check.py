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


class UncheckedStepsTests(unittest.TestCase):
    """An unchecked step never shows as "no change" (Deploy for ClawRouter, 25 Nov 2026)."""

    def run_check(self, packages, wazuh=True, check=True):
        task = next(t for t in yaml.safe_load((ROLE / 'tasks/main.yml').read_text())
                    if t.get('name') == 'Report the steps this dry run could not check as changes')
        with tempfile.TemporaryDirectory() as directory:
            play = Path(directory) / 'play.yml'
            play.write_text(yaml.safe_dump([{'hosts': 'localhost', 'gather_facts': False, 'connection': 'local',
                'vars': {'security_agent_wazuh': wazuh},
                'pre_tasks': [{'ansible.builtin.set_fact': {'ansible_facts': {'packages': {p: [] for p in packages}}},
                               'check_mode': False}] if packages is not None else [],
                'tasks': [task]}]))
            env = {**os.environ, 'ANSIBLE_NOCOLOR': '1', 'ANSIBLE_LOCALHOST_WARNING': 'False',
                   'ANSIBLE_INVENTORY_UNPARSED_WARNING': 'False'}
            run = subprocess.run(['ansible-playbook', *(['--check'] if check else []), '-i', 'localhost,', str(play)],
                                 env=env, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        return run.stdout

    def test_a_missing_package_reads_as_a_change(self):
        out = self.run_check([])
        self.assertRegex(out, r'changed=1 ')
        self.assertIn('Not checked by this dry run: alloy is not installed', out)
        self.assertIn('Not checked by this dry run: wazuh-agent is not installed', out)
        self.assertRegex(self.run_check(['wazuh-agent']), r'changed=1 ')
        self.assertNotIn('wazuh-agent is not installed', self.run_check([], wazuh=False))

    def test_a_complete_preview_with_no_change_stays_unchanged(self):
        self.assertRegex(self.run_check(['alloy', 'wazuh-agent']), r'changed=0 ')

    def test_apply_has_no_package_facts_and_skips_the_report(self):
        self.assertRegex(self.run_check(None, check=False), r'changed=0 ')


class WazuhDbHasAgentTests(unittest.TestCase):
    """#1157: the role restarts the manager only when global.db lacks the agent."""

    def run_script(self, *args):
        return subprocess.run(['python3', '-I', str(ROLE / 'files/wazuh-db-has-agent.py'), *args],
                              capture_output=True, text=True)

    def test_answers_in_not_in_and_unreadable(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / 'global.db'
            con = sqlite3.connect(db)
            con.execute('CREATE TABLE agent (id INTEGER PRIMARY KEY, name TEXT)')
            con.executemany('INSERT INTO agent VALUES (?, ?)',
                            [(0, 'wazuh-1'), (6, 'prod-forge-openbao-2')])
            con.commit()
            con.close()
            found = self.run_script('prod-forge-openbao-2', str(db))
            self.assertEqual((found.returncode, found.stdout), (0, 'prod-forge-openbao-2: in wazuh-db\n'))
            missing = self.run_script('prod-forge-openbao-3', str(db))
            self.assertEqual((missing.returncode, missing.stdout), (1, 'prod-forge-openbao-3: NOT in wazuh-db\n'))
            # Agent 000 is the manager itself, never a sign that a key synced.
            self.assertEqual(self.run_script('wazuh-1', str(db)).returncode, 1)
            self.assertEqual(self.run_script('x', str(Path(directory) / 'absent.db')).returncode, 2)
            self.assertEqual(self.run_script().returncode, 2)
            before = db.stat().st_mtime_ns
            self.run_script('prod-forge-openbao-2', str(db))
            self.assertEqual(db.stat().st_mtime_ns, before)

    def test_role_restarts_the_manager_only_for_a_missing_agent(self):
        def flat(items):
            for task in items:
                yield task
                yield from flat(task.get('block', []))
        tasks = {task.get('name'): task for task in flat(yaml.safe_load((ROLE / 'tasks/main.yml').read_text()))}
        check = tasks['Check that wazuh-db on wazuh-1 knows this agent']
        self.assertEqual(check['failed_when'], 'security_agent_in_wdb.rc not in [0, 1]')
        self.assertFalse(check['check_mode'])
        restart = tasks['Restart the Wazuh manager so wazuh-db loads the new key']
        self.assertIn('security_agent_in_wdb.rc == 1', restart['when'])
        self.assertIn('not ansible_check_mode', restart['when'])
        self.assertEqual(restart['ansible.builtin.systemd_service']['name'], 'wazuh-manager')


class BoxStatusTests(unittest.TestCase):
    """A managed customer box sends the console's two status series only."""

    def test_status_file_sends_two_series_and_no_logs(self):
        text = (ROLE / 'files/alloy/status.alloy').read_text()
        self.assertNotIn('loki.', text)
        self.assertNotIn('prometheus.exporter.unix', text)
        self.assertIn('regex         = "up|probe_success"', text)
        self.assertIn('replacement  = "alloy-status"', text)
        self.assertIn('http://127.0.0.1:18789/healthz', text)

    def test_a_status_box_gets_only_the_status_file_and_needs_the_customer_yes(self):
        tasks = yaml.safe_load((ROLE / 'tasks/alloy.yml').read_text())
        pick = next(t for t in tasks if t['name'] == "Pick this host's Alloy files")
        self.assertIn("['status'] + (['box-stats'] if security_agent_box_stats | bool else []) if security_agent_status_only",
                      pick['ansible.builtin.set_fact']['security_agent_alloy_files'])
        journal = next(t for t in tasks if t['name'] == 'Alloy reads the journal and auth logs')
        self.assertEqual(journal['when'], 'not security_agent_status_only | bool')

        plays = yaml.safe_load((ROOT / 'ansible/playbooks/openclaw-gateway.yml').read_text())
        play = next(p for p in plays if p['name'] == 'Box status for the console')
        self.assertIn('box_status | default(true) is sameas true', play['vars']['security_agent_customer_approved'])
        self.assertFalse(play['vars']['security_agent_wazuh'])
        agents = [task for task in play['tasks']
                  if task.get('ansible.builtin.include_role', {}).get('name') == 'security-agent']
        self.assertEqual([task.get('when') for task in agents], ['security_agent_customer_approved | bool'])
        self.assertIn('box_stats | default(true) is sameas true', play['vars']['security_agent_box_stats'])

    def test_box_stats_take_metrics_on_loopback_only_with_a_closed_label_set(self):
        # Privacy and the bill (#1543): no logs or traces pipeline, the
        # receiver on loopback, no resource or scope labels, and only these
        # label names leave the box, so the series count is fixed here.
        text = (ROLE / 'files/alloy/box-stats.alloy').read_text()
        self.assertNotIn('loki.', text)
        self.assertNotIn('traces =', text)
        self.assertNotIn('logs =', text)
        self.assertIn('endpoint = "127.0.0.1:4318"', text)
        self.assertIn('keep_keys(resource.attributes, [])', text)
        self.assertIn('include_target_info = false', text)
        self.assertIn('include_scope_info  = false', text)
        self.assertIn('regex  = "__name__|mountpoint|outcome|openclaw_token"', text)
        self.assertIn('replacement  = "alloy-box"', text)
        self.assertIn('regex         = "openclaw_.+_bucket"', text)


if __name__ == '__main__':
    unittest.main()
