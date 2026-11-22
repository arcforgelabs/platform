"""Offline tests: no sudo, runc, APT transfer, actual artifact, or loop device."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import sandbox as s


class Policy(unittest.TestCase):
    def setUp(self):
        self.root = Path('/synthetic/capped')
        self.cfg = s.config(self.root, 1001, 101)

    def test_only_admitted_filesystems(self):
        binds = {m['destination']: m for m in self.cfg['mounts'] if m['type'] == 'bind'}
        self.assertEqual(set(binds), {'/input', '/work', '/src', s.KEYS})
        for dst, expected, ro in [('/input', self.root/'inputs', True), ('/src', self.root/'reader', True),
                                  (s.KEYS, s.KEYS, True), ('/work', self.root/'work', False)]:
            self.assertEqual(binds[dst]['source'], str(expected))
            self.assertEqual(set(binds[dst]['options']), {'bind', 'nosuid', 'noexec', 'nodev', 'ro' if ro else 'rw'})
        self.assertEqual({(m['destination'], m['type']) for m in self.cfg['mounts'] if m['type'] != 'bind'},
                         {('/proc', 'proc'), ('/dev', 'tmpfs')})
        self.assertEqual(self.cfg['root'], {'path': 'rootfs', 'readonly': True})

    def test_fixed_unprivileged_entry(self):
        p = self.cfg['process']
        self.assertEqual(p['args'], ['/usr/bin/python3', '-B', s.ENTRY])
        self.assertFalse(p['terminal'])
        self.assertTrue(p['noNewPrivileges'])
        self.assertFalse(any(p['capabilities'].values()))
        self.assertEqual(p['user'], dict(uid=1001, gid=101, additionalGids=[]))
        self.assertEqual(set(p['env']), {'PATH=/usr/bin:/bin', 'HOME=/nonexistent', 'LC_ALL=C', 'TMPDIR=/work'})
        for uid, gid in [(0, 100), (100, 0)]:
            with self.assertRaises(ValueError):
                s.config(self.root, uid, gid)

    def test_kernel_boundaries(self):
        k = self.cfg['linux']
        self.assertEqual({n['type'] for n in k['namespaces']}, {'mount', 'uts', 'network', 'ipc', 'pid', 'cgroup'})
        denied = {name for rule in k['seccomp']['syscalls'] if rule['action'] == 'SCMP_ACT_ERRNO' and not rule['args']
                  for name in rule['names']}
        self.assertTrue({'socket', 'io_uring_setup', 'setns', 'unshare', 'clone3'} <= denied)
        self.assertFalse(any('path' in n for n in k['namespaces']))
        self.assertNotIn('hooks', self.cfg)

    def test_refuses_nonhosted_before_work(self):
        proc = subprocess.run(['bash', Path(__file__).with_name('sandbox.sh'), '/unavailable', '/unused'],
                              env={'RUNNER_ENVIRONMENT': 'self-hosted'}, capture_output=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout + proc.stderr, b'')

    def test_original_refusal_requires_exact_failure_frame(self):
        prefix = b''.join(('audit:'+p+'\n').encode() for p in s.PHASES[:s.PHASES.index('original-controls')+1])
        line = b'audit:refused-zero-inode\n'
        for tail, complete, label in [(line,False,'original-controls/zero-inode'), (line,True,'original-controls'),
                                     (line+b'private',False,'original-controls'), (line*2,False,'original-controls'),
                                     (b'audit:refused-::error::private\n',False,'original-controls')]:
            with self.assertRaises(SystemExit) as refused: s.finish(prefix+tail,complete)
            self.assertEqual(str(refused.exception), 'Offline audit failed at '+label+'; no receipt.')
        self.assertEqual(s.control_schema.original_reason(ValueError('private')), 'other')

    def test_bounded_receipt(self):
        record = {k:'1'*64 for k in ('lock_sha256', 'source_plan_sha256', 'image_sha256', 'status_sha256',
                                     'artifact_sha256', 'archive_keyring_sha256', 'image_keyring_sha256')}
        record.update(artifact_bytes=1, artifact_id=1, stage_run=1, locked_ubuntu_debs=1, release_files=15,
                      stage_commit='a'*40, image_signer='F'*40, snapshot_utc='20261109T000000Z', apt_version='2.8.4',
                      inrelease_sha256={k:'1'*64 for k in ('resolute','resolute-updates','resolute-security')},
                      independent_extraction=dict(partition_start=1, partition_sectors=2, inode='3', virtual_bytes=4, raw_allocated_bytes=5))
        record['control_inventory'] = dict(activation='blocked', packages=[[n,None,'1','amd64','0'*64] for n in ['cloudflared',*[f'p{i}' for i in range(9)]]], controls=[],file_hits=[],declared_hits=[],declarations=[],units=[],registry_sha256='0'*64)
        self.assertEqual(json.loads(s.receipt(json.dumps(record).encode())),record)
        markers = b''.join(('audit:' + phase + '\n').encode() for phase in s.PHASES)
        self.assertEqual(json.loads(s.finish(markers + json.dumps(record).encode(), True)), record)
        for raw, ok, last in [(markers, True, 'receipt'), (markers+b'\xff', True, 'receipt'),
                              (markers + json.dumps(record).encode(), False, 'receipt'),
                              (b'audit:keys\naudit:plan\n::error::secret', False, 'plan'),
                              (b'audit:receipt\n::error::secret', True, 'entry'),
                              (markers + b' '*16385, True, 'receipt')]:
            with self.assertRaises(SystemExit) as stop:
                s.finish(raw, ok)
            self.assertEqual(str(stop.exception), f'Offline audit failed at {last}; no receipt.')
        for raw in (b'{}', b'{"lock_sha256":"::warning::not a command"}', b'[]', b' ' * 16385):
            with self.assertRaises(ValueError):
                s.receipt(raw)


class Admission(unittest.TestCase):
    def test_space_and_input_boundaries(self):
        need = 3584*s.M + 100*s.M + 2*s.G
        with tempfile.TemporaryDirectory() as tmp, patch.object(Path, 'is_mount', return_value=True), \
                patch.object(s.os, 'statvfs', return_value=SimpleNamespace(f_blocks=7680, f_frsize=s.M)), \
                patch.object(s.shutil, 'disk_usage') as space:
            root = Path(tmp)
            inputs = root/'inputs'
            inputs.mkdir()
            for name in s.INPUTS:
                (inputs/name).touch()
            space.return_value.free = need
            s.check(root)
            space.return_value.free -= 1
            with self.assertRaisesRegex(ValueError, 'reserve'):
                s.check(root)
            space.return_value.free = need
            os.link(inputs/'candidate.zip', root/'second-link')
            with self.assertRaisesRegex(ValueError, 'unsafe input'):
                s.check(root)
            (root/'second-link').unlink()
            (inputs/'candidate.zip').unlink()
            (inputs/'candidate.zip').symlink_to('SHA256SUMS')
            with self.assertRaisesRegex(ValueError, 'unsafe input'):
                s.check(root)
            (inputs/'socket-not-expected').touch()
            with self.assertRaisesRegex(ValueError, 'input inventory'):
                s.check(root)


if __name__ == '__main__':
    unittest.main()
