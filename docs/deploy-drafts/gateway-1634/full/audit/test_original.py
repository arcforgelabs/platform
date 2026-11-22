"""Synthetic original-image proof. No mount, device, guest execution or download."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import original


class Formats(unittest.TestCase):
    def test_bad_or_incomplete_listing(self):
        dots = b'/2/040755/0/0/.//\n/2/040755/0/0/..//\n'
        row = b'/12/100644/0/0/example.postinst/10/\n'
        for raw in (dots + row, dots + row + row + b'\n', dots + row.replace(b'/10/', b'//') + b'\n',
                    dots + row.replace(b'example', b'bad\nname') + b'\n', dots.replace(b'/2/', b'/3/') + b'\n'):
            with self.subTest(), self.assertRaises(ValueError):
                original.entries(raw, 2, 2)

    def test_zero_inode_is_diagnosed_not_accepted(self):
        # Exact row form observed after removing the first file in a noninitial
        # directory block of a disposable ext4 fixture with stock debugfs.
        raw = b'/2/040755/0/0/.//\n/2/040755/0/0/..//\n/0/000000/0/0/fixture-0035.list/0/\n\n'
        with self.assertRaises(ValueError) as refused:
            original.entries(raw, 2, 2)
        import control_schema
        self.assertEqual(control_schema.original_reason(refused.exception), 'zero-inode')

    def test_registry_owner_validation(self):
        self.assertEqual(original.file_owners(b'/dir/name x.y+2:amd64/noawait\n/dir/name other\n'),
                         {'x.y+2:amd64', 'other'})
        for raw in (b'/path aa', b'/dir/../name aa\n', b'/dir  aa\n', b'/dir aa\r\n', b'/dir aa:bad;cmd\n',
                    b'/dir aa/unknown\n', b'/dir aa\n/dir aa/noawait\n', b'/dir aa\n'*4097):
            with self.subTest(), self.assertRaises(ValueError):
                original.file_owners(raw)


@unittest.skipUnless(all(os.access('/usr/sbin/'+t, os.X_OK) for t in ('debugfs', 'mke2fs')),
                     'requires host e2fsprogs for the synthetic ext reader')
class ExtReader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.work = Path(tmp.name)
        root = cls.work/'src'
        info, triggers = (root/'var/lib/dpkg'/name for name in ('info', 'triggers'))
        for d in (info, triggers):
            d.mkdir(parents=True)
        cls.registry = b'/usr/share/fixture file-owner:amd64/noawait\n'
        (triggers/'File').write_bytes(cls.registry)
        (triggers/'Unincorp').touch()
        for member in original.MEMBERS - {'triggers'}:
            (info/('lib.sample+1:amd64.'+member)).write_bytes(member.encode()+b'\x00fixture\n')
        for name in ('scriptless.list', 'explicit-owner.triggers', 'explicit-owner.postinst', 'file-owner:amd64.postinst',
                     'ambiguous:amd64.postrm', 'ambiguous:i386.list'):
            (info/name).write_bytes(b'interest-noawait demo\n' if name.endswith('.triggers') else b'synthetic')
        (info/'sym-owner.postinst').symlink_to('file-owner:amd64.postinst')
        (info/'hard-owner.postinst').write_bytes(b'synthetic')
        os.link(info/'hard-owner.postinst', root/'linked')
        with (info/'huge-owner.postinst').open('wb') as f:
            f.truncate(4*original.M+1)
        fs = cls.work/'ext'
        with fs.open('wb') as f:
            f.truncate(12*original.M)
        subprocess.run(['/usr/sbin/mke2fs', '-Fqt', 'ext4', '-d', root, fs], check=True, timeout=20,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # Same kind of libext2fs locator used by image.raw_status().
        cls.raw = cls.work/'disk.raw'
        with cls.raw.open('wb') as out, fs.open('rb') as src:
            out.seek(4096)
            shutil.copyfileobj(src, out)
        cls.part = str(cls.raw)+'?offset=4096'
        fs.unlink()

    def test_bounded_scope_exact_bytes_and_no_writes(self):
        before = hashlib.sha256(self.raw.read_bytes()).digest()
        with patch.object(original, 'run', wraps=original.run) as runner:
            controls, registry, pending = original.collect(self.work, self.part, ['lib.sample+1', 'scriptless', 'new-pkg'])
        for call in runner.call_args_list:
            argv = call.args[0]
            self.assertEqual(argv[:2], ['/usr/sbin/debugfs', '-R'])
            self.assertRegex(argv[2], r'^(ls -p|stat|cat) <[1-9][0-9]*>$')
            self.assertEqual(argv[3:], [self.part])
        self.assertEqual((registry, pending), (self.registry, b''))
        self.assertEqual(controls, {
            'lib.sample+1:amd64': {m: m.encode()+b'\x00fixture\n' for m in original.MEMBERS-{'triggers'}},
            'scriptless': {}, 'explicit-owner': {'postinst': b'synthetic', 'triggers': b'interest-noawait demo\n'},
            'file-owner:amd64': {'postinst': b'synthetic'}})
        self.assertEqual(before, hashlib.sha256(self.raw.read_bytes()).digest())

    def test_linked_oversized_ambiguous_and_invalid(self):
        for name in ('hard-owner', 'sym-owner', 'huge-owner', 'ambiguous', 'bad;name', '../escape'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                original.collect(self.work, self.part, [name])

    def test_budgets(self):
        from control_schema import original_reason
        probes=[('MAX_FILES',1,'file-count'),('MAX_DECLARATIONS',0,'declaration-count'),
                ('MAX_TOTAL',len(self.registry),'bytes'),('MAX_OWNERS',1,'owners')]
        for constant,cap,code in probes:
            with self.subTest(constant=constant), patch.object(original,constant,cap), self.assertRaises(ValueError) as exc:
                original.collect(self.work,self.part,[])
            self.assertEqual(original_reason(exc.exception),code)
        with patch.object(original.time,'monotonic',side_effect=[0,121]), self.assertRaises(ValueError) as exc:
            original.collect(self.work,self.part,[])
        self.assertEqual(original_reason(exc.exception),'deadline')

    def test_inconsistent_stat_and_incomplete_read(self):
        actual = original.run
        for kind in ('size', 'short'):
            def inconsistent(cmd, *args, **kwargs):
                result = actual(cmd, *args, **kwargs)
                if kind == 'size' and cmd[2].startswith('stat ') and b'Type: regular ' in result:
                    return result.replace(b'   Size: ', b'   Size: 1', 1)
                if kind == 'short' and cmd[2].startswith('cat '):
                    return result[:-1]
                return result
            with self.subTest(kind=kind), patch.object(original, 'run', side_effect=inconsistent), self.assertRaises(ValueError):
                original.collect(self.work, self.part, [])


if __name__ == '__main__':
    unittest.main()
