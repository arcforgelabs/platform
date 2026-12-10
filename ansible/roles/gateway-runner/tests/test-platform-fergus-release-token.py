#!/usr/bin/env python3
"""Synthetic only: no credential retrieval, network, secret placement or publishing."""
import base64
import copy
import ctypes
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[4]
SCRIPT = ROOT / 'ansible/roles/gateway-runner/files/platform-fergus-release-token'


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


owner = load('fergus_owner_test', SCRIPT)
validator = load('fergus_validator_test', ROOT / 'scripts/plugin-release/release.py')
SHA = 'a' * 40
SENTINEL = b'fabricated-private-token-sentinel-8W3_!'


def environment():
    return dict(id=123, name=owner.ENVIRONMENT, can_admins_bypass=False,
        deployment_branch_policy=dict(protected_branches=False, custom_branch_policies=True),
        protection_rules=[dict(type='required_reviewers', prevent_self_review=False,
            reviewers=[dict(type='User', reviewer=dict(id=7961255, login='IAMSamuelRodda'))])])


class Remote:
    def __init__(self):
        self.env = environment()
        self.repo = dict(id=owner.REPOSITORY_ID, full_name=owner.REPO, private=True, default_branch='main')
        self.branches = dict(total_count=1, branch_policies=[dict(name='main', type='branch')])
        self.custom = dict(total_count=0, custom_deployment_protection_rules=[])
        self.rows = []
        self.calls = []
        self.error = None
        self.before_put = None

    def request(self, method, path, body=None):
        self.calls.append((method, path))
        if method == 'PUT':
            assert path == owner.SECRETS + '/' + owner.SECRET
            assert set(body) == {'key_id', 'encrypted_value'}
            assert SENTINEL not in json.dumps(body).encode()
            if self.before_put:
                self.before_put()
            if self.error:
                raise self.error
            self.rows = [dict(name=owner.SECRET, created_at='2026-12-04T00:00:00Z', updated_at='2026-12-04T00:00:00Z')]
            return None
        if path == owner.BASE:
            return copy.deepcopy(self.repo)
        if path == owner.ENV:
            return copy.deepcopy(self.env)
        if 'deployment-branch-policies?' in path:
            return copy.deepcopy(self.branches)
        if path.endswith('/deployment_protection_rules'):
            return copy.deepcopy(self.custom)
        if path.endswith('/public-key'):
            return dict(key_id='123', key=base64.b64encode(b'P' * 32).decode())
        if path == owner.SECRETS + '?per_page=100&page=1':
            return dict(total_count=len(self.rows), secrets=copy.deepcopy(self.rows))
        if path == owner.SECRETS + '/' + owner.SECRET:
            return copy.deepcopy(self.rows[0])
        raise AssertionError(path)

    def puts(self):
        return sum(method == 'PUT' for method, _ in self.calls)


class Placement(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name) / 'work'
        self.patches = [mock.patch.object(owner, 'WORK', self.work),
            mock.patch.object(owner, 'private_directory', lambda: self.work.mkdir(mode=0o700, exist_ok=True)),
            mock.patch.object(owner, 'publisher')]
        for patch in self.patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.remote = Remote()
        self.admit = mock.Mock()
        self.read = mock.Mock(return_value=SENTINEL)

    def run_place(self, mode='place', sha=SHA):
        return owner.place(mode, sha, self.remote.request, validator, self.admit, self.read)

    def test_one_put_after_durable_metadata_only_intent(self):
        def boundary():
            path = self.work / 'placement-intent.json'
            self.assertEqual(path.stat().st_mode & 0o777, 0o400)
            record = json.loads(path.read_text())
            self.assertEqual(set(record), {'version','source','repository','repository_id','environment','environment_id','secret'})
            self.assertEqual(record['source'], SHA)
            self.assertNotIn(SENTINEL, path.read_bytes())
        self.remote.before_put = boundary
        with mock.patch.object(owner.os, 'fsync', wraps=os.fsync) as sync:
            result = self.run_place()
            self.assertEqual(sync.call_count, 3)
        self.assertIn('unverified', result['result'])
        self.assertEqual(self.remote.puts(), 1)
        self.assertEqual(self.admit.call_count, 2)
        self.read.assert_called_once()
        self.assertFalse(any('repos/' in path for _, path in self.remote.calls))

    def test_every_future_mode_sha_and_remote_deletion_only_observes(self):
        self.run_place()
        original = (self.work / 'placement-intent.json').read_bytes()
        self.read.reset_mock(); self.admit.reset_mock()
        for sha in (SHA, 'b' * 40):
            for mode in ('place', 'reconcile'):
                for deleted in (False, True):
                    if deleted:
                        self.remote.rows = []
                    self.assertEqual(self.run_place(mode, sha)['replay'], 'forbidden')
        self.assertEqual(self.remote.puts(), 1)
        self.read.assert_not_called(); self.admit.assert_not_called()
        self.assertEqual((self.work / 'placement-intent.json').read_bytes(), original)

    def test_timeout_unknown_effect_never_replayed(self):
        self.remote.error = TimeoutError('private-provider-detail')
        with self.assertRaises(TimeoutError):
            self.run_place()
        self.assertTrue(owner.has_intent())
        self.remote.error = None
        self.assertIn('uncertain', self.run_place()['result'])
        self.assertEqual(self.remote.puts(), 1)

    def test_crash_after_reservation_and_partial_record_latch(self):
        self.work.mkdir()
        (self.work / 'placement-intent.json').write_bytes(b'{')
        result = self.run_place()
        self.assertIn('uncertain', result['result'])
        self.assertEqual(self.remote.puts(), 0)
        self.read.assert_not_called()

    def test_fsync_failure_reserves_but_never_puts(self):
        with mock.patch.object(owner.os, 'fsync', side_effect=OSError('synthetic')):
            with self.assertRaises(OSError):
                self.run_place()
        self.assertTrue(owner.has_intent())
        self.run_place()
        self.assertEqual(self.remote.puts(), 0)
        self.assertEqual(self.read.call_count, 1)

    def test_existing_secret_or_ambiguous_inventory_never_consumes_input(self):
        for rows in ([dict(name=owner.SECRET, created_at='2026-12-04T00:00:00Z', updated_at='2026-12-04T00:00:00Z')], [dict(name='BAD')]):
            self.remote.rows = rows
            with self.assertRaises(owner.Refused):
                self.run_place()
        self.read.assert_not_called()
        self.assertEqual(self.remote.puts(), 0)

    def test_native_refusal_no_input_no_effect(self):
        self.admit.side_effect = ValueError('not native')
        with self.assertRaises(ValueError):
            self.run_place()
        self.read.assert_not_called()
        self.assertFalse(owner.has_intent())

    def test_incomplete_secret_inventory_and_404_are_never_absence(self):
        for listing in (dict(total_count=101,secrets=[]),dict(total_count=1,secrets=[]),dict(total_count=True,secrets=[]),dict(secrets=[])):
            with self.assertRaises(owner.Refused):
                owner.metadata(lambda *args:listing)
        with self.assertRaises(HTTPError):
            owner.metadata(lambda *args: (_ for _ in ()).throw(HTTPError('fixed',404,'ambiguous',{},None)))
        self.assertEqual(self.remote.puts(),0)

    def test_repository_identity_privacy_main_guards(self):
        for key, value in [('id', 1), ('full_name', 'other/platform'), ('private', False), ('default_branch', 'other')]:
            self.remote.repo = dict(Remote().repo, **{key:value})
            with self.assertRaises(owner.Refused):
                self.run_place()
        self.read.assert_not_called()

    def test_placement_accepts_configured_reviewers(self):
        user = dict(type='User', reviewer=dict(id=42, login='another-owner'))
        team = dict(type='Team', reviewer=dict(id=43, slug='maintainer'))
        for index, configured in enumerate(([user], [team], [user, team])):
            with self.subTest(reviewers=configured), \
                    mock.patch.object(owner, 'WORK', self.work.parent / f'configured-{index}'), \
                    mock.patch.object(owner, 'private_directory',
                        lambda: owner.WORK.mkdir(mode=0o700, exist_ok=True)):
                self.remote = Remote()
                self.remote.env['protection_rules'][0].update(
                    reviewers=configured, prevent_self_review=True)
                self.run_place()
                self.assertEqual(self.remote.puts(), 1)
                self.assertTrue((owner.WORK / 'placement-intent.json').exists())

    def test_protection_inventories_fail_closed(self):
        bad = []
        for key, value in [('can_admins_bypass', True), ('deployment_branch_policy', None), ('protection_rules', [])]:
            bad.append(dict(environment(), **{key:value}))
        for rule in [dict(type='unknown'), dict(type='wait_timer', wait_timer=1), dict(type='wait_timer', wait_timer=False), dict(type='wait_timer'), dict(type='required_reviewers')]:
            env = environment(); env['protection_rules'].append(rule); bad.append(env)
        for key, value in [('prevent_self_review', None), ('reviewers', []), ('unknown', False)]:
            env = environment(); env['protection_rules'][0][key] = value; bad.append(env)
        for key, value in [('id', True), ('login', '')]:
            env = environment(); env['protection_rules'][0]['reviewers'][0]['reviewer'][key] = value; bad.append(env)
        for env in bad:
            self.remote.env = env
            with self.subTest(env=env), self.assertRaises((ValueError, owner.Refused)):
                self.run_place()
        self.remote.env = environment()
        for branches in [dict(total_count=2, branch_policies=[dict(name='main',type='branch')]), dict(total_count=True,branch_policies=[dict(name='main',type='branch')]),dict(total_count=1,branch_policies=[dict(name='main',type='tag')])]:
            self.remote.branches = branches
            with self.assertRaises(ValueError): self.run_place()
        self.remote.branches = Remote().branches
        self.remote.custom = dict(total_count=1, custom_deployment_protection_rules=[dict(id=1)])
        with self.assertRaises(ValueError): self.run_place()
        self.read.assert_not_called()

    def test_only_null_integer_zero_timer_normalize(self):
        for timer in (None, 0):
            self.remote.env = environment()
            self.remote.env['protection_rules'].append(dict(type='wait_timer', wait_timer=timer))
            owner.protection(self.remote.request, validator)

    def test_early_concurrent_writer_is_detected(self):
        original = self.remote.request
        lists = 0
        def request(method, path, body=None):
            nonlocal lists
            if path == owner.SECRETS + '?per_page=100&page=1':
                lists += 1
                if lists == 3:
                    self.remote.rows = [dict(name=owner.SECRET,created_at='2026-12-04T00:00:00Z',updated_at='2026-12-04T00:00:00Z')]
            return original(method,path,body)
        with self.assertRaises(owner.Refused):
            owner.place('place',SHA,request,validator,self.admit,self.read)
        self.assertEqual(self.remote.puts(),0)

    def test_late_upsert_race_cannot_be_claimed_as_cas(self):
        # A late competing write is indistinguishable from ours: explicitly
        # demonstrate the provider limitation, not fictional equality proof.
        self.remote.before_put = lambda: setattr(self.remote, 'rows', [dict(name=owner.SECRET,created_at='2026-12-04T00:00:00Z',updated_at='2026-12-04T00:00:00Z')])
        result = self.run_place()
        self.assertIn('attribution-unverified', result['result'])
        self.assertEqual(self.remote.puts(),1)

    def test_exclusive_reservation_race_only_one_winner(self):
        errors = []
        barrier = threading.Barrier(2)
        def reserve():
            barrier.wait()
            try: owner.intent(dict(source=SHA))
            except (owner.Refused, FileExistsError) as error: errors.append(error)
        threads = [threading.Thread(target=reserve) for _ in range(2)]
        for thread in threads: thread.start()
        for thread in threads: thread.join()
        self.assertEqual(len(errors),1)
        self.assertTrue(owner.has_intent())

    def test_reconcile_without_intent_never_reads_token(self):
        self.run_place('reconcile')
        self.read.assert_not_called(); self.admit.assert_not_called()
        self.assertFalse(owner.has_intent())


class Transport(unittest.TestCase):
    def pipe_input(self, data):
        read, write = os.pipe()
        try:
            os.write(write,data); os.close(write); write = None
            return owner.private_input(read)
        finally:
            os.close(read)
            if write is not None: os.close(write)

    def test_preserves_exact_bytes_and_rejects_controls_newlines_bounds(self):
        self.assertEqual(self.pipe_input(SENTINEL),SENTINEL)
        for data in (b'',b'short',SENTINEL+b'\n',SENTINEL+b'\r',SENTINEL+b'\0',SENTINEL+b' ',SENTINEL+b'\x7f',b'x'*4097):
            with self.subTest(data_length=len(data)), self.assertRaises(owner.Refused): self.pipe_input(data)

    def test_regular_file_and_tty_transport_refused(self):
        with tempfile.TemporaryFile() as file:
            with self.assertRaises(owner.Refused): owner.private_input(file.fileno())
        with mock.patch.object(owner.os,'isatty',return_value=True):
            read,write=os.pipe()
            try:
                with self.assertRaises(owner.Refused): owner.private_input(read)
            finally: os.close(read);os.close(write)

    def test_timeout_is_bounded(self):
        read,write=os.pipe()
        try:
            with mock.patch.object(owner.select,'select',return_value=([],[],[])):
                with self.assertRaises(owner.Refused): owner.private_input(read)
        finally: os.close(read);os.close(write)

    def test_private_sentinel_subprocess_no_argv_env_transcript_or_file_leak(self):
        # Sentinel enters child ONLY over its pipe, never script/argv/env/file.
        child = "import importlib.machinery,importlib.util,sys,base64; l=importlib.machinery.SourceFileLoader('o',sys.argv[1]); o=importlib.util.module_from_spec(importlib.util.spec_from_loader('o',l)); l.exec_module(o); print('ready',flush=True); t=o.private_input(); o.seal({'key_id':'123','key':base64.b64encode(b'P'*32).decode()},t); print('sealed')"
        with tempfile.TemporaryDirectory() as folder:
            proc = subprocess.Popen([sys.executable,'-I','-c',child,str(SCRIPT)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=folder,env={'PATH':'/usr/bin:/bin'})
            try:
                self.assertEqual(proc.stdout.readline(),b'ready\n')
                for name in ('cmdline','environ'):
                    self.assertNotIn(SENTINEL,Path(f'/proc/{proc.pid}/{name}').read_bytes())
                stdout,stderr=proc.communicate(SENTINEL,timeout=5)
                self.assertEqual(proc.returncode,0,stderr)
                self.assertEqual(stdout,b'sealed\n'); self.assertEqual(stderr,b'')
                self.assertEqual(list(Path(folder).iterdir()),[])
            finally:
                if proc.poll() is None: proc.kill();proc.wait()

    def test_fixed_whoami_wrong_account_and_redirects_refused(self):
        with mock.patch.object(owner,'request_json',return_value={'user':{'handle':'IAMSamuelRodda'}}) as request:
            owner.publisher(SENTINEL)
            request.assert_called_once_with(owner.WHOAMI,SENTINEL.decode())
        for who in ({'user':{'handle':'other'}},{'label':'Arc Forge publishing'},{'user':None}):
            with mock.patch.object(owner,'request_json',return_value=who), self.assertRaises(owner.Refused): owner.publisher(SENTINEL)
        self.assertIsNone(owner.NoRedirect().redirect_request(None,None,None,None,None,None))

    def test_http_no_proxies_retries_or_redirect_and_numeric_endpoints(self):
        with mock.patch.object(owner.urllib.request,'build_opener') as build:
            response=build.return_value.open.return_value.__enter__.return_value
            response.status=200;response.read.return_value=b'{"user":{"handle":"IAMSamuelRodda"}}'
            owner.publisher(SENTINEL)
            request=build.return_value.open.call_args.args[0]
            self.assertEqual(request.full_url,owner.WHOAMI)
            self.assertEqual(request.get_header('Authorization'),'Bearer '+SENTINEL.decode())
            self.assertEqual(build.call_args.args[0].proxies,{})
            self.assertIs(build.call_args.args[1],owner.NoRedirect)
            self.assertEqual(build.return_value.open.call_count,1)
            build.return_value.open.side_effect=HTTPError(owner.WHOAMI,302,'secret-like-detail',{},None)
            with self.assertRaises(HTTPError): owner.publisher(SENTINEL)
        with mock.patch.object(owner,'request_json') as request:
            api=owner.github_api('synthetic-github')
            for method,path in [('GET','https://evil.test'),('GET','/repos/other/platform'),('PUT',owner.SECRETS+'/OTHER'),('DELETE',owner.SECRETS+'/'+owner.SECRET)]:
                with self.assertRaises(owner.Refused): api(method,path,{})
            request.assert_not_called()
            api('GET',owner.SECRETS+'/public-key')
            self.assertEqual(request.call_args.args[0],'https://api.github.com'+owner.SECRETS+'/public-key')

    def test_real_libsodium_roundtrip_and_malformed_keys(self):
        sodium=ctypes.CDLL('libsodium.so.23');sodium.sodium_init()
        public=ctypes.create_string_buffer(32);private=ctypes.create_string_buffer(32)
        self.assertEqual(sodium.crypto_box_keypair(public,private),0)
        sealed=owner.seal(dict(key_id='123',key=base64.b64encode(public.raw).decode()),SENTINEL)
        encrypted=base64.b64decode(sealed['encrypted_value'])
        plain=ctypes.create_string_buffer(len(SENTINEL))
        self.assertEqual(sodium.crypto_box_seal_open(plain,encrypted,ctypes.c_ulonglong(len(encrypted)),public,private),0)
        self.assertEqual(plain.raw,SENTINEL)
        for row in ({},dict(key_id='123',key='bad!'),dict(key_id='123',key=base64.b64encode(b'short').decode())):
            with self.assertRaises((owner.Refused,ValueError)):owner.seal(row,SENTINEL)


class SourceAndEntry(unittest.TestCase):
    def test_main_requests_actions_and_mode_specific_environment_permissions(self):
        actual_place = owner.place
        for mode, latched in (('place', False), ('reconcile', False), ('place', True)):
            with self.subTest(mode=mode, latched=latched), tempfile.TemporaryDirectory() as folder:
                work = Path(folder) / 'work'
                work.mkdir()
                if latched:
                    (work / 'placement-intent.json').write_text('{}')
                remote = Remote()
                token_tool = mock.Mock()
                permissions = {}
                def mint(requested, **kwargs):
                    self.assertEqual(kwargs, {'repo': 'platform'})
                    permissions.update(requested)
                    return 'synthetic-github'
                token_tool.installation_token.side_effect = mint
                def api(credential):
                    self.assertEqual(credential, 'synthetic-github')
                    def request(method, path, body=None):
                        if path == owner.ENV or 'deployment' in path:
                            owner.require(permissions.get('actions') == 'read')
                        if path.startswith(owner.SECRETS):
                            owner.require(permissions.get('environments') in ('read', 'write'))
                            if method == 'PUT':
                                owner.require(permissions.get('environments') == 'write')
                        return remote.request(method, path, body)
                    return request
                role = mock.Mock(ROLE_LOCK='role')
                role.host_lock.side_effect = lambda *a, **k: os.open(os.devnull, os.O_RDONLY)
                native = mock.Mock()
                def modules(name, path):
                    return {'fergus_role': role, 'fergus_github': token_tool,
                            'fergus_native': native}[name]
                read = mock.Mock(return_value=SENTINEL)
                def run_place(*args):
                    return actual_place(*args, read=read)
                with mock.patch.object(owner, 'WORK', work), \
                     mock.patch.object(owner, 'private_directory'), \
                     mock.patch.object(owner.os, 'geteuid', return_value=0), \
                     mock.patch.object(owner.resource, 'setrlimit'), \
                     mock.patch.object(owner.ctypes, 'CDLL') as library, \
                     mock.patch.object(owner, 'tools_root', return_value=Path('/usr/local')), \
                     mock.patch.object(Path, 'lstat', return_value=types.SimpleNamespace(st_uid=0, st_mode=0o100755)), \
                     mock.patch.object(owner, 'load', side_effect=modules), \
                     mock.patch.object(owner, 'source', return_value=validator), \
                     mock.patch.object(owner, 'github_api', side_effect=api), \
                     mock.patch.object(owner, 'publisher'), \
                     mock.patch.object(owner, 'seal', return_value={'key_id': '123', 'encrypted_value': 'synthetic-sealed'}), \
                     mock.patch.object(owner, 'place', side_effect=run_place), \
                     mock.patch('sys.stdout', new_callable=io.StringIO), \
                     mock.patch('sys.stderr', new_callable=io.StringIO):
                    library.return_value.prctl.return_value = 0
                    self.assertEqual(owner.main([mode, SHA]), 0)
                observing = latched or mode == 'reconcile'
                self.assertEqual(permissions, {'actions': 'read',
                    'environments': 'read' if observing else 'write'})
                self.assertEqual(remote.puts(), 0 if observing else 1)
                self.assertEqual(read.call_count, 0 if observing else 1)
                self.assertEqual(native.native_admission.call_count, 0 if observing else 2)

    def test_uninstalled_source_or_changed_owner_never_executes_validator(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); snapshot=root/'snapshot';snapshot.mkdir()
            approved=mock.Mock();approved.snapshot.return_value=str(snapshot)
            rs=mock.Mock();rs.installed_source.return_value=approved
            token=mock.Mock()
            # First comparison fails before any validator import or API token.
            installed=root/'sbin/platform-fergus-release-token';installed.parent.mkdir();installed.write_bytes(b'changed')
            expected=snapshot/owner.RELATIVE;expected.parent.mkdir(parents=True);expected.write_bytes(b'approved')
            with self.assertRaises(owner.Refused):owner.source(SHA,root,rs,token)
            token.installation_token.assert_not_called()
            approved.snapshot.side_effect=ValueError('not activated')
            with self.assertRaises(ValueError):owner.source(SHA,root,rs,token)

    def test_private_provider_exception_never_reaches_transcript(self):
        output=io.StringIO()
        with mock.patch.object(owner.os,'geteuid',return_value=0), mock.patch.object(owner.resource,'setrlimit'), mock.patch.object(owner.ctypes,'CDLL') as library, mock.patch.object(owner,'tools_root',side_effect=RuntimeError(SENTINEL.decode())), mock.patch('sys.stderr',output):
            library.return_value.prctl.return_value=0
            self.assertEqual(owner.main(['place',SHA]),1)
        self.assertNotIn(SENTINEL.decode(),output.getvalue())
        self.assertIn('refused or uncertain',output.getvalue())

    def test_intent_directory_root_custody_and_symlink_guards(self):
        fake=mock.Mock();fake.parents=[]
        fake.lstat.return_value=types.SimpleNamespace(st_uid=0,st_mode=0o40700)
        fake.stat.return_value=fake.lstat.return_value
        with mock.patch.object(owner,'WORK',fake):
            owner.private_directory()
            for uid,mode in ((1000,0o40700),(0,0o40777),(0,0o120700)):
                fake.lstat.return_value=types.SimpleNamespace(st_uid=uid,st_mode=mode)
                with self.assertRaises(owner.Refused):owner.private_directory()

    def test_approved_source_pin_and_main_only_resolution(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)/'shelf'; snapshot=Path(folder)/'snapshot';snapshot.mkdir()
            paths={owner.RELATIVE:'sbin/platform-fergus-release-token',
                'ansible/roles/gateway-runner/files/platform-ordinary-provider':'sbin/platform-ordinary-provider',
                'ansible/roles/gateway-runner/files/platform-role-self':'sbin/platform-role-self',
                'ansible/roles/gateway-runner/files/platform-github-token':'libexec/platform-runner/platform-github-token'}
            for relative,installed in paths.items():
                for path in (snapshot/relative,root/installed):
                    path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'approved source')
            reader=snapshot/owner.VALIDATOR;reader.parent.mkdir(parents=True);reader.write_text('verified = True')
            approved=mock.Mock();approved.snapshot.return_value=str(snapshot);approved.approved_file.return_value=str(reader)
            rs=mock.Mock();rs.installed_source.return_value=approved
            token=mock.Mock();token.installation_token.return_value='synthetic-read'
            self.assertTrue(owner.source(SHA,root,rs,token).verified)
            approved.snapshot.assert_called_once_with(SHA)
            approved.approved_file.assert_called_once_with(SHA,owner.VALIDATOR)
            rs.resolve.assert_called_once_with(token.github,owner.REPO,'synthetic-read',SHA,trains=False)
            for relative,installed in paths.items():
                path=root/installed;path.write_bytes(b'changed')
                with self.assertRaises(owner.Refused):owner.source(SHA,root,rs,token)
                path.write_bytes(b'approved source')

    def test_wrong_cli_caller_file_url_force_rotation_refused_without_load(self):
        with mock.patch.object(owner,'load') as load, mock.patch('sys.stderr',new_callable=io.StringIO):
            for argv in ([],['place','main'],['place',SHA,'file'],['force',SHA],['rotate',SHA],['place','https://evil.test']):
                self.assertEqual(owner.main(argv),1)
            load.assert_not_called()

    def test_uninstalled_native_entry_has_no_ambient_root_fallback(self):
        native=load('fergus_native_test',ROOT/'ansible/roles/gateway-runner/files/platform-ordinary-provider')
        context=load('fergus_actual_context',ROOT/'ansible/roles/gateway-runner/files/platform-job-context')
        with mock.patch.object(native,'load',return_value=context):
            with self.assertRaises((ValueError,OSError)):native.native_admission(['place',SHA],fergus=True)

    def test_fixed_install_inventory_hardware_only_not_cert_or_generic_menu(self):
        import jinja2
        role=ROOT/'ansible/roles/gateway-runner'
        env=jinja2.Environment(loader=jinja2.FileSystemLoader(role/'templates'))
        rendered=env.get_template('sudoers-operators.j2').render(ansible_managed='test',platform_mint_scripts=[],platform_operators=[dict(name='hardware',ssh_public_key='verify-required sk-ssh-ed25519@openssh.com AAAA'),dict(name='plain',ssh_public_key='ssh-ed25519 AAAA')])
        rows=[row for row in rendered.splitlines() if 'ALL=' in row and 'platform-fergus-release-token' in row]
        self.assertEqual(rows,['hardware ALL=(root) NOPASSWD: /usr/local/sbin/platform-fergus-release-token ^(place|reconcile) [0-9a-f]{40}$'])
        self.assertIn('!log_input, !log_output',rendered)
        # The gateway uses classic sudo. Its parser is installed alongside
        # sudo-rs on Ubuntu releases that use alternatives.
        visudo = Path('/usr/sbin/visudo.ws')
        if not visudo.is_file():
            visudo = Path('/usr/sbin/visudo')
        with tempfile.TemporaryDirectory() as folder:
            policy=Path(folder)/'sudoers';policy.write_text(rendered)
            checked=subprocess.run([str(visudo),'-cf',str(policy)],capture_output=True,text=True)
            self.assertEqual(checked.returncode,0,checked.stderr)
        self.assertNotIn('fergus-release-token',(role/'files/platform-operator-command').read_text())
        defaults=(role/'defaults/main.yml').read_text()
        self.assertIn('dest: platform-fergus-release-token',defaults.split('platform_mint_scripts:',1)[0])
        self.assertNotIn('dest: platform-fergus-release-token',defaults.split('platform_mint_scripts:',1)[1])


if __name__ == '__main__':
    unittest.main()
