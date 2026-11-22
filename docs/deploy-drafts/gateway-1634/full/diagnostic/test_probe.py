"""Offline boundary fixtures. Exercise actual require_guest(), not mocked refusal strings."""
from contextlib import ExitStack
from pathlib import Path
import io
import os
import stat
import sys
import unittest
from types import SimpleNamespace,ModuleType
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.extend(str(HERE.parent/d) for d in ('driver','qualify','observe'))
import probe,codes,admission
import control,diagnostic_seed


class Paths(unittest.TestCase):
    def setUp(self):
        # Same positive observations as the reviewed driver admission unit fixture, not a guest transcript.
        self.stack=ExitStack(); self.addCleanup(self.stack.close)
        self.diag=ModuleType('diagnostic_admission')
        exec(diagnostic_seed.inputs()['admission.py'], self.diag.__dict__)
        self.stack.enter_context(patch.object(probe,'admission',self.diag))
        self.root='25 1 253:1 / / rw,relatime - ext4 /dev/vda1 rw\n'
        self.fs={'/proc/1/comm':'systemd','/sys/class/dmi/id/product_serial':'fixture-1634-no-network',
                 '/sys/class/net/lo/type':'772','/sys/block/vda/ro':'0','/sys/block/vdb/ro':'1',
                 '/sys/class/block/vda1/dev':'253:1','/sys/bus/virtio/devices/v0/device':'0x0002',
                 '/sys/bus/virtio/devices/v1/device':'0x0002','/proc/self/mountinfo':self.root,
                 '/etc/nsswitch.conf':'hosts: files','/etc/resolv.conf':'nameserver 127.0.0.53',
                 '/etc/passwd':'root:x:0:0::/:/bin/sh'}
        self.dirs={'/sys/class/net':['lo'],'/sys/bus/virtio/devices':['v0','v1'],'/sys/block':['vda','vdb'],'/etc/ssh':[]}
        for n,val in [('os.getuid',0),('os.geteuid',0),('platform.system','Linux'),('platform.machine','x86_64'),
                      ('platform.freedesktop_os_release',{'ID':'ubuntu','VERSION_ID':'26.04'}),
                      ('socket.gethostname','rehearsal-1634'),('os.path.samefile',True)]:
            self.stack.enter_context(patch('admission.'+n,return_value=val))
        self.stack.enter_context(patch('admission.os.listdir',side_effect=self.dirs.__getitem__))
        def read(p,*a,**kw):
            try: return self.fs[str(p)]
            except KeyError: raise FileNotFoundError('private fixture evidence') from None
        self.stack.enter_context(patch.object(Path,'read_text',read))

    def test_same_original_result_different_real_predicates(self):
        cases=[('/proc/self/mountinfo',self.root+'26 1 0:3 / /example rw - tmpfs tmpfs rw\n','mount-policy'),
               ('/sys/block/vdb/ro','0','seed-device'),('/etc/resolv.conf','search example.invalid','resolver-policy')]
        # The two lib probes are prerequisites, not input to admission. Stub only libbpf symbol loading;
        # use the real GIO codec, old entry point, real checker and parser. Never call any control.
        with patch('kernel_exec._Lib'),patch.object(control,'exec_controls',side_effect=AssertionError), \
                patch('scratch_manager.exercise',side_effect=AssertionError):
            for path,val,reason in cases:
                with self.subTest(reason=reason),patch.dict(self.fs,{path:val}):
                    self.assertEqual(control.controls(),'refused.loaded.loaded.untested.untested')
                    self.assertEqual(probe.observe(),reason)

    def test_each_failed_input_operation(self):
        # Add every optional mount partition and an inert loop, so each read is reachable.
        self.fs.update({'/sys/class/block/vda16/dev':'253:16','/sys/class/block/vda15/dev':'253:15',
                        '/sys/block/loop7/size':'0'})
        self.fs['/proc/self/mountinfo']+=('26 25 253:16 / /boot rw - ext4 /dev/vda16 rw\n'
                                         '27 25 253:15 / /boot/efi rw - vfat /dev/vda15 rw\n')
        self.dirs['/sys/block'].append('loop7')
        observed=set()
        def check(label):
            with self.assertRaisesRegex(admission.AdmissionError,'^guest evidence unavailable or invalid$'):
                admission.require_guest()
            reason=probe.observe(); self.assertEqual(reason,'input-'+label)
            self.assertEqual(codes.parse(codes.line('f'*32,reason)+b'\n','f'*32),{'reason':reason}); observed.add(label)
        for label,fn in [('uid','os.getuid'),('effective-uid','os.geteuid'),('system','platform.system'),
                         ('machine','platform.machine'),('hostname','socket.gethostname'),('release','platform.freedesktop_os_release')]:
            with self.subTest(label=label),patch('admission.'+fn,side_effect=OSError('private')): check(label)
        for label,name in [('dmi','/sys/class/dmi/id/product_serial'),('init-name','/proc/1/comm'),
                  ('loopback-type','/sys/class/net/lo/type'),('virtio-type','/sys/bus/virtio/devices/v1/device'),
                  ('loop-size','/sys/block/loop7/size'),('system-disk-ro','/sys/block/vda/ro'),
                  ('seed-disk-ro','/sys/block/vdb/ro'),('root-dev','/sys/class/block/vda1/dev'),
                  ('boot-dev','/sys/class/block/vda16/dev'),('efi-dev','/sys/class/block/vda15/dev'),
                  ('mountinfo','/proc/self/mountinfo'),('nss-read','/etc/nsswitch.conf'),('resolver-read','/etc/resolv.conf')]:
            val=self.fs.pop(name)
            with self.subTest(label=label): check(label)
            self.fs[name]=val
        for label,name in [('interfaces','/sys/class/net'),('virtio-list','/sys/bus/virtio/devices'),('block-list','/sys/block')]:
            def listing(p):
                if p==name: raise PermissionError('private')
                return self.dirs[p]
            with self.subTest(label=label),patch('os.listdir',side_effect=listing): check(label)
        for label,first in [('root-compare','/'),('seed-compare','/dev/disk/by-label/cidata')]+[
                    ('namespace-'+n,'/proc/self/ns/'+n) for n in ('mnt','net','pid','user','uts')]:
            def compare(a,b):
                if a==first: raise FileNotFoundError('private')
                return True
            with self.subTest(label=label),patch('os.path.samefile',side_effect=compare): check(label)
        with patch.dict(self.fs,{'/etc/resolv.conf':'nameserver malformed.invalid'}): check('resolver-parse')
        self.assertEqual(observed,codes.INPUTS)
        self.assertEqual(probe.observe(),'no-refusal')

    def test_decode_error_stays_at_file_site_and_unmapped_error_has_no_receipt(self):
        original=Path.read_text
        def decode(p,*a,**kw):
            if str(p)=='/etc/resolv.conf': return b'\xff'.decode('utf-8')
            return original(p,*a,**kw)
        with patch.object(Path,'read_text',decode): self.assertEqual(probe.observe(),'input-resolver-read')
        with patch.object(self.diag,'_check',side_effect=ValueError('private')):
            with self.assertRaisesRegex(ValueError,'^unmapped diagnostic failure$'): probe.observe()
        with self.assertRaises(ValueError): codes.line('0'*32,'evidence-unavailable')

    def test_other_real_checks(self):
        with patch.dict(self.fs,{'/proc/self/mountinfo':self.root.replace(' / / ',' /sub / ')}):
            self.assertEqual(probe.observe(),'mount-subtree')
        with patch.dict(self.dirs,{'/sys/block':['vda','vdb','extra']}): self.assertEqual(probe.observe(),'block-device')
        del self.fs['/sys/block/vdb/ro']; self.assertEqual(probe.observe(),'input-seed-disk-ro')

    def test_later_identity_is_never_a_qualification(self):
        self.assertEqual(probe.observe(),'no-refusal')
        with patch.dict(self.fs,{'/etc/passwd':self.fs['/etc/passwd']+'\narc-operator:x:3:3::/var/empty:/sbin/nologin'}):
            self.assertEqual(probe.observe(),'operator-present')
        with patch.dict(self.dirs,{'/etc/ssh':['ssh_host_fixture_key']}): self.assertEqual(probe.observe(),'host-key-present')

    def test_nonlocal_nss_never_written_or_converted_to_admitted(self):
        self.fs['/etc/nsswitch.conf']='hosts: files dns\n'; raw=self.fs['/etc/nsswitch.conf'].encode()
        st=SimpleNamespace(st_mode=stat.S_IFREG|0o644,st_uid=0,st_gid=0,st_nlink=1,st_size=len(raw))
        def ro(path,flags):
            self.assertEqual(path,'/etc/nsswitch.conf'); self.assertEqual(flags & os.O_ACCMODE,os.O_RDONLY); return 7
        with patch.object(os,'open',side_effect=ro),patch.object(os,'fstat',return_value=st), \
                patch.object(os,'fdopen',side_effect=lambda fd,mode: io.BytesIO(raw) if mode=='rb' else self.fail()):
            self.assertEqual(probe.observe(),'nss-preparation-not-run')
            with patch.dict(self.fs,{'/etc/resolv.conf':'nameserver 192.0.2.1'}):
                self.assertEqual(probe.observe(),'nss-and-resolver-address')
            with patch.object(st,'st_nlink',2): self.assertEqual(probe.observe(),'nss-file')
        with self.assertRaisesRegex(admission.AdmissionError,'nonlocal NSS'): admission.require_guest()


class Wire(unittest.TestCase):
    def test_no_arbitrary_strings_wrong_nonce_duplicates_truncation_or_oversize(self):
        n='0'*32
        for reason in codes.REASONS:
            packet=b'boot noise\n'+codes.line(n,reason)+b'\r\n'
            self.assertEqual(codes.parse(packet,n),{'reason':reason})
        packet=codes.line(n,'mount-policy')+b'\n'
        for raw in [packet+packet,b'prefix'+packet,packet[:-1],packet.replace(b'0'*32,b'f'*32),b'x'*1048576+packet,
                    packet.replace(b'mount-policy',b'/etc/example'),packet.replace(b'mount-policy',b'example')]:
            with self.assertRaises(ValueError): codes.parse(raw,n)
