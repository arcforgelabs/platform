#!/usr/bin/env python3
"""Meeting capture is off by default and, on, renders captions-only settings."""
import json
from pathlib import Path
import unittest
import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template

ROLE = Path(__file__).resolve().parents[1]
IDS = ['zoom-meetings', 'teams-meetings', 'google-meet']


def render(customer):
    values = yaml.safe_load((ROLE / 'defaults/main.yml').read_text()) | yaml.safe_load(
        (ROLE / 'tests/recommended-setup-vars.yml').read_text()) | {'openclaw_gateway_customer': customer}
    # The real switch reads the customer file, as Ansible templates the role default.
    values['openclaw_gateway_meeting_capture'] = trust_as_template(values['openclaw_gateway_meeting_capture'])
    values['openclaw_gateway_desktop'] = trust_as_template(values['openclaw_gateway_desktop'])
    text = (ROLE / 'templates/recommended-setup.json.j2').read_text()
    return json.loads(Templar(loader=DataLoader(), variables=values).template(trust_as_template(text)))


class MeetingCapture(unittest.TestCase):
    def test_off_without_the_customer_line(self):
        for customer in ({'id': 'c0test', 'desktop': False}, {'id': 'c0test', 'meeting_capture': False, 'desktop': False}):
            config = render(customer)
            # Off: no Chrome; only the Browser Relay auth default is there.
            self.assertEqual(config['browser'], {'extensionRelay': {'allowLegacyAuth': False}})
            for plugin in IDS:
                self.assertNotIn(plugin, config['plugins']['entries'])

    def test_on_is_captions_only(self):
        # Without the desktop the meeting browser is headless; with it, headed on the desktop.
        config = render({'id': 'c0test', 'meeting_capture': True, 'desktop': False})
        self.assertEqual(config['browser'], {'executablePath': '/usr/bin/google-chrome-stable', 'headless': True,
                                             'extensionRelay': {'allowLegacyAuth': False}})
        self.assertFalse(render({'id': 'c0test', 'meeting_capture': True})['browser']['headless'])
        for plugin in IDS:
            self.assertEqual(config['plugins']['entries'][plugin], {'enabled': True, 'config': {'defaultMode': 'transcribe'}})
        # Captions only: no speech-to-text entry, and the memory plugins stay as they are.
        self.assertNotIn('media', config['tools'])
        self.assertEqual(config['plugins']['slots'], {'contextEngine': 'lossless-claw', 'memory': 'knowledge'})

    def test_chrome_and_plugins_run_only_when_on(self):
        main = yaml.safe_load((ROLE / 'tasks/main.yml').read_text())
        chrome = next(t for t in main if t.get('ansible.builtin.import_tasks') == 'chrome.yml')
        self.assertIn('openclaw_gateway_meeting_capture | bool', chrome['when'])
        plugins = yaml.safe_load((ROLE / 'tasks/plugins.yml').read_text())
        install = next(t for t in plugins if t['name'] == 'Install the stock plugins when absent')
        self.assertEqual(install['loop'], '{{ openclaw_gateway_stock_plugins }}')
        self.assertIn('--no-enable', install['ansible.builtin.command']['argv'])
        stock = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())['openclaw_gateway_stock_plugins']
        self.assertIn('openclaw_gateway_meeting_plugins if openclaw_gateway_meeting_capture | bool', stock)


if __name__ == '__main__':
    unittest.main()
