"""Local proof only. Never manufacture missing release assets or a trusted lock."""
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from zipfile import ZipFile

import inputs as d

HERE = Path(__file__).resolve().parent


class InputsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)

    def cli(self, *args):
        return subprocess.run([sys.executable, '-B', str(HERE / 'inputs.py'), *args],
                              cwd=self.base, capture_output=True, text=True)

    def test_plan_from_real_pins(self):
        r = self.cli('plan')
        self.assertEqual(r.returncode, 0, r.stderr)
        p = json.loads(r.stdout)
        self.assertEqual(len(p['assets']), 15)
        self.assertEqual(len(p['role_apt_names']), 11)
        self.assertEqual(p['assets']['ansible_core-2.21.5-py3-none-any.whl']['sha256'],
                         '08886f9f3e23d129aa98a01271c4a47833516e1cb7c737a246788cb474f41222')
        self.assertIn(d.IMAGE.encode(), d.blob('b64268c43544f711e35c4dc3ef69820e70564f24',
                        'docs/deploy-drafts/gateway-1634/guest/boot.py'))

    def test_empty_cache_no_output(self):
        cache = self.base / 'cache'
        cache.mkdir()
        output = self.base / 'new'
        r = self.cli('build', 'release', cache, output)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('ansible_core-2.21.5', r.stderr)
        self.assertIn('crabbox_arcforge-22f70b8', r.stderr)
        self.assertFalse(output.exists())

    def test_runtime_source_and_tamper(self):
        rt = self.base / 'runtime'
        d.runtime(rt, True)
        d.runtime(rt, False)
        installer = rt / 'scripts/install-ansible'
        self.assertEqual(d.sha(installer.read_bytes()), d.plan()['installer_sha256'])
        installer.write_bytes(installer.read_bytes() + b'\n')
        with self.assertRaisesRegex(ValueError, 'wrong runtime'):
            d.runtime(rt, False)

    def test_symlink_is_not_an_input(self):
        path = self.base / 'versions.yaml'
        path.symlink_to(d.ROOT / 'versions.yaml')
        with self.assertRaisesRegex(ValueError, 'regular input'):
            d.check_file(path, d.plan()['versions_sha256'])

    def test_wrong_bytes_fail_even_when_named_correctly(self):
        asset, pin = next(iter(d.plan()['assets'].items()))
        path = self.base / asset
        path.write_bytes(d.blob(d.PRE, 'versions.yaml'))
        with self.assertRaisesRegex(ValueError, 'wrong SHA-256'):
            d.check_file(path, pin['sha256'])

    def test_member_hashes_and_ambiguity(self):
        # Real source bytes for archive-reader tests, never accepted as tool releases.
        name = 'scripts/install-ansible'
        source = self.base / 'source'
        source.write_bytes(d.blob(d.PRE, name))
        expected = {name: d.plan()['installer_sha256']}
        for ext in ('tar.gz', 'zip'):
            path = self.base / ('source.' + ext)
            if ext == 'zip':
                with ZipFile(path, 'w') as z:
                    z.write(source, name)
            else:
                with tarfile.open(path, 'w:gz') as t:
                    t.add(source, './' + name)
            self.assertEqual(d.members(path, [name]), expected)
            with self.assertRaisesRegex(ValueError, 'missing release member'):
                d.members(path, ['not-in-this-archive'])
        with tarfile.open(self.base / 'dup.tar.gz', 'w:gz') as t:
            t.add(source, name)
            t.add(source, './' + name)
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            d.members(self.base / 'dup.tar.gz', [name])

    def test_ubuntu_needs_external_pin_and_matching_lock(self):
        r = self.cli('verify', 'ubuntu', self.base)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('independently reviewed', r.stderr)
        (self.base / d.LOCK).write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError, 'wrong Ubuntu lock SHA-256'):
            d.ubuntu_inputs(self.base, d.IMAGE, d.plan())

    def test_duplicate_lock_keys_are_ambiguous_even_if_bytes_match(self):
        raw = b'{"debs":{},"debs":{}}'
        (self.base / d.LOCK).write_bytes(raw)
        with self.assertRaisesRegex(ValueError, 'duplicate key'):
            d.ubuntu_inputs(self.base, d.sha(raw), d.plan())

    def test_solver_cannot_use_hosts_installed_apt(self):
        (self.base / d.STATUS).write_bytes(b'')
        d.simulate(self.base, [], [])  # Empty solution succeeds; failure below is the missing package.
        with self.assertRaisesRegex(ValueError, 'no offline apt solution'):
            d.simulate(self.base, [], ['apt'])


if __name__ == '__main__':
    unittest.main()
