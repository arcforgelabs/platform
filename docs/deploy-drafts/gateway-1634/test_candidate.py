"""Offline acceptance of the review packet, not host or install proof."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import tomllib
import unittest

import verify


class Candidate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads((verify.HERE / 'manifest.json').read_bytes())

    def test_shelf_delta(self):
        rows = self.manifest['tools']
        self.assertEqual(len(rows), 46)
        changed = {Path(path).name for path, row in rows.items() if 'both' not in row}
        self.assertEqual(changed, {'platform-stack-keys', 'platform-tofu', 'platform-customer-gateway',
                                   'place-key', 'mint-token', 'linode-mint-token', 'vultr-place-keys'})
        for path, row in rows.items():
            a, b = (row['both'], row['both']) if 'both' in row else (row['pre'], row['target'])
            if Path(path).name == 'platform-stack-keys':
                self.assertIsNone(a)
                self.assertEqual(b['mode'], '0700')
            else:
                self.assertEqual(a['fixed'], b['fixed'])
                self.assertEqual(a['mode'], b['mode'])
            if Path(path).name in ('platform-role-self', 'platform-github-token', 'platform-plan-source'):
                self.assertIn('both', row)
                self.assertEqual(b['fixed'], 'regular')
            else:
                self.assertEqual(b['fixed'], verify.CURRENT + '/' + b['shelf_path'])
        self.assertEqual(self.manifest['current'][verify.CURRENT]['pre'].split('/')[-1],
                         '16613ed291fabe040774b454d504f9cff45e87e3')

    def test_fixed_delta_and_pin(self):
        rows = self.manifest['fixed_regular']
        self.assertEqual({p for p, r in rows.items() if 'both' not in r}, {
            '/etc/sudoers.d/platform-openclaw-operator', '/etc/arcforge/platform/secret-register.toml',
            '/usr/local/libexec/platform-runner/platform-operator-command'})
        pin = rows['/etc/arcforge/platform/box-users-sync.ref']['both']
        self.assertEqual((pin['mode'], pin['sha256']),
                         ('0644', 'a8fe3e9d4c979b26341684a879433b93040f333e659c39ac1d14c0f668e36549'))

    def test_only_named_register_row_added(self):
        def register(commit):
            return tomllib.loads(verify.blob(commit, 'docs/secrets/register.toml').decode())
        old, new = register(verify.BASE), register(verify.TARGET)
        added = [r for r in new['secret'] if r not in old['secret']]
        self.assertEqual([r['id'] for r in added], ['gateway-stack-reader-machine'])
        new['secret'].remove(added[0])
        self.assertEqual(old, new)

    def test_only_named_sudo_rule_added(self):
        rule = b'arc-operator ALL=(root) NOPASSWD: /usr/local/sbin/platform-customer-gateway ^bubblewrap-audit c235hc [0-9a-f]{40}$\n'
        old, new = verify.sudo_bytes(verify.BASE), verify.sudo_bytes(verify.TARGET)
        self.assertEqual(new.count(rule), 1)
        self.assertEqual(new.replace(rule, b''), old)
        for policy in (old, new):
            subprocess.run(['/usr/sbin/visudo', '-cf', '-'], input=policy, check=True, stdout=subprocess.PIPE)

    def test_dropped_tool_rejected(self):
        edited = dict(self.manifest, tools=dict(self.manifest['tools']))
        del edited['tools']['/usr/local/sbin/platform-role-self']
        with TemporaryDirectory() as work:
            path = Path(work) / 'incomplete.json'
            path.write_text(json.dumps(edited, indent=2) + '\n')
            proc = subprocess.run([sys.executable, verify.__file__, '--manifest', path], capture_output=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn(b'Mismatch:', proc.stderr)


if __name__ == '__main__':
    unittest.main()
