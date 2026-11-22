"""Offline: all guest observations are synthetic. No probes, mounts or writes."""
import os
from pathlib import Path
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import mount_admission as admission


ROOT = '25 1 253:1 / / rw,relatime shared:1 - ext4 /dev/vda1 rw\n'
MOUNTS = ROOT + '''26 25 0:1 / /sys rw - sysfs sysfs rw
27 25 0:2 / /run rw - tmpfs tmpfs rw
30 25 259:42 / /boot rw - ext4 /dev/root rw
28 25 253:15 / /boot/efi rw - vfat /dev/vda15 rw
'''


class GuestAdmission(unittest.TestCase):
    def setUp(self):
        self.files = {
            '/proc/1/comm': 'systemd\n', '/proc/self/mountinfo': MOUNTS,
            '/sys/class/dmi/id/product_serial': 'fixture-1634-no-network\n',
            '/sys/class/net/lo/type': '772\n', '/sys/class/block/vda1/dev': '253:1\n',
            '/sys/class/block/vda15/dev': '253:15\n', '/sys/block/vda/ro': '0\n',
            '/sys/block/vdb/ro': '1\n', '/sys/block/vda/size': '7340032\n',
            '/sys/block/vda/queue/logical_block_size': '512\n', '/sys/block/loop0/size': '0\n',
            '/sys/bus/virtio/devices/virtio0/device': '0x0002\n',
            '/sys/bus/virtio/devices/virtio1/device': '0x0002\n',
            '/etc/nsswitch.conf': 'passwd: files systemd\nhosts: files # fixture\n',
            '/etc/resolv.conf': '# stub\nnameserver 127.0.0.53\noptions edns0 trust-ad\nsearch .\n',
        }
        # Invented IDs/geometry only. The extended device minor intentionally differs from slot.
        rows=[('/',1,4096,2048,'253:1'),('/boot',7,8192,1024,'259:42'),('/boot/efi',15,10240,512,'253:15')]
        self.contract={}; self.nodes={}; self.uuids={}; self.mount_stats={}
        for target,slot,start,size,device in rows:
            uuid=f'01234567-89ab-4cde-8fab-{slot:012x}'
            self.contract[target]=(slot,start,size,uuid)
            self.mount_stats[target]=SimpleNamespace(st_mode=stat.S_IFDIR,
                st_dev=os.makedev(*map(int,device.split(':'))))
            node=Path('/fixture/sys/block/vda')/f'vda{slot}'
            self.nodes[Path('/sys/dev/block')/device]=node
            self.uuids[Path('/dev/disk/by-partuuid')/uuid]=SimpleNamespace(st_mode=stat.S_IFBLK,
                st_rdev=os.makedev(*map(int,device.split(':'))))
            for key,value in [('partition',slot),('start',start),('size',size),('dev',device)]:
                self.files[str(node/key)]=str(value)+'\n'
        def fetch(mapping,p):
            try: return mapping[p]
            except KeyError: raise FileNotFoundError('private fixture evidence') from None
        self.patch('_IMAGE_PARTITIONS',new=self.contract)
        self.patch('os.stat',new=lambda path: fetch(self.mount_stats,path))
        self.patch('Path.resolve',new=lambda path,*,strict: fetch(self.nodes,path) if strict else self.fail())
        self.patch('Path.stat',new=lambda path: fetch(self.uuids,path))
        self.dirs = {'/sys/class/net': ['lo'], '/sys/block': ['loop0', 'vda', 'vdb'],
                     '/sys/bus/virtio/devices': ['virtio0', 'virtio1']}
        for name, value in [('os.getuid', 0), ('os.geteuid', 0), ('platform.system', 'Linux'),
                            ('platform.machine', 'x86_64'), ('socket.gethostname', 'rehearsal-1634'),
                            ('platform.freedesktop_os_release', {'ID': 'ubuntu', 'VERSION_ID': '26.04'})]:
            self.patch(name, return_value=value)
        self.patch('os.path.samefile',side_effect=lambda a,b: a==Path('/fixture/sys/block/vda') if b=='/sys/block/vda' else True)
        self.patch('os.listdir', side_effect=self.dirs.__getitem__)
        self.read = self.patch('_text', side_effect=lambda path: fetch(self.files,str(path)))

    def patch(self, name, **opts):
        p = patch('mount_admission.' + name, **opts)
        self.addCleanup(p.stop)
        return p.start()

    def test_admits_synthetic_layout(self):
        self.assertIsNone(admission.require_guest())

    def test_missing_contract_is_not_permission(self):
        with patch.dict(self.contract,clear=True), self.assertRaisesRegex(admission.AdmissionError,'unreviewed'):
            admission.require_guest()

    def test_wrong_parent_even_with_same_slot_geometry(self):
        link=Path('/sys/dev/block/259:42'); other=Path('/fixture/sys/block/vdb/vdb7')
        for field in ['dev','partition','start','size']:
            self.files[str(other/field)]=self.files[str(self.nodes[link]/field)]
        self.nodes[link]=other
        with self.assertRaisesRegex(admission.AdmissionError,'unexpected mount partition'): admission.require_guest()

    def test_wrong_partition_or_geometry(self):
        path='/proc/self/mountinfo'
        with patch.dict(self.files,{path:MOUNTS.replace('259:42','253:1')}), self.assertRaises(admission.AdmissionError):
            admission.require_guest()
        for field,bad in [('partition','1'),('dev','259:43'),('start','8193'),('size','1025')]:
            with patch.dict(self.files,{'/fixture/sys/block/vda/vda7/'+field:bad}),self.assertRaises(admission.AdmissionError):
                admission.require_guest()
        uuid=Path('/dev/disk/by-partuuid')/self.contract['/boot'][3]
        for mode,dev in [(stat.S_IFBLK,os.makedev(253,1)),(stat.S_IFREG,os.makedev(259,42))]:
            with patch.dict(self.uuids,{uuid:SimpleNamespace(st_mode=mode,st_rdev=dev)}), self.assertRaises(admission.AdmissionError):
                admission.require_guest()

    def test_refuses_changed_mount_device_or_disk_geometry(self):
        wrong = SimpleNamespace(st_mode=stat.S_IFDIR, st_dev=os.makedev(253,1))
        with patch.dict(self.mount_stats,{'/boot':wrong}), self.assertRaisesRegex(
                admission.AdmissionError,'mount device changed'):
            admission.require_guest()
        for key, value in [('size','7340033'), ('queue/logical_block_size','4096')]:
            with patch.dict(self.files,{'/sys/block/vda/'+key:value}), self.assertRaisesRegex(
                    admission.AdmissionError,'unexpected disk geometry'):
                admission.require_guest()

    def test_refuses_mount_table_change_during_check(self):
        original = self.read.side_effect
        readings = iter([MOUNTS, MOUNTS.replace('30 25', '31 25')])
        self.read.side_effect = lambda path: (next(readings) if path == '/proc/self/mountinfo' else original(path))
        with self.assertRaisesRegex(admission.AdmissionError,'mount table changed'):
            admission.require_guest()

    def test_missing_mount_or_binding(self):
        for target in admission._DISK:
            layout='\n'.join(line for line in MOUNTS.splitlines() if line.split()[4]!=target)
            with patch.dict(self.files,{'/proc/self/mountinfo':layout}), self.assertRaisesRegex(admission.AdmissionError,'missing required'):
                admission.require_guest()
        for mapping,key in [(self.nodes,Path('/sys/dev/block/259:42')),(self.files,'/fixture/sys/block/vda/vda7/size'),
                            (self.uuids,Path('/dev/disk/by-partuuid')/self.contract['/boot'][3])]:
            with patch.dict(mapping):
                del mapping[key]
                with self.assertRaisesRegex(admission.AdmissionError,'evidence unavailable'): admission.require_guest()

    def test_identity(self):
        for name, value in [('os.getuid', 1000), ('os.geteuid', 1000), ('platform.system', 'Darwin'),
                            ('platform.machine', 'aarch64'), ('socket.gethostname', 'runner'),
                            ('platform.freedesktop_os_release', {'ID': 'ubuntu', 'VERSION_ID': '24.04'}),
                            ('platform.freedesktop_os_release', {'ID': 'other', 'VERSION_ID': '26.04'})]:
            with self.subTest(name=name, value=value), patch('mount_admission.' + name, return_value=value):
                with self.assertRaises(admission.AdmissionError):
                    admission.require_guest()

    def test_namespace_root_and_seed(self):
        for first in ('/proc/self/ns/net', '/proc/self/ns/mnt', '/', '/dev/disk/by-label/cidata'):
            with self.subTest(first=first), patch('mount_admission.os.path.samefile', side_effect=lambda a, b: a != first):
                with self.assertRaises(admission.AdmissionError):
                    admission.require_guest()

    def test_device_and_guest_evidence(self):
        for key, value in [('/sys/class/dmi/id/product_serial', 'wrong'), ('/proc/1/comm', 'init'),
                           ('/sys/block/vdb/ro', '0'), ('/sys/block/loop0/size', '300'),
                           ('/sys/bus/virtio/devices/virtio0/device', '0x001a'), ('/sys/class/net/lo/type', '1')]:
            with self.subTest(key=key), patch.dict(self.files, {key: value}), self.assertRaises(admission.AdmissionError):
                admission.require_guest()
        for key, extra in [('/sys/class/net', 'eth0'), ('/sys/block', 'vdc'), ('/sys/bus/virtio/devices', 'virtio2')]:
            with self.subTest(key=key), patch.dict(self.dirs, {key: self.dirs[key] + [extra]}):
                with self.assertRaises(admission.AdmissionError):
                    admission.require_guest()

    def test_refuses_mounts(self):
        for layout in ['', 'malformed', ROOT + ROOT, ROOT.replace('253:1', '8:1'),
                       ROOT + '29 25 253:1 /shared /mnt rw - ext4 /dev/vda1 rw',
                       ROOT + '29 25 0:2 / /provider rw - tmpfs tmpfs rw',
                       *(ROOT + f'29 25 0:2 / /run ro - {fs} share ro' for fs in
                         ('9p', 'virtiofs', 'nfs4', 'fuse.sshfs', 'vboxsf', 'cifs', 'overlay'))]:
            with self.subTest(layout=layout), patch.dict(self.files, {'/proc/self/mountinfo': layout}):
                with self.assertRaises(admission.AdmissionError):
                    admission.require_guest()

    def test_refuses_external_or_ambiguous_resolvers(self):
        for key, vals in [('/etc/nsswitch.conf', ['', 'hosts: files dns', 'hosts: files\nhosts: resolve']),
                          ('/etc/resolv.conf', ['nameserver 192.0.2.1', 'nameserver 2001:db8::1',
                                               'nameserver', 'search example.invalid', 'nameserver malformed'])]:
            for value in vals:
                with self.subTest(value=value), patch.dict(self.files, {key: value}):
                    with self.assertRaises(admission.AdmissionError):
                        admission.require_guest()

    def test_unavailable_evidence_fails_without_disclosure(self):
        self.read.side_effect = PermissionError('sensitive diagnostic')
        with self.assertRaisesRegex(admission.AdmissionError, '^guest evidence unavailable or invalid$'):
            admission.require_guest()


if __name__ == '__main__':
    unittest.main()
