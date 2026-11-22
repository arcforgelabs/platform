"""Real sparse regular files + synthetic namespace; never mount, fetch, boot or use a device."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import image
import receipt
from safeio import ENV, M

VERSION = b'debugfs 1.47.0 (5-Feb-2023)\n'
ROOT = b'Inode: 2   Type: directory    Mode:  0755   Flags: 0x80000\nUser: 0   Group: 0   Project: 0   Size: 4096\n'


class DiskLookup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def disk(self, tree, size):
        disk = self.work/'synthetic.raw'
        with disk.open('xb') as f: f.truncate(size)
        offset = M
        length = size - 2*M
        subprocess.run(['/usr/sbin/sfdisk','--quiet','--no-reread','--no-tell-kernel',disk],
                       input=f'label: gpt\nstart=2048,size={length//512},type=L\n'.encode(),check=True,timeout=10)
        subprocess.run(['/usr/sbin/mke2fs','-q','-F','-t','ext4','-b','4096','-L','cloudimg-rootfs',
                        '-E',f'offset={offset},nodiscard,lazy_itable_init=1,lazy_journal_init=1',
                        '-d',tree,disk,str(length//4096)],check=True,timeout=30)
        return disk,offset

    def test_sparse_offset_all_paths(self):
        tree = self.work/'tree'
        (tree/'etc/cloud').mkdir(parents=True)
        (tree/'etc/cloud').chmod(0o3710)
        raw, offset = self.disk(tree,3758096384)  # Same logical disk length as 05b02714 test_image_budget.VIRTUAL.
        self.assertLess(raw.stat().st_blocks*512,64*M)
        self.assertEqual((raw,offset),image.root_partition(self.work,raw))
        old = raw.stat()
        rows = receipt.disk_rows(raw,offset)
        self.assertEqual(len(rows),41)
        self.assertEqual(rows['/etc/cloud'],dict(kind='dir',uid=os.getuid(),gid=os.getgid(),mode='3710'))
        self.assertEqual(rows['/etc/cloud/cloud.cfg.d'],dict(kind='absent'))
        self.assertFalse((self.work/'root.ext4').exists())
        self.assertEqual(raw.stat().st_mtime_ns,old.st_mtime_ns)
        # Compare modes on the SAME offset, both positive and missing, without substituting -c in the reader.
        for p in ['/','/etc/cloud','/etc/cloud/cloud.cfg.d']:
            for args in ([],['-c']):
                for extra in ({},{'DEBUGFS_PAGER':'/bin/cat','PAGER':'/bin/cat'}):
                    r=subprocess.run(['/usr/sbin/debugfs',*args,'-R','stat '+p,f'{raw}?offset={offset}'],
                                     env=ENV | extra,stdin=subprocess.DEVNULL,capture_output=True,check=True,timeout=10)
                    self.assertEqual(receipt.debug_row(p,r.stdout,r.stderr),rows[p])

    def test_never_descend_through_symlink(self):
        tree = self.work/'tree'
        (tree/'other/cloud').mkdir(parents=True)
        (tree/'etc').symlink_to('other')
        raw,offset = image.root_partition(self.work,self.disk(tree,32*M)[0])
        real = subprocess.run
        with patch('receipt.subprocess.run',wraps=real) as runs, self.assertRaises(ValueError):
            receipt.disk_rows(raw,offset)
        self.assertEqual([call.args[0][2] for call in runs.call_args_list],['stat /','stat /etc'])
        # Using the nested name directly would have followed that symlink.
        r = real(['/usr/sbin/debugfs','-R','stat /etc/cloud',f'{raw}?offset={offset}'],env=ENV,
                 stdin=subprocess.DEVNULL,check=True,capture_output=True,timeout=5)
        self.assertEqual(receipt.debug_row('/etc/cloud',r.stdout,r.stderr)['kind'],'dir')

    def test_invalid_inputs(self):
        tree = self.work/'tree'; tree.mkdir()
        raw,offset = self.disk(tree,32*M)
        for name in ['symlink','query?offset=2']:
            p=self.work/name; p.symlink_to(raw)
            with self.assertRaisesRegex(ValueError,'ambiguous disk'): image.root_partition(self.work,p)
        with raw.open('r+b') as f:
            f.seek(offset+1024+4); f.write(b'\xff'*4)
        with self.assertRaisesRegex(ValueError,'extends beyond'): image.root_partition(self.work,raw)
        # A broken filesystem or wrong offset is never treated as absence.
        with self.assertRaises((ValueError,subprocess.CalledProcessError)): receipt.disk_rows(raw,0)

    def test_exact_absence_only(self):
        missing = b'/etc: File not found by ext2_lookup \n'
        self.assertEqual(receipt.debug_row('/etc',b'',VERSION+missing),{'kind':'absent'})
        for p,out,err in [('/',b'',VERSION+missing.replace(b'/etc:',b'/:')),('/usr',b'',VERSION+missing),
                          ('/etc',b'',VERSION),('/etc',b'',VERSION+missing+b'error\n'),
                          ('/etc',ROOT,VERSION+missing),('/etc',ROOT+ROOT,VERSION),('/etc',b'',b'I/O error'),
                          ('/etc',ROOT.replace(b'directory',b'regular'),VERSION)]:
            with self.assertRaises(ValueError): receipt.debug_row(p,out,err)

    def test_total_deadline_no_partial_return(self):
        def valid(cmd,**kw):
            self.assertEqual(cmd[:2],['/usr/sbin/debugfs','-R'])
            self.assertEqual(kw['env']['DEBUGFS_PAGER'], '/bin/cat')
            kw['stdout'].write(ROOT); kw['stderr'].write(VERSION)
        with patch('receipt.monotonic',side_effect=[100,100,185,191]), patch('receipt.subprocess.run',side_effect=valid) as runs:
            with self.assertRaisesRegex(TimeoutError,'inventory deadline'): receipt.disk_rows(self.work/'raw',M)
            self.assertEqual([c.kwargs['timeout'] for c in runs.call_args_list],[60,5])
        with patch('receipt.subprocess.run',side_effect=subprocess.TimeoutExpired('debugfs',60)) as runs:
            with self.assertRaises(subprocess.TimeoutExpired): receipt.disk_rows(self.work/'raw',M)
            self.assertEqual(runs.call_count,1)
        with patch('receipt.subprocess.run',side_effect=subprocess.CalledProcessError(1,'debugfs')):
            with self.assertRaises(subprocess.CalledProcessError): receipt.disk_rows(self.work/'raw',M)


if __name__ == '__main__': unittest.main()
