#!/usr/bin/env python3
"""Every box gets the agent desktop: loopback only, a headed browser on it, first defaults only."""
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template

ROLE = Path(__file__).resolve().parents[1]


def values(customer):
    out = yaml.safe_load((ROLE / 'defaults/main.yml').read_text()) | yaml.safe_load(
        (ROLE / 'tests/recommended-setup-vars.yml').read_text()) | {'openclaw_gateway_customer': customer}
    for key in ('openclaw_gateway_meeting_capture', 'openclaw_gateway_desktop', 'openclaw_gateway_desktop_dir'):
        out[key] = trust_as_template(out[key])
    return out


def render(customer):
    text = (ROLE / 'templates/recommended-setup.json.j2').read_text()
    return json.loads(Templar(loader=DataLoader(), variables=values(customer)).template(trust_as_template(text)))


class Desktop(unittest.TestCase):
    def test_on_by_default(self):
        config = render({'id': 'c0test'})
        self.assertEqual(config['desktop'], {'host': {
            'enabled': True, 'port': 5900, 'passwordFile': '/home/openclaw/.arcforge/desktop/password'}})
        self.assertEqual(config['env'], {'vars': {'DISPLAY': ':1'}})
        self.assertIs(config['browser']['headless'], False)
        # Chrome is found by OpenClaw; only meeting capture pins the path (an enforced setting).
        self.assertNotIn('executablePath', config['browser'])

    def test_customer_line_turns_it_off(self):
        config = render({'id': 'c0test', 'desktop': False})
        self.assertNotIn('desktop', config)
        self.assertNotIn('env', config)
        self.assertNotIn('headless', config['browser'])

    def test_box_keeps_its_own_desktop_and_browser_settings(self):
        """Seeds only: a box that set the desktop or headless keeps it."""
        import importlib.util
        spec = importlib.util.spec_from_file_location('box_settings', ROLE / 'filter_plugins/box_settings.py')
        merge = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(merge)
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        rec = render({'id': 'c0test'})
        now = {'browser': {'headless': True}, 'desktop': {'host': {'enabled': False, 'managed': True}}}
        out = merge.box_settings_merge(now, rec, defaults['openclaw_gateway_enforced_settings'], {},
                                       defaults['openclaw_gateway_seed_whole'],
                                       defaults['openclaw_gateway_removed_settings'])['config']
        self.assertIs(out['browser']['headless'], True)
        self.assertEqual(out['desktop'], {'host': {'enabled': False, 'managed': True}})
        # A box with no desktop setting gets the whole first default.
        out = merge.box_settings_merge({}, rec, defaults['openclaw_gateway_enforced_settings'], {},
                                       defaults['openclaw_gateway_seed_whole'],
                                       defaults['openclaw_gateway_removed_settings'])['config']
        self.assertEqual(out['desktop'], rec['desktop'])

    def test_no_setting_is_enforced(self):
        enforced = {i['path'] for i in yaml.safe_load((ROLE / 'defaults/main.yml').read_text())['openclaw_gateway_enforced_settings']}
        for path in enforced:
            self.assertFalse(path.startswith(('desktop', 'env', 'browser.headless')), path)

    def test_screen_is_loopback_only(self):
        tasks = yaml.safe_load((ROLE / 'tasks/desktop.yml').read_text())
        units = next(t for t in tasks if t['name'] == 'Install the desktop services')
        screen = next(u for u in units['loop'] if u['name'] == 'arcforge-desktop.service')['content']
        for flag in ('-localhost yes', '-nolisten tcp', '-SecurityTypes VncAuth', 'User={{ openclaw_gateway_user }}'):
            self.assertIn(flag, screen)
        password = next(t for t in tasks if t['name'] == "Make the desktop's VNC password once")
        self.assertTrue(password['no_log'])
        self.assertIn('creates', password['ansible.builtin.shell'])

    def test_runs_on_every_box_unless_off(self):
        main = yaml.safe_load((ROLE / 'tasks/main.yml').read_text())
        desktop = next(t for t in main if t.get('ansible.builtin.import_tasks') == 'desktop.yml')
        self.assertEqual(desktop['when'], 'openclaw_gateway_desktop | bool')
        chrome = next(t for t in main if t.get('ansible.builtin.import_tasks') == 'chrome.yml')
        self.assertIn('openclaw_gateway_desktop | bool', chrome['when'])

    def test_first_layout_is_clean_and_kept(self):
        tasks = yaml.safe_load((ROLE / 'tasks/desktop.yml').read_text())
        layout = next(t for t in tasks if t['name'] == 'Give the desktop its first layout')
        self.assertIs(layout['ansible.builtin.copy']['force'], False)
        names = [t['name'] for t in tasks]
        self.assertLess(names.index('Give the desktop its first layout'), names.index('Start the desktop now and at boot'))
        for item in layout['loop']:
            self.assertTrue((ROLE / 'files/desktop' / f'{item}.xml').is_file(), item)
        background = next(t for t in tasks if t['name'] == 'Give the desktop its first background')
        self.assertIs(background['ansible.builtin.template']['force'], False)
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        for photo in defaults['openclaw_gateway_desktop_wallpapers']:
            self.assertTrue((ROLE / 'files/desktop/wallpapers' / f'{photo}.jpg').is_file(), photo)
            self.assertIn(f'`{photo}.jpg`', (ROLE / 'files/desktop/wallpapers/SOURCES.md').read_text())
        # Compositing only for the see-through dock: no shadows, no vblank wait.
        xfwm = (ROLE / 'files/desktop/xfwm4.xml').read_text()
        for line in ('name="show_frame_shadow" type="bool" value="false"', 'name="sync_to_vblank" type="bool" value="false"'):
            self.assertIn(line, xfwm)
        # Each dock button the panel names has its application in the role's dock list.
        panel = (ROLE / 'files/desktop/xfce4-panel.xml').read_text()
        dock = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())['openclaw_gateway_desktop_dock']
        for entry in dock:
            self.assertIn(f'<property name="plugin-{entry["id"]}" type="string" value="launcher">', panel)
            self.assertIn(f'<value type="string" value="{entry["app"]}.desktop"/>', panel)


class IsolatedDock(unittest.TestCase):
    def test_new_customer_default_preserves_existing_profiles(self):
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        self.assertIs(defaults['openclaw_gateway_isolation_rollout'], True)
        steps = yaml.safe_load((ROLE / 'tasks/isolation-profile.yml').read_text())
        expression = next(step['ansible.builtin.set_fact']['openclaw_gateway_isolated']
                          for step in steps if 'ansible.builtin.set_fact' in step)
        for profile, account, home, marker, rollout, expected in [
            ('customer', None, False, False, True, True),
            ('customer', None, False, False, False, False),
            ('customer', ['existing'], False, False, True, False),
            ('customer', None, True, False, True, False),
            ('customer', ['existing'], True, True, False, True),
            ('team', None, False, False, True, False),
        ]:
            variables = dict(openclaw_gateway_profile=profile, openclaw_gateway_user='openclaw',
                             openclaw_gateway_isolation_rollout=rollout,
                             ansible_facts=dict(getent_passwd=dict(openclaw=account)),
                             arc_profile=dict(stat=dict(exists=marker)), arc_home=dict(stat=dict(exists=home)))
            result = Templar(loader=DataLoader(), variables=variables).template(trust_as_template(expression))
            self.assertIs(result, expected, variables)

    def test_chrome_sandbox(self):
        image = (ROLE / 'files/tigervnc.Dockerfile').read_text()
        self.assertIn('google-chrome-stable', image)
        self.assertNotIn('--no-sandbox', image)
        tasks = yaml.safe_load((ROLE / 'tasks/isolated-desktop.yml').read_text())
        setup = tasks[-1]['block'][-1]['block']
        args = next(step['vars']['desktop_args'] for step in setup if 'desktop_args' in step.get('vars', {}))
        for arg in ('--user=1000:1000', '--cap-drop=ALL', '--read-only', '--security-opt=no-new-privileges',
                    '--security-opt=seccomp={{ desktop_dir }}/chrome.json'):
            self.assertIn(arg, args)
        rules = next(step['vars']['chrome_rules'] for step in setup if 'chrome_rules' in step.get('vars', {}))
        self.assertEqual({name for rule in rules for name in rule['names']}, {'clone', 'unshare', 'chroot'})
        for rule in rules:
            if rule['names'] == ['clone']:
                arg, = rule['args']
                self.assertEqual((arg['index'], arg['op'], arg['value']), (0, 'SCMP_CMP_MASKED_EQ', 0x7e020000))
                self.assertIn(arg['valueTwo'], (0x10000000, 0x20000000, 0x70000000))
            elif rule['names'] == ['unshare']:
                self.assertEqual(rule['args'], [dict(index=0, value=0x10000000, op='SCMP_CMP_EQ')])

    def test_console_icons_for_stock_apps(self):
        image = (ROLE / 'files/tigervnc.Dockerfile').read_text()
        self.assertIn('librsvg2-common', image)
        for slot, app, icon, color in [
            (1, 'google-chrome', 'globe', '#74d4ff'),
            (2, 'thunar', 'folder', '#fee685'),
            (3, 'xfce4-terminal', 'terminal', '#ffffff'),
        ]:
            self.assertIn(f"'{slot} {app} {icon}'", image)
            svg = ET.parse(ROLE / 'files/desktop/icons' / f'{icon}.svg').getroot()
            self.assertEqual(svg.get('stroke'), color)
            self.assertEqual(svg.get('viewBox'), '0 0 24 24')
            self.assertGreater(len(svg), 0)


class Wallpaper(unittest.TestCase):
    def pick(self, host, customer):
        v = values(customer) | {'inventory_hostname': host}
        v['openclaw_gateway_desktop_wallpaper'] = trust_as_template(v['openclaw_gateway_desktop_wallpaper'])
        return Templar(loader=DataLoader(), variables=v).template(trust_as_template('{{ openclaw_gateway_desktop_wallpaper }}'))

    def test_forest_by_default_and_the_file_can_choose(self):
        self.assertEqual(self.pick('prod-gw-c235hc-01', {'id': 'c235hc'}), 'forest')
        self.assertEqual(self.pick('prod-gw-c235hc-01', {'id': 'c235hc', 'wallpaper': 'pines'}), 'pines')


if __name__ == '__main__':
    unittest.main()
