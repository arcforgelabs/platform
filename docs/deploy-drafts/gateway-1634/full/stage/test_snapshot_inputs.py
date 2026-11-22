"""Offline input-contract checks. No package, image, network, or host APT lists."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import apt_pkg
import snapshot


class SnapshotInputs(unittest.TestCase):
    def test_native_release_cleartext(self):
        # Fields from the gpgv-authenticated 20261109T000000Z releases.
        # The Date of the immutable base is months older than the snapshot;
        # Launchpad emits a space-padded hour and no Valid-Until on both updates.
        pockets = (
            ('resolute', 'Thu, 23 Apr 2026 17:07:15 UTC', 15960824,
             '1587be86d66d38542325215e0e109f75bd695c8f24d793ace2762038a6ad581e'),
            ('resolute-updates', 'Sun, 08 Nov 2026  0:30:00 UTC', 375884,
             '22492d94a328f31ab0b9e7129d58aa780dd3b7963cb539c59067ac67a0e368f7'),
            ('resolute-security', 'Sun, 08 Nov 2026  0:29:29 UTC', 207508,
             'ce723e9375124cd78c687baa6b3ff316589f5bc996bede1d974868fe35bcf000'),
        )
        rel = 'universe/binary-amd64/Packages.xz'
        for pocket, date, size, sha in pockets:
            with self.subTest(pocket=pocket):
                clear = (f'Origin: Ubuntu\nSuite: {pocket}\nCodename: resolute\nDate: {date}\n'
                         'Architectures: amd64 amd64v3 arm64 armhf i386 ppc64el riscv64 s390x\n'
                         f'Components: main restricted universe multiverse\nSHA256:\n {sha} {size:16} {rel}\n').encode()
                self.assertEqual(snapshot.index_pin(clear, pocket, rel), (sha, size))
                with self.assertRaisesRegex(ValueError, 'release not valid'):
                    snapshot.index_pin(clear+b'Valid-Until: Sun, 08 Nov 2026 23:59:59 UTC\n', pocket, rel)

    def test_replayed_release_refused_before_index_access(self):
        # A same-length replacement must not reach the signature/index parser.
        # Use the real bounded transfer checker, not a real network request.
        import io
        from safeio import copy_checked

        def substituted(url, dst, maximum, hosts, expected=None, size=None):
            self.assertTrue(url.endswith('/resolute/InRelease'))
            return copy_checked(io.BytesIO(b'x'*135549), dst, maximum, expected, size)

        with tempfile.TemporaryDirectory() as tmp, patch('snapshot.fetch', substituted), \
                patch('snapshot.signed', side_effect=AssertionError('unpinned metadata admitted')):
            with self.assertRaisesRegex(ValueError, 'resolute: pinned InRelease'):
                snapshot.indices(Path(tmp), Path(tmp))

    def test_upgrade_vs_install_summary(self):
        apt_pkg.init_system()
        out = ('Inst fixture [1] (2 localhost [amd64])\nInst dep (3 localhost [all])\n'
               '1 upgraded, 1 newly installed, 0 to remove and 0 not upgraded.\n')
        self.assertEqual(snapshot.plan_ops(out), {'fixture': ('2', 'amd64'), 'dep': ('3', 'all')})
        with self.assertRaisesRegex(ValueError, 'APT summary disagreement'):
            snapshot.plan_ops(out.replace('1 upgraded, 1 newly', '0 upgraded, 2 newly'))


if __name__ == '__main__':
    unittest.main()
