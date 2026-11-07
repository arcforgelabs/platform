#!/usr/bin/env python3
"""Exercise real installer entrypoints; never reach the host user manager."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class RemoteControlCheck(unittest.TestCase):
    def test_service_executable_not_path_is_the_contract(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            units = home / '.config/systemd/user'
            units.mkdir(parents=True)
            source = ROOT / 'configs/systemd/codex-remote-control.service'
            (units / source.name).write_bytes(source.read_bytes())
            bin_dir = home / 'bin'
            bin_dir.mkdir()
            effects = home / 'effects'
            for name, body in [('codex', 'exit 0'), ('loginctl', 'echo yes'),
                               ('systemctl', 'touch "$HOME/effects"; exit 99')]:
                executable = bin_dir / name
                executable.write_text('#!/bin/sh' + chr(10) + body + chr(10))
                executable.chmod(0o755)
            env = os.environ | {'HOME': str(home), 'XDG_CONFIG_HOME': str(home / '.config'),
                                'PATH': str(bin_dir) + ':/usr/bin:/bin'}
            command = ['bash', str(ROOT / 'scripts/workstation/install-agent-remote-control.sh')]
            def run(mode, profile='codex'):
                return subprocess.run(command + [mode, '--profile', profile],
                                      env=env, capture_output=True)
            self.assertNotEqual(run('--check').returncode, 0)
            self.assertNotEqual(run('--install').returncode, 0)
            self.assertFalse(effects.exists(), 'missing CLI must not reach systemctl')
            local = home / '.local/bin'
            local.mkdir(parents=True)
            (local / 'codex').symlink_to(bin_dir / 'codex')
            self.assertNotEqual(run('--check').returncode, 0, 'other builds are not standalone')
            (local / 'codex').unlink()
            standalone = home / '.codex/packages/standalone/releases/test/bin/codex'
            standalone.parent.mkdir(parents=True)
            standalone.write_text('#!/bin/sh' + chr(10) + 'exit 0' + chr(10))
            standalone.chmod(0o755)
            (local / 'codex').symlink_to(standalone)
            self.assertEqual(run('--check').returncode, 0)
            for unit in ['claude-remote-control.service', 'claude-remote-control@.service',
                         'claude-remote-control-projects.target']:
                source = ROOT / 'configs/systemd' / unit.replace('@', '-template')
                (units / unit).write_bytes(source.read_bytes())
            helper = home / '.local/libexec/arc-forge/claude-remote-control-start-delay'
            helper.parent.mkdir(parents=True)
            helper.write_bytes((ROOT / 'scripts/workstation' / helper.name).read_bytes())
            (local / 'claude').write_text('#!/bin/sh' + chr(10) + 'exit 0' + chr(10))
            (local / 'claude').chmod(0o755)
            self.assertEqual(run('--check', 'full').returncode, 0)
            self.assertFalse(effects.exists())


if __name__ == '__main__':
    unittest.main()
