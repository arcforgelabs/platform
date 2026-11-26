#!/usr/bin/env python3
"""The browser proxy is off by default, browser-only when on, and comes off again."""
import importlib.util
import json
from pathlib import Path
import re
import unittest
import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template

ROLE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('box_settings', ROLE / 'filter_plugins/box_settings.py')
box_settings = importlib.util.module_from_spec(spec)
spec.loader.exec_module(box_settings)
PROXY = 'http://au1.proxy.example:8080'


def defaults():
    return yaml.safe_load((ROLE / 'defaults/main.yml').read_text())


def render(customer):
    values = defaults() | yaml.safe_load((ROLE / 'tests/recommended-setup-vars.yml').read_text()) | {
        'openclaw_gateway_customer': customer}
    for name in ('openclaw_gateway_meeting_capture', 'openclaw_gateway_browser_proxy'):
        values[name] = trust_as_template(values[name])
    text = (ROLE / 'templates/recommended-setup.json.j2').read_text()
    return json.loads(Templar(loader=DataLoader(), variables=values).template(trust_as_template(text)))


def merge(now, customer):
    line = customer.get('browser_proxy', '')
    switches = {'browser_proxy': str(line) not in ('', 'False', 'false'),
                'browser_proxy_off': str(line) in ('False', 'false')}
    d = defaults()
    return box_settings.box_settings_merge(now, render(customer), d['openclaw_gateway_enforced_settings'], switches,
                                           d['openclaw_gateway_seed_whole'], d['openclaw_gateway_removed_settings'])


def assert_pattern():
    tasks = yaml.safe_load((ROLE / 'tasks/recommended-setup.yml').read_text())
    check = next(t for t in tasks if t['name'] == 'Check the browser proxy line')
    return re.search(r"match\('([^']+)'\)", check['ansible.builtin.assert']['that']).group(1)


class BrowserProxy(unittest.TestCase):
    def test_off_without_the_customer_line(self):
        for customer in ({'id': 'c0test'}, {'id': 'c0test', 'browser_proxy': False}):
            self.assertNotIn('extraArgs', render(customer)['browser'])

    def test_on_sets_only_the_browser_flag(self):
        config = render({'id': 'c0test', 'browser_proxy': PROXY})
        self.assertEqual(config['browser']['extraArgs'], ['--proxy-server=' + PROXY])
        # Nothing else on the box is routed through it.
        rest = json.dumps({k: v for k, v in config.items() if k != 'browser'})
        self.assertNotIn(PROXY, rest)
        self.assertNotIn('proxy-server', rest)

    def test_on_is_put_back_and_off_comes_off(self):
        now = {'browser': {'extraArgs': ['--proxy-server=http://old.example:1']}}
        on = merge(now, {'id': 'c0test', 'browser_proxy': PROXY})
        self.assertEqual(on['config']['browser']['extraArgs'], ['--proxy-server=' + PROXY])
        self.assertIn('browser.extraArgs', on['reset'])
        off = merge(on['config'], {'id': 'c0test', 'browser_proxy': False})
        self.assertNotIn('extraArgs', off['config']['browser'])
        # No line at all: the box's own browser arguments stay its own.
        own = merge({'browser': {'extraArgs': ['--lang=en-AU']}}, {'id': 'c0test'})
        self.assertEqual(own['config']['browser']['extraArgs'], ['--lang=en-AU'])
        self.assertEqual(own['reset'], [])

    def test_line_with_a_login_is_refused(self):
        pattern = assert_pattern()
        for good in (PROXY, 'socks5://10.0.0.1:1080', 'https://p.example.au:443'):
            self.assertRegex(good, pattern)
        for bad in ('http://user:pass@p.example:8080', 'p.example:8080', 'http://p.example', 'ftp://p.example:21',
                    'http://p.example:8080 --disable-web-security'):
            self.assertNotRegex(bad, pattern)


if __name__ == '__main__':
    unittest.main()
