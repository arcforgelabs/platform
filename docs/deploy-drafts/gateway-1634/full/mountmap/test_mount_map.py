"""Read-only mount mapping from real filesystems, without mounts or loop devices."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest


SECTOR = 512
# (GPT slot, first LBA, sectors, PARTUUID). Deliberately neither contiguous
# slots nor in mount order, so a compacted sfdisk list is not a slot oracle.
BOOT = (2, 2048, 16384, '18f470ab-c347-45af-9c61-47f54d917eb2')
ROOT = (7, 18432, 24576, '7b3b97b5-ff04-4fd1-a381-0c3c63518060')
ESP = (11, 43008, 81920, 'ec478e68-2ea2-4153-904e-c2bc2a4a12a4')
BIOS = (13, 124928, 2048, 'ace7dcf3-7039-4328-ab4f-618ba3db4ca0')
BIOS_TYPE = '21686148-6449-6e6f-744e-656564454649'
ROOT_UUID = 'd31cc7b4-5584-48b1-a6aa-6ab73d5fc930'
BOOT_UUID = '844210a0-1bc7-4b70-8cb1-d1596701eea0'
ROOT_LINE = 'LABEL=cloudimg-rootfs / ext4 defaults 0 1'
BOOT_LINE = f'UUID={BOOT_UUID} /boot ext4 defaults 0'
ESP_LINE = f'PARTUUID={ESP[3]} /boot/efi vfat umask=0077'
COMMENT = '# fixture-only text that must not enter the result'
FSTAB = '\n'.join([COMMENT, ESP_LINE, ROOT_LINE, BOOT_LINE, ''])


def tool(name, *args, stdin=None):
    proc = subprocess.run(['/usr/sbin/' + name, *args], input=stdin, text=True,
                          stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if proc.returncode:
        raise RuntimeError(f'{name} failed ({proc.returncode}): {proc.stderr}')


def fixture(work, fstab=FSTAB, *, boot_uuid=BOOT_UUID, boot_label='BOOT',
            bios_type=None, short=None, boot_fs='ext4', boot_type='L', root_type='L'):
    raw = work / 'image.raw'
    with raw.open('xb') as disk:
        disk.truncate(64 << 20)
    layout = [(BOOT, boot_type), (ROOT, root_type), (ESP, 'U')]
    if bios_type:
        layout.append((BIOS, bios_type))
    lines = ['label: gpt']
    for (slot, start, sectors, guid), kind in layout:
        # For geometry tests, keep the filesystems intact but understate their
        # partition size. Both GPT copies and their CRCs remain valid.
        if short == slot:
            sectors -= 2048
        lines.append(f'{slot}: start={start},size={sectors},type={kind},uuid={guid}')
    tool('sfdisk', '--quiet', '--no-reread', '--no-tell-kernel', raw,
         stdin='\n'.join(lines) + '\n')
    with tempfile.TemporaryDirectory() as tree:
        etc = Path(tree) / 'etc'
        etc.mkdir()
        if fstab is not None:
            (etc / 'fstab').write_text(fstab, encoding='ascii')
        for part, kind, label, uuid, files in [
                (ROOT, 'ext4', 'cloudimg-rootfs', ROOT_UUID, ['-d', tree]),
                (BOOT, boot_fs, boot_label, boot_uuid, [])]:
            tool('mke2fs', '-q', '-F', '-t', kind, '-b', '1024', '-L', label,
                 '-U', uuid, '-E', f'offset={part[1] * SECTOR},nodiscard', *files,
                 raw, str(part[2] // 2))
    tool('mkfs.fat', '-F', '32', '-s', '1', '-n', 'UEFI', '-i', 'A10BC23D',
         f'--offset={ESP[1]}', raw, str(ESP[2] // 2))
    raw.chmod(0o400)
    return raw


class MountMapTest(unittest.TestCase):
    def inspect(self, raw):
        from mount_map import inspect_raw
        return inspect_raw(raw.parent, raw)

    def test_gapped_slots_match_actual_fstab_sources(self):
        for bios_type, fstab in [
                (None, FSTAB),
                (BIOS_TYPE, FSTAB.replace('LABEL=cloudimg-rootfs', f'PARTUUID={ROOT[3]}')
                                 .replace(f'UUID={BOOT_UUID}', 'LABEL=BOOT')
                                 .replace(f'PARTUUID={ESP[3]}', 'UUID=A10B-C23D'))]:
            with self.subTest(bios_type=bios_type), tempfile.TemporaryDirectory() as work:
                raw = fixture(Path(work), fstab, bios_type=bios_type)
                with raw.open('rb') as f:
                    before = hashlib.file_digest(f, 'sha256').digest()
                result = self.inspect(raw)
                keys = ('target', 'slot', 'start', 'sectors', 'partuuid')
                self.assertEqual([tuple(m[k] for k in keys) for m in result['mounts']],
                                 [('/', *ROOT), ('/boot', *BOOT), ('/boot/efi', *ESP)])
                self.assertRegex(result['gpt_sha256'], r'\A[0-9a-f]{64}\Z')
                serialized = json.dumps(result)
                for line in fstab.splitlines():
                    self.assertNotIn(line, serialized)
                with raw.open('rb') as f:
                    self.assertEqual(hashlib.file_digest(f, 'sha256').digest(), before)
                self.assertEqual(raw.stat().st_mode & 0o777, 0o400)

    def test_accepts_xbootldr_as_boot_only(self):
        from mount_map import XBOOTLDR, XROOT
        with tempfile.TemporaryDirectory() as work:
            raw = fixture(Path(work), bios_type=BIOS_TYPE, boot_type=XBOOTLDR, root_type=XROOT)
            mounts = self.inspect(raw)['mounts']
            self.assertEqual([(m['target'], m['slot'], m['type_guid']) for m in mounts[:2]],
                             [('/', ROOT[0], XROOT), ('/boot', BOOT[0], XBOOTLDR)])
        for boot_type in ('L', XBOOTLDR):
            with self.subTest(boot_type=boot_type), tempfile.TemporaryDirectory() as work:
                raw = fixture(Path(work), boot_type=boot_type, root_type=XBOOTLDR)
                with self.assertRaises(ValueError):
                    self.inspect(raw)

    def test_refuses_inconsistent_or_unsupported_fstab(self):
        # All source IDs in the swapped map are genuine and unique: resolving
        # every source is not enough if '/' doesn't name the root we inspected.
        swapped = FSTAB.replace('LABEL=cloudimg-rootfs', f'UUID={BOOT_UUID}').replace(
            f'UUID={BOOT_UUID} /boot', f'UUID={ROOT_UUID} /boot')
        for why, fstab in {
                'missing file': None, 'duplicate mount': FSTAB + ROOT_LINE + '\n',
                'missing boot': FSTAB.replace(BOOT_LINE, ''), 'false root': swapped,
                'unknown UUID': FSTAB.replace(BOOT_UUID, BIOS[3]),
                'noncanonical UUID': FSTAB.replace(BOOT_UUID, BOOT_UUID.replace('-', '')),
                'label case mismatch': FSTAB.replace('cloudimg-rootfs', 'Cloudimg-rootfs'),
                'unsupported device source': FSTAB.replace('LABEL=cloudimg-rootfs', '/dev/vda7'),
                'wrong type': FSTAB.replace(' vfat ', ' ext4 '),
                'extra target': FSTAB + 'tmpfs /scratch tmpfs defaults\n',
                'extra field': FSTAB.replace(ROOT_LINE, ROOT_LINE + ' ignored'),
                'short record': FSTAB.replace(ESP_LINE, ESP_LINE.rsplit(' ', 1)[0]),
        }.items():
            with self.subTest(why=why), tempfile.TemporaryDirectory() as work:
                raw = fixture(Path(work), fstab)
                with self.assertRaises(ValueError):
                    self.inspect(raw)

    def test_refuses_inconsistent_filesystems(self):
        for why, kwargs in [
                ('ambiguous UUID', {'boot_uuid': ROOT_UUID, 'fstab': FSTAB.replace(BOOT_UUID, ROOT_UUID)}),
                ('ambiguous label', {'boot_label': 'cloudimg-rootfs'}),
                ('ext2 is not ext4', {'boot_fs': 'ext2'}),
                ('unknown unformatted GPT partition', {'bios_type': '0657fd6d-a4ab-43c4-84e5-0933c84b4f4f'}),
                ('ext4 exceeds GPT extent', {'short': ROOT[0]}),
                ('FAT exceeds GPT extent', {'short': ESP[0]})]:
            with self.subTest(why=why), tempfile.TemporaryDirectory() as work:
                raw = fixture(Path(work), **kwargs)
                with self.assertRaises(ValueError):
                    self.inspect(raw)

    def test_requires_clean_root_and_unformatted_bios_partition(self):
        for why in ('dirty root', 'formatted BIOS'):
            with self.subTest(why=why), tempfile.TemporaryDirectory() as work:
                raw = fixture(Path(work), bios_type=BIOS_TYPE)
                raw.chmod(0o600)
                if why == 'dirty root':
                    tool('debugfs', '-w', '-R', 'set_super_value state 0',
                         f'{raw}?offset={ROOT[1] * SECTOR}')
                else:
                    tool('mkfs.fat', '-F', '12', f'--offset={BIOS[1]}', raw, str(BIOS[2] // 2))
                raw.chmod(0o400)
                with self.assertRaises(ValueError):
                    self.inspect(raw)

    def test_refuses_damaged_primary_or_backup_gpt(self):
        for name, lba in [('primary header', 1), ('primary array', 2),
                          ('backup header', -1), ('backup array', -33)]:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as work:
                raw = fixture(Path(work))
                raw.chmod(0o600)
                with raw.open('r+b') as f:
                    f.seek(lba * SECTOR, 2 if lba < 0 else 0)
                    b = f.read(1)
                    f.seek(-1, 1)
                    f.write(bytes([b[0] ^ 1]))
                raw.chmod(0o400)
                with self.assertRaises(ValueError):
                    self.inspect(raw)

    def test_gpt_digest_and_cross_copy_agreement(self):
        with tempfile.TemporaryDirectory() as work:
            raw = fixture(Path(work))
            first = self.inspect(raw)['gpt_sha256']
            with raw.open('rb') as f:
                f.seek(-33 * SECTOR, 2)
                old_backup = f.read()
            # Retain the same file systems and fstab. Change only an unreferenced
            # PARTUUID using sfdisk, which updates both arrays and their headers.
            raw.chmod(0o600)
            tool('sfdisk', '--part-uuid', raw, str(BOOT[0]), BIOS[3])
            raw.chmod(0o400)
            self.assertNotEqual(self.inspect(raw)['gpt_sha256'], first)
            # Each header/array is internally valid, but the two copies disagree.
            raw.chmod(0o600)
            with raw.open('r+b') as f:
                f.seek(-len(old_backup), 2)
                f.write(old_backup)
            raw.chmod(0o400)
            with self.assertRaises(ValueError):
                self.inspect(raw)


if __name__ == '__main__':
    unittest.main()
