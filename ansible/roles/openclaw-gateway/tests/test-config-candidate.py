#!/usr/bin/env python3
"""recommended-setup.yml validates the merged config before the Gateway stops.

Regression (23 Nov 2026, Deploy #1692): a Dev-channel OpenClaw rejected
`skills.workshop` after the role had stopped the Gateway and written the
config, and the box stayed down. A synthetic CLI here accepts or rejects
configs the way such a release does. No credentials, no network.
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROLE = Path(__file__).resolve().parents[1]

CLI = r'''
import json, os, sys
log = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'calls.log')
with open(log, 'a') as f:
    f.write(' '.join(sys.argv[1:]) + ' ' + os.environ.get('OPENCLAW_CONFIG_PATH', '-') + '\n')
mode = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mode')).read().strip()
if sys.argv[1:3] == ['config', 'validate']:
    path = os.environ.get('OPENCLAW_CONFIG_PATH') or os.path.expanduser('~/.openclaw/openclaw.json')
    config = json.load(open(path))
    if mode == 'reject-all':
        print('plugins: Unrecognized key: "synthetic"'); sys.exit(1)
    if mode == 'no-workshop' and 'workshop' in config.get('skills', {}):
        print('skills: Unrecognized key: "workshop"'); sys.exit(1)
    plugins = config.get('plugins', {})
    if mode == 'workshop-then-knowledge' and 'workshop' in config.get('skills', {}):
        print('skills: Unrecognized key: "workshop"'); sys.exit(1)  # schema first: plugins not reached
    if mode in ('workshop-then-knowledge', 'knowledge-entry') and 'knowledge' in plugins.get('entries', {}):
        print(json.dumps({'valid': False, 'issues': [{'path': 'plugins.slots.memory', 'message': 'plugin not found: knowledge'}]}))
        sys.exit(1)
    if mode.startswith('no-knowledge') and (plugins.get('slots', {}).get('memory') == 'knowledge'
            or (mode == 'no-knowledge-entries' and 'knowledge' in plugins.get('entries', {}))):
        print(json.dumps({'valid': False, 'issues': [{'path': 'plugins.slots.memory', 'message': 'plugin not found: knowledge'}]}))
        sys.exit(1)
    if mode == 'no-plugin' and 'skill-workshop' in config.get('plugins', {}).get('entries', {}):
        print(json.dumps({'valid': True, 'warnings': [{'path': 'plugins.entries.skill-workshop',
            'message': 'plugin removed: skill-workshop (stale plugin config ignored)'}]}))
sys.exit(0)
'''


class ConfigCandidate(unittest.TestCase):
    def run_setup(self, mode, start=None):
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        customer = yaml.safe_load((ROLE / 'tests/recommended-setup-vars.yml').read_text())
        tmp = tempfile.TemporaryDirectory(prefix='config-candidate-')
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / '.openclaw').mkdir()
        config = root / '.openclaw/openclaw.json'
        config.write_text(json.dumps(start or {'plugins': {'entries': {'unrelated-test-plugin': {'enabled': True}}}}))
        cli = root / 'cli/synthetic-cli.py'
        cli.parent.mkdir()
        cli.write_text(CLI)
        (cli.parent / 'mode').write_text(mode)
        # The isolated browser image is already present. Never let the
        # synthetic role reach Docker or the network.
        docker = cli.parent / 'docker'
        docker.write_text('#!/bin/sh\n[ "$1" = image ] && [ "$2" = inspect ]\n')
        docker.chmod(0o755)
        values = defaults | customer | {
            'openclaw_gateway_profile': 'customer',
            'openclaw_gateway_user': os.environ['USER'], 'openclaw_gateway_home': str(root),
            'openclaw_gateway_env': {'HOME': str(root)}, 'ansible_become': False,
            'openclaw_gateway_cli': [shutil.which('python3'), str(cli)],
        }
        play = root / 'play.json'
        play.write_text(json.dumps([{'hosts': 'localhost', 'connection': 'local', 'gather_facts': False,
            'vars': values, 'tasks': [{'ansible.builtin.include_role': {'name': str(ROLE), 'tasks_from': 'recommended-setup'}}]}]))
        result = subprocess.run([shutil.which('ansible-playbook'), '-i', 'localhost,', str(play)],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60,
            env=dict(os.environ, ANSIBLE_SKIP_TAGS='sandbox-host', ANSIBLE_ROLES_PATH=str(ROLE.parent),
                     PATH=str(cli.parent) + os.pathsep + os.environ['PATH']))
        calls = (cli.parent / 'calls.log').read_text().splitlines() if (cli.parent / 'calls.log').exists() else []
        leftovers = [p for p in Path(tempfile.gettempdir()).glob('openclaw-config-candidate-*') if p.stat().st_uid == os.getuid()]
        return result, json.loads(config.read_text()), calls, leftovers

    def test_the_setup_writes_the_plugin_setting_not_the_legacy_key(self):
        result, written, calls, _ = self.run_setup('accept')
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn('skills', written)
        self.assertEqual(written['plugins']['entries']['skill-workshop'], {'config': {'autonomous': {'mode': 'propose'}}})
        self.assertTrue(any(c.startswith('gateway stop') for c in calls))

    def test_a_release_without_the_plugin_gets_skills_workshop(self):
        # 2026.11.5 and 2026.11.7 ignore the plugin key with a warning (26 Nov 2026).
        result, written, calls, leftovers = self.run_setup('no-plugin')
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(written['skills']['workshop'], {'autonomous': {'mode': 'propose'}})
        self.assertNotIn('skill-workshop', written['plugins']['entries'])
        self.assertTrue(written['plugins']['entries']['unrelated-test-plugin']['enabled'])
        validations = [c for c in calls if c.startswith('config validate')]
        self.assertEqual(len(validations), 3, calls)  # candidate, moved candidate, written config
        self.assertEqual(leftovers, [])

    def test_a_release_with_skills_workshop_keeps_a_saved_legacy_key(self):
        result, written, _, _ = self.run_setup('accept', {
            'skills': {'workshop': {'autonomous': {'mode': 'off'}}},
            'plugins': {'entries': {'unrelated-test-plugin': {'enabled': True}}}})
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(written['skills']['workshop'], {'autonomous': {'mode': 'off'}})

    def test_a_release_without_skills_workshop_gets_the_plugin_setting(self):
        # The original failure, including the key the failed run left on disk.
        result, written, calls, leftovers = self.run_setup('no-workshop', {
            'skills': {'workshop': {'autonomous': {'mode': 'off'}}},
            'plugins': {'entries': {'unrelated-test-plugin': {'enabled': True}}}})
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn('skills', written)
        self.assertEqual(written['plugins']['entries']['skill-workshop'], {'config': {'autonomous': {'mode': 'off'}}})
        self.assertTrue(written['plugins']['entries']['unrelated-test-plugin']['enabled'])
        validations = [c for c in calls if c.startswith('config validate')]
        self.assertEqual(len(validations), 3, calls)  # candidate, moved candidate, written config
        self.assertTrue(validations[-1].endswith(' -'), 'the written config is validated in place')
        self.assertLess(calls.index(validations[1]), next(i for i, c in enumerate(calls) if c.startswith('gateway stop')))
        self.assertEqual(leftovers, [])

    def test_a_release_without_knowledge_keeps_the_box_memory(self):
        # c0test, #1867 (27 Nov 2026): an older OpenClaw has no Knowledge plugin.
        result, written, calls, leftovers = self.run_setup('no-knowledge')
        self.assertEqual(result.returncode, 0, result.stdout)
        plugins = written['plugins']
        self.assertNotIn('memory', plugins['slots'])
        self.assertEqual(plugins['slots']['contextEngine'], 'lossless-claw')
        self.assertNotIn('knowledge', plugins['entries'])
        self.assertNotIn('memory-core', plugins['entries'])
        self.assertTrue(plugins['entries']['lossless-claw']['enabled'])
        self.assertTrue(plugins['entries']['unrelated-test-plugin']['enabled'])
        self.assertIn('no Knowledge plugin', result.stdout)
        validations = [c for c in calls if c.startswith('config validate')]
        self.assertEqual(len(validations), 3, calls)  # candidate, moved candidate, written config
        self.assertEqual(leftovers, [])

    def test_a_box_that_chose_its_own_memory_entries_keeps_them(self):
        start = {'plugins': {'slots': {'memory': 'memory-core'},
                             'entries': {'memory-core': {'enabled': True}, 'unrelated-test-plugin': {'enabled': True}}}}
        result, written, _, _ = self.run_setup('no-knowledge-entries', start)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(written['plugins']['slots']['memory'], 'memory-core')
        self.assertEqual(written['plugins']['entries']['memory-core'], {'enabled': True})
        self.assertNotIn('knowledge', written['plugins']['entries'])

    def test_a_box_set_to_knowledge_is_not_rewritten(self):
        # The box chose Knowledge itself: a rejection there is a real stop.
        start = {'plugins': {'slots': {'memory': 'knowledge'}, 'entries': {'unrelated-test-plugin': {'enabled': True}}}}
        result, written, calls, _ = self.run_setup('no-knowledge', start)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Gateway was not', result.stdout)
        self.assertEqual(written, start)
        self.assertFalse(any(c.startswith('gateway') for c in calls), calls)

    def test_knowledge_found_only_after_a_schema_error_is_still_left_out(self):
        # The first check stops at a schema key, so Knowledge shows only on the moved candidate.
        start = {'plugins': {'entries': {'unrelated-test-plugin': {'enabled': True}}},
                 'skills': {'workshop': {'autonomous': {'mode': 'off'}}}}
        result, written, calls, _ = self.run_setup('workshop-then-knowledge', start)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn('knowledge', written['plugins']['entries'])
        self.assertNotIn('memory', written['plugins'].get('slots', {}))
        self.assertIn('no Knowledge plugin', result.stdout)
        self.assertIn('rejected', result.stdout)  # the receipt says what the first check refused

    def test_a_box_whose_own_slot_is_knowledge_keeps_it_without_the_seeded_entry(self):
        # c0test (#1867): the box's slot already names Knowledge; the seeded entry is what this release refuses.
        start = {'plugins': {'slots': {'memory': 'knowledge'}, 'entries': {'unrelated-test-plugin': {'enabled': True}}}}
        result, written, _, _ = self.run_setup('knowledge-entry', start)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(written['plugins']['slots']['memory'], 'knowledge')
        self.assertNotIn('knowledge', written['plugins']['entries'])

    def test_the_same_settings_in_another_key_order_are_not_rewritten(self):
        # Deploy #1828: the check predicted a write that only reordered keys.
        _, first, _, _ = self.run_setup('accept')
        reordered = json.loads(json.dumps(first, sort_keys=True))
        reordered = dict(reversed(list(reordered.items())))
        result, written, calls, leftovers = self.run_setup('accept', reordered)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(written, first)
        self.assertFalse(any(c.startswith('gateway') for c in calls), calls)
        self.assertRegex(result.stdout, r'Write the recommended setup in one write[^\n]*\*+\nskipping')
        self.assertEqual(leftovers, [])

    def test_a_rejected_config_stops_nothing_and_writes_nothing(self):
        start = {'plugins': {'entries': {'unrelated-test-plugin': {'enabled': True}}}}
        result, written, calls, leftovers = self.run_setup('reject-all', start)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Gateway was not', result.stdout)
        self.assertEqual(written, start)
        self.assertFalse(any(c.startswith('gateway') for c in calls), calls)
        self.assertEqual(leftovers, [])



REPAIR_CLI = r'''
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, 'calls.log'), 'a') as f:
    f.write(' '.join(sys.argv[1:]) + '\n')
path = os.path.expanduser('~/.openclaw/openclaw.json')
config = json.load(open(path))
if sys.argv[1:3] == ['config', 'validate']:
    issues = [{'path': 'skills', 'message': 'Unrecognized key: "workshop"'}] if 'workshop' in config.get('skills', {}) else []
    if open(os.path.join(here, 'mode')).read().strip() == 'other':
        issues.append({'path': 'gateway', 'message': 'Unrecognized key: "synthetic"'})
    print(json.dumps({'ok': not issues, 'valid': not issues, 'issues': issues}))
    sys.exit(1 if issues else 0)
if sys.argv[1:3] == ['config', 'set']:
    node = config
    *parents, leaf = sys.argv[3].split('.')
    for key in parents:
        node = node.setdefault(key, {})
    node[leaf] = sys.argv[4]
    config.setdefault('meta', {}).setdefault('migrations', {})['skillWorkshopPlugin'] = True
    json.dump(config, open(path, 'w'))
sys.exit(0)
'''


class ConfigRepair(unittest.TestCase):
    """config-repair.yml runs before the first CLI call that reads the config."""

    def run_repair(self, mode, start):
        tmp = tempfile.TemporaryDirectory(prefix='config-repair-')
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / '.openclaw').mkdir()
        config = root / '.openclaw/openclaw.json'
        config.write_text(json.dumps(start))
        cli = root / 'cli/synthetic-cli.py'
        cli.parent.mkdir()
        cli.write_text(REPAIR_CLI)
        (cli.parent / 'mode').write_text(mode)
        play = root / 'play.json'
        play.write_text(json.dumps([{'hosts': 'localhost', 'connection': 'local', 'gather_facts': False,
            'vars': {'openclaw_gateway_user': os.environ['USER'], 'openclaw_gateway_home': str(root),
                     'openclaw_gateway_env': {'HOME': str(root)}, 'ansible_become': False,
                     'openclaw_gateway_cli': [shutil.which('python3'), str(cli)]},
            'tasks': [{'ansible.builtin.include_role': {'name': str(ROLE), 'tasks_from': 'config-repair'}}]}]))
        result = subprocess.run([shutil.which('ansible-playbook'), '-i', 'localhost,', str(play)],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60,
            env=dict(os.environ, ANSIBLE_SKIP_TAGS='sandbox-host', ANSIBLE_ROLES_PATH=str(ROLE.parent)))
        calls = (cli.parent / 'calls.log').read_text().splitlines()
        return result, json.loads(config.read_text()), calls

    def test_the_dev_channel_config_is_repaired(self):
        result, written, calls = self.run_repair('only-workshop', {
            'skills': {'workshop': {'autonomous': {'mode': 'off'}}},
            'plugins': {'entries': {'unrelated-test-plugin': {'enabled': True}}}})
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn('skills', written)
        self.assertEqual(written['plugins']['entries']['skill-workshop'], {'config': {'autonomous': {'mode': 'off'}}})
        self.assertTrue(written['meta']['migrations']['skillWorkshopPlugin'])
        self.assertTrue(written['plugins']['entries']['unrelated-test-plugin']['enabled'])
        self.assertEqual(calls[-1], 'config validate --json')

    def test_other_skills_settings_stay(self):
        result, written, _ = self.run_repair('only-workshop', {
            'skills': {'workshop': {'autonomous': {'mode': 'off'}}, 'install': {'nodeManager': 'npm'}}})
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(written['skills'], {'install': {'nodeManager': 'npm'}})

    def test_a_valid_config_is_left_alone(self):
        start = {'plugins': {'entries': {'unrelated-test-plugin': {'enabled': True}}}}
        result, written, calls = self.run_repair('only-workshop', start)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(written, start)
        self.assertEqual(calls, ['config validate --json'])

    def test_any_other_rejection_is_not_touched(self):
        start = {'skills': {'workshop': {'autonomous': {'mode': 'off'}}}}
        result, written, calls = self.run_repair('other', start)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(written, start)
        self.assertEqual(calls, ['config validate --json'])


if __name__ == '__main__':
    unittest.main()
