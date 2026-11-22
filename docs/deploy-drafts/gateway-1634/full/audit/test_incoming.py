"""Synthetic nonroot incoming-deb tests. No host packages or package actions."""
import gzip
import io
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import incoming


def archive(*members, fmt=tarfile.GNU_FORMAT):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode='w', format=fmt) as t:
        for name, kind, data in members:
            info = tarfile.TarInfo(name)
            info.type = kind
            if kind in (tarfile.SYMTYPE, tarfile.LNKTYPE):
                info.linkname = data.decode()
                data = b''
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    return out.getvalue()


def regular(name, data=b''):
    return name, tarfile.REGTYPE, data


def ar(name, data):
    header = f'{name:<16}{0:<12}{0:<6}{0:<6}{100644:<8}{len(data):<10}`\n'.encode()
    return header + data + (b'\n' if len(data) % 2 else b'')


@unittest.skipIf(os.geteuid() == 0, 'nonroot fixture only')
class Incoming(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root/'work'
        self.work.mkdir()
        self.deb = self.root/'incoming.deb'

    def inspect(self, data=None, control=None):
        if control is None:
            control = archive(regular('./control', b'Package: fixture\n'))
        if data is None:
            data = archive()
        self.deb.write_bytes(b'!<arch>\n' + ar('debian-binary', b'2.0\n') +
                             ar('control.tar.gz', gzip.compress(control)) + ar('data.tar.gz', gzip.compress(data)))
        return incoming.inspect_deb(self.work, self.deb)

    def test_real_builder_read_only(self):
        root = self.root/'package'
        meta = root/'DEBIAN'
        meta.mkdir(parents=True)
        (meta/'control').write_text('Package: fixture\nVersion: 1\nArchitecture: all\n'
                                    'Maintainer: Fixture <test@example.invalid>\nDescription: inert\n')
        sentinel = self.work/'ran'
        controls = {name: f'#!/bin/sh\n: > {sentinel}\n# {name}\n'.encode() for name in incoming.CONTROLS}
        controls['triggers'] = b'interest-noawait /usr/share/fixture\n'
        for name, body in controls.items():
            (meta/name).write_bytes(body)
            (meta/name).chmod(0o755)
        (meta/'templates').write_bytes(b'unselected metadata')
        lib = root/'usr/lib/fixture'
        lib.mkdir(parents=True)
        longname = 'item'*32
        (lib/longname).write_bytes(b'not returned')
        (lib/'link').symlink_to('../../share/fixture')
        (lib/'hard').hardlink_to(lib/longname)
        subprocess.run(['/usr/bin/dpkg-deb', '--build', '--root-owner-group', root, self.deb], check=True,
                       env=incoming.ENV, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.assertEqual(incoming.inspect_deb(self.work, self.deb), (controls, {'/', '/usr', '/usr/lib',
                         '/usr/lib/fixture', *('/usr/lib/fixture/' + n for n in ('link', 'hard', longname))}))
        self.assertEqual(list(self.work.iterdir()), [])

    def test_empty_data_and_raw_controls(self):
        raw = b'fixture\xff\r\n\x00'
        self.assertEqual(self.inspect(control=archive(regular('control'), regular('config', raw))), ({'config': raw}, set()))

    def test_ustar_prefix_and_gnu_long_link(self):
        path = ('prefix/' * 17) + 'leaf'
        for fmt in (tarfile.USTAR_FORMAT, tarfile.GNU_FORMAT):
            with self.subTest(fmt=fmt):
                self.assertEqual(self.inspect(archive(regular(path), fmt=fmt)), ({}, {'/' + path}))
        self.assertEqual(self.inspect(archive(regular(path), ('ln', tarfile.LNKTYPE, path.encode()))), ({}, {'/ln', '/'+path}))

    def test_ambiguous_names_and_types(self):
        for members in ((regular('./one'), regular('one')), (regular('a/../b'),), (regular('/a'),), (regular('a//b'),),
                        (regular('a/./b'),), (regular('bad\nname'),), (regular('a/'),), (('fifo', tarfile.FIFOTYPE, b''),),
                        (('char', tarfile.CHRTYPE, b''),), (('s', tarfile.SYMTYPE, b't'), regular('s/f')),
                        (regular('s/f'), ('s', tarfile.SYMTYPE, b't')), (('h', tarfile.LNKTYPE, b'../f'),),
                        (('h', tarfile.LNKTYPE, b'missing'),), (('unexpected', tarfile.XHDTYPE, b''),)):
            with self.subTest(case=members), self.assertRaises(ValueError):
                self.inspect(archive(*members))

    def test_ambiguous_control_inventory(self):
        for controls in ((regular('control'), regular('postinst'), regular('./postinst')),
                         (regular('control'), ('postinst', tarfile.SYMTYPE, b'missing')),
                         (regular('control'), ('config', tarfile.DIRTYPE, b'')),
                         (regular('control'), regular('a/postrm')), (regular('preinst'),)):
            with self.subTest(case=controls), self.assertRaises(ValueError):
                self.inspect(control=archive(*controls))

    def test_complete_single_tar_required(self):
        good = archive(regular('f', b'byte'))
        for broken in (good[:512], good[:1536], good[:516] + b'!' + good[517:], b'!' + good[1:], good + good):
            with self.assertRaises(ValueError):
                self.inspect(broken)

    def test_expansion_member_name_and_body_bounds(self):
        data = archive(regular('one'), regular('two', b'a'*32768))
        for limit, n in (('DEB_LIMIT', 128), ('CTRL_TAR_LIMIT', 1536), ('DATA_TAR_LIMIT', 35000), ('MEMBERS', 1),
                         ('NAMES_LIMIT', 7), ('NAME_LIMIT', 7)):
            with self.subTest(limit=limit), patch.object(incoming, limit, n), self.assertRaises(ValueError):
                sample = archive(regular('longname')) if limit in ('NAME_LIMIT', 'NAMES_LIMIT') else data
                self.inspect(sample)
        with patch.object(incoming, 'CONTROL_LIMIT', 1), self.assertRaises(ValueError):
            self.inspect(data, archive(regular('control'), regular('preinst', b'xx')))
        self.assertEqual(list(self.work.iterdir()), [])

    def test_nonregular_and_stalled_stream(self):
        target = self.root/'target'
        target.write_bytes(b'not a package')
        self.deb.symlink_to(target)
        with self.assertRaises(ValueError):
            incoming.inspect_deb(self.work, self.deb)
        self.deb.unlink()
        os.mkfifo(self.deb)
        with self.assertRaises(ValueError):
            incoming.inspect_deb(self.work, self.deb)
        r, w = os.pipe()
        with os.fdopen(r, 'rb') as src, os.fdopen(w, 'wb'), self.assertRaisesRegex(ValueError, 'deadline'):
            incoming._Pipe(src, 1024, incoming.monotonic()+0.01).readinto(bytearray(512))
