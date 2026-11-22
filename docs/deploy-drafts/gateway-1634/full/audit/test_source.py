"""Local proof; needs Git and the reader's system Python/PyYAML, not any original Git DB."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

import source


class SourceTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        # Model a source distribution without .git, plus one unwanted file.
        full = self.work / 'review' / source.LAYOUT
        for name in (*source.READER, 'audit/source.py', 'audit/source-witness.json'):
            (full / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source.FULL / name, full / name)
        (full / 'audit/unwanted').touch()
        self.script = full / 'audit/source.py'
        self.witness = full / 'audit/source-witness.json'
        self.root = self.work / 'reader'
        self.root.mkdir(mode=0o700)

    def prepare(self):
        return subprocess.run([sys.executable, '-B', self.script, 'prepare', self.root], cwd=self.work,
                              capture_output=True, umask=0o077, env={'PATH': '/usr/bin:/bin'})

    def test_isolated_reader(self):
        self.prepare().check_returncode()
        full = self.root / source.LAYOUT
        staged = {str(p.relative_to(full)) for p in full.rglob('*') if p.is_file()}
        self.assertEqual(staged, set(source.READER))
        for path in (self.root, *self.root.rglob('*')):
            self.assertEqual(path.stat().st_uid, os.geteuid())
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o755 if path.is_dir() else 0o644)
        objs = source.git(self.root, 'cat-file', '--batch-check=%(objectname)', '--batch-all-objects')
        self.assertEqual(set(objs.decode().splitlines()), set(json.loads(self.witness.read_bytes())))
        self.assertEqual(len(objs.splitlines()), 21)
        self.assertFalse((self.root / '.git/objects/info/alternates').exists())
        self.assertEqual(source.git(self.root, 'remote'), b'')
        self.assertEqual(source.git(self.root, 'for-each-ref'), b'')
        plan = subprocess.check_output([sys.executable, '-B', full / 'deps/inputs.py', 'plan'], cwd=self.work)
        self.assertEqual(hashlib.sha256(plan).hexdigest(), 'aa0b40f2cafa8edcc13344f22a472bb1bed0053a7b8f67d6ce56dbc878893798')
        self.assertEqual(subprocess.check_output([sys.executable, '-B', self.script, 'export', self.root]),
                         self.witness.read_bytes())

    def test_changed_blob(self):
        obj = json.loads(self.witness.read_bytes())
        next(r for r in obj.values() if r['type'] == 'blob')['lines'].append('changed')
        self.witness.write_bytes(source.encode(obj))
        self.assertNotEqual(self.prepare().returncode, 0)

    def test_missing_tree(self):
        obj = json.loads(self.witness.read_bytes())
        del obj[next(k for k, r in obj.items() if r['type'] == 'tree')]
        self.witness.write_bytes(source.encode(obj))
        self.assertNotEqual(self.prepare().returncode, 0)

    def test_extra_valid_object(self):
        obj = json.loads(self.witness.read_bytes())
        obj['e69de29bb2d1d6434b8b29ae775ad8c2e48c5391'] = {'type': 'blob', 'lines': ['']}
        self.witness.write_bytes(source.encode(obj))
        self.assertNotEqual(self.prepare().returncode, 0)

    def test_existing_data_untouched(self):
        (self.root / 'keep').touch()
        self.assertNotEqual(self.prepare().returncode, 0)
        self.assertEqual(list(self.root.iterdir()), [self.root / 'keep'])


if __name__ == '__main__':
    unittest.main()
