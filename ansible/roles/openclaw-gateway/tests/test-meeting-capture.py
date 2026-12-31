#!/usr/bin/env python3
"""Check the private installation tasks. Core checks the rendered profile."""
from pathlib import Path
import unittest
import yaml

ROLE = Path(__file__).resolve().parents[1]


class MeetingCapture(unittest.TestCase):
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
