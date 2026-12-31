#!/usr/bin/env python3
"""Check the private installation tasks. Core checks the rendered profile."""
from pathlib import Path
import unittest
import yaml

ROLE = Path(__file__).resolve().parents[1]


class HubSpot(unittest.TestCase):
    def test_only_opted_in_boxes_install_the_existing_clawhub_listing(self):
        plugins = yaml.safe_load((ROLE / 'tasks/plugins.yml').read_text())
        wire = next(t for t in plugins if t.get('ansible.builtin.import_tasks') == 'hubspot.yml')
        self.assertEqual(wire['when'], 'openclaw_gateway_hubspot | bool')
        tasks = yaml.safe_load((ROLE / 'tasks/hubspot.yml').read_text())
        install, inspect, verify = tasks[1]['block']
        argv = install['ansible.builtin.command']['argv']
        self.assertIn("'--no-enable'", argv)
        self.assertIn('clawhub:@arcforgelabs/openclaw-hubspot@', argv)
        self.assertIn('inspect', inspect['ansible.builtin.command']['argv'])
        self.assertIn('record.version == openclaw_gateway_hubspot_version',
                      verify['ansible.builtin.assert']['that'])


if __name__ == '__main__':
    unittest.main()
