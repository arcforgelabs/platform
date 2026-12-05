#!/usr/bin/python3 -I
"""Synthetic evidence for replacement setup. No live calls or credentials."""
import base64
import contextlib
from datetime import datetime, timedelta, timezone
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
FILES = ROOT / 'ansible/roles/gateway-runner/files'
STACK = ROOT / 'tofu/prod-forge-gateway/replacement'
SHA = 'a' * 40
OLD = 'prod-forge-gateway'
DEPLOY = 'Deploy2059'


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


setup = load('setup', FILES / 'platform-replacement-setup')
state = load('state', STACK / 'state-owner.py')
build = load('build', ROOT / 'scripts/gateway/replacement-build-owner.py')
role = load('role', FILES / 'platform-role-self')


class Setup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        for k, path in dict(FIRST=self.d, READY=self.d / 'ready', PLACED=self.d / 'placed',
                            CLOSE_STARTED=self.d / 'closure', PLACE_STARTED=self.d / 'started',
                            SLOTS=self.d / 'slots').items():
            change = mock.patch.object(setup, k, path)
            change.start()
            self.addCleanup(change.stop)
        self.role = mock.Mock(TARGET=str(self.d / 'host'), INSTALLED=str(self.d / 'floor'),
                              SUCCESS=str(self.d / 'complete'))
        self.role.diagnostic_file.side_effect = lambda path, _: Path(path).read_bytes()
        for p, text in [(self.role.TARGET, setup.HOST), (self.role.INSTALLED, SHA)]:
            setup.write_new(Path(p), (text + "\n").encode())
        setup.SLOTS.mkdir(mode=0o700)
        patch = mock.patch.object(setup, 'private_slots', side_effect=lambda: (
            setup.SLOTS / 'github-app.pem', setup.SLOTS / 'github-app.json'))
        patch.start()
        self.addCleanup(patch.stop)
        self.identity = setup.receipt(SHA, DEPLOY)
        setup.write_new(setup.READY, self.identity)

    def test_wrong_machine_source_and_unknown_close(self):
        with mock.patch.object(setup.socket, 'gethostname', return_value=OLD):
            self.assertRaises(ValueError, setup.admit, self.role, SHA)
        self.role.installed_source.assert_not_called()
        with mock.patch.object(setup.socket, 'gethostname', return_value=setup.HOST):
            self.assertRaises(ValueError, setup.admit, self.role, 'b' * 40)
            setup.admit(self.role, SHA)
            setup.write_new(setup.CLOSE_STARTED, self.identity)
            self.assertRaises(ValueError, setup.admit, self.role, SHA)

    def test_old_role_path_unchanged_and_next_requires_samuel(self):
        with mock.patch.object(setup.socket, 'gethostname', return_value=OLD):
            self.assertIsNone(role.replacement_setup(OLD, SHA, 'check'))
            self.assertRaises(role.Refused, role.replacement_setup, setup.HOST, SHA, None)
        with mock.patch.object(setup.socket, 'gethostname', return_value=setup.HOST), mock.patch.dict(os.environ, SUDO_USER='other'):
            self.assertRaises(role.Refused, role.replacement_setup, setup.HOST, SHA, None)

    def test_native_approval_has_fixed_short_wire_without_vendor_entry(self):
        self.mark_placed(self.identity)
        real_claim = load('claim', FILES / 'platform-go-claim')
        with mock.patch.object(real_claim, 'forced_routes', return_value=load('route', FILES / 'platform-operator-command')):
            self.role.load.return_value = real_claim
            mint = mock.Mock()
            approved = mock.Mock()
            setup.sitting(self.role, mint, SHA, self.identity, approved)
            args, kw = mint.cmd_window.call_args
            self.assertEqual(args[0], '-')
            self.assertEqual(kw['gos'], ['role-run ' + SHA])
            self.assertEqual(kw['minutes'], 5)
            self.assertIs(kw['approve'], approved)

    def test_failed_approval_revocation_and_private_output(self):
        staff = mock.Mock()
        staff.login.return_value = 'fictional-staff-token'
        self.role.load.return_value = staff
        mint = mock.Mock()
        mint.openbao_addr.return_value = "https://fixture.invalid"
        mint.bao.return_value.returncode = 1
        with mock.patch.dict(os.environ, {}), contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertRaises(ValueError, setup.approve, self.role, mint)
        mint.bao.assert_called_once_with(['token', 'revoke', '-self'], 'fictional-staff-token')
        self.assertNotIn('fictional-staff-token', err.getvalue())

    def test_fictional_approval_link_only_reaches_separate_private_stderr_pipe(self):
        marker = 'https://fixture.invalid/synthetic-approval-marker'
        staff = mock.Mock()
        def login(deliver, *, mint):
            self.assertTrue(mint)
            deliver(marker)
            return 'fictional-staff-token'
        staff.login.side_effect = login
        self.role.load.return_value = staff
        owner = mock.Mock()
        owner.openbao_addr.return_value = 'https://fixture.invalid'
        owner.bao.return_value.returncode = 0
        read_fd, write_fd = os.pipe()
        with os.fdopen(read_fd) as reader:
            with os.fdopen(write_fd, 'w') as private, mock.patch.dict(os.environ), \
                    contextlib.redirect_stdout(io.StringIO()) as public, contextlib.redirect_stderr(private):
                setup.approve(self.role, owner)
            observed = reader.read()
        self.assertEqual(observed.count(marker), 1)
        self.assertNotIn(marker, public.getvalue())
        self.assertNotIn(marker, repr(owner.mock_calls))
        self.assertNotIn('fictional-staff-token', observed)
        self.assertFalse(setup.PLACE_STARTED.exists())
        self.assertFalse(setup.PLACED.exists())

    def test_other_deploy_at_same_sha_cannot_open_window(self):
        self.mark_placed(setup.receipt(SHA, 'OtherDeploy'))
        mint, approved = mock.Mock(), mock.Mock()
        self.assertRaises(ValueError, setup.sitting, self.role, mint, SHA, self.identity, approved)
        mint.cmd_window.assert_not_called()
        approved.assert_not_called()

    def body(self, identity=None):
        return setup.approval_body(identity or self.identity, setup.ids(123, 456),
                                   int(setup.time.time()), 'a' * 64)

    @staticmethod
    def header(body):
        return setup.canonical(dict(body=base64.b64encode(body).decode(),
                                    signature=base64.b64encode(b'synthetic signature').decode()))

    def mark_placed(self, identity):
        body = self.body(identity)
        setup.write_new(setup.PLACE_STARTED, body)
        key, settings = setup.private_slots()
        setup.write_new(key, b'synthetic')
        setup.write_new(settings, setup.canonical(setup.ids(123, 456)))
        setup.write_new(setup.PLACED, setup.canonical(dict(
            approval_sha256=hashlib.sha256(body).hexdigest(),
            key_sha256=hashlib.sha256(b'synthetic').hexdigest())))
        with mock.patch.object(setup, 'read_slot', side_effect=lambda _, p, limit: p.read_bytes()):
            self.assertEqual(setup.placed(self.role, identity), setup.ids(123, 456))
        patch = mock.patch.object(setup, 'read_slot', side_effect=lambda _, p, limit: p.read_bytes())
        patch.start()
        self.addCleanup(patch.stop)

    def tool(self, *, repo=None, app=None, revoke_status=204):
        jwt, token = 'synthetic-jwt', 'synthetic-token'
        adapter = load('token_adapter', FILES / 'platform-github-token')
        opener = mock.MagicMock()
        self.addCleanup(lambda: opener.open.assert_called_once() if opener.open.called else None)
        adapter._opener = opener
        if revoke_status is None:
            opener.open.side_effect = TimeoutError('fictional lost reply')
        else:
            response = opener.open.return_value.__enter__.return_value
            response.status = revoke_status
            response.read.return_value = '{"unexpected":"success"}'
        tool = mock.Mock()
        tool.app_jwt.return_value = jwt
        def github(method, path, auth, body=None):
            if path == '/app':
                self.assertEqual((method, auth), ('GET', jwt))
                return dict(id=123, slug=app or setup.APP, owner=dict(login=setup.ORG))
            if path == '/app/installations/456':
                self.assertEqual((method, auth), ('GET', jwt))
                return dict(id=456, app_id=123, account=dict(login=setup.ORG, type='Organization'),
                            suspended_at=None)
            if path == '/app/installations/456/access_tokens':
                self.assertEqual((method, auth, body),
                                 ('POST', jwt, dict(repositories=['platform'], permissions=setup.READ)))
                self.assertTrue(setup.PLACE_STARTED.exists())
                return dict(token=token, permissions=dict(contents='read', checks='read'),
                            expires_at=(datetime.now(timezone.utc) + timedelta(minutes=59)).isoformat())
            self.assertEqual(auth, token)
            if path == '/installation/repositories?per_page=2':
                return dict(total_count=1, repositories=[dict(full_name=repo or setup.REPO)])
            self.assertEqual((method, path), ('DELETE', '/installation/token'))
            return adapter.github(method, path, auth)
        tool.github.side_effect = github
        return tool

    def test_exact_signed_placement_and_no_pem_on_openbao_gap(self):
        self.role.installed_source.return_value.snapshot.return_value = self.d
        verifier = self.role.load.return_value
        verifier.SK = b'sk-fixture'
        verifier.signature_structure.return_value = b'fixture-public'
        tool = mock.Mock()
        body = self.body()
        header = self.header(body)
        stream = io.BytesIO(header + b'fictional pem')
        self.assertRaises(setup.OpenBaoOwnerGap, setup.place, self.role, tool, SHA, self.identity, stream)
        self.assertEqual(stream.tell(), len(header))
        self.assertFalse(setup.PLACE_STARTED.exists())
        verifier.cryptographic_verify.assert_called_once()
        self.assertEqual(verifier.cryptographic_verify.call_args.args[0], body)
        self.assertEqual(verifier.cryptographic_verify.call_args.kwargs['namespace'], setup.NAMESPACE)
        self.assertEqual(tool.mock_calls, [])
        for field, value in dict(deploy='Foreign', source='b' * 40, target=OLD,
                                 slots=['/tmp/elsewhere'], action='other',
                                 issued_at=1, app='different-app').items():
            tampered = setup.canonical(dict(json.loads(body), **{field: value}))
            with self.subTest(field=field):
                self.assertRaises(ValueError, setup.signed_placement, self.role, SHA, self.identity,
                                  io.BytesIO(self.header(tampered)))
        self.assertEqual(verifier.cryptographic_verify.call_count, 1)

    def test_signed_path_claims_before_pem_and_revokes_before_receipt(self):
        self.role.installed_source.return_value.snapshot.return_value = self.d
        verifier = self.role.load.return_value
        verifier.SK = b'sk-fixture'
        verifier.signature_structure.return_value = b'fixture-public'
        tool = self.tool()
        body = self.body()
        pem = b'-----BEGIN RSA PRIVATE KEY-----\nRklYVFVSRQ==\n-----END RSA PRIVATE KEY-----\n'
        gate = mock.Mock()
        with mock.patch.object(setup, 'staff_write_admission', gate),              contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            setup.place(self.role, tool, SHA, self.identity, io.BytesIO(self.header(body) + pem))
        gate.assert_called_once_with()
        key, values = setup.private_slots()
        self.assertEqual(key.read_bytes(), pem)
        self.assertEqual(key.stat().st_mode & 0o777, 0o600)
        self.assertEqual(values.read_bytes(), setup.canonical(setup.ids(123, 456)))
        self.assertEqual(setup.PLACE_STARTED.read_bytes(), body)
        self.assertTrue(setup.PLACED.exists())
        tool.github.assert_called_with('DELETE', '/installation/token', 'synthetic-token')
        self.role.resolve.assert_called_with(tool.github, setup.REPO, 'synthetic-token', SHA, trains=False)
        self.role.ci_gate_passed.assert_called_with(
            setup.REPO, SHA, checks_token='synthetic-token', github=tool.github)
        self.assertNotIn('RklYVFVSRQ', out.getvalue() + err.getvalue())
        self.assertNotIn('synthetic-token', out.getvalue() + err.getvalue())
        self.assertRaises(ValueError, setup.place, self.role, tool, SHA, self.identity, io.BytesIO())
        self.assertEqual(verifier.cryptographic_verify.call_count, 1)

    def test_probe_wrong_repo_and_revocation_failure_leave_no_success(self):
        body = self.body()
        for options, error in [(dict(app='not-the-existing-app'), ValueError),
                               (dict(repo='arcforgelabs/other'), ValueError),
                               (dict(revoke_status=None), TimeoutError),
                               (dict(revoke_status=200), ValueError)]:
            with self.subTest(options=options):
                tool = self.tool(**options)
                with tempfile.TemporaryDirectory(dir=self.d) as temp:
                    paths = [Path(temp) / name for name in ('pem', 'settings', 'started', 'placed')]
                    with mock.patch.object(setup, 'private_slots', return_value=tuple(paths[:2])),                          mock.patch.object(setup, 'PLACE_STARTED', paths[2]),                          mock.patch.object(setup, 'PLACED', paths[3]),                          mock.patch.object(setup, 'staff_write_admission'),                          mock.patch.object(setup, 'signed_placement', return_value=(
                             body, json.loads(body), setup.ids(123, 456))),                          contextlib.redirect_stderr(io.StringIO()):
                        self.assertRaises(error, setup.place, self.role, tool, SHA, self.identity,
                                          io.BytesIO(b'-----BEGIN PRIVATE KEY-----\nRklYVFVSRQ==\n'
                                                     b'-----END PRIVATE KEY-----\n'))
                        self.assertTrue(paths[2].exists())
                        self.assertFalse(paths[1].exists())
                        self.assertFalse(paths[3].exists())
                        if 'app' not in options:
                            tool.github.assert_called_with('DELETE', '/installation/token', 'synthetic-token')

    def test_replacement_role_revokes_before_match_and_claim(self):
        from contextlib import ExitStack
        self.mark_placed(self.identity)
        events = []
        verifier = mock.Mock()
        verifier.snapshot.return_value = self.d / 'snapshot'
        config = self.d / 'config'
        config.write_text(json.dumps(dict(repo=setup.REPO)))
        (self.d / 'target').write_text(setup.HOST + "\n")
        for failure in ('ci', 'lost-reply', 'unexpected-2xx', 'mismatch', None):
            with self.subTest(failure=failure), ExitStack() as stack:
                events.clear()
                (self.d / SHA).mkdir(exist_ok=True)
                tool = self.tool(revoke_status={'lost-reply': None, 'unexpected-2xx': 202}.get(failure, 204))
                original = tool.github.side_effect
                def github(method, *args, **kwargs):
                    if method == 'DELETE':
                        events.append('revoke')
                    return original(method, *args, **kwargs)
                tool.github.side_effect = github
                tarball = mock.MagicMock()
                def load_helper(name, _):
                    return {'platform_github_token': tool, 'platform_plan_source': tarball,
                            'replacement_native': mock.Mock()}[name]
                def ci(*_, **kw):
                    events.append('ci')
                    self.assertEqual(kw['checks_token'], 'synthetic-token')
                    if failure == 'ci':
                        raise role.Refused('fixture')
                def compare(path, *, immutable=False):
                    events.append('snapshot' if immutable else 'download')
                    return 1 if failure == 'mismatch' and immutable else 0
                verifier.manifest.side_effect = compare
                stack.enter_context(mock.patch.object(role.os, 'geteuid', return_value=0))
                stack.enter_context(mock.patch.multiple(
                    role, TARGET=str(self.d / 'target'), CONFIG=str(config), WORK=str(self.d),
                    host_lock=mock.Mock(), replacement_setup=mock.Mock(
                        return_value=(setup, self.identity, setup.ids(123, 456), None)),
                    installed_source=mock.Mock(return_value=verifier), load=load_helper,
                    ci_gate_passed=ci, resolve=mock.Mock(return_value=SHA), not_older=mock.Mock(),
                    unpack=mock.Mock(), validate_role_source=mock.Mock(), record=mock.Mock(),
                    require_owner_go=mock.Mock(side_effect=lambda *_: events.append('claim')),
                    full_role=mock.Mock(side_effect=lambda *_: events.append('role') or 0)))
                stack.enter_context(mock.patch.object(setup, 'closure_finished'))
                output = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                self.assertEqual(role.main([SHA]), int(failure is not None))
                self.assertNotIn('synthetic-token', output.getvalue())
                self.assertEqual(events[:2], ['ci', 'revoke'])
                self.assertEqual(events.count('revoke'), 1)
                if failure:
                    self.assertNotIn('claim', events)
                    self.assertFalse(setup.CLOSE_STARTED.exists())
                else:
                    self.assertEqual(events, ['ci', 'revoke', 'download', 'snapshot', 'claim', 'role'])
                    self.assertEqual(setup.CLOSE_STARTED.read_bytes(), self.identity)

    def test_existing_slot_and_dangling_link_stop_before_approval_input(self):
        key, _ = setup.private_slots()
        key.symlink_to(self.d / 'missing')
        stream = io.BytesIO(b'no read')
        self.assertRaises(ValueError, setup.place, self.role, mock.Mock(), SHA, self.identity, stream)
        self.assertEqual(stream.tell(), 0)
        self.assertFalse(setup.PLACE_STARTED.exists())



class Maintenance(unittest.TestCase):
    def setUp(self):
        self.fixture = Setup()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        f = self.fixture
        self.root, self.identity = f.d, f.identity
        self.env = contextlib.ExitStack()
        self.addCleanup(self.env.close)
        self.paths = {name: self.root / name.lower().replace('_', '-') for name in
                      ('CLOSE_FINISHED', 'CLOSED', 'BOOTSTRAP_PIN')}
        self.env.enter_context(mock.patch.multiple(
            setup, **self.paths, FIRST=self.root, UPDATE_PENDING=self.root / 'role-update-pending', ROOT_KEYS=str(self.root / 'root-keys'),
            HOST_KEY=str(self.root / 'host.pub')))
        self.env.enter_context(mock.patch.object(setup.socket, 'gethostname', return_value=setup.HOST))
        self.owner = f.role
        self.owner.diagnostic_file.side_effect = lambda path, limit=65536: Path(path).read_bytes()
        config = self.root / 'config'
        config.write_text(json.dumps(dict(repo=setup.REPO)))
        self.config = config
        Path(self.owner.TARGET).write_text(setup.HOST + '\n')
        self.set_source(SHA)
        setup.READY.write_bytes(self.identity)
        f.mark_placed(self.identity)
        setup.write_new(setup.CLOSE_STARTED, self.identity)
        self.boot = 'f' * 32
        self.env.enter_context(mock.patch.object(setup, 'boot_id', return_value=self.boot))
        self.clock = self.env.enter_context(mock.patch.object(setup, 'clock_us', return_value=100_000_000))
        setup.closure_finished(self.owner, self.identity, SHA)
        self.clock.return_value = 101_000_000
        self.native = dict(boot=self.boot, session_us=100_100_000, local=('100.64.0.2', 2222),
                           remote=('100.64.0.3', 10240))
        # Valid public-key wire shapes, test bytes only. No private key exists.
        for name, fill in ((setup.ROOT_KEYS, b'X'), (setup.HOST_KEY, b'Y')):
            wire = bytes.fromhex('0000000b') + b'ssh-ed25519' + bytes.fromhex('00000020') + fill * 32
            Path(name).write_bytes(b'ssh-ed25519 ' + base64.b64encode(wire) + b' fixture\n')
        setup.capture_bootstrap_pin(self.owner)
        Path(setup.ROOT_KEYS).unlink()
        self.pin = setup.BOOTSTRAP_PIN.read_text().strip()
        self.event = {'_BOOT_ID': self.boot, '_UID': '0', '_EXE': '/usr/lib/openssh/sshd-session',
                      '_SYSTEMD_UNIT': 'ssh.service', '__MONOTONIC_TIMESTAMP': '100050000',
                      'MESSAGE': f'Failed publickey for root from 100.64.0.3 port 1234 ssh2: ED25519 {self.pin}'}
        self.journal = setup.canonical(self.event)
        self.env.enter_context(mock.patch.object(setup.subprocess, 'run', side_effect=self.probe))
        self.signature = self.env.enter_context(mock.patch.object(setup, 'verify_signature'))

    def set_source(self, sha):
        for path in (self.owner.INSTALLED, self.owner.SUCCESS):
            Path(path).write_text(sha + '\n')

    def probe(self, args, **kwargs):
        self.assertTrue(kwargs['check'])
        self.assertEqual(kwargs['timeout'], 5)
        if args[0] == '/usr/sbin/sshd':
            self.assertEqual(args[1:], ['-T', '-C', 'user=root,host=100.64.0.3,addr=100.64.0.3,laddr=100.64.0.2,lport=2222'])
            return types.SimpleNamespace(stdout=b'permitrootlogin no\nloglevel VERBOSE\n')
        self.assertEqual(args[0], '/usr/bin/journalctl')
        self.assertIn('--unit=ssh.service', args)
        self.assertIn('_UID=0', args)
        return types.SimpleNamespace(stdout=self.journal)

    def verify(self):
        body = setup.closure_body(self.owner, SHA, self.native)
        setup.prove_closure(self.owner, SHA, self.native, io.BytesIO(self.fixture.header(body)))
        self.signature.assert_called_with(self.owner, SHA, body, b'synthetic signature',
                                          setup.CLOSURE_NS, setup.CLOSURE_PRINCIPAL)
        return body

    def test_closure_proof_needs_fresh_native_session_and_managed_root_key_denial(self):
        self.assertRaises(ValueError, setup.role_admission, self.owner, 'b' * 40)
        self.assertRaises(ValueError, setup.closure_body, self.owner, SHA,
                          dict(self.native, session_us=100_000_000))
        self.assertRaises(ValueError, setup.closure_body, self.owner, SHA, dict(self.native, boot='0'*32))
        for override in ({'_UID': '1001'}, {'_SYSTEMD_UNIT': 'other.service'},
                         {'_EXE': '/usr/bin/logger'}, {'_BOOT_ID': '0' * 32},
                         {'__MONOTONIC_TIMESTAMP': '100000000'},
                         {'MESSAGE': self.event['MESSAGE'].replace(self.pin, 'SHA256:' + 'A' * 43)},
                         {'MESSAGE': 'Connection closed by 100.64.0.3 port 1234 [preauth]'}):
            with self.subTest(override=override):
                self.journal = setup.canonical(dict(self.event, **override))
                self.assertRaises(ValueError, setup.closure_body, self.owner, SHA, self.native)
        self.journal = b''
        self.assertRaises(ValueError, setup.closure_body, self.owner, SHA, self.native)
        self.journal = setup.canonical(self.event)
        self.clock.return_value += 301_000_000
        self.assertRaises(ValueError, setup.closure_body, self.owner, SHA, self.native)
        self.clock.return_value -= 301_000_000
        body = setup.closure_body(self.owner, SHA, self.native)
        tampered = setup.canonical(dict(json.loads(body), action='unrelated'))
        self.assertRaises(ValueError, setup.prove_closure, self.owner, SHA, self.native,
                          io.BytesIO(self.fixture.header(tampered)))
        self.signature.assert_not_called()
        self.assertEqual(self.verify(), body)
        self.assertEqual(json.loads(setup.CLOSED.read_bytes()), dict(
            proof=json.loads(body), signature=base64.b64encode(b'synthetic signature').decode()))
        self.assertRaises(ValueError, setup.prove_closure, self.owner, SHA, self.native,
                          io.BytesIO(self.fixture.header(body)))
        self.assertRaises(ValueError, setup.admit, self.owner, SHA)
        self.assertEqual(setup.CLOSE_STARTED.read_bytes(), self.identity)

    def test_unknown_closure_cannot_mint_or_verify(self):
        setup.CLOSE_FINISHED.unlink()
        self.assertRaises(FileNotFoundError, setup.closure_body, self.owner, SHA, self.native)
        self.assertRaises(ValueError, setup.role_admission, self.owner, 'b' * 40)
        self.signature.assert_not_called()

    def test_two_successive_updates_and_no_replay_or_claim_after_bad_source(self):
        self.check_update_lifecycle(interrupt_after_activation=True)

    def test_nonzero_role_exit_requires_reconciliation_and_blocks_replay(self):
        self.check_update_lifecycle(interrupt_after_activation=False)

    def check_update_lifecycle(self, *, interrupt_after_activation):
        self.verify()
        events, windows = [], []
        claim = mock.Mock()
        claim.owner_wire.side_effect = lambda tool, args: 'role-run ' + args[0]
        self.owner.load.return_value = claim
        mint, native = mock.Mock(), mock.Mock()
        state = dict(window=None, comparison='ahead', revoke=None, role=0)
        def open_window(*args, **kw):
            self.assertEqual(kw['minutes'], 5)
            self.assertEqual(len(kw['gos']), 1)
            kw['approve']()
            windows.append((kw['gos'][0], kw['digest']))
            state['window'] = kw['gos'][0]
        mint.cmd_window.side_effect = open_window
        def claim_window(tool, args):
            self.assertEqual(tool, 'platform-role-self')
            wire = 'role-run ' + args[0]
            if state['window'] != wire:
                raise role.Refused('wrong or consumed window')
            state['window'] = None
            events.append('claim')
        tool = self.fixture.tool()
        provider = tool.github.side_effect
        def github(method, path, *args, **kwargs):
            if path.startswith('/repos/'):
                current = Path(self.owner.INSTALLED).read_text().strip()
                self.assertTrue(path.startswith(f'/repos/{setup.REPO}/compare/{current}...'))
                events.append('floor')
                return {'status': state['comparison']}
            if method == 'DELETE':
                events.append('revoke')
                if state['revoke']:
                    raise state['revoke']
            return provider(method, path, *args, **kwargs)
        tool.github.side_effect = github
        def full_role(_, __, ___, sha):
            self.assertTrue(setup.UPDATE_PENDING.exists())
            events.append('role')
            if state['role'] == 0:
                self.set_source(sha)
            return state['role']
        stack = self.env
        stack.enter_context(mock.patch.dict(os.environ, SUDO_USER='samuel'))
        stack.enter_context(mock.patch.object(role.os, 'geteuid', return_value=0))
        verifier = self.owner.installed_source
        libexec = self.root / 'libexec'
        libexec.mkdir()
        setup.READY.rename(self.root / 'initial-verified')
        stack.enter_context(mock.patch.object(setup, 'READY', self.root / 'initial-verified'))
        (libexec / 'platform-approved-source').touch()
        stack.enter_context(mock.patch.multiple(
            role, TARGET=self.owner.TARGET, INSTALLED=self.owner.INSTALLED, SUCCESS=self.owner.SUCCESS,
            CONFIG=str(self.config), WORK=str(self.root / 'role-work'), LIBEXEC=str(libexec), REPLACEMENT_STATE=str(self.root), installed_source=verifier,
            diagnostic_file=self.owner.diagnostic_file, host_lock=mock.Mock(), load=lambda name, _: {
                'replacement_setup': setup, 'replacement_native': native, 'platform_github_token': tool,
                'platform_plan_source': mock.MagicMock()}[name],
            ci_gate_passed=lambda *a, **kw: events.append('ci'), resolve=mock.Mock(side_effect=lambda *a, **kw: a[3]),
            unpack=mock.Mock(), validate_role_source=mock.Mock(),
            record=lambda sha, write_floor=role.record: write_floor(sha, self.owner.INSTALLED),
            require_owner_go=claim_window, full_role=full_role))
        out = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        def approve(sha):
            identity, _, current = setup.role_admission(self.owner, sha)
            setup.sitting(self.owner, mint, sha, identity, mock.Mock(), current=current)
        first, second, third = (digit * 40 for digit in 'bcd')
        def status(sha):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(role.main(['status', sha]), 0)
            return json.loads(output.getvalue())

        self.assertEqual(status(first)['replacement_update'], {'state': 'not-recorded'})
        for sha in (first, second):
            approve(sha)
            events.clear()
            self.assertEqual(role.main([sha]), 0)
            self.assertEqual(events, ['ci', 'floor', 'revoke', 'claim', 'role'])
            self.assertFalse(setup.UPDATE_PENDING.exists())
            self.assertTrue((setup.FIRST / ('role-complete-' + sha)).exists())
            self.assertEqual(status(sha)['replacement_update'], {'state': 'complete', 'source': sha})
            self.assertEqual(role.main([sha]), 1)
        # A receipt for a different SHA or Deploy cannot certify this update.
        complete = setup.FIRST / ('role-complete-' + second)
        saved = complete.read_bytes()
        for body in (setup.update_body(self.identity, SHA, first),
                     setup.update_body(setup.receipt(SHA, 'OtherDeploy'), first, second)):
            complete.write_bytes(body)
            self.assertEqual(status(second)['replacement_update'], {'state': 'unavailable'})
        complete.write_bytes(saved)
        self.assertEqual([wire for wire, _ in windows], ['role-run ' + first, 'role-run ' + second])
        self.assertNotEqual(windows[0][1], windows[1][1])
        verifier.return_value.manifest.assert_not_called()
        self.assertGreaterEqual(native.native_admission.call_count, 4)
        approve(third)
        state['comparison'] = 'behind'
        events.clear()
        self.assertEqual(role.main([third]), 1)
        self.assertEqual(events, ['ci', 'floor', 'revoke'])
        state['comparison'] = 'ahead'
        for error in (OSError('lost reply'), ValueError('unexpected 200')):
            with self.subTest(error=error):
                state['revoke'] = error
                events.clear()
                self.assertEqual(role.main([third]), 1)
                self.assertEqual(events, ['ci', 'floor', 'revoke'])
                self.assertFalse(setup.UPDATE_PENDING.exists())
        state['revoke'] = None
        events.clear()
        if interrupt_after_activation:
            class Interrupted(BaseException):
                pass

            # Stop after activation but before the completion receipt is written.
            with mock.patch.object(setup, 'complete_update', side_effect=Interrupted), \
                    self.assertRaises(Interrupted):
                role.main([third])
        else:
            state['role'] = 7
            with mock.patch.object(setup, 'complete_update') as complete_update:
                self.assertEqual(role.main([third]), 7)
                complete_update.assert_not_called()
            self.assertEqual(json.loads(out.getvalue().splitlines()[-1])['outcome'], 'unknown')
        self.assertEqual(events, ['ci', 'floor', 'revoke', 'claim', 'role'])
        pending = setup.UPDATE_PENDING.read_bytes()
        self.assertEqual(pending, setup.update_body(self.identity, second, third))
        observed = status(third)
        self.assertEqual(observed['installed_floor'], third)
        self.assertEqual(observed['full_role_success'], third if interrupt_after_activation else second)
        if interrupt_after_activation:
            self.assertEqual(observed['activation'], 'verified')
        self.assertEqual(observed['replacement_update'], {'state': 'pending-reconcile', 'source': third})
        self.assertFalse((setup.FIRST / ('role-complete-' + third)).exists())
        self.assertEqual(status(second)['replacement_update'], observed['replacement_update'])
        events.clear()
        self.assertEqual(role.main([third]), 1)
        self.assertEqual(role.main(['e' * 40]), 1)
        self.assertEqual(events, [])
        self.assertEqual(setup.UPDATE_PENDING.read_bytes(), pending)
        self.assertNotIn('synthetic-token', out.getvalue())


def rows():
    return [dict(address='linode_instance.replacement', mode='managed', values=dict(
                id=123, label=setup.HOST, firewall_id=321)),
            dict(address='linode_firewall.replacement', mode='managed', values=dict(
                id='321', label=setup.HOST + '-fw'))]


def unchanged_plan():
    def output(value):
        return dict(actions=['no-op'], before=value, after=value, after_unknown=False,
                    before_sensitive=False, after_sensitive=False)

    return dict(format_version='1.2', terraform_version='1.13.1', errored=False,
                output_changes=dict(linode_id=output(123), ipv4=output(['192.0.2.1'])),
                resource_changes=[dict(address=r['address'], mode=r['mode'],
                                  change=dict(actions=['no-op'], before=dict(r['values']),
                                              after=dict(r['values']))) for r in rows()])


class State(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.env = dict(AWS_ACCESS_KEY_ID='1' * 32, AWS_SECRET_ACCESS_KEY='2' * 64)
        self.ciphertext = b'fictional encrypted envelope'
        self.file = self.d / 'copy'
        self.file.write_bytes(self.ciphertext)
        self.facts = dict(state.FIXED, ciphertext_sha256=hashlib.sha256(self.ciphertext).hexdigest(),
                          ids=state.id_rows(rows()))

    def test_unknown_write_is_consumed_and_never_retried(self):
        def timeout(*args, **kwargs):
            self.assertTrue((self.d / 'state-consumed').exists())
            self.assertEqual(args[0], ['--header', 'If-None-Match: *', '--upload-file', str(self.file),
                             state.FIXED['endpoint'] + '/' + state.FIXED['bucket'] + '/' + state.FIXED['key']])
            raise subprocess.TimeoutExpired(['/usr/bin/curl'], 60)
        with mock.patch.object(state, 'object_call', side_effect=timeout) as call:
            self.assertRaises(subprocess.TimeoutExpired, state.store_once, build, self.d, b'approval', self.file, self.env)
            self.assertRaises(FileExistsError, state.store_once, build, self.d, b'approval', self.file, self.env)
        call.assert_called_once()
        self.assertEqual(self.file.read_bytes(), self.ciphertext)

    def test_mismatched_ciphertext_stops_before_any_plan(self):
        with mock.patch.object(state, 'object_call', return_value=b'not the approved file'), mock.patch.object(state, 'run') as tofu:
            self.assertRaises(ValueError, state.proof, build, self.d, b'approval', self.d, ['tofu'], self.env, self.facts)
            tofu.assert_not_called()
        self.assertFalse((self.d / 'state-verified').exists())

    def test_lost_seed_reply_readback_absent_then_present(self):
        body = b'approved ciphertext identity'
        # The upload had an ambiguous result. Honor the durable consumption
        # across both reads; a missing object never creates a retry path.
        with mock.patch.object(state, 'object_call', side_effect=subprocess.TimeoutExpired('curl', 60)):
            self.assertRaises(subprocess.TimeoutExpired, state.store_once, build, self.d, body, self.file, self.env)
        with mock.patch.object(state, 'object_call', side_effect=ValueError('HTTP failure')) as remote:
            self.assertRaises(ValueError, state.proof, build, self.d, body, self.d, ['tofu'], self.env, self.facts)
            self.assertRaises(FileExistsError, state.store_once, build, self.d, body, self.file, self.env)
            remote.assert_called_once()
            self.assertFalse(remote.call_args.kwargs.get('write', False))
        self.assertEqual((self.d / 'state-consumed').read_bytes(), body)
        self.assertFalse((self.d / 'state-verified').exists())
        plan = unchanged_plan()
        with mock.patch.object(state, 'object_call', return_value=self.ciphertext) as remote, \
             mock.patch.object(state, 'run', side_effect=[None, None, json.dumps(plan).encode()]) as tofu, \
             contextlib.redirect_stdout(io.StringIO()):
            state.proof(build, self.d, body, self.d, ['tofu'], self.env, self.facts)
        self.assertEqual(remote.call_count, 2)
        self.assertTrue(all(not c.kwargs.get('write', False) for c in remote.call_args_list))
        self.assertIn('-lock-timeout=0s', tofu.call_args_list[1].args[0])
        self.assertEqual((self.d / 'state-verified').read_bytes(), body)

    def test_plan_rejects_old_or_wrong_ids_and_effects(self):
        state.plan_ids(unchanged_plan(), self.facts['ids'])
        for change in [lambda p: p['resource_changes'][0]['change']['after'].update(label=OLD),
                       lambda p: p['resource_changes'][0]['change']['before'].update(id=456),
                       lambda p: p['resource_changes'][0]['change'].update(actions=['update']),
                       lambda p: p.update(resource_drift=[{}]),
                       lambda p: p.update(terraform_version='1.13.0'),
                       lambda p: p.update(format_version='1.3'),
                       lambda p: p.update(checks=[{'status': 'pass', 'instances': [{'status': 'fail'}]}]),
                       lambda p: p['output_changes']['linode_id'].update(after_unknown=True),
                       lambda p: p['output_changes']['ipv4'].update(after=['192.0.2.2']),
                       lambda p: p['output_changes'].update(other={})]:
            obj = unchanged_plan()
            change(obj)
            self.assertRaises(ValueError, state.plan_ids, obj, self.facts['ids'])

    def test_object_request_passes_credentials_only_through_private_pipe(self):
        with mock.patch.object(state.subprocess, 'run', return_value=types.SimpleNamespace(returncode=0, stdout=b'')) as run:
            state.object_call(['https://example.test'], b'fictional-curl-credential\n')
        args, kw = run.call_args
        self.assertNotIn('fictional-curl-credential', repr(args))
        self.assertNotIn('fictional-curl-credential', repr(kw['env']))
        self.assertEqual(kw['input'], b'fictional-curl-credential\n')
        self.assertEqual(kw['stderr'], subprocess.DEVNULL)

    def test_prepare_and_readback_keep_remote_credentials_out_of_local_inspection(self):
        task = self.d / 'task'
        task.mkdir(mode=0o700)
        ledger = self.d / 'ledger'
        ledger.mkdir(mode=0o700)
        remote = dict(self.env, TF_VAR_linode_token='fictional-reader')
        cipher = build.canonical(dict(serial=1, lineage='fixture', meta={}, encrypted_data='cipher',
                                     encryption_version='v0'))
        build.write_new(task / 'replacement.tfstate', cipher)
        claim = dict(deploy='Deploy2059', reviewed_main_sha=SHA, provider_account='test')
        work = task / 'prepare'
        work.mkdir(mode=0o700)
        secret = 'fictional-passphrase-' + 'x' * 32
        local_env = {'TF_VAR_state_passphrase': secret}
        decoded = {'values': {'root_module': {'resources': rows()}}}
        argv = types.SimpleNamespace(action='state-prepare')
        with mock.patch.object(state.os, 'isatty', return_value=True), \
             mock.patch.object(state.getpass, 'getpass', return_value=secret) as prompt, \
             mock.patch.object(state, 'remote_inputs', return_value=remote) as credentials, \
             mock.patch.object(state, 'context', return_value=(work, work, ['tofu'], local_env)) as context, \
             mock.patch.object(state, 'run', side_effect=[None, build.canonical(decoded)]) as local, \
             contextlib.redirect_stdout(io.StringIO()) as out:
            state.execute(build, argv, task, ledger, STACK, claim)
            prompt.assert_called_once_with('Replacement state passphrase: ')
            credentials.assert_not_called()
            context.assert_called_once_with(build, task, local_env, claim)
            self.assertTrue(all(c.args[1] == local_env for c in local.call_args_list))
            self.assertNotIn(secret, out.getvalue())
        build.write_new(ledger / 'state-consumed', (task / 'state-approval.json').read_bytes())
        work = task / 'readback'
        work.mkdir(mode=0o700)
        order = []
        def get_remote():
            self.assertEqual(order, ['init', 'show'])
            return remote
        def project(cmd, env, **kw):
            order.append(cmd[1])
            self.assertEqual(env, local_env)
            return build.canonical(decoded)
        argv.action = 'state-readback'
        with mock.patch.object(state, 'local_inputs', return_value=local_env), \
             mock.patch.object(state, 'remote_inputs', side_effect=get_remote), \
             mock.patch.object(state, 'context', return_value=(work, work, ['tofu'], local_env)), \
             mock.patch.object(state, 'run', side_effect=project), \
             mock.patch.object(state, 'proof') as proof, mock.patch.object(state, 'store_once') as put:
            state.execute(build, argv, task, ledger, STACK, claim)
            self.assertEqual(proof.call_args.args[5]['TF_VAR_linode_token'], 'fictional-reader')
            put.assert_not_called()

    def test_cleanup_reports_only_known_path_absence_after_bound_readback(self):
        task = self.d / 'task'
        task.mkdir(mode=0o700)
        ledger = self.d / 'ledger'
        ledger.mkdir(mode=0o700)
        facts = dict(self.facts, deploy='Deploy2059', source=SHA)
        body = build.canonical(facts)
        build.write_new(task / 'state-approval.json', body)
        build.write_new(ledger / 'state-consumed', body)
        with self.assertRaises(FileNotFoundError):
            state.cleanup_report(build, task, ledger, facts)
        build.write_new(ledger / 'state-verified', body)
        private = task / 'inputs.json'
        # Even a broken symlink is not reported as absent.
        private.symlink_to(task / 'fixture-not-present')
        with contextlib.redirect_stdout(io.StringIO()) as out:
            state.cleanup_report(build, task, ledger, facts)
        self.assertEqual(json.loads(out.getvalue())['listed_paths']['inputs.json']['status'], 'present')
        self.assertTrue(private.is_symlink())
        self.assertFalse(list(ledger.glob('cleanup-observed-*')))
        private.unlink()  # Synthetic operator cleanup; the owner has no delete path.
        with contextlib.redirect_stdout(io.StringIO()) as out:
            state.cleanup_report(build, task, ledger, facts)
        receipts = list(ledger.glob('cleanup-observed-*'))
        self.assertEqual(len(receipts), 1)
        self.assertEqual(receipts[0].read_text(), out.getvalue())
        self.assertEqual((ledger / 'state-verified').read_bytes(), body)
        with self.assertRaises(ValueError):
            state.cleanup_report(build, task, ledger, dict(facts, deploy='different'))

    def test_backend_keeps_old_bucket_and_uses_own_native_lock(self):
        old = (STACK.parent / 'versions.tf').read_text()
        next_backend = (STACK / 'state-backend.tf.example').read_text()
        self.assertIn('bucket = "' + state.FIXED['bucket'] + '"', next_backend)
        self.assertIn('key    = "' + state.FIXED['key'] + '"', next_backend)
        self.assertIn('use_lockfile                = true', next_backend)
        self.assertIn('bucket = "arcforge-platform-tfstate-prod-forge-gateway"', old)


class BucketPlan(unittest.TestCase):
    def test_full_plan_only_creates_exact_bucket(self):
        guard = load('bucket', STACK / 'bucket-plan-check.py')
        row = dict(address=guard.ADDRESS, mode='managed', type='cloudflare_r2_bucket',
                   change=dict(actions=['create'], before=None, after=dict(guard.EXPECTED), after_unknown={}))
        plan = dict(format_version='1.2', terraform_version='1.13.1', errored=False, resource_changes=[row])
        guard.check(plan)
        self.assertRaises(ValueError, guard.check, dict(plan, terraform_version='1.13.0'))
        self.assertRaises(ValueError, guard.check, dict(plan, resource_drift=[{}]))
        self.assertRaises(ValueError, guard.check, dict(plan, resource_changes=[row, row]))
        self.assertRaises(ValueError, guard.check, dict(plan, resource_changes=[row, dict(row, address='other')]))
        self.assertRaises(ValueError, guard.check, dict(plan, resource_changes=[dict(row, previous_address='old')]))
        row['change']['after_unknown']['account_id'] = True
        self.assertRaises(ValueError, guard.check, plan)


if __name__ == '__main__':
    unittest.main()
