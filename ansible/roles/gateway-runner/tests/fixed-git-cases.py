"""Fixed Git boundary proof. Isolated apt state and fake dpkg; no live host/SSH."""
import runpy
import ast
import base64
import contextlib
import copy
from datetime import datetime, timezone
import gzip
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import socket
import stat
import subprocess
import tempfile
import threading
import time
import types
import unittest
from unittest.mock import patch, Mock

operator_hosts = runpy.run_path(str(Path(__file__).with_name("fixtures") / "operator-host.py"))
TEAM_BOX = operator_hosts["roboforge_box"]()

ROOT = Path(__file__).resolve().parents[4]
FILES = ROOT / 'ansible/roles/gateway-runner/files'


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


base = load('fixed_git_base_fixture', Path(__file__).with_name('test-platform-customer-gateway.py'))
gateway = base.pcg
worker = load('fixed_git_host_worker', ROOT / 'ansible/files/fixed-git-repair.py')
claim = load('fixed_git_go_claim', FILES / 'platform-go-claim')
forced = load('fixed_git_forced', FILES / 'platform-operator-command')
client = load('fixed_git_client', ROOT / 'scripts/gateway/operator-client.py')
staff = load('fixed_git_staff', ROOT / 'scripts/openbao/staff-login.py')
mint = load('fixed_git_mint', ROOT / 'scripts/cloudflare/mint-token')
SHA, IDENT = 'a' * 40, 'b' * 64
SUBJECT = '11111111-2222-4333-8444-555555555555'
APPROVAL = '99999999-2222-4333-8444-555555555555'


def snapshot():
    return {'os': 'noble', 'apt_config': 'c' * 64, 'candidate_supports_feature': True,
            'managed_git': {'path': '/usr/local/bin/git', 'sha256': 'd' * 64, 'path_sha256': 'e' * 64, 'supports': False},
            'packages': {name: {kind: {'version': version, 'sha256': ('f' if kind == 'candidate' else '1') * 64,
                                      'architecture': 'amd64' if name == 'git' else 'all',
                                      'filename': 'pool/main/g/git/' + name + '_2.45.2-1ubuntu1_' + ('amd64' if name == 'git' else 'all') + '.deb', 'size': 123}
                               for kind, version in [('candidate', '1:2.45.2-1ubuntu1'), ('rollback', '1:2.43.0-1ubuntu1')]}
                         for name in ('git', 'git-man')}}


def approved(wire):
    return {'staff_subject': SUBJECT, 'holder': SUBJECT, 'approval_id': APPROVAL,
            'action': f'{TEAM_BOX}/git-repair', 'wire_hash': forced.go_hash(wire)}


def evidence(operation):
    return {'operation': operation, 'intent': 'matched', 'result': 'failed-or-uncertain',
            'artifacts': {kind: {name: 'missing' for name in ('git', 'git-man')}
                          for kind in ('candidate', 'rollback')}, 'extracted': 'missing',
            'installed': {name: {'version': '1.0', 'status': 'installed', 'hold': False}
                          for name in ('git', 'git-man', 'libcurl3t64-gnutls')},
            'unrelated_pending': {'configure': 0, 'triggers': 0},
            'curl_requirement': 'unavailable', 'curl_relation': 'unavailable', 'simulation': 'not-run'}


class RouteTests(unittest.TestCase):
    fake = base.PlatformCustomerGatewayTests.fake
    patched = base.PlatformCustomerGatewayTests.patched
    custody = base.PlatformCustomerGatewayTests.custody

    def test_real_route_parse_classifier_and_sudo_forms(self):
        import jinja2
        for mode in ('check', 'repair'):
            wire = f'support-git-{mode} {TEAM_BOX} {SHA}' + (' ' + IDENT if mode == 'repair' else '')
            rows = forced.commands(wire)
            args = list(rows[0][1:])
            self.assertEqual(gateway.parse(args), ('git-' + mode, TEAM_BOX, SHA, IDENT if mode == 'repair' else ''))
            self.assertEqual(forced.needs_go(rows), mode == 'repair')
            self.assertIsNone(forced.gate(wire, rows))
            for account in ('arc-operator', 'roboforge-operator', 'aegis-operator'):
                self.assertEqual(forced.admitted(rows, account), account != 'aegis-operator')
                text = jinja2.Environment(loader=jinja2.FileSystemLoader(str(FILES.parent / 'templates'))).get_template('openclaw-operator-sudoers.j2').render(ansible_managed='fixture', platform_cert_operator={'account': account})
                self.assertEqual(f'^git-check {TEAM_BOX}' in text, account != 'aegis-operator')
            for machine in ('prod-arc-haven', f'prod-gw-{TEAM_BOX}-01'):
                with self.assertRaises(KeyError):
                    client.request(wire, {'machine_identity': machine})  # passes route; missing gateway_host fixture
            with patch.object(claim, 'FORCED_COMMAND', str(FILES / 'platform-operator-command')):
                self.assertEqual(claim.owner_wire('platform-customer-gateway', args), wire if mode == 'repair' else None)
            for bad in (wire.replace(TEAM_BOX, 'c0test'), wire.replace(SHA, 'main'), wire + ' extra',
                        f'support-git-repair {TEAM_BOX} {SHA}', f'support-git-check {TEAM_BOX} {SHA} {IDENT}'):
                with self.assertRaises(ValueError):
                    forced.commands(bad)

    def test_real_entry_uses_activated_source_target_locks_and_special_owner(self):
        for mode in ('git-check', 'git-repair'):
            rs, work, secrets = self.fake(box=TEAM_BOX, customer_file=f'id: {TEAM_BOX}\nlogin: arcforge\nsupport_email: support@arcforge.example\nagent_name: Test\n')
            self.addCleanup(__import__('shutil').rmtree, work)
            self.addCleanup(__import__('shutil').rmtree, secrets)
            args = [mode, TEAM_BOX, SHA] + ([IDENT] if mode == 'git-repair' else [])
            with self.patched(rs, work, secrets), patch.object(gateway, 'run_fixed_git', return_value=0) as action:
                self.assertEqual(gateway.main(args), 0)
                self.assertEqual(action.call_args.args[2:5], (mode, SHA, IDENT if mode == 'git-repair' else ''))
            self.assertEqual(rs.locks, [(f'customer-{TEAM_BOX}', mode == 'git-check'), ('gateway-role', True)])
            rs.installed_source().snapshot.assert_called()
            rs.installed_source().checkout.assert_called_once()
            rs.require_owner_go.assert_not_called()  # specialized owner claims after exact package preflight
            self.assertEqual(rs.not_older.call_count, int(mode == 'git-repair'))

    def test_source_install_gate_stays_separate_and_mandatory(self):
        rows = forced.route('role-run ' + SHA)
        self.assertTrue(forced.needs_go(rows))
        self.assertTrue(forced.owner_go(rows))
        self.assertNotEqual(forced.go_hash('role-run ' + SHA), forced.go_hash(f'support-git-repair {TEAM_BOX} ' + SHA + ' ' + IDENT))


class IdentityTests(unittest.TestCase):
    def reply(self):
        return {'request_id': APPROVAL, 'auth': {'client_token': 'synthetic-token', 'policies': ['git-repair-auth'],
                'metadata': {'private_subject': SUBJECT, 'configured_holder': SUBJECT, 'action': f'{TEAM_BOX}/git-repair'}}}

    def test_verified_private_subject_not_caller_or_staff_approve(self):
        reply = self.reply()
        self.assertEqual(staff.git_repair_receipt(reply)['approval_id'], APPROVAL)
        for field, value in [('private_subject', APPROVAL), ('configured_holder', APPROVAL), ('action', 'box.root')]:
            bad = copy.deepcopy(reply); bad['auth']['metadata'][field] = value
            with patch.dict(os.environ, {'STAFF_UUID': SUBJECT}), self.assertRaises(ValueError):
                staff.git_repair_receipt(bad)
        bad = copy.deepcopy(reply); bad['auth']['identity_policies'] = ['staff-approve']
        with self.assertRaises(ValueError): staff.git_repair_receipt(bad)
        for policies in (['staff-approve'], ['git-repair-auth', 'default'], ['root']):
            bad = copy.deepcopy(reply); bad['auth']['policies'] = policies
            with self.assertRaises(ValueError): staff.git_repair_receipt(bad)
        hcl = (ROOT / 'tofu/staff-keycloak/openbao.tf').read_text()
        self.assertIn('git_repair_holder = keycloak_user.staff["samuel"].id', hcl)
        self.assertNotIn('keycloak_user.staff["samuel"].email', hcl)

    def test_device_real_login_uses_dedicated_auth_and_revokes_on_success_and_mismatch(self):
        issuer = json.loads((ROOT / 'scripts/openbao/staff-jwt.json').read_text())['bound_issuer']
        for mismatch in (False, True):
            reply = self.reply()
            if mismatch: reply['auth']['metadata']['private_subject'] = APPROVAL
            posts = [(200, {'verification_uri_complete': issuer + '/device?user_code=FIXEDTEST', 'device_code': 'synthetic', 'expires_in': 30, 'interval': 1}), (200, {'access_token': 'synthetic-jwt'})]
            with patch.dict(os.environ, {'BAO_ADDR': 'https://fixture.example'}), patch.object(staff, 'post', side_effect=posts) as post, patch.object(staff.time, 'sleep'), patch.object(staff, 'bao', side_effect=[json.dumps(reply).encode(), b'']) as bao:
                if mismatch:
                    with self.assertRaises(ValueError):staff.login(lambda _: None, git_repair=True)
                else:self.assertEqual(staff.login(lambda _: None, git_repair=True)['staff_subject'], SUBJECT)
                self.assertTrue(all(c.args[3]['client_id'] == 'openbao-git-repair' for c in post.call_args_list))
                self.assertEqual(bao.call_args_list[0].args[0][2], 'auth/jwt-git-repair/login')
                self.assertEqual(bao.call_args_list[1].args[0], ['token', 'revoke', '-self'])
                self.assertEqual(bao.call_args_list[1].args[2]['BAO_TOKEN'], 'synthetic-token')

    def test_real_window_has_single_action_receipt_and_no_replay(self):
        wire = f'support-git-repair {TEAM_BOX} {SHA} {IDENT}'
        receipt = approved(wire)
        with tempfile.TemporaryDirectory() as directory:
            ready, answer, error = threading.Event(), [], []
            def record(**fields):
                if fields.get('phase') == 'open': ready.set()
            def serve():
                try:
                    mint.cmd_window('-', mint.datetime.now(mint.timezone.utc), directory=directory,
                                    gos=[wire], go_caller=lambda *_: True)
                except BaseException as ex:error.append(ex); ready.set()
            write_state = mint.write_window_state
            def persist(path, fields):
                write_state(path, fields)
                record(**fields)
            with patch.object(mint, 'WINDOW_PEER_UID', os.geteuid()), patch.object(mint, 'write_window_state', side_effect=persist), patch.object(mint, 'job_staff_login', return_value={key: value for key, value in receipt.items() if key != 'wire_hash'}) as login, patch.object(mint, 'approve_only', side_effect=AssertionError('legacy approval is not fixed-action authority')):
                thread = threading.Thread(target=serve); thread.start()
                self.assertTrue(ready.wait(3))
                with socket.socket(socket.AF_UNIX) as connection:
                    connection.connect(directory + '/socket'); connection.sendall(json.dumps({'go': mint.go_hash(wire)}).encode() + b'\n')
                    answer = json.loads(connection.makefile('rb').readline())
                thread.join(3)
                self.assertFalse(thread.is_alive()); self.assertFalse(error)
                login.assert_called_once_with(f'{TEAM_BOX}/git-repair', git_repair=True)
            self.assertEqual(answer['approval'], receipt)
            self.assertEqual(json.loads(Path(directory, mint.WINDOW_STATE).read_text())['phase'], 'closed')
            self.assertFalse(Path(directory, 'socket').exists())
        with patch.object(mint, 'job_staff_login') as login:
            for keys, wires in [('widgets-setup', [wire]), ('-', [wire, 'role-run ' + SHA])]:
                with self.assertRaises(SystemExit):mint.cmd_window(keys, mint.datetime.now(mint.timezone.utc), gos=wires)
            login.assert_not_called()
        gateway.git_approval_valid(receipt, wire)
        with self.assertRaises(ValueError):gateway.git_approval_valid(receipt, wire.replace(SHA, 'f' * 40))


class OwnerTests(unittest.TestCase):
    @contextlib.contextmanager
    def installed(self, host_error=None, diagnostic_result=None, observation_error=None, observed=None, response_override=None):
        import shutil
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source'; source.mkdir()
            controller = source / 'ansible/roles/gateway-runner/files/platform-customer-gateway'
            controller.parent.mkdir(parents=True); controller.write_bytes(gateway.INSTALLED_SOURCE)
            target = source / 'ansible/files/fixed-git-repair.py'; target.parent.mkdir(parents=True)
            target.write_bytes((ROOT / 'ansible/files/fixed-git-repair.py').read_bytes())
            shelf = root / 'shelf/libexec/platform-runner'; shelf.mkdir(parents=True)
            manifest = (ROOT / 'ansible/roles/gateway-runner/defaults/main.yml').read_text()
            entry, = [line for line in manifest.splitlines() if f'src: ansible/files/{target.name},' in line]
            installed = entry.split('dest: ', 1)[1].split(',', 1)[0]
            self.assertEqual(Path(installed).name, installed)
            shutil.copy(target, shelf / installed)
            enrollment = source / f'hosts/prod-gw-{TEAM_BOX}-01/operator-enrollment.json'
            enrollment.parent.mkdir(parents=True)
            enrollment.write_text(json.dumps({'server_id': SUBJECT, 'gateway_host_key': 'fixture-host-key'}))
            effects, transport_calls = [], []
            def transport(argv, **kw):
                self.assertEqual(argv[-2:], [f'arcforge@{TEAM_BOX}-ssh.arcforge.space', 'sudo -n /usr/bin/python3 -I -'])
                self.assertIn('StrictHostKeyChecking=yes', argv)
                self.assertIn('IdentityAgent=none', argv)
                self.assertEqual(kw['pass_fds'], (17, 18))
                payload = (ROOT / 'ansible/files/fixed-git-repair.py').read_bytes()
                self.assertTrue(kw['input'].startswith(payload))
                namespace = {}
                exec(compile(payload, '<fixed-git-payload>', 'exec'), namespace)
                self.assertEqual(namespace['PPA_KEYRING'], worker.PPA_KEYRING)
                self.assertEqual(namespace['PPA_FINGERPRINT'], worker.PPA_FINGERPRINT)
                tree = ast.parse(kw['input'])
                invocation = next(node for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'main')
                values = [ast.literal_eval(arg) for arg in invocation.args]
                transport_calls.append(values)
                if host_error is not None:
                    # Execute the real generated remote entry, not a copied handler.
                    def fail(*args):
                        raise host_error
                    output = io.StringIO()
                    entry = ast.Module(body=[tree.body[-1]], type_ignores=[])
                    with contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as stopped:
                        exec(compile(entry, '<fixed-git-remote-entry>', 'exec'),
                             {'main': fail, 'json': json, 'check_failure': worker.check_failure,
                              'package_evidence': worker.package_evidence})
                    self.assertEqual(stopped.exception.code, 1)
                    kw['stdout'].write(output.getvalue().encode())
                    return subprocess.CompletedProcess(argv, 1)
                result = snapshot() if values[0] == 'check' else {'state': 'repaired', 'managed_git_pass': True, 'rollback_retained': True}
                if len(values) == 5:
                    # Execute the generated suffix and actual read-only main.
                    output = io.StringIO()
                    with contextlib.redirect_stdout(output), patch.object(worker, 'instance'), \
                            patch.object(worker, 'observe', return_value=observed or snapshot(), side_effect=observation_error), \
                            patch.object(worker, 'diagnose', return_value=diagnostic_result or evidence(values[4]['operation'])):
                        exec(compile(ast.Module(body=[tree.body[-1]], type_ignores=[]), '<diagnostic-entry>', 'exec'),
                             {'main': worker.main, 'json': json, 'check_failure': worker.check_failure,
                              'package_evidence': worker.package_evidence})
                    result = json.loads(output.getvalue())
                    if response_override is not None:result = response_override
                if values[0] == 'repair':effects.append(values)
                kw['stdout'].write(json.dumps(result).encode())
                return subprocess.CompletedProcess(argv, 0)
            claim_boundary = Mock(side_effect=lambda tool, args: approved(f'support-git-repair {TEAM_BOX} ' + args[2] + ' ' + args[3]))
            helper = types.SimpleNamespace(digest=worker.digest, write_once=worker.write_once,
                trusted_directory=lambda _: None, CHECK_FAILURE_REASONS=worker.CHECK_FAILURE_REASONS,
                PackageEvidenceRefused=worker.PackageEvidenceRefused, package_evidence=worker.package_evidence,
                diagnostic_json=lambda path: json.loads(path.read_text()), diagnostic_valid=worker.diagnostic_valid)
            rs = types.SimpleNamespace(load=lambda name, path: helper if name == 'fixed_git_worker' else types.SimpleNamespace(require_owner=claim_boundary))
            with patch.object(gateway, 'TOOLS', str(root / 'shelf')), patch.object(gateway, 'WORK', str(root / 'work')), patch.object(gateway, 'roboforge_binding', return_value={'server_id': SUBJECT, 'host': f'prod-gw-{TEAM_BOX}-01'}), patch.object(gateway, 'roboforge_provider_id', return_value=SUBJECT), patch.object(gateway, 'valid_roboforge_host_key', return_value=True), patch.object(gateway, 'pinned_roboforge_env', return_value={}), patch.object(gateway.subprocess, 'run', side_effect=transport):
                (root / 'work').mkdir()
                yield source, rs, effects, transport_calls, claim_boundary, root

    def check(self, source, rs):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(gateway.run_fixed_git(str(source), {}, 'git-check', SHA, '', rs, (17, 18)), 0)
        return json.loads(out.getvalue())

    def test_read_only_failure_reports_fixed_reason_without_plan_claim_or_effect(self):
        for error, reason in ((ValueError('package is not from the configured official Ubuntu archive'), 'package-origin'),
                              (ModuleNotFoundError('private diagnostic', name='apt'), 'apt-module'),
                              (ValueError('secret arbitrary host error'), 'unclassified')):
            with self.subTest(reason=reason), self.installed(host_error=error) as (source, rs, effects, calls, claim, root):
                with self.assertRaisesRegex(ValueError, '^Git check refused: ' + reason + '; no package install ran$'):
                    self.check(source, rs)
                self.assertEqual([call[0] for call in calls], ['check'])
                claim.assert_not_called()
                self.assertFalse(effects)
                self.assertEqual(list((root / 'work/git-repair').iterdir()), [])

    def test_package_refusal_crosses_generated_entry_and_owner_without_effect(self):
        error = worker.PackageEvidenceRefused('origin-untrusted', 'git-man', 'rollback',
                                             'noble', '1:2.43.0-1ubuntu7')
        with self.installed(host_error=error) as (source, rs, effects, calls, claim, root):
            with self.assertRaises(ValueError) as stopped:
                self.check(source, rs)
            message = str(stopped.exception)
            self.assertIn('no package install ran', message)
            self.assertEqual(json.loads(message.split('; ', 2)[1]), error.evidence)
            claim.assert_not_called()
            self.assertFalse(effects)
            self.assertEqual(list((root / 'work/git-repair').iterdir()), [])

    def test_invalid_package_refusal_never_serializes_arbitrary_fields(self):
        error = worker.PackageEvidenceRefused('secret text', 'git', 'candidate', 'noble', '1:2.43.0')
        error.evidence['credential'] = 'private diagnostic'
        with self.installed(host_error=error) as (source, rs, effects, calls, claim, root):
            with self.assertRaisesRegex(ValueError, '^Git check refused: unclassified; no package install ran$'):
                self.check(source, rs)
            claim.assert_not_called()
            self.assertFalse(effects)

    def test_repair_failure_keeps_uncertain_no_replay_receipt(self):
        with self.installed() as (source, rs, effects, calls, claim, root):
            plan = self.check(source, rs)
            # The preliminary check succeeds; fail only the actual repair entry.
            original_run = gateway.subprocess.run
            def fail_repair(argv, **kw):
                tree = ast.parse(kw['input'])
                entry = next(node for node in ast.walk(tree) if isinstance(node, ast.Call)
                             and isinstance(node.func, ast.Name) and node.func.id == 'main')
                if ast.literal_eval(entry.args[0]) != 'repair':
                    return original_run(argv, **kw)
                output = io.StringIO()
                def fail(*args):raise ValueError('private diagnostic')
                with contextlib.redirect_stdout(output), self.assertRaises(SystemExit):
                    exec(compile(ast.Module(body=[tree.body[-1]], type_ignores=[]), '<repair-entry>', 'exec'),
                         {'main': fail, 'json': json})
                self.assertEqual(json.loads(output.getvalue()), {'state': 'failed-or-uncertain', 'replay': 'blocked'})
                kw['stdout'].write(output.getvalue().encode())
                return subprocess.CompletedProcess(argv, 1)
            with patch.object(gateway.subprocess, 'run', side_effect=fail_repair):
                with self.assertRaisesRegex(ValueError, 'retain original job and never replay'):
                    gateway.run_fixed_git(str(source), {}, 'git-repair', SHA, plan['plan_id'], rs, (17, 18))
            self.assertTrue((root / 'work/git-repair/action.intent').exists())
            self.assertFalse(effects)

    def test_actual_owner_binds_packages_before_claim_and_durably_blocks_even_new_source(self):
        with self.installed() as (source, rs, effects, calls, approved_claim, root):
            plan = self.check(source, rs)
            self.assertEqual(plan['snapshot'], snapshot()); self.assertTrue(plan['eligible'])
            approved_claim.assert_not_called(); self.assertFalse(effects)
            ident = plan['plan_id']
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(gateway.run_fixed_git(str(source), {}, 'git-repair', SHA, ident, rs, (17, 18)), 0)
            result = json.loads(out.getvalue())
            self.assertEqual(result['approval_id'], APPROVAL); self.assertEqual(result['grant'], 'closed')
            self.assertEqual(result['owner_notice'], 'delivery-not-verified')
            self.assertEqual(effects[0][2:], [snapshot(), ident])
            with self.assertRaises(ValueError):gateway.run_fixed_git(str(source), {}, 'git-repair', SHA, ident, rs, (17, 18))
            with contextlib.redirect_stdout(io.StringIO()):
                newer = self.check(source, rs)
            self.assertTrue(newer['replay_blocked']); self.assertEqual(len(effects), 1)
            approved_claim.assert_called_once()

    def test_expired_same_observations_renew_only_before_consumption(self):
        with self.installed() as (source, rs, effects, calls, approved_claim, root):
            plan = self.check(source, rs); ident = plan['plan_id']
            saved = root / 'work/git-repair' / (ident + '.plan')
            value = json.loads(saved.read_text()); value['expires'] = 1
            saved.write_text(json.dumps(value))
            with self.assertRaises(ValueError):gateway.run_fixed_git(str(source), {}, 'git-repair', SHA, ident, rs, (17, 18))
            approved_claim.assert_not_called()
            with patch.object(gateway.time, 'time', return_value=1000000):
                renewed = self.check(source, rs)
            self.assertEqual(renewed['plan_id'], ident)
            self.assertEqual(json.loads(saved.read_text())['expires'], 1001800)
            # Action-wide consumption forbids renewing expiry as a retry path.
            receipt = {'box': TEAM_BOX, 'source': SHA, 'plan_id': ident, 'state': 'consumed',
                       **approved(f'support-git-repair {TEAM_BOX} ' + SHA + ' ' + ident)}
            worker.write_once(root / 'work/git-repair/action.intent', receipt)
            worker.write_once(root / 'work/git-repair' / (ident + '.intent'), receipt)
            original = saved.read_bytes()
            with patch.object(gateway.time, 'time', return_value=2000000):
                stopped = self.check(source, rs)
            self.assertTrue(stopped['replay_blocked']); self.assertEqual(saved.read_bytes(), original)
            self.assertFalse(effects); approved_claim.assert_not_called()

    def test_mismatch_source_target_changed_choices_or_staff_receipt_prevents_effect(self):
        for fault in ('source', 'target', 'choices', 'staff'):
            with self.subTest(fault=fault), self.installed() as (source, rs, effects, calls, approved_claim, root):
                plan = self.check(source, rs); ident = plan['plan_id']
                with contextlib.ExitStack() as stack:
                    if fault == 'source':(source / 'ansible/files/fixed-git-repair.py').write_text('# changed')
                    elif fault == 'target':stack.enter_context(patch.object(gateway, 'roboforge_provider_id', return_value=APPROVAL))
                    elif fault == 'choices':
                        saved = root / 'work/git-repair' / (ident + '.plan')
                        value = json.loads(saved.read_text()); value['plan']['snapshot']['apt_config'] = '9' * 64
                        saved.write_text(json.dumps(value))
                    else:approved_claim.side_effect = lambda *args: {'staff_subject': SUBJECT}
                    with self.assertRaises(ValueError):gateway.run_fixed_git(str(source), {}, 'git-repair', SHA, ident, rs, (17, 18))
                self.assertFalse(effects)
                if fault != 'staff':approved_claim.assert_not_called()

    def test_consumed_check_uses_original_expired_plan_without_rewriting_any_evidence(self):
        with self.installed() as (source, rs, effects, calls, claim, root):
            plan = self.check(source, rs)
            ident = plan['plan_id']
            with contextlib.redirect_stdout(io.StringIO()):
                gateway.run_fixed_git(str(source), {}, 'git-repair', SHA, ident, rs, (17, 18))
            directory = root / 'work/git-repair'
            saved = directory / (ident + '.plan')
            stored = json.loads(saved.read_text()); stored['expires'] = 1
            saved.write_text(json.dumps(stored))
            before = {path.name: path.read_bytes() for path in directory.iterdir()}
            with contextlib.redirect_stdout(io.StringIO()) as out:
                gateway.run_fixed_git(str(source), {}, 'git-check', 'f' * 40, '', rs, (17, 18))
            checked = json.loads(out.getvalue())
            self.assertTrue(checked['replay_blocked'])
            self.assertFalse(checked['eligible'])
            self.assertEqual(checked['retained_result'], 'repaired')
            self.assertEqual(checked['snapshot'], snapshot())
            self.assertEqual(checked['diagnostic']['operation'], ident)
            self.assertEqual(calls[-1][4], {'snapshot': snapshot(), 'operation': ident})
            self.assertEqual(before, {path.name: path.read_bytes() for path in directory.iterdir()})
            with self.assertRaises((ValueError, FileNotFoundError)):
                gateway.run_fixed_git(str(source), {}, 'git-repair', 'f' * 40, checked['plan_id'], rs, (17, 18))
            self.assertEqual(len(effects), 1); claim.assert_called_once()

    def test_retained_evidence_survives_observation_refusal_without_plan_renewal(self):
        for error, reason in ((ValueError('package is not from the configured official Ubuntu archive'), 'package-origin'),
                              (ValueError('private /path https://private.invalid/token'), 'unclassified'),
                              (ValueError('managed Git packages are not installed'), 'installed-packages')):
            with self.subTest(reason=reason), self.installed(observation_error=error) as (source, rs, effects, calls, claim, root):
                plan = self.check(source, rs); ident = plan['plan_id']
                with contextlib.redirect_stdout(io.StringIO()):
                    gateway.run_fixed_git(str(source), {}, 'git-repair', SHA, ident, rs, (17, 18))
                directory = root / 'work/git-repair'
                saved = directory / (ident + '.plan')
                stored = json.loads(saved.read_text()); stored['expires'] = 1
                saved.write_text(json.dumps(stored))
                before = {path.name: path.read_bytes() for path in directory.iterdir()}
                checked = self.check(source, rs)
                self.assertEqual(checked['diagnostic'], evidence(ident))
                self.assertEqual(checked['observation_failure'], reason)
                self.assertFalse(checked['eligible']); self.assertTrue(checked['replay_blocked'])
                self.assertNotIn('snapshot', checked); self.assertNotIn('plan_id', checked)
                self.assertNotIn('private', json.dumps(checked))
                self.assertEqual(before, {path.name: path.read_bytes() for path in directory.iterdir()})
                with self.assertRaises(ValueError):
                    gateway.run_fixed_git(str(source), {}, 'git-repair', SHA, ident, rs, (17, 18))
                self.assertEqual(len(effects), 1); claim.assert_called_once()

    def test_consumed_candidate_already_installed_still_collects_evidence(self):
        current = snapshot(); current['managed_git']['supports'] = True
        with self.installed(observed=current) as (source, rs, effects, calls, claim, root):
            plan = self.check(source, rs); ident = plan['plan_id']
            directory = root / 'work/git-repair'
            receipt = {'box': TEAM_BOX, 'source': SHA, 'plan_id': ident, 'state': 'consumed',
                       **approved(f'support-git-repair {TEAM_BOX} ' + SHA + ' ' + ident)}
            worker.write_once(directory / 'action.intent', receipt)
            worker.write_once(directory / (ident + '.intent'), receipt)
            before = {path.name: path.read_bytes() for path in directory.iterdir()}
            checked = self.check(source, rs)
            self.assertEqual(checked['snapshot'], current)
            self.assertEqual(checked['diagnostic'], evidence(ident))
            self.assertFalse(checked['eligible']); self.assertTrue(checked['replay_blocked'])
            self.assertEqual(before, {path.name: path.read_bytes() for path in directory.iterdir()})
            self.assertFalse(effects); claim.assert_not_called()

    def test_retained_observation_response_rejects_raw_labels_and_mixed_snapshots(self):
        for fault in ('reason', 'reason-type', 'snapshot', 'extra', 'simulation'):
            bad = {'diagnostic': evidence(IDENT), 'observation_failure': 'package-origin'}
            if fault == 'reason':bad['observation_failure'] = '/private https://private.invalid'
            if fault == 'reason-type':bad['observation_failure'] = []
            if fault == 'snapshot':bad['snapshot'] = snapshot()
            if fault == 'extra':bad['stderr'] = 'private'
            if fault == 'simulation':bad['diagnostic']['simulation'] = 'retained-pair-only'
            with self.subTest(fault=fault), self.installed(response_override=bad) as (source, rs, effects, calls, claim, root):
                plan = self.check(source, rs); ident = plan['plan_id']
                bad['diagnostic']['operation'] = ident
                directory = root / 'work/git-repair'
                receipt = {'box': TEAM_BOX, 'source': SHA, 'plan_id': ident, 'state': 'consumed',
                           **approved(f'support-git-repair {TEAM_BOX} ' + SHA + ' ' + ident)}
                worker.write_once(directory / 'action.intent', receipt)
                worker.write_once(directory / (ident + '.intent'), receipt)
                before = {path.name: path.read_bytes() for path in directory.iterdir()}
                with self.assertRaises(ValueError):self.check(source, rs)
                self.assertEqual(before, {path.name: path.read_bytes() for path in directory.iterdir()})
                self.assertFalse(effects); claim.assert_not_called()

    def test_retained_binding_and_remote_diagnostic_injection_fail_closed(self):
        for fault in ('intent-path', 'plan-binding', 'intent-binding', 'result-binding', 'receipt-path', 'receipt-count', 'receipt-operation'):
            bad = evidence(IDENT)
            if fault == 'receipt-path':bad['stderr'] = '/private/secret'
            if fault == 'receipt-count':bad['unrelated_pending']['configure'] = True
            with self.subTest(fault=fault), self.installed(diagnostic_result=bad) as (source, rs, effects, calls, claim, root):
                plan = self.check(source, rs); ident = plan['plan_id']
                directory = root / 'work/git-repair'
                receipt = {'box': TEAM_BOX, 'source': SHA, 'plan_id': ident, 'state': 'consumed',
                           **approved(f'support-git-repair {TEAM_BOX} ' + SHA + ' ' + ident)}
                if fault == 'intent-path':receipt['plan_id'] = '../../private/secret'
                if fault == 'intent-binding':receipt['source'] = 'f' * 40
                worker.write_once(directory / 'action.intent', receipt)
                worker.write_once(directory / (ident + '.intent'), receipt)
                if fault == 'result-binding':
                    worker.write_once(directory / (ident + '.result'), {**receipt, 'source': 'f' * 40,
                                      'state': 'failed-or-uncertain', 'grant': 'closed', 'replay': 'blocked'})
                if fault == 'plan-binding':
                    saved = directory / (ident + '.plan')
                    stored = json.loads(saved.read_text()); stored['plan']['server_id'] = APPROVAL
                    saved.write_text(json.dumps(stored))
                if fault != 'receipt-operation':bad['operation'] = ident
                before = {path.name: path.read_bytes() for path in directory.iterdir()}
                with self.assertRaises(ValueError):self.check(source, rs)
                self.assertEqual(before, {path.name: path.read_bytes() for path in directory.iterdir()})
                self.assertFalse(effects); claim.assert_not_called()



class HostTests(unittest.TestCase):
    def test_retained_diagnostic_precedes_observation(self):
        events = []
        def diagnose(*args):
            events.append('diagnose'); return evidence(IDENT)
        def observe():
            events.append('observe'); raise ValueError('private /path https://private.invalid')
        with patch.object(worker, 'instance'), patch.object(worker, 'diagnose', side_effect=diagnose), \
                patch.object(worker, 'observe', side_effect=observe):
            response = worker.main('check', 'fixed', diagnostic={'snapshot': snapshot(), 'operation': IDENT})
        self.assertEqual(events, ['diagnose', 'observe'])
        self.assertEqual(response, {'diagnostic': evidence(IDENT), 'observation_failure': 'unclassified'})

    def test_diagnostic_parameter_is_not_a_write_route(self):
        with patch.object(worker, 'instance'), patch.object(worker, 'observe') as observe, \
                patch.object(worker, 'repair') as repair, patch.object(worker, 'write_once') as write, \
                patch.object(worker.fcntl, 'flock') as lock:
            with self.assertRaisesRegex(ValueError, '^diagnostics are read-only$'):
                worker.main('repair', 'fixed', snapshot(), IDENT,
                            diagnostic={'snapshot': snapshot(), 'operation': IDENT})
            observe.assert_not_called(); repair.assert_not_called()
            write.assert_not_called(); lock.assert_not_called()

    def test_diagnostic_collector_bounds_stdout_stderr_and_time(self):
        for stream in ('stdout', 'stderr'):
            program = "import sys; sys." + stream + ".write('private-output' * 10000)"
            with self.subTest(stream=stream), self.assertRaisesRegex(ValueError, '^diagnostic command bound$'):
                worker.diagnostic_run(['/usr/bin/python3', '-I', '-c', program], limit=1024)
        with self.assertRaisesRegex(ValueError, '^diagnostic command bound$'):
            worker.diagnostic_run(['/usr/bin/python3', '-I', '-c', 'while True: pass'], timeout=0.05)

    def test_diagnostic_reader_rejects_custody_links_and_size_before_read(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(worker, 'trusted_directory'):
            path = Path(directory) / 'artifact'; path.write_bytes(b'{}')
            info = path.stat()
            for fault in ('owner', 'group', 'writable', 'hardlink', 'oversize'):
                fields = [info.st_mode, info.st_ino, info.st_dev, 1, 0, 0, 2,
                          info.st_atime, info.st_mtime, info.st_ctime]
                if fault == 'owner':fields[4] = 12345
                if fault == 'group':fields[5] = 12345
                if fault == 'writable':fields[0] |= 0o020
                if fault == 'hardlink':fields[3] = 2
                if fault == 'oversize':fields[6] = 16385
                with self.subTest(fault=fault), patch.object(os, 'fstat', return_value=os.stat_result(fields)), \
                        patch.object(os, 'read', side_effect=AssertionError('unsafe read')), self.assertRaises(ValueError):
                    worker.diagnostic_json(path)
            link = Path(directory) / 'link'; link.symlink_to(path)
            with self.assertRaises(OSError):worker.diagnostic_json(link)

    def test_fetch_refuses_redirects_encoded_or_oversized_responses(self):
        for fault in (None, 'encoding', 'oversized', 'redirect'):
            response = Mock(status=200, headers={})
            response.__enter__ = Mock(return_value=response)
            response.__exit__ = Mock(return_value=False)
            response.read1 = Mock(side_effect=[b'abcd' if fault == 'oversized' else b'abc', b''])
            if fault == 'encoding':response.headers = {'Content-Encoding': 'gzip'}
            def opener(*handlers):
                self.assertEqual(handlers[0].proxies, {})
                if fault == 'redirect':handlers[1].redirect_request(None, None, None, None, None)
                return Mock(open=Mock(return_value=response))
            with patch.object(worker.urllib.request, 'build_opener', side_effect=opener):
                if fault is None:self.assertEqual(worker.fetch(worker.PPA + 'fixed', 3), b'abc')
                else:
                    with self.subTest(fault=fault), self.assertRaises(ValueError):worker.fetch(worker.PPA + 'fixed', 3)

    def test_signed_metadata_linkage_fixed_authority_and_bounds(self):
        import apt_pkg
        apt_pkg.init()
        packages = '\n\n'.join(
            '\n'.join(['Package: ' + name, 'Source: git', 'Version: 1:2.56.1-0ppa1~ubuntu24.04.1',
                       'Architecture: ' + arch, 'Size: 123', 'SHA256: ' + 'f' * 64,
                       'Filename: pool/main/g/git/' + name + '_2.56.1-0ppa1~ubuntu24.04.1_' + arch + '.deb'])
            for name, arch in [('git', 'amd64'), ('git-man', 'all')]).encode()
        compressed = gzip.compress(packages)
        release = ('Origin: LP-PPA-git-core\nLabel: Git stable releases\nSuite: noble\nCodename: noble\n'
                   'Architectures: amd64\nComponents: main\nDate: '
                   + datetime.now(timezone.utc).strftime('%a, %d %b %Y %H:%M:%S +0000')
                   + '\nSHA256:\n ' + hashlib.sha256(compressed).hexdigest() + ' '
                   + str(len(compressed)) + ' ' + worker.INDEX + '\n').encode()
        status = '[GNUPG:] VALIDSIG ' + worker.PPA_FINGERPRINT + ' 2026-12-08 1 0 4 0 1 10 01 ' + worker.PPA_FINGERPRINT
        for fault in (None, 'signature', 'wrong-key', 'index-hash', 'authority', 'filename', 'old', 'bomb'):
            current = release
            if fault == 'authority':current = current.replace(b'Codename: noble', b'Codename: jammy')
            if fault == 'old':current = current.replace(current.split(b'Date: ')[1].split(b'\n')[0], b'Tue, 01 Jan 2019 00:00:00 +0000')
            index = compressed
            if fault == 'index-hash':index += b'changed'
            if fault in ('filename', 'bomb'):
                index = gzip.compress(packages.replace(b'pool/main/g/git/git_', b'https://other/git_')) if fault == 'filename' else gzip.compress(b'x' * (4 * 1024 * 1024 + 1))
                current = current.replace(hashlib.sha256(compressed).hexdigest().encode(), hashlib.sha256(index).hexdigest().encode()).replace(str(len(compressed)).encode(), str(len(index)).encode())
            def verify(*argv):
                self.assertEqual(argv[0], '/usr/bin/gpgv')
                self.assertEqual(Path(argv[argv.index('--keyring') + 1]).read_bytes(), worker.PPA_KEYRING)
                if fault == 'signature':raise ValueError('fixed command failed')
                Path(argv[argv.index('--output') + 1]).write_bytes(current)
                return status.replace(worker.PPA_FINGERPRINT, '0' * 40) if fault == 'wrong-key' else status
            with patch.object(worker, 'fetch', side_effect=[b'signed', index]) as network, patch.object(worker, 'read', side_effect=verify):
                if fault is None:
                    self.assertEqual(set(worker.ppa_candidates()), {'git', 'git-man'})
                    self.assertEqual([call.args[0] for call in network.call_args_list], [worker.PPA + 'dists/noble/InRelease', worker.PPA + 'dists/noble/' + worker.INDEX])
                else:
                    with self.subTest(fault=fault), self.assertRaises(ValueError):worker.ppa_candidates()

    def test_snapshot_binds_only_fixed_filenames_sizes_and_os(self):
        gateway.git_snapshot_valid(snapshot())
        for field, value in [('filename', 'https://other/git.deb'), ('filename', 'pool/main/g/git/../git.deb'),
                             ('size', True), ('size', worker.MAX_DEB + 1)]:
            bad = snapshot();bad['packages']['git']['candidate'][field] = value
            with self.assertRaises(ValueError):gateway.git_snapshot_valid(bad)
        bad = snapshot();bad['os'] = 'jammy'
        with self.assertRaises(ValueError):gateway.git_snapshot_valid(bad)

    def test_download_uses_canonical_host_not_configured_mirror_and_rejects_hash(self):
        state = snapshot()
        with tempfile.TemporaryDirectory() as directory, patch.object(worker, 'fetch', return_value=b'wrong') as network:
            with self.assertRaises(ValueError):worker.download(state, Path(directory) / 'rollback', 'rollback')
            self.assertEqual(network.call_args.args[0], 'https://archive.ubuntu.com/ubuntu/' + state['packages']['git']['rollback']['filename'])

    def test_exact_public_package_reason_does_not_export_raw_origin_or_uri(self):
        origin = types.SimpleNamespace(trusted=True, origin='Ubuntu', label='Ubuntu',
            codename='noble', archive='noble-updates', site='archive.ubuntu.com')
        version = types.SimpleNamespace(version='1:2.43.0-1ubuntu7', source_name='git',
            architecture='amd64', origins=[origin],
            uris=['http://archive.ubuntu.com/ubuntu/git.deb'], record={'SHA256': 'f' * 64, 'Filename': 'pool/main/g/git/git_2.43.0-1ubuntu7_amd64.deb', 'Size': '123'})
        for field, value, reason in (('trusted', False, 'origin-untrusted'),
                                    ('origin', 'LP-PPA-private', 'origin-name'),
                                    ('label', 'private label', 'origin-label'),
                                    ('codename', 'other', 'origin-codename')):
            bad = copy.deepcopy(version);setattr(bad.origins[0], field, value)
            with self.subTest(reason=reason), self.assertRaises(worker.PackageEvidenceRefused) as stopped:
                worker.official(bad, 'noble', 'git-man', 'rollback')
            self.assertEqual(worker.package_evidence(stopped.exception), {
                'reason': reason, 'package': 'git-man', 'selection': 'rollback',
                'os': 'noble', 'version': version.version})
        version.record['Filename'] = 'https://private@unknown.example/git.deb'
        with self.assertRaises(ValueError):worker.official(version, 'noble')

    def test_check_delegates_observation_without_action_or_package_writes(self):
        with patch.object(worker, 'instance'), patch.object(worker, 'observe', return_value=snapshot()), patch.object(worker.os, 'open', side_effect=AssertionError('write')), patch.object(worker, 'repair', side_effect=AssertionError('effect')):
            self.assertEqual(worker.main('check', 'fixed-instance'), snapshot())

    def test_official_origin_hash_and_version_are_required(self):
        version = types.SimpleNamespace(version='1:2.45.2-1ubuntu1', source_name='git', architecture='amd64',
            origins=[types.SimpleNamespace(trusted=True, origin='Ubuntu', label='Ubuntu', codename='noble', archive='noble-updates', site='archive.ubuntu.com')],
            uris=['http://archive.ubuntu.com/ubuntu/pool/main/g/git/git.deb'], record={'SHA256': 'f' * 64, 'Filename': 'pool/main/g/git/git_2.43.0-1ubuntu7_amd64.deb', 'Size': '123'})
        self.assertEqual(worker.official(version, 'noble')['sha256'], 'f' * 64)
        for attr, value in [('trusted', False), ('origin', 'LP-PPA-git-core'), ('codename', 'resolute')]:
            bad = copy.deepcopy(version); setattr(bad.origins[0], attr, value)
            with self.assertRaises(ValueError):worker.official(bad, 'noble')
        version.uris = ['https://unknown.example/git.deb']
        self.assertEqual(worker.official(version, 'noble')['filename'], version.record['Filename'])

    def test_status_pseudo_origin_is_not_authority_or_a_false_refusal(self):
        status = types.SimpleNamespace(trusted=False, origin='', label='', codename='', archive='now', site='')
        official = types.SimpleNamespace(trusted=True, origin='Ubuntu', label='Ubuntu', codename='noble', archive='noble-security', site='security.ubuntu.com')
        version = types.SimpleNamespace(version='1:2.45.2-1ubuntu1', source_name='git', architecture='amd64',
            origins=[official, status], uris=['http://security.ubuntu.com/ubuntu/pool/main/g/git/git.deb'], record={'SHA256': 'f' * 64, 'Filename': 'pool/main/g/git/git_2.43.0-1ubuntu7_amd64.deb', 'Size': '123'})
        self.assertEqual(worker.official(version, 'noble')['version'], version.version)
        version.origins = [status]
        with self.assertRaises(ValueError):worker.official(version, 'noble')
        self.assertIn('apt.Cache(memonly=True)', (ROOT / 'ansible/files/fixed-git-repair.py').read_text())

    def test_managed_service_path_runs_only_as_actual_service_user(self):
        account = types.SimpleNamespace(pw_dir='/home/openclaw', pw_uid=1002)
        def read(*argv, **kwargs):
            self.assertEqual(kwargs, {'cwd': '/home/openclaw'})
            self.assertEqual(argv[:4], ('/usr/sbin/runuser', '-u', 'openclaw', '--'))
            if '/usr/bin/systemctl' in argv:return '1234'
            self.assertIn('PATH=/usr/local/bin:/usr/bin', argv)
            self.assertEqual(argv[-4:], ('/usr/bin/python3', '-I', '-c', worker.USER_PROBE))
            return json.dumps({'path': '/usr/local/bin/git', 'sha256': 'd' * 64, 'supports': True})
        with patch.object(worker.pwd, 'getpwnam', return_value=account), patch.object(worker, 'read', side_effect=read), patch.object(worker.Path, 'stat', return_value=types.SimpleNamespace(st_uid=1002)), patch.object(worker.Path, 'read_bytes', return_value=b'OTHER=ignored\x00PATH=/usr/local/bin:/usr/bin\x00TOKEN=not-exported\x00'):
            self.assertTrue(worker.managed_git()['supports'])

    def test_package_plan_refuses_unrelated_changes_and_wrong_version(self):
        for output in ('Inst git [1:2.43.0] (1:2.45.2-1ubuntu1 local-deb [amd64])\nConf git (1:2.45.2-1ubuntu1 local-deb)\nInst git-man (1:2.45.2-1ubuntu1 local-deb [all])\nConf git-man (1:2.45.2-1ubuntu1 local-deb)',):
            with patch.object(worker, 'read', return_value=output):worker.simulate(snapshot(), Path('/private'))
        for output in ('', 'Conf git (1:2.45.2-1ubuntu1 local-deb)', 'Inst openssh-server (1:9.0 Ubuntu)', 'Remv git', 'Inst git (1:2.46.0 Ubuntu)'):
            with patch.object(worker, 'read', return_value=output), self.assertRaises(ValueError):worker.simulate(snapshot(), Path('/private'))

    def test_predownload_candidate_and_rollback_then_feature_before_exact_install(self):
        with tempfile.TemporaryDirectory() as directory:
            commands, downloads = [], []
            def download(snap, target, kind):
                downloads.append(kind); target.mkdir(); return target / 'git.deb'
            def command(argv, **kw):
                commands.append(argv); return subprocess.CompletedProcess(argv, 0, b'')
            with patch.object(worker, 'ROOT', Path(directory)), patch.object(worker, 'download', side_effect=download), patch.object(worker, 'run', side_effect=command), patch.object(worker, 'observe', return_value=snapshot()), patch.object(worker, 'simulate'), patch.object(worker, 'managed_git', return_value={'supports': True}), patch.object(worker, 'read', return_value='1:2.45.2-1ubuntu1'):
                self.assertEqual(worker.repair(snapshot(), IDENT)['state'], 'repaired')
            self.assertEqual(downloads, ['rollback', 'candidate'])
            self.assertEqual(commands[1][-2:], ['--no-lazy-fetch', '--version'])
            install = commands[-1]
            self.assertIn('--no-download', install); self.assertIn('--no-remove', install)
            self.assertEqual(install[-3:], ['install', *worker.package_args(snapshot(), Path(directory) / (IDENT + '.candidate'))])
            self.assertNotIn('upgrade', install); self.assertNotIn('update', install)
            self.assertEqual(worker.ENV['NEEDRESTART_MODE'], 'l')

    def test_unsupported_official_candidate_and_already_good_wrapper_have_no_effect(self):
        for field in ('candidate_supports_feature', 'managed_git'):
            state = snapshot()
            if field == 'managed_git': state[field]['supports'] = True
            else: state[field] = False
            with patch.object(worker, 'instance'), patch.object(worker, 'repair') as effect, self.assertRaises(ValueError):worker.main('repair', 'fixed', state, IDENT)
            effect.assert_not_called()

    def test_consumed_and_uncertain_host_operation_cannot_replay(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(worker, 'ROOT', Path(directory)), patch.object(worker, 'instance'), patch.object(worker, 'trusted_directory'), patch.object(worker, 'observe', return_value=snapshot()), patch.object(worker, 'repair', side_effect=ValueError('fixture uncertainty')) as effect:
                with self.assertRaises(ValueError):worker.main('repair', 'fixed', snapshot(), IDENT)
                with self.assertRaises(FileExistsError):worker.main('repair', 'fixed', snapshot(), IDENT)
                self.assertEqual(effect.call_count, 1)
                self.assertEqual(json.loads(Path(directory, IDENT + '.result').read_text())['replay'], 'blocked')


class AptTransactionTests(unittest.TestCase):
    """Real apt, real locks, private state, fake dpkg. Never host package writes."""

    @contextlib.contextmanager
    def fixture(self, dependency=None):
        with tempfile.TemporaryDirectory(prefix='fixed-git-apt-') as temporary:
            root = Path(temporary)
            for name in ('state/lists/partial', 'cache/archives/partial', 'log', 'etc/parts',
                         'etc/sources.list.d', 'etc/preferences.d', 'dpkg/updates', 'dpkg/info', 'dpkg/triggers'):
                (root / name).mkdir(parents=True)
            (root / 'etc/sources.list').touch()
            state = snapshot()
            for name in ('git', 'git-man'):
                package = state['packages'][name]
                package['rollback']['version'] = '1.0'
                package['candidate']['version'] = '2.0'
                arch = package['candidate']['architecture']
                package['candidate']['filename'] = 'pool/main/g/git/' + name + '_2.0_' + arch + '.deb'
                control = root / (name + '-package/DEBIAN')
                control.mkdir(parents=True)
                (control / 'control').write_text(chr(10).join([
                    'Package: ' + name, 'Version: 2.0', 'Architecture: ' + arch,
                    *(['Depends: ' + dependency] if dependency and name == 'git' else []),
                    'Maintainer: Fixture <fixture@example.invalid>', 'Description: fixture', '']))
                archive = root / Path(package['candidate']['filename']).name
                subprocess.run(['/usr/bin/dpkg-deb', '--build', str(control.parent), str(archive)],
                               check=True, capture_output=True, timeout=10)
                package['candidate']['sha256'] = hashlib.sha256(archive.read_bytes()).hexdigest()
            fake = root / 'fake-dpkg'
            fake.write_text(chr(10).join([
                '#!/usr/bin/python3', 'import json, sys',
                "if sys.argv[1:] == ['--print-foreign-architectures']: raise SystemExit(0)",
                'with open(' + repr(str(root / 'dpkg-calls')) + ', "a") as stream:',
                '    stream.write(json.dumps(sys.argv[1:]) + chr(10))', '']))
            fake.chmod(0o700)
            config = root / 'apt.conf'
            config.write_text(chr(10).join([
                'Dir "' + str(root) + '";', 'Dir::Etc "etc";', 'Dir::Etc::parts "parts";',
                'Dir::Etc::main "missing";', 'Dir::State "state";',
                'Dir::State::status "' + str(root / 'dpkg/status') + '";',
                'Dir::Cache "cache";', 'Dir::Cache::archives "' + str(root) + '";',
                'Dir::Log "log";', 'Dir::Bin::dpkg "' + str(fake) + '";',
                'DPkg::Use-Pty "false";', '']))
            with patch.dict(worker.ENV, {'APT_CONFIG': str(config)}):
                self.status(root)
                yield root, state

    def status(self, root, unrelated='installed'):
        text = ''
        for name in ('git', 'git-man', 'review-unrelated'):
            text += chr(10).join(['Package: ' + name,
                'Status: install ok ' + (unrelated if name == 'review-unrelated' else 'installed'),
                'Priority: optional', 'Section: utils',
                'Architecture: ' + ('all' if name == 'git-man' else 'amd64'),
                'Version: 1.0', 'Description: fixture',
                *(['Triggers-Pending: fixture-trigger'] if unrelated == 'triggers-pending'
                  and name == 'review-unrelated' else []), '', ''])
        (root / 'dpkg/status').write_text(text)

    def effects(self, root):
        path = root / 'dpkg-calls'
        calls = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        return [args for args in calls if any(action in args for action in
                ('--unpack', '--configure', '--remove', '--purge', '--triggers-only', '--set-selections'))]

    @contextlib.contextmanager
    def diagnostic_fixture(self, dependency=None):
        import shutil
        with self.fixture(dependency) as (root, state):
            target = root / 'repair'; target.mkdir(mode=0o700)
            worker.write_once(target / 'action.intent', {'operation': IDENT, 'state': 'consumed'})
            worker.write_once(target / (IDENT + '.intent'), {'operation': IDENT, 'state': 'consumed'})
            worker.write_once(target / (IDENT + '.result'), {'state': 'failed-or-uncertain', 'replay': 'blocked'})
            candidate = target / (IDENT + '.candidate'); candidate.mkdir(mode=0o700)
            for name in ('git', 'git-man'):
                record = state['packages'][name]['candidate']
                path = root / Path(record['filename']).name
                record['size'] = path.stat().st_size
                shutil.copy(path, candidate / path.name)
            extracted = target / (IDENT + '.extract'); extracted.mkdir(mode=0o700)
            (extracted / 'must-not-run').write_text('not executable evidence')
            with (root / 'dpkg/status').open('a') as stream:
                stream.write('Package: libcurl3t64-gnutls\nStatus: hold ok installed\nArchitecture: amd64\nVersion: 8.0.1\nDescription: fixture\n\n')
            # Only fixture custody is translated. All file opens, reads, hashes,
            # control commands and bounded collectors are real. No apt is called.
            original_fstat, original_run = os.fstat, worker.diagnostic_run
            def root_fstat(fd):
                st = original_fstat(fd)
                return os.stat_result((st.st_mode, st.st_ino, st.st_dev, st.st_nlink, 0, 0,
                                       st.st_size, st.st_atime, st.st_mtime, st.st_ctime))
            def custody(path):
                path.relative_to(root)
                for directory in (path, *path.parents):
                    info = directory.lstat()
                    if not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o022:
                        raise ValueError('unsafe fixture directory')
                    if directory == root:break
            calls = []
            def run(argv, **kw):
                calls.append(argv)
                if argv[0] == '/usr/bin/dpkg-query':
                    argv = [argv[0], '--admindir=' + str(root / 'dpkg'), *argv[1:]]
                return original_run(argv, **kw)
            with patch.object(worker, 'ROOT', target), patch.object(worker, 'trusted_directory', side_effect=custody), \
                    patch.object(os, 'fstat', side_effect=root_fstat), \
                    patch.object(worker, 'diagnostic_run', side_effect=run), \
                    patch.object(worker, 'instance'), patch.object(worker, 'observe', return_value=state), \
                    patch.object(worker, 'fetch', side_effect=AssertionError('diagnostic network')), \
                    patch.object(worker, 'write_once', side_effect=AssertionError('diagnostic write')), \
                    patch.object(worker.fcntl, 'flock', side_effect=AssertionError('diagnostic lock')):
                yield root, target, state, calls

    def test_read_only_evidence_runs_real_control_without_apt_or_changes(self):
        with self.diagnostic_fixture() as (root, target, state, calls):
            self.status(root, 'triggers-pending')
            # Keep curl installed and held while adding unrelated pending data.
            with (root / 'dpkg/status').open('a') as stream:
                stream.write('Package: libcurl3t64-gnutls\nStatus: hold ok installed\nArchitecture: amd64\nVersion: 8.0.1\nDescription: fixture\n\n')
            def retained():
                return {str(p.relative_to(root)): (p.is_dir(), p.stat().st_mtime_ns,
                        p.read_bytes() if p.is_file() else None) for p in root.rglob('*')}
            before = retained()
            response = worker.main('check', 'fixed', diagnostic={'snapshot': state, 'operation': IDENT})
            result = response['diagnostic']
            self.assertEqual(response['snapshot'], state)
            self.assertEqual(result['artifacts']['candidate'], {'git': 'control-verified', 'git-man': 'control-verified'})
            self.assertEqual(result['simulation'], 'not-run')
            self.assertEqual(result['unrelated_pending'], {'configure': 0, 'triggers': 1})
            self.assertEqual(result['installed']['libcurl3t64-gnutls'], {'version': '8.0.1', 'status': 'installed', 'hold': True})
            self.assertEqual(result['extracted'], 'present')
            self.assertEqual(result['result'], 'failed-or-uncertain')
            self.assertEqual(before, retained())
            self.assertFalse(self.effects(root))
            self.assertEqual([call[0] for call in calls], ['/usr/bin/dpkg-query', '/usr/bin/dpkg-deb', '/usr/bin/dpkg-deb'])

    def test_inherited_install_hook_never_runs_during_diagnostic(self):
        with self.diagnostic_fixture('libcurl3t64-gnutls (>= 8.3.0)') as (root, target, state, calls):
            marker = root / 'inherited-hook-marker'
            # A real inherited apt hook, not a mocked apt response. All apt
            # state and the marker stay inside this private fixture.
            (root / 'etc/parts/99-install-hook').write_text(
                'APT::Install::Pre-Invoke { "touch ' + str(marker) + '"; };' + chr(10))
            config = subprocess.run(['/usr/bin/apt-config', 'dump'], env=worker.ENV,
                                    check=True, capture_output=True, text=True, timeout=10)
            self.assertIn('APT::Install::Pre-Invoke', config.stdout)
            self.assertIn(str(marker), config.stdout)
            response = worker.main('check', 'fixed', diagnostic={'snapshot': state, 'operation': IDENT})
            result = response['diagnostic']
            self.assertEqual(result['artifacts']['candidate'], {'git': 'control-verified', 'git-man': 'control-verified'})
            self.assertEqual(result['simulation'], 'not-run')
            self.assertEqual(result['curl_relation'], 'below-required')
            self.assertFalse(marker.exists())
            self.assertFalse(any(call[0] == '/usr/bin/apt-get' for call in calls))
            self.assertFalse(self.effects(root))

    def test_dependency_mismatch_is_evidence_not_a_production_cause(self):
        with self.diagnostic_fixture('libcurl3t64-gnutls (>= 8.3.0)') as (root, target, state, calls):
            result = worker.diagnose(state, IDENT)
            self.assertEqual(result['curl_requirement'], '8.3.0')
            self.assertEqual(result['curl_relation'], 'below-required')
            self.assertEqual(result['simulation'], 'not-run')
            self.assertNotIn('review-unrelated', json.dumps(result))
            self.assertFalse(self.effects(root))

    def test_unsafe_or_changed_artifacts_never_invoke_apt(self):
        for fault in ('symlink', 'directory-link', 'oversize', 'different', 'control', 'intent', 'injected-operation'):
            with self.subTest(fault=fault), self.diagnostic_fixture() as (root, target, state, calls):
                candidate = target / (IDENT + '.candidate')
                path = candidate / Path(state['packages']['git']['candidate']['filename']).name
                if fault == 'symlink':
                    path.unlink(); path.symlink_to(root / path.name)
                elif fault == 'directory-link':
                    candidate.rename(target / 'retained'); candidate.symlink_to(target / 'retained')
                elif fault == 'oversize':
                    with path.open('r+b') as stream:stream.truncate(worker.MAX_DEB + 1)
                elif fault == 'different':path.write_bytes(b'different')
                elif fault == 'control':state['packages']['git']['candidate']['version'] = '3.0'
                elif fault == 'intent':(target / 'action.intent').write_text(json.dumps({'operation': '9' * 64, 'state': 'consumed'}))
                if fault == 'injected-operation':
                    with self.assertRaises(ValueError):worker.diagnose(state, '../private')
                else:
                    result = worker.diagnose(state, IDENT)
                    self.assertEqual(result['simulation'], 'not-run')
                    worker.diagnostic_valid(result, IDENT)
                self.assertFalse(any(call[0] == '/usr/bin/apt-get' for call in calls))
                self.assertFalse(self.effects(root))

    def test_actual_hook_refuses_unrelated_pending_before_any_dpkg_effect(self):
        for pending in ('unpacked', 'half-configured'):
            with self.subTest(pending=pending), self.fixture() as (root, state):
                self.status(root, pending)
                before = (root / 'dpkg/status').read_bytes()
                with self.assertRaises(ValueError):
                    worker.install(state, root)
                self.assertFalse(self.effects(root))
                self.assertEqual((root / 'dpkg/status').read_bytes(), before)

    def test_change_after_simulation_is_refused_at_actual_apt_boundary(self):
        with self.fixture() as (root, state):
            worker.simulate(state, root)
            # Another operation finishes before apt acquires its normal locks.
            self.status(root, 'unpacked')
            with self.assertRaises(ValueError):
                worker.install(state, root)
            self.assertFalse(self.effects(root))

    def test_exact_transaction_reaches_only_named_dpkg_calls_without_trigger_sweep(self):
        with self.fixture() as (root, state):
            worker.simulate(state, root)
            # Fake dpkg proves actual invocations, not a completed installation.
            worker.install(state, root)
            calls = self.effects(root)
            self.assertEqual(len(calls), 2, calls)
            self.assertTrue(any('--unpack' in args for args in calls))
            configure = next(args for args in calls if '--configure' in args)
            self.assertEqual(set(configure[configure.index('--configure') + 1:]), {'git:amd64', 'git-man:all'})
            unpack = next(args for args in calls if '--unpack' in args)
            self.assertEqual(unpack[-2:], worker.package_args(state, root))
            for args in calls:
                self.assertIn('--no-triggers', args)
                self.assertNotIn('--pending', args)
                self.assertNotIn('--triggers-only', args)
                self.assertFalse(any('review-unrelated' in arg for arg in args))

    def test_existing_unrelated_triggers_are_not_run_or_drained(self):
        with self.fixture() as (root, state):
            self.status(root, 'triggers-pending')
            before = (root / 'dpkg/status').read_bytes()
            worker.install(state, root)
            for args in self.effects(root):
                self.assertIn('--no-triggers', args)
                self.assertNotIn('--pending', args)
                self.assertNotIn('--triggers-only', args)
                self.assertFalse(any('review-unrelated' in arg for arg in args))
            self.assertEqual((root / 'dpkg/status').read_bytes(), before)

    def test_stock_lock_contention_is_not_bypassed(self):
        import fcntl
        with self.fixture() as (root, state):
            lock = root / 'dpkg/lock-frontend'
            with lock.open('w') as stream:
                fcntl.lockf(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                with self.assertRaises(ValueError):
                    worker.install(state, root)
            self.assertFalse(self.effects(root))

    def test_hook_refuses_other_protocols_actions_versions_and_changed_bytes(self):
        with self.fixture() as (root, state):
            lines = []
            for name, archive in zip(('git', 'git-man'), worker.package_args(state, root)):
                arch = state['packages'][name]['candidate']['architecture']
                for action in (archive, '**CONFIGURE**'):
                    lines.append(' '.join([name, '1.0', arch, 'none', '<', '2.0', arch, 'none', action]))
            valid = chr(10).join(['VERSION 3', '', *lines, ''])
            program = worker.transaction_guard(state, root)
            env = {**worker.ENV, 'APT_HOOK_INFO_FD': '0', 'DPKG_FRONTEND_LOCKED': 'true'}
            def check(payload, wanted, environment=env):
                result = subprocess.run(['/usr/bin/python3', '-I', '-c', program], input=payload.encode(),
                                        env=environment, capture_output=True, timeout=10)
                self.assertEqual(result.returncode == 0, wanted, result.stderr)
            check(valid, True)
            for bad in (valid.replace('VERSION 3', 'VERSION 2'), valid.replace('2.0', '3.0'),
                        valid.replace('**CONFIGURE**', '**REMOVE**', 1),
                        valid.replace('**CONFIGURE**', '**TRIGGERS**', 1),
                        valid.replace('amd64', 'i386', 1), valid + lines[0] + chr(10),
                        chr(10).join(valid.splitlines()[:-1]),
                        valid + 'review-unrelated 1.0 amd64 none = 1.0 amd64 none **CONFIGURE**' + chr(10)):
                check(bad, False)
            check(valid, False, {**env, 'DPKG_FRONTEND_LOCKED': 'false'})
            Path(worker.package_args(state, root)[0]).write_bytes(b'changed')
            check(valid, False)

if __name__ == '__main__':unittest.main()
