#!/usr/bin/env python3
"""HubSpot is off by default and, on, installs the reviewed archive and uses a store token."""
import json
from pathlib import Path
import unittest
import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template

ROLE = Path(__file__).resolve().parents[1]
TOKEN = {'source': 'store', 'provider': 'default', 'id': 'HUBSPOT_TOKEN'}


def render(customer):
    values = yaml.safe_load((ROLE / 'defaults/main.yml').read_text()) | yaml.safe_load(
        (ROLE / 'tests/recommended-setup-vars.yml').read_text()) | {'openclaw_gateway_customer': customer}
    # In a role run the identity is the customer file (tasks/identity.yml).
    values['openclaw_gateway_identity'] = values['openclaw_gateway_identity'] | customer
    for key in ('openclaw_gateway_hubspot', 'openclaw_gateway_meeting_capture', 'openclaw_gateway_limited_access'):
        values[key] = trust_as_template(values[key])
    text = (ROLE / 'templates/recommended-setup.json.j2').read_text()
    return json.loads(Templar(loader=DataLoader(), variables=values).template(trust_as_template(text)))


class HubSpot(unittest.TestCase):
    def test_off_without_the_customer_line(self):
        for customer in ({'id': 'c0test'}, {'id': 'c0test', 'hubspot': False}):
            self.assertNotIn('arcforgelabs-hubspot', render(customer)['plugins']['entries'])

    def test_on_uses_the_protected_store_token(self):
        config = render({'id': 'c0test', 'hubspot': True})
        entry = config['plugins']['entries']['arcforgelabs-hubspot']
        self.assertEqual(entry['enabled'], True)
        self.assertEqual(entry['config']['accessToken'], TOKEN)
        self.assertEqual(entry['config']['webhook'], {
            'clientSecret': {'source': 'store', 'provider': 'default', 'id': 'HUBSPOT_WEBHOOK_SECRET'},
            'publicUrl': 'https://c0test-hooks.arcforge.space',
            'agentId': config['gateway']['roles']['definitions']['member']['agents'][0],
        })
        # No token value anywhere in the rendered settings, and memory stays as it is.
        self.assertNotIn('pat-', json.dumps(config))
        self.assertEqual(config['plugins']['slots'], {'contextEngine': 'lossless-claw', 'memory': 'knowledge'})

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


class LimitedAccess(unittest.TestCase):
    def test_admins_on_host_members_sandboxed(self):
        config = render({'id': 'c0test', 'login': 'arcforge', 'access': 'limited'})
        self.assertEqual(config['agents']['defaults']['sandbox']['mode'], 'off')
        self.assertEqual(config['agents']['defaults']['sandbox']['docker']['network'], 'bridge')
        roles = config['gateway']['roles']['definitions']
        self.assertEqual(roles['member']['sandbox'], 'required')
        self.assertEqual(roles['observer']['sandbox'], 'required')
        self.assertNotIn('sandbox', roles['administrator'])
        self.assertFalse(config['tools']['elevated']['enabled'])

    def test_every_chat_sandboxed_without_the_line_or_off_arcforge(self):
        for customer in ({'id': 'c0test', 'login': 'arcforge'}, {'id': 'c0test', 'login': 'email_code', 'access': 'limited',
                                                                  'staff': {'emails': ['a@example.com']}}):
            config = render(customer)
            self.assertEqual(config['agents']['defaults']['sandbox']['mode'], 'all')
            self.assertEqual(config['agents']['defaults']['sandbox']['docker']['network'], 'arc-sandbox-web')
            for role in config['gateway']['roles']['definitions'].values():
                self.assertNotIn('sandbox', role)


if __name__ == '__main__':
    unittest.main()
