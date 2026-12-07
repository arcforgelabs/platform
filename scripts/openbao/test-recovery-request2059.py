#!/usr/bin/env python3
"""Public preparation proof; no hardware, production OpenBao or live enrollment.

Native OpenSSL verifies synthetic CSR signatures. OpenSSH rejects forged
SSHSIG containers. A fake signature can never prove PIN/touch or authorization.
"""
import base64
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location('request2059', HERE/'recovery-request2059.py')
r = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(r)


def run(argv, data=None):
    result = subprocess.run(argv, input=data, capture_output=True, timeout=10,
                            env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'})
    if result.returncode:
        raise AssertionError('Synthetic crypto fixture failed; output withheld')
    return result.stdout


def body(csr, now=1000, **changes):
    obj = dict(version=1, action='enroll-temporary-requester', issuer_host='prod-forge-openbao',
               target='prod-forge-gateway-next', role='recovery2059-stack-write',
               path='kv-admin/data/platform/stack-write', source='a'*40, deploy='Deploy2059',
               csr_sha256=hashlib.sha256(csr).hexdigest(), nonce='b'*64,
               issued_at=now, expires_at=now+300)
    obj.update(changes)
    return (json.dumps(obj, sort_keys=True, separators=(',', ':'))+'\n').encode()


class PublicPreparation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='request2059-proof-')
        cls.work = Path(cls.temp.name)
        cls.csrs = {}
        for label, identity, curve in (('good', 'recovery2059-stack-write', 'prime256v1'),
                                       ('other', 'other-machine', 'prime256v1'),
                                       ('curve', 'recovery2059-stack-write', 'secp384r1'),
                                       ('second', 'recovery2059-stack-write', 'prime256v1')):
            cls.csrs[label] = run(['/usr/bin/openssl', 'req', '-new', '-newkey', 'ec',
                                   '-pkeyopt', 'ec_paramgen_curve:'+curve, '-nodes',
                                   '-subj', '/CN='+identity, '-keyout', str(cls.work/(label+'.key'))])

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_native_csr_signature_identity_curve_and_bound_key(self):
        good = self.csrs['good']
        self.assertEqual(r.csr_identity(good), hashlib.sha256(good).hexdigest())
        for label, error in (('other', 'CSR identity'), ('curve', 'P256')):
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, error):
                r.csr_identity(self.csrs[label])
        # Damage signed bytes without changing armor or subject.
        raw = bytearray(base64.b64decode(b''.join(good.splitlines()[1:-1])))
        raw[-1] ^= 1
        damaged = b'-----BEGIN CERTIFICATE REQUEST-----\n'+base64.encodebytes(raw)+b'-----END CERTIFICATE REQUEST-----\n'
        with self.assertRaisesRegex(ValueError, 'crypto input refused'):
            r.csr_identity(damaged)
        with self.assertRaisesRegex(ValueError, 'CSR digest mismatch'):
            r.verify_enrollment(body(good), self.csrs['second'], b'', 1000, 'a'*40)
        with self.assertRaisesRegex(ValueError, 'CSR armor'):
            r.csr_identity((self.work/'good.key').read_bytes())

    def test_native_verification_accepts_only_positive_single_stream_output(self):
        from unittest.mock import patch
        native_run = subprocess.run
        success = b'Certificate request self-signature verify OK\n'
        failure = b'Certificate request self-signature verify failure\n'
        for stdout, stderr, code, accepted in (
                (b'', success, 0, True), (success, b'', 0, True),
                (success, success, 0, False), (b'', b'', 0, False),
                (failure, b'', 0, False), (success, failure, 0, False),
                (success, b'', 1, False)):
            def output_channel(argv, **kwargs):
                result = native_run(argv, **kwargs)
                if argv == ['/usr/bin/openssl', 'req', '-verify', '-noout']:
                    # Native verification still runs; adapt its output channel
                    # to both upstream contracts and explicit rejected replies.
                    result.stdout, result.stderr, result.returncode = stdout, stderr, code
                return result
            with self.subTest(stdout=stdout, stderr=stderr, code=code):
                with patch.object(r.subprocess, 'run', output_channel):
                    if accepted:
                        self.assertEqual(r.csr_identity(self.csrs['good']),
                                         hashlib.sha256(self.csrs['good']).hexdigest())
                    else:
                        with self.assertRaisesRegex(ValueError, 'crypto input refused'):
                            r.csr_identity(self.csrs['good'])

    def test_public_csr_framing_rejects_hidden_private_and_trailing_bytes(self):
        good = self.csrs['good']
        footer = b'-----END CERTIFICATE REQUEST-----\n'
        private = (self.work/'good.key').read_bytes()
        der = base64.b64decode(b''.join(good.splitlines()[1:-1]))
        trailing_der = (b'-----BEGIN CERTIFICATE REQUEST-----\n'
                        + base64.encodebytes(der+b'\x00\x00') + footer)
        cases = (good+private+footer, good+footer, good+good,
                 good.replace(b'\n', b'\n!', 1), trailing_der)
        for number, candidate in enumerate(cases):
            with self.subTest(case=number), tempfile.TemporaryDirectory() as directory:
                with self.assertRaises(ValueError):
                    r.Custody(directory).reserve(body(candidate), candidate, 1000)
                self.assertFalse((Path(directory)/'request2059.pending').exists())
        # A previously retained mixed record must also refuse on observation.
        with tempfile.TemporaryDirectory() as directory:
            candidate = good+private+footer
            retained = r.canonical({'request': base64.b64encode(body(candidate)).decode(),
                                    'csr': base64.b64encode(candidate).decode()})
            path = Path(directory)/'request2059.pending'
            path.write_bytes(retained)
            path.chmod(0o600)
            with self.assertRaises(ValueError):
                r.Custody(directory).observe()

    def test_exact_target_role_source_and_expiry(self):
        good = self.csrs['good']
        self.assertEqual(r.request(body(good), 1000)['path'], 'kv-admin/data/platform/stack-write')
        for changes in (dict(target='prod-forge-gateway'), dict(issuer_host='prod-forge-gateway'),
                        dict(role='prod-forge-gateway'), dict(path='kv-admin/data/cloudflare/master'),
                        dict(source='main'), dict(deploy='../bad path'), dict(nonce='new'),
                        dict(expires_at=1301), dict(expires_at=1000), dict(version=True)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                r.request(body(good, **changes), 1000)
        for now in (999, 1300):
            with self.subTest(now=now), self.assertRaisesRegex(ValueError, 'expired or future'):
                r.request(body(good), now)
        with self.assertRaisesRegex(ValueError, 'wrong installed source'):
            r.verify_enrollment(body(good), good, b'', 1000, 'c'*40)
        with self.assertRaisesRegex(ValueError, 'duplicate JSON'):
            r.request(body(good).replace(b'"version":1', b'"version":1,"version":1'), 1000)

    def test_public_cli_never_claims_installation_or_reads_stdin(self):
        now = int(time.time())
        claim, csr = self.work/'request.json', self.work/'public.csr'
        claim.write_bytes(body(self.csrs['good'], now))
        csr.write_bytes(self.csrs['good'])
        args = ['/usr/bin/python3', '-I', str(HERE/'recovery-request2059.py')]
        result = subprocess.run(args+['inspect-public', 'a'*40, str(claim), str(csr)],
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['stage'], 'public-preparation-only')
        for action in ('enroll', 'sign', 'approve', 'reconcile', 'withdraw'):
            # Keep stdin open and unwritten: a secret prompt/read would hang.
            process = subprocess.Popen(args+[action], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE)
            try:
                self.assertEqual(process.wait(timeout=3), 2)
                self.assertEqual(process.stdout.read(), b'')
            finally:
                if process.poll() is None:
                    process.kill()
                process.communicate()

    def test_dropped_public_reply_reopens_same_reservation_never_replaces_it(self):
        with tempfile.TemporaryDirectory() as directory:
            csr = self.csrs['good']
            r.Custody(directory).reserve(body(csr), csr, 1000)
            record = Path(directory)/'request2059.pending'
            before = record.read_bytes()
            # New owner instance after a dropped response observes exact input.
            reopened = r.Custody(directory)
            claim, observed = reopened.observe()
            self.assertEqual(observed, csr)
            self.assertEqual(claim['nonce'], 'b'*64)
            for changes in ({}, dict(nonce='c'*64), dict(source='d'*40), dict(deploy='Deploy2060')):
                with self.subTest(changes=changes), self.assertRaises(FileExistsError):
                    reopened.reserve(body(csr, **changes), csr, 1000)
            self.assertEqual(record.read_bytes(), before)
            self.assertEqual(record.stat().st_mode & 0o777, 0o600)

    def test_custody_refuses_symlinks_corruption_and_open_permissions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'request2059.pending').symlink_to(root/'elsewhere')
            with self.assertRaises(FileExistsError):
                r.Custody(root).reserve(body(self.csrs['good']), self.csrs['good'], 1000)
            with self.assertRaisesRegex(ValueError, 'pending request'):
                r.Custody(root).observe()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            owner = r.Custody(root)
            owner.reserve(body(self.csrs['good']), self.csrs['good'], 1000)
            owner.pending.write_bytes(b'partial')
            with self.assertRaises(ValueError):
                owner.observe()
            root.chmod(0o755)
            with self.assertRaisesRegex(ValueError, 'private custody'):
                r.Custody(root)

    def test_observation_rejects_noncanonical_or_replaced_custody(self):
        csr = self.csrs['good']
        with tempfile.TemporaryDirectory() as directory:
            owner = r.Custody(directory)
            owner.reserve(body(csr), csr, 1000)
            owner.pending.write_bytes(b' ' + owner.pending.read_bytes())
            with self.assertRaisesRegex(ValueError, 'canonical'):
                owner.observe()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            owner = r.Custody(root)
            owner.reserve(body(csr), csr, 1000)
            root.chmod(0o755)
            with self.assertRaisesRegex(ValueError, 'private custody'):
                owner.observe()
            root.chmod(0o700)

    def test_fifo_pending_record_refuses_without_waiting_for_a_writer(self):
        import os
        with tempfile.TemporaryDirectory() as directory:
            os.mkfifo(Path(directory)/'request2059.pending', 0o600)
            process = subprocess.Popen(
                ['/usr/bin/python3', '-I', str(HERE/'recovery-request2059.py'),
                 'observe-public', directory],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                output, _ = process.communicate(timeout=3)
                self.assertEqual(process.returncode, 1)
                self.assertEqual(output, b'')
            finally:
                if process.poll() is None:
                    process.kill()
                process.communicate()

    def test_wrong_signer_and_forged_pinned_container_are_rejected(self):
        # Reuse the existing helper's public inventory, not a new identity pin.
        path = HERE.parent/'gateway/replacement-build-owner.py'
        spec = importlib.util.spec_from_file_location('inventory_verifier', path)
        v = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(v)
        def wire(data):
            return struct.pack('>I', len(data))+data
        def fake(public, namespace):
            inner = wire(v.SK)+wire(b'x'*64)+b'\x05'+struct.pack('>I', 1)
            raw = b'SSHSIG'+struct.pack('>I', 1)+wire(public)+wire(namespace)+wire(b'')+wire(b'sha512')+wire(inner)
            return b'-----BEGIN SSH SIGNATURE-----\n'+base64.encodebytes(raw)+b'-----END SSH SIGNATURE-----\n'
        pinned = base64.b64decode(v.KEYS[0])
        for signature, error in ((fake(pinned, b'other'), 'namespace'),
                                 (fake(wire(v.SK)+wire(b'z'*32)+wire(b'ssh:unknown'), r.NAMESPACE), 'unrecognized'),
                                 (fake(pinned, r.NAMESPACE), 'cryptographic verification failed')):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                r.verify_enrollment(body(self.csrs['good']), self.csrs['good'], signature, 1000, 'a'*40)


if __name__ == '__main__':
    unittest.main()
