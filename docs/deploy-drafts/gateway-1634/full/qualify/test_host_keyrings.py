from pathlib import Path
from types import SimpleNamespace
import stat
import tempfile
import unittest
import keyrings as k


class NobleKeyrings(unittest.TestCase):
    def test_runner_source_with_packaged_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            for name in k.PINS:
                path=Path(d)/name
                data=(k.SOURCE/name).read_bytes(); path.write_bytes(data); path.chmod(0o777)
                self.assertEqual(data,k.checked_bytes(path,anchor=False))
                path.write_bytes(bytes([data[0]^1])+data[1:])
                with self.assertRaisesRegex(ValueError,'digest mismatch'): k.checked_bytes(path,anchor=False)
                path.unlink(); path.symlink_to(k.SOURCE/name)
                with self.assertRaises(OSError): k.checked_bytes(path,anchor=False)

    def test_protected_paths_report_failed_predicate(self):
        cases=[(stat.S_IFREG|0o777,0,'writable mode 0777'),(stat.S_IFREG|0o444,1000,'owner uid 1000'),
               (stat.S_IFLNK|0o777,0,'wrong file type')]
        for mode,uid,text in cases:
            with self.assertRaisesRegex(ValueError,text):
                k.protected('ring',SimpleNamespace(st_uid=uid,st_mode=mode),False)
        with self.assertRaisesRegex(ValueError,'writable mode'):
            k.protected('parent',SimpleNamespace(st_uid=0,st_mode=stat.S_IFDIR|0o777),True)
