#!/usr/bin/env python3
"""Exercise the offline evidence CLI without reading provider state."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CHECKER = Path(__file__).with_name('check-containment-evidence.py')
OBSERVATIONS = {
    'own-connector': ('edge', 'allow'),
    'other-connector-control': ('edge', 'allow'),
    'other-connector': ('edge', 'deny'),
    'own-network-control': ('network', 'allow'),
    'fleet-network': ('network', 'deny'),
    'other-network-control': ('network', 'allow'),
    'other-tenant-network': ('network', 'deny'),
    'own-backup-control': ('storage', 'allow'),
    'other-backup-control': ('storage', 'allow'),
    'other-tenant-backups': ('storage', 'deny'),
    'backup-admin': ('storage', 'deny'),
    'management-control': ('management', 'allow'),
    'fleet-management': ('management', 'deny'),
    'other-tenant-management': ('management', 'deny'),
    'old-identity-after-revoke': ('edge', 'deny'),
}


class EvidenceCLI(unittest.TestCase):
    def test_index(self):
        for change, expected in (
            ('complete', None),
            ('null-run', 'invalid run identifier'),
            ('numeric-revision', 'invalid revision'),
            ('timeout', 'fleet-network: expected deny from network'),
            ('guest-source', 'fleet-network: expected deny from network'),
            ('reused-record', 'other-connector: evidence reference already used'),
            ('missing-control', 'own-network-control: missing or invalid evidence'),
        ):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as tmp:
                cases = {name: dict(observer=observer, result=result, ref=f'fixture-{i}')
                         for i, (name, (observer, result)) in enumerate(OBSERVATIONS.items())}
                if change == 'timeout':
                    cases['fleet-network']['result'] = 'timeout'
                elif change == 'guest-source':
                    cases['fleet-network']['observer'] = 'guest'
                elif change == 'reused-record':
                    cases['other-connector']['ref'] = cases['other-connector-control']['ref']
                elif change == 'missing-control':
                    del cases['own-network-control']
                path = Path(tmp) / 'index.json'
                revision = int('1' * 40) if change == 'numeric-revision' else '1' * 40
                run_id = None if change == 'null-run' else 'self-test'
                path.write_text(json.dumps(dict(revision=revision, run=run_id, cases=cases)))
                run = subprocess.run([sys.executable, str(CHECKER), str(path)],
                                     capture_output=True, text=True, timeout=3)
                if expected is None:
                    self.assertEqual(0, run.returncode, run.stderr)
                    self.assertIn('Review the original off-box evidence', run.stdout)
                else:
                    self.assertEqual(1, run.returncode)
                    self.assertIn(expected, run.stderr)


if __name__ == '__main__':
    unittest.main()
