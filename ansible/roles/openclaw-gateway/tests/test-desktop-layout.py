#!/usr/bin/env python3
"""Real configurator, private HOME and D-Bus; no Ansible/apt or live display.

Protect once-only defaults, browser associations, explicit overrides, and the
live-daemon safety boundary. Existing role proof covers none of these contracts.
"""
import configparser
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

TOOL = Path(__file__).resolve().parents[1] / 'files/desktop-layout.py'
SCHEMA = 'net.launchpad.plank.dock.settings:/net/launchpad/plank/docks/claw/'


class LayoutTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix='golden-layout-test-')
        self.addCleanup(self.directory.cleanup)
        self.home = Path(self.directory.name)
        runtime = self.home / 'runtime'
        runtime.mkdir(mode=0o700)
        self.env = dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(self.home / '.config'),
                        XDG_DATA_HOME=str(self.home / '.local/share'), XDG_CACHE_HOME=str(self.home / '.cache'),
                        XDG_RUNTIME_DIR=str(runtime))
        for key in ('DBUS_SESSION_BUS_ADDRESS', 'DISPLAY', 'SESSION_MANAGER', 'GSETTINGS_BACKEND', 'DCONF_PROFILE'):
            self.env.pop(key, None)

    def run_tool(self, *args, ok=True):
        result = subprocess.run(['python3', str(TOOL), *args], env=self.env, text=True, capture_output=True)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)['changed']
        self.assertNotEqual(result.returncode, 0)
        return result

    def snapshot(self):
        return {str(p.relative_to(self.home)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.home.rglob('*') if p.is_file()}

    def test_seed_once_browser_defaults_and_explicit_position_override(self):
        self.assertTrue(self.run_tool('--check'))
        self.assertEqual(self.snapshot(), {})
        self.assertTrue(self.run_tool('--apply'))
        profile = self.home / '.local/share/openclaw-desktop-chrome'
        self.assertEqual(profile.stat().st_mode & 0o777, 0o700)
        for mime in ('x-scheme-handler/http', 'x-scheme-handler/https', 'text/html'):
            actual = subprocess.check_output(['xdg-mime', 'query', 'default', mime], env=self.env, text=True).strip()
            self.assertEqual(actual, 'arcforge-browser.desktop')
        actual = subprocess.check_output(['dbus-run-session', '--', 'gsettings', 'get', SCHEMA, 'icon-size'], env=self.env, text=True).strip()
        self.assertEqual(actual, '48')
        # Mutations by the user are not drift, nor is their browser data erased.
        (profile / 'keep-user-data').write_text('private fixture, not cookies')
        helper = self.home / '.config/xfce4/helpers.rc'
        helper.write_text('WebBrowser=user-browser\nTerminalEmulator=user-terminal\n')
        before = self.snapshot()
        self.assertFalse(self.run_tool('--apply'))
        self.assertFalse(self.run_tool('--check'))
        self.assertEqual(self.snapshot(), before)
        # Explicit variable change alters only the dock position, not defaults.
        self.assertTrue(self.run_tool('--apply', '--position', 'left'))
        actual = subprocess.check_output(['dbus-run-session', '--', 'gsettings', 'get', SCHEMA, 'position'], env=self.env, text=True).strip()
        self.assertEqual(actual, "'left'")
        self.assertEqual(helper.read_text(), 'WebBrowser=user-browser\nTerminalEmulator=user-terminal\n')
        self.assertTrue((profile / 'keep-user-data').exists())
        self.assertFalse(self.run_tool('--apply', '--position', 'left'))

    def test_adoption_backup_and_active_daemon_refusal(self):
        path = self.home / '.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-session.xml'
        path.parent.mkdir(parents=True)
        path.write_text('<channel name="xfce4-session" version="1.0"><property name="unrelated" type="string" value="keep"/></channel>')
        original = path.read_bytes()
        before = self.snapshot()
        self.assertIn('Existing desktop layout', self.run_tool('--apply', ok=False).stderr)
        self.assertEqual(self.snapshot(), before)
        self.assertTrue(self.run_tool('--apply', '--reset'))
        self.assertEqual(ET.parse(path).find("./property[@name='unrelated']").get('value'), 'keep')
        copies = list((self.home / '.local/state/openclaw-desktop/backups').glob('*/.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-session.xml'))
        self.assertEqual([p.read_bytes() for p in copies], [original])
        # Use a real xfconfd on a private bus, not a mock supplying the guard.
        before = path.read_bytes()
        result = subprocess.run(['dbus-run-session', '--', 'sh', '-ec',
                                 'xfconf-query -c xfce4-session -p /unrelated; exec python3 "$1" --apply --reset', 'sh', str(TOOL)],
                                env=self.env, text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Desktop configuration is active', result.stderr)
        self.assertEqual(path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
