"""Offline refusal boundaries; all inputs are disposable synthetic files or tool bytes."""
from contextlib import contextmanager
import hashlib
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import mount_map
from mount_map import image
from refusal import Refusal, stage
import test_mount_map as disk


class MeasurementStages(unittest.TestCase):
    @contextmanager
    def refused(self, code):
        with self.assertRaises(Refusal) as raised:
            yield
        self.assertEqual(raised.exception.code, code)

    def test_intake(self):
        pin = hashlib.sha256(b'expected payload').hexdigest()
        manifest = f'{pin} *{image.NAME}\n'.encode('ascii')
        status = b'[GNUPG:] VALIDSIG ' + image.IMAGE_SIGNER.encode() + b' ...\n'
        for code in ('sums-fetch', 'signature-fetch', 'sums-signature', 'sums-pin', 'image-fetch'):
            with self.subTest(code=code), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                # Model the three transport responses, not fetch()'s validation or its digest.
                def response(url, timeout):
                    name = url.removeprefix(image.BASE)
                    body = {'SHA256SUMS': manifest if code != 'sums-pin' else b'wrong entry',
                            'SHA256SUMS.gpg': b'signature', image.NAME: b'wrong payload'}[name]
                    r = io.BytesIO(body)
                    r.status = 404 if (code,name) in [('sums-fetch','SHA256SUMS'),
                                                       ('signature-fetch','SHA256SUMS.gpg')] else 200
                    r.headers = {'Content-Length': str(len(body))}
                    return r
                with (patch('safeio.build_opener') as opener, patch.object(image, 'checked_bytes'),
                      patch.object(image, 'run', return_value=b'no valid signer' if code=='sums-signature' else status)):
                    opener.return_value.open.side_effect = response
                    with self.refused(code):
                        image.authenticated_qcow(work, work, pin, stage=stage)

    def test_conversion(self):
        header = bytearray(104); header[:4] = b'QFI\xfb'
        struct.pack_into('>IQIIQI', header, 4, 3, 0, 0, 16, 512, 0)
        for code in ('image-pin', 'qcow-header', 'raw-reserve', 'qemu-convert', 'raw-output'):
            with self.subTest(code=code), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp); qcow = work/'fixture'
                qcow.write_bytes(b'unknown format' if code=='qcow-header' else header)
                pin = '0'*64 if code=='image-pin' else image.digest(qcow)
                # false fails the process; true succeeds without creating the required raw.
                tool = '/usr/bin/true' if code=='raw-output' else '/usr/bin/false'
                with patch('safeio.free', return_value=0 if code=='raw-reserve' else 4*image.G):
                    with self.refused(code), image.converted_raw(work, qcow, pin, stage=stage, converter=tool):
                        self.fail('invalid conversion yielded a raw file')
                self.assertEqual(list(work.iterdir()), [qcow])

    def test_disk_and_fstab(self):
        for code, kwargs in [
                ('gpt-layout', dict(bios_type='0657fd6d-a4ab-43c4-84e5-0933c84b4f4f')),
                ('bios-probe', dict(bios_type=disk.BIOS_TYPE)),
                ('filesystem-probe', dict(short=disk.ROOT[0])),
                ('filesystem-identity', dict(boot_uuid=disk.ROOT_UUID)),
                ('root-select', {}), ('fstab-stat', dict(fstab=None)),
                ('fstab-record', dict(fstab=disk.FSTAB.replace('defaults','loop'))),
                ('join-root', dict(fstab=disk.FSTAB.replace('LABEL=cloudimg-rootfs','LABEL=unknown'))),
                ('join-boot', dict(fstab=disk.FSTAB.replace(disk.BOOT_UUID,disk.BIOS[3]))),
                ('join-efi', dict(fstab=disk.FSTAB.replace(disk.ESP[3],disk.BIOS[3]))),
                ('join-map', dict(fstab=disk.FSTAB.replace(disk.BOOT_LINE,'')))]:
            with self.subTest(code=code), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp); raw = disk.fixture(work, **kwargs)
                if code=='bios-probe':
                    raw.chmod(0o600)
                    disk.tool('mkfs.fat','-F','12',f'--offset={disk.BIOS[1]}',raw,str(disk.BIOS[2]//2))
                    raw.chmod(0o400)
                if code=='root-select':
                    raw.chmod(0o600)
                    disk.tool('debugfs','-w','-R','set_super_value volume_name other-root',
                              f'{raw}?offset={disk.ROOT[1]*disk.SECTOR}')
                    raw.chmod(0o400)
                with self.refused(code):
                    mount_map.inspect_raw(work, raw)

    def test_missing_raw_and_damaged_gpt(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp); raw = work/'raw'
            with self.refused('raw-input'):
                mount_map.inspect_raw(work, raw)
            raw.write_bytes(bytes(4096)); raw.chmod(0o400)
            with self.refused('gpt-copies'):
                mount_map.inspect_raw(work, raw)

    def test_tool_output_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp); raw = disk.fixture(work)
            real_run = image.run
            for code in ('gpt-inventory', 'gpt-crosscheck', 'fstab-read'):
                with self.subTest(code=code):
                    def altered(cmd, *args, **kwargs):
                        out = real_run(cmd, *args, **kwargs)
                        if cmd[0]=='/usr/sbin/sfdisk':
                            if code=='gpt-inventory': return b'not JSON'
                            if code=='gpt-crosscheck':
                                table = json.loads(out)
                                table['partitiontable']['id'] = disk.BIOS[3]
                                return json.dumps(table).encode('ascii')
                        if code=='fstab-read' and cmd[0]=='/usr/sbin/debugfs' and cmd[2].startswith('cat '):
                            return out[:-1]
                        return out
                    with patch.object(image, 'run', altered), self.refused(code):
                        mount_map.inspect_raw(work, raw)
