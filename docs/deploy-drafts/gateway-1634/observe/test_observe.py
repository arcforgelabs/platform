"""Offline tests. No QEMU, real image, network, role, system service or mount."""
import base64
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from contextlib import ExitStack
from unittest.mock import patch

import image
import job
import probe
import receipt
from safeio import M


class Observation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def test_inventory(self):
        self.assertEqual(len(probe.PATHS), 41)
        # Expanded cc5a913c check-fragments missing_positive_parents, joined with LF, no trailing LF.
        self.assertEqual(hashlib.sha256('\n'.join(probe.PATHS).encode()).hexdigest(),
                         '449faba667f6a2270f3b2b3361164b189958b1c8b503e2f1502d650a74182d5a')

    def test_seed_diff(self):
        base, new = self.work/'base', self.work/'observed'
        job.prepare.seed(base)
        job.seed(new)
        def cfg(p):
            return json.loads((p/'user-data').read_text().split('\n',1)[1])
        first, second = cfg(base), cfg(new)
        observer = second['write_files'].pop()
        self.assertEqual(observer['path'], '/run/rehearsal/probe.py')
        self.assertEqual(gzip.decompress(base64.b64decode(observer['content'])), (job.HERE/'probe.py').read_bytes())
        cmd = ['/usr/bin/python3','-I',observer['path']]
        self.assertEqual(second['runcmd'], ['set -e', cmd+['pre'], *first['runcmd'], cmd+['post']])
        second['runcmd'] = first['runcmd']
        self.assertEqual(first, second)
        for name in ['meta-data','network-config']:
            self.assertEqual((base/name).read_bytes(),(new/name).read_bytes())
        for script, pin in [('guest.py','adf9069f715b216988484bf2acea1539b7a1e9d66c3548231b8fca3322d0acbf'),
                            ('prepare.py','cbf237a90521bd047e3edcf72f61b03a99be4d9d5134df6c9e4561abe5c686cb'),
                            ('boot_tcg.py','a144f5cdecc38b3d391271c686a681e89be3bc5d90e141a3005017f65429fdb6')]:
            self.assertEqual(hashlib.sha256((job.prepare.HERE/script).read_bytes()).hexdigest(),pin)

    def test_probe(self):
        root=self.work
        (root/'etc').mkdir(mode=0o700)
        (root/'etc').chmod(0o2710)
        self.assertEqual(probe.inode(root,'/etc'), ('dir',os.getuid(),os.getgid(),'2710'))
        self.assertEqual(probe.inode(root,'/etc/missing/child'), ('absent',))
        (root/'link').symlink_to(root/'etc')
        for p in ['/link','/link/child']:
            with self.assertRaises((OSError,ValueError)): probe.inode(root,p)
        text='1 0 1:1 / / rw - ext4 dev rw\n2 1 0:2 / /run rw - tmpfs tmpfs rw'
        probe.mount_check(text)
        for bad in [text.replace('tmpfs','ext4'), text.splitlines()[0], text+'\n'+text.splitlines()[1],
                    text+'\n3 1 1:1 /etc /etc/cloud rw - ext4 dev rw']:
            with self.assertRaises(ValueError): probe.mount_check(bad)

    def test_real_unmounted_partition(self):
        fs, disk, tree = (self.work/n for n in ('fs','disk','tree'))
        (tree/'etc/cloud').mkdir(parents=True)
        (tree/'etc/cloud').chmod(0o1775)
        with fs.open('xb') as f: f.truncate(12*M)
        subprocess.run(['/usr/sbin/mke2fs','-q','-F','-t','ext4','-L','cloudimg-rootfs','-d',tree,fs],check=True)
        with disk.open('xb') as f: f.truncate(16*M)
        subprocess.run(['/usr/sbin/sfdisk','--quiet','--no-reread','--no-tell-kernel',disk],
                       input=b'label: gpt\nstart=2048,size=1024,type=U\nstart=4096,size=24576,type=L\n',check=True)
        with fs.open('rb') as src, disk.open('r+b') as dst:
            dst.seek(4096*512); shutil.copyfileobj(src,dst)
        before = image.digest(disk)
        raw, offset = image.root_partition(self.work,disk)
        self.assertEqual((raw, offset), (disk, 4096*512))
        self.assertFalse((self.work/'root.ext4').exists())
        rows = receipt.disk_rows(raw, offset)
        self.assertEqual(before,image.digest(raw))
        self.assertEqual(rows['/etc/cloud'],dict(kind='dir', uid=os.getuid(), gid=os.getgid(), mode='1775'))
        self.assertEqual(rows['/etc/arcforge/secrets'],dict(kind='absent'))
        self.assertEqual(sorted(rows),probe.PATHS)

    def test_auth_before_parser(self):
        qcow = self.work/'image'
        qcow.write_bytes(b'bad input')
        with patch('image.header', side_effect=AssertionError), self.assertRaisesRegex(ValueError,'image pin'):
            image.extract(self.work,qcow,job.boot_tcg.IMAGE_SHA)
        # Supplying an unauthenticated file must fail independently of staging availability.
        with self.assertRaisesRegex(ValueError,'protected cloud ring'):
            image.signed(self.work,'/usr/share/keyrings/ubuntu-cloudimage-keyring.gpg',qcow,qcow)

    def test_launch_sequence_without_boot(self):
        # Replace all external effects of observe() with recorders. Real parser handles the transcript.
        qcow, part = self.work/'signed-base', self.work/'slice'
        qcow.touch(); part.touch()
        disk = {p:dict(kind='absent') for p in probe.PATHS}
        calls = []
        def recorded(name, result=None):
            def stub(*args, **kwargs):
                calls.append((name,args,kwargs))
                return result
            return stub
        def fake_qemu(*args, **kwargs):
            recorded('qemu')(*args, **kwargs)
            pre, post = ['\n'.join(f'{probe.PREFIX} {ph} {i} absent' for i in range(41)) for ph in ('pre','post')]
            (self.work/'serial.log').write_text('\n'.join((pre,job.boot_tcg.PASS,post)))
        with ExitStack() as patches:
            for target, result in [('authenticated',qcow),('extract',(part,4096*512)),('disk_rows',disk),
                                   ('boot_tcg.check_image',None),('room',None),('run',None),
                                   ('shutil.copyfile',None),('seed',None)]:
                patches.enter_context(patch('job.'+target,recorded(target,result)))
            patches.enter_context(patch('job.subprocess.run',fake_qemu))
            self.assertEqual(len(job.observe(self.work)),41)
        self.assertEqual([n for n,_,_ in calls],['authenticated','extract','disk_rows','boot_tcg.check_image',
                         'room','run','shutil.copyfile','seed','run','qemu','boot_tcg.check_image'])
        self.assertEqual(calls[5][1][0],['/usr/bin/qemu-img','create','-f','qcow2','-F','qcow2',
                                        '-b',qcow.name,'disk.qcow2'])
        _,(args,),kw=calls[-2]
        self.assertEqual(args,job.boot_tcg.qemu_args())
        self.assertEqual(args[args.index('-nic')+1],'none')
        self.assertEqual(set(kw['env']),{'PATH','LC_ALL','HOME','TMPDIR'})
        self.assertEqual(kw['timeout'],1200)
        self.assertEqual(kw['stdin'],subprocess.DEVNULL)
        self.assertFalse(part.exists())

    def test_nonhosted_refusal(self):
        with patch.dict(os.environ,{},clear=True), patch('job.observe',side_effect=AssertionError), self.assertRaises(ValueError):
            job.main()

    def test_serial(self):
        success = job.boot_tcg.PASS
        phases = ['\n'.join(f'{probe.PREFIX} {ph} {i} '+('dir 0 3 3710' if i == 0 else 'absent')
                           for i in range(41)) for ph in ('pre','post')]
        raw = ('private boot noise\n'+phases[0]+'\n'+success+'\n'+phases[1]).encode()
        obs = receipt.serial_rows(raw,success)
        self.assertEqual(obs['post']['/'], dict(kind='dir',uid=0,gid=3,mode='3710'))
        for bad in [raw+raw, raw.replace(success.encode(),b''), raw.replace(b'pre 1 ',b'pre 2 '),
                    raw.replace(b'3710',b'8888'), raw.replace(b'absent',b'absent 0755'),
                    raw.replace(b'dir 0',b'dir 4294967296'), b'q'*(M+1)]:
            with self.assertRaises(ValueError): receipt.serial_rows(bad,success)
        for out, err in [(b'',b'debugfs 1.2 (today)\n/etc: permission denied\n'), (b'noise', b'')]:
            with self.assertRaises(ValueError): receipt.debug_row('/etc',out,err)
        disk = obs['post'].copy()
        disk['/run/rehearsal'] = obs['post']['/']
        obs['post']['/etc/arcforge'] = obs['post']['/']
        rows = {r['path']:r for r in receipt.records(disk,obs)}
        self.assertEqual(rows['/run/rehearsal']['phase_comparison'],'image-only')
        self.assertEqual(rows['/run/rehearsal']['smoke_fs'],'run-tmpfs')
        self.assertEqual(rows['/etc/arcforge']['phase_comparison'],'appeared-during-original-setup')


if __name__ == '__main__':
    unittest.main()
