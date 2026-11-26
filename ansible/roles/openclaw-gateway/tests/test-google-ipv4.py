#!/usr/bin/env python3
"""Every box reaches Google over IPv4: the nft rule covers Google's ranges and is on unless the customer file says no."""
import ipaddress
import os
import re
import shutil
import subprocess
from pathlib import Path
import unittest
import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template

ROLE = Path(__file__).resolve().parents[1]
RULES = (ROLE / 'files/google-ipv4.nft').read_text()


def enabled(customer):
    value = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())['openclaw_gateway_google_ipv4']
    return Templar(loader=DataLoader(), variables={'openclaw_gateway_customer': customer}).template(trust_as_template(value))


def prefixes():
    block = re.search(r'elements = \{(.*?)\}', RULES, re.S).group(1)
    return [ipaddress.ip_network(p.strip()) for p in block.split(',') if p.strip()]


class GoogleIPv4(unittest.TestCase):
    def test_on_by_default_and_off_by_customer_line(self):
        self.assertIs(enabled({'id': 'c0test'}), True)
        self.assertIs(enabled({'id': 'c0test', 'google_ipv4': False}), False)

    def test_covers_google_front_ends(self):
        nets = prefixes()
        # Sydney and global front ends seen for accounts.google.com, mail and youtube.
        for addr in ('2404:6800:4006:80a::200e', '2001:4860:4860::8888', '2607:f8b0:4005:80b::200e', '2a00:1450:4001:82a::200e'):
            self.assertTrue(any(ipaddress.ip_address(addr) in n for n in nets), addr)
        # Never our own hosting ranges or the metadata service.
        for addr in ('2400:8907::2000:deff:fe17:5c2', 'fd00:a9fe:a9fe::1', '::1'):
            self.assertFalse(any(ipaddress.ip_address(addr) in n for n in nets), addr)

    def test_only_ipv6_and_rejects_at_once(self):
        self.assertNotIn('ip daddr', RULES)
        self.assertIn('reject with tcp reset', RULES)
        self.assertNotIn(' drop', RULES)

    # nft -c needs netlink (root); the box checks it again on copy (validate).
    @unittest.skipUnless(shutil.which('nft') and os.geteuid() == 0, 'needs nft as root')
    def test_rules_parse(self):
        subprocess.run(['nft', '-c', '-f', str(ROLE / 'files/google-ipv4.nft')], check=True)

    def test_a_first_check_run_does_not_start_the_predicted_unit(self):
        # c235hc 26 Nov 2026: the check run predicted the new unit file, then asked
        # systemd to start a unit that was not there yet. Same guard as box-roles.yml.
        for path, task in (('tasks/google-ipv4.yml', 'Turn the Google IPv4 rule on'),
                           ('tasks/metadata-guard.yml', 'Turn the metadata guard on')):
            on = next(t for t in yaml.safe_load((ROLE / path).read_text()) if t['name'] == task)
            self.assertIn('not ansible_check_mode or', on['when'], path)
            self.assertRegex(on['when'], r'_unit is not changed', path)
        dock = next(t for t in yaml.safe_load((ROLE / 'tasks/desktop.yml').read_text())
                    if t['name'] == 'Put each application on the dock')
        self.assertIn('not ansible_check_mode', dock['when'])

    def test_role_runs_it_and_off_stops_unit(self):
        main = yaml.safe_load((ROLE / 'tasks/main.yml').read_text())
        self.assertTrue(any(t.get('ansible.builtin.import_tasks') == 'google-ipv4.yml' for t in main))
        tasks = yaml.safe_load((ROLE / 'tasks/google-ipv4.yml').read_text())
        off = next(t for t in tasks if t['name'] == 'Turn the Google IPv4 rule off')
        self.assertEqual(off['ansible.builtin.systemd_service']['state'], 'stopped')
        unit = (ROLE / 'files/arcforge-google-ipv4.service').read_text()
        self.assertIn('ExecStop=/usr/sbin/nft delete table inet arcforge_google_ipv4', unit)


if __name__ == '__main__':
    unittest.main()
