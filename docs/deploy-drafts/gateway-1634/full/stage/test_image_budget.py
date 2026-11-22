"""Offline extraction proofs. Synthetic files only, no mount or guest execution."""
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import image
from safeio import G, M, digest


STATUS = b'Package: example\nStatus: install ok installed\nArchitecture: all\nVersion: 1\n\n'
VIRTUAL = 3758096384  # Only a synthetic 104-byte header; never allocate 3.5 GiB in tests.
QCOW_BYTES = 861563904


class ImageBudgetTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def disk(self):
        disk = self.work/'disk'
        with disk.open('xb') as f:
            f.truncate(24*M)
        subprocess.run(['/usr/sbin/sfdisk', '--quiet', '--no-reread', '--no-tell-kernel', disk],
                       input=b'label: gpt\nstart=2048,size=16384,type=L\nstart=18432,size=24576,type=L\n', check=True)
        tree = self.work/'fixture-tree'
        (tree/'var/lib/dpkg').mkdir(parents=True)
        (tree/'var/lib/dpkg/status').write_bytes(STATUS)
        # Two Linux-type ext partitions. Place the root second and make it
        # distinguishable only by ext superblock, not a partition number.
        for start, blocks, label in [(2048, 8192, 'BOOT'), (18432, 12288, 'cloudimg-rootfs')]:
            subprocess.run(['/usr/sbin/mke2fs', '-q', '-F', '-b', '1024', '-t', 'ext4', '-L', label,
                            '-d', tree, '-E', f'offset={512*start}', disk, str(blocks)], check=True)
        return disk

    def test_reads_only_labeled_root_without_partition_copy(self):
        disk = self.disk()
        original = digest(disk)
        def observed(cmd, *args, **kwargs):
            if cmd[0] == '/usr/sbin/debugfs':
                self.assertEqual(cmd[-1], f'{disk}?offset={18432*512}')
                self.assertFalse((self.work/'root.ext4').exists())
                self.assertNotIn('-w', cmd)
            return real_run(cmd, *args, **kwargs)
        real_run = image.run
        out = self.work/'status'
        with patch('image.run', side_effect=observed):
            seen = []
            self.assertEqual(image.raw_status(self.work, disk, out, seen.append)['partition_start'], 18432)
            self.assertEqual(seen, ['gpt', 'partition', 'debugfs-stat', 'debugfs-read'])
        self.assertEqual(original, digest(disk))
        self.assertEqual(out.read_bytes(), STATUS)

    def test_duplicate_dirty_or_oversize_root(self):
        disk = self.disk()
        sb = 18432*512 + 1024
        for pos, data, why in [(2048*512 + 1024 + 120, b'cloudimg-rootfs\0', 'ambiguous'),
                               (sb+58, b'\x03\0', 'unclean'), (sb+4, b'\xff'*4, 'beyond partition')]:
            with self.subTest(why), disk.open('r+b') as f:
                f.seek(pos); before = f.read(len(data)); f.seek(pos); f.write(data); f.flush()
                with self.assertRaisesRegex(ValueError, why):
                    image.raw_status(self.work, disk, self.work/'out')
                f.seek(pos); f.write(before)

    def test_require_exactly_one_expected_cloud_signer(self):
        expected = b'[GNUPG:] VALIDSIG ' + image.IMAGE_SIGNER.encode() + b' 2026-11-14 ...\n'
        manifest, sig = self.work/'sums', self.work/'sig'
        # gpgv success alone would accept other signers on the same distro ring.
        with patch('image.checked_bytes'), patch('image.run', return_value=expected):
            image.signed(self.work, image.CLOUD, manifest, sig)
        for result in (b'', expected+expected, expected.replace(image.IMAGE_SIGNER.encode(), b'F'*40)):
            with patch('image.checked_bytes'), patch('image.run', return_value=result), self.assertRaisesRegex(ValueError, 'signer'):
                image.signed(self.work, image.CLOUD, manifest, sig)

    def test_full_raw_reservation_and_cleanup(self):
        fixture = self.work/'synthetic.qcow'
        header = bytearray(104); header[:4] = b'QFI\xfb'
        struct.pack_into('>IQIIQI', header, 4, 3, 0, 0, 16, VIRTUAL, 0)
        fixture.write_bytes(header)
        pin = digest(fixture)
        # Simulate the pinned envelope. 4 GiB scratch fails BEFORE the tool;
        # 7.5 GiB minus a conservative 256 MiB FS overhead fits without banking
        # on sparse writes. safeio.room also reserves 2 GiB plus headroom.
        with patch('safeio.free', return_value=4*G-QCOW_BYTES), patch('image.subprocess.run') as tool:
            phases = []
            with self.assertRaisesRegex(ValueError, 'free floor'):
                image.extract(self.work, fixture, pin, self.work/'out', phases.append)
            self.assertEqual(phases, ['raw-reserve'])
            tool.assert_not_called()
        def fail_after_create(cmd, **kwargs):
            self.assertEqual(cmd[:-1], [image.QEMU_IMG, 'convert', '-f', 'qcow2', '-O', 'raw', '-S', '4096', str(fixture)])
            Path(cmd[-1]).write_bytes(b'incomplete')
            raise subprocess.CalledProcessError(1, cmd)
        with (patch('safeio.free', return_value=7680*M-256*M-QCOW_BYTES),
              patch('image.qemu_img', return_value=image.QEMU_IMG),
              patch('image.subprocess.run', side_effect=fail_after_create)):
            phases = []
            with self.assertRaises(subprocess.CalledProcessError):
                image.extract(self.work, fixture, pin, self.work/'out', phases.append)
            self.assertEqual(phases, ['raw-reserve', 'qemu-convert'])
        self.assertEqual(list(self.work.iterdir()), [fixture])

    def test_preselected_converter(self):
        native = self.work/'native'; native.touch(mode=0o700)
        tool = self.work/'stage-1634/fs/host-tools/bin/qemu-img'
        tool.parent.mkdir(parents=True); tool.touch(mode=0o700)
        with patch('image.QEMU_IMG', str(native)), patch.dict(os.environ, RUNNER_TEMP=str(self.work)):
            self.assertEqual(image.qemu_img(), str(native))
            native.unlink()
            self.assertEqual(image.qemu_img(), str(tool))
            tool.chmod(0o600)
            with self.assertRaisesRegex(ValueError, 'missing runner qemu-img'):
                image.qemu_img()

    def test_qcow_to_exact_status(self):
        try:
            qemu = image.qemu_img()
        except ValueError:
            self.skipTest('qemu-img not provisioned; no installs')
        disk = self.disk(); qcow = self.work/'fixture.qcow'; out = self.work/'out'
        subprocess.run([qemu, 'convert', '-f', 'raw', '-O', 'qcow2', disk, qcow], check=True)
        disk.unlink()
        proof = image.extract(self.work, qcow, digest(qcow), out)
        self.assertEqual(proof['partition_start'], 18432)
        self.assertGreater(proof['virtual_bytes'], proof['raw_allocated_bytes'])
        self.assertEqual(out.read_bytes(), STATUS)


if __name__ == '__main__':
    unittest.main()
