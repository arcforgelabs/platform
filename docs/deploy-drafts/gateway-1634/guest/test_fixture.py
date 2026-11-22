"""Local proof without KVM, sudo, root ownership, system services or Ansible."""
import base64
import gzip
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import boot
import guest
import prepare


class Fixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = prepare.baseline()

    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)

    def check_tree(self):
        guest.verify(self.root, self.model, (os.getuid(), os.getgid()))

    def test_baseline_and_drift(self):
        guest.install(self.root, self.model)
        self.check_tree()
        current = self.root / 'opt/platform-tools/current'
        self.assertEqual(current.readlink().name, '16613ed291fabe040774b454d504f9cff45e87e3')
        self.assertEqual(len(self.model['files']), 45 + 3 + 10)
        self.assertEqual(len(self.model['links']), 42 + 1)
        self.assertEqual((self.root / 'etc/arcforge/platform/box-users-sync.ref').read_bytes(),
                         b'aba85749b4943efe44e22c89d4331be5f578fefd\n')
        extra = self.root / self.model['shelf'][1:] / 'extra'
        extra.touch()
        with self.assertRaisesRegex(ValueError, 'unexpected shelf content'):
            self.check_tree()
        extra.unlink()
        absent = self.root / 'usr/local/libexec/platform-runner/platform-stack-keys'
        absent.symlink_to('/does-not-exist')
        with self.assertRaisesRegex(ValueError, 'expected absent'):
            self.check_tree()
        absent.unlink()
        pin = self.root / 'etc/arcforge/platform/box-users-sync.ref'
        pin.chmod(0o666)
        with self.assertRaisesRegex(ValueError, 'box-users-sync.ref'):
            self.check_tree()
        pin.chmod(0o644)
        pin.write_text('wrong\n')
        with self.assertRaisesRegex(ValueError, 'box-users-sync.ref'):
            self.check_tree()
        with self.assertRaisesRegex(ValueError, 'already exists'):
            guest.install(self.root, self.model)

    def test_refuse_parent_symlink_before_install(self):
        (self.root / 'etc').symlink_to('/')
        with self.assertRaisesRegex(ValueError, 'parent link'):
            guest.install(self.root, self.model)
        self.assertFalse((self.root / 'opt').exists())

    def test_generated_seed(self):
        seed = self.root / 'seed'
        prepare.seed(seed)
        self.assertEqual({p.name for p in seed.iterdir()}, {'meta-data', 'network-config', 'user-data'})
        config = json.loads((seed / 'user-data').read_text().split('\n', 1)[1])
        self.assertEqual(config['users'], [])
        self.assertFalse(config['allow_public_ssh_keys'])
        self.assertEqual(config['cloud_init_modules'], ['set_hostname', 'write_files'])
        self.assertEqual(config['runcmd'], [['/usr/bin/python3', '-I', '/run/rehearsal/guest.py']])
        payload = {d['path']: gzip.decompress(base64.b64decode(d['content'], validate=True)) for d in config['write_files']}
        self.assertEqual(set(payload), {'/run/rehearsal/baseline.json', '/run/rehearsal/guest.py'})
        self.assertEqual(json.loads(payload['/run/rehearsal/baseline.json']), self.model)
        self.assertEqual(payload['/run/rehearsal/guest.py'], (prepare.HERE / 'guest.py').read_bytes())
        with self.assertRaises(FileExistsError):
            prepare.seed(seed)

    def test_no_host_install_or_unpinned_image(self):
        failure = subprocess.run(['/usr/bin/python3', '-I', prepare.HERE / 'guest.py'], capture_output=True)
        self.assertNotEqual(failure.returncode, 0)
        self.assertIn(b'not the isolated rehearsal guest', failure.stderr)
        bad_image = self.root / 'image'
        bad_image.write_bytes(b'not the pinned image')
        with self.assertRaisesRegex(ValueError, 'refusing boot'):
            boot.check_image(bad_image)
        args = boot.qemu_args()
        self.assertEqual(args[args.index('-nic') + 1], 'none')
        self.assertFalse({'-netdev', '-virtfs', '-fsdev', '-qmp', '-incoming'} & set(args))


if __name__ == '__main__':
    unittest.main()
