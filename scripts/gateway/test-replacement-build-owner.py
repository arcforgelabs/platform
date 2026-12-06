#!/usr/bin/env python3
"""Secretless offline proof. Real software SSHSIG crypto is NOT FIDO proof.
Fake SK containers test parsing/refusal only; no enrolled handle is accessed.
All provider/process effects below are synthetic I/O, never live OpenTofu.
"""
import base64
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import tarfile
import tempfile
import time
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SPEC = importlib.util.spec_from_file_location('replacement_owner', HERE / 'replacement-build-owner.py')
b = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(b)


def wire(raw):
    return struct.pack('>I', len(raw)) + raw


def armor(raw):
    encoded = base64.b64encode(raw)
    return (b'-----BEGIN SSH SIGNATURE-----\n' + b'\n'.join(encoded[i:i + 70] for i in range(0, len(encoded), 70))
            + b'\n-----END SSH SIGNATURE-----\n')


def fake_sk(flags=5, public=None, namespace=b.NAMESPACE, reserved=b'', hashname=b'sha512',
            algorithm=b.SK, sig=b'x' * 64, inner_tail=b'', outer_tail=b''):
    public = base64.b64decode(b.KEYS[0]) if public is None else public
    inner = wire(algorithm) + wire(sig) + bytes([flags]) + struct.pack('>I', 42) + inner_tail
    return armor(b'SSHSIG' + struct.pack('>I', 1) + wire(public) + wire(namespace)
                 + wire(reserved) + wire(hashname) + wire(inner) + outer_tail)


def valid(now=1000):
    return dict(b.FIXED, reviewed_main_sha='a' * 40, archive_sha256='b' * 64,
                binary_plan_sha256='c' * 64, bootstrap_key_sha256='d' * 64,
                tofu_data_sha256='e' * 64, nonce='f' * 64, deploy='Deploy2059',
                provider_account='account-example', issued_at=now, expires_at=now + 300)


def put(path, data, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.write_bytes(data)
    path.chmod(mode)


class Approval(unittest.TestCase):
    def test_exact_schema_canonical_time_and_target(self):
        body = b.canonical(valid())
        self.assertEqual(b.approval(body, now=1000)['target'], 'prod-forge-gateway-next')
        for now in (999, 1300, 5000):
            with self.subTest(now=now), self.assertRaises(ValueError):
                b.approval(body, now=now)
        mutations = [dict(target='prod-forge-gateway'), dict(region='us-east'),
                     dict(size='g6-standard-1'), dict(image='linode/ubuntu24.04'),
                     dict(build_id='build2060'), dict(namespace='ssh'), dict(scope=[]),
                     dict(expires_at=1301), dict(expires_at=1000), dict(issued_at=True),
                     dict(version=True), dict(nonce='weak'), dict(reviewed_main_sha='main'),
                     dict(deploy=''), dict(provider_account='not public\nvalue'), dict(extra='hook')]
        for mutation in mutations:
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                b.approval(b.canonical(dict(valid(), **mutation)), now=1000)
        for malformed in (body + b' ', body + b'{}', body.replace(b'"version":1', b'"version":1,"version":1'),
                          body.replace(b'"version":1', b'"version":NaN'), b'[]', b'x' * 8193):
            with self.subTest(raw=malformed[:32]), self.assertRaises(ValueError):
                b.approval(malformed, now=1000)


class Signature(unittest.TestCase):
    def test_fake_structure_requires_both_signed_flags_not_hardware_proof(self):
        self.assertEqual(b.signature_structure(fake_sk()), base64.b64decode(b.KEYS[0]))
        for flags in (0, 1, 4, 0x85, 0xff):
            with self.subTest(flags=flags), self.assertRaisesRegex(ValueError, 'UP .*UV'):
                b.signature_structure(fake_sk(flags=flags))

    def test_fake_structure_rejects_wrong_key_algorithm_and_containers(self):
        other = wire(b.SK) + wire(b'z' * 32) + wire(b'ssh:unrecognized')
        for kwargs in (dict(public=other), dict(public=base64.b64decode(b.KEYS[0]) + b'x'),
                       dict(namespace=b'other'), dict(reserved=b'x'), dict(hashname=b'sha256'),
                       dict(algorithm=b'ssh-ed25519'), dict(sig=b'x' * 63),
                       dict(inner_tail=b'x'), dict(outer_tail=b'x')):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                b.signature_structure(fake_sk(**kwargs))
        good = fake_sk()
        for raw in (b'', good + b'\n', good + b'trailing', good[:-10],
                    good.replace(b'SIGNATURE', b'OTHER'), armor(b'SSHSIG' + struct.pack('>II', 1, 0xffffffff)),
                    good.replace(b'\n', b'\r\n'), b'x' * 16385,
                    good.replace(b'\nU1NI', b'\n!!!!')):
            with self.subTest(raw=raw[:35]), self.assertRaises(ValueError):
                b.signature_structure(raw)

    def test_inventory_pins_match_current_public_enrollment(self):
        # Independent enrollment source, not a second expected key inventory.
        inventory = (REPO / 'ansible/inventory/hosts.yml').read_text()
        start = inventory.index('          - name: samuel\n')
        end = inventory.index('          - name: forge-agent\n', start)
        enrolled = inventory[start:end]
        observed = []
        for line in enrolled.splitlines():
            if 'verify-required sk-ssh-ed25519@openssh.com ' in line:
                observed.append(line.split('sk-ssh-ed25519@openssh.com ', 1)[1].split()[0])
        self.assertEqual(set(b.KEYS), set(observed))


class Crypto(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.key, cls.other = cls.root / 'software-test-key', cls.root / 'other-test-key'
        for key in (cls.key, cls.other):
            subprocess.run(['/usr/bin/ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(key)], check=True)
        cls.body = b.canonical(valid())
        cls.bodyfile = cls.root / 'public-approval'
        cls.bodyfile.write_bytes(cls.body)
        subprocess.run(['/usr/bin/ssh-keygen', '-Y', 'sign', '-f', str(cls.key),
                        '-n', 'arcforge-replacement-build2059', str(cls.bodyfile)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.sig = Path(str(cls.bodyfile) + '.sig')
        cls.allowed = cls.root / 'allowed'
        cls.allowed.write_text('samuel-replacement-build2059 ' + Path(str(cls.key) + '.pub').read_text())

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_real_software_sshsig_crypto_exact_body_and_wrong_key(self):
        b.cryptographic_verify(self.body, self.sig, self.allowed)
        with self.assertRaisesRegex(ValueError, 'cryptographic'):
            b.cryptographic_verify(self.body + b' ', self.sig, self.allowed)
        other = self.root / 'wrong-allowed'
        other.write_text('samuel-replacement-build2059 ' + Path(str(self.other) + '.pub').read_text())
        with self.assertRaisesRegex(ValueError, 'cryptographic'):
            b.cryptographic_verify(self.body, self.sig, other)
        # A valid software signature is NOT an admitted FIDO signature.
        with self.assertRaisesRegex(ValueError, 'FIDO keys'):
            b.signature_structure(self.sig.read_bytes())

    def test_real_crypto_rejects_fake_fido_even_when_structure_passes(self):
        sigfile, allowed = self.root / 'fake-fido', self.root / 'fake-allowed'
        sigfile.write_bytes(fake_sk())
        allowed.write_text('samuel-replacement-build2059 sk-ssh-ed25519@openssh.com ' + b.KEYS[0] + '\n')
        b.signature_structure(sigfile.read_bytes())
        with self.assertRaisesRegex(ValueError, 'cryptographic'):
            b.cryptographic_verify(self.body, sigfile, allowed)

    def test_entrypoint_never_loads_plan_for_invalid_signature(self):
        with tempfile.TemporaryDirectory() as name:
            task = Path(name)
            put(task / 'approval.json', b.canonical(valid(int(time.time()))))
            put(task / 'approval.json.sig', fake_sk())
            with mock.patch.object(b, 'inspect_plan') as inspect:
                with self.assertRaisesRegex(ValueError, 'cryptographic'):
                    b.verify(task)
                inspect.assert_not_called()


def receipt(task, obj):
    put(task / 'owner-generation.json', b.canonical(dict(version=1, build_id=b.BUILD,
        task=str(task), backend=str(task / 'replacement.tfstate'),
        **{key: obj[key] for key in b.GENERATION_FIELDS})))


class PlanBoundary(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.task = Path(self.temp.name)
        self.obj = valid(int(time.time()))
        self.bootstrap = 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA test-only'
        put(self.task / 'bootstrap.pub', (self.bootstrap + '\n').encode())
        put(self.task / 'build.plan', b'encrypted synthetic saved-plan bytes, NOT a real tofu plan')
        # This file is never parsed by the test or owner. Only the process stub
        # receives its path. No supplied or existing secrets are accessed.
        put(self.task / 'inputs.json', b'synthetic-not-credentials')
        put(self.task / 'tofu-data/terraform.tfstate', b.canonical({'backend': {'type': 'local', 'config': {'path': str(self.task / 'replacement.tfstate')}}}))
        self.obj['binary_plan_sha256'] = b.digest(self.task / 'build.plan')
        self.obj['tofu_data_sha256'] = b.tree_digest(self.task / 'tofu-data')
        self.obj['bootstrap_key_sha256'] = hashlib.sha256((self.bootstrap + '\n').encode()).hexdigest()
        files = {b.OWNER_REL: (HERE / 'replacement-build-owner.py').read_bytes(),
                 b.GUARD_REL: (HERE / 'replacement-plan-check.py').read_bytes(),
                 'scripts/gateway/replacement-first-install': b'reviewed first install fixture',
                 'tofu/prod-forge-gateway/cloud-init.yaml.tftpl': b'reviewed cloud init fixture',
                 b.ROOT_REL + '/state-owner.py': (HERE.parents[1] / b.ROOT_REL / 'state-owner.py').read_bytes(),
                 b.ROOT_REL + '/main.tf': b'reviewed root fixture'}
        archive = self.task / 'source.tar'
        with tarfile.open(archive, 'w', format=tarfile.PAX_FORMAT, pax_headers={'comment': 'a' * 40}) as tar:
            for name, data in files.items():
                row = tarfile.TarInfo(name)
                row.size = len(data)
                tar.addfile(row, io.BytesIO(data))
                put(self.task / 'source' / name, data)
        archive.chmod(0o600)
        self.obj['archive_sha256'] = b.digest(archive)
        receipt(self.task, self.obj)
        self.root = self.task / 'source' / b.ROOT_REL
        patch = mock.patch.object(b, '__file__', str(self.task / 'source' / b.OWNER_REL))
        patch.start()
        self.addCleanup(patch.stop)
        # Only external process I/O is simulated. The real source/custody/hash,
        # plan guard and binding checks all run unchanged.
        patch = mock.patch.object(b, 'checked_tofu', return_value=self.task / 'bin/tofu')
        patch.start()
        self.addCleanup(patch.stop)
        host = dict(label='prod-forge-gateway-next', region='ap-southeast', type='g6-standard-2',
                    image='linode/ubuntu26.04', backups_enabled=False, authorized_keys=[self.bootstrap])
        wall = dict(inbound_policy='DROP', outbound_policy='ACCEPT', inbound=[])
        self.plan = dict(format_version='1.2', terraform_version='1.13.1', errored=False,
                         configuration={'root_module': {'resources': [{'address': 'linode_instance.replacement',
                         'expressions': {'firewall_id': {'references': ['linode_firewall.replacement.id', 'linode_firewall.replacement']}}}]}},
                         variables={k: {'value': v} for k, v in dict(source_commit='a' * 40,
                         archive_sha256=self.obj['archive_sha256'], deploy=self.obj['deploy'], bootstrap_public_key=self.bootstrap).items()},
                         resource_changes=[dict(address=a, mode='managed', change=dict(actions=['create'], after=v))
                         for a, v in [('linode_instance.replacement', host), ('linode_firewall.replacement', wall)]])

    def show(self, *args, **kwargs):
        kwargs['stdout'].write(json.dumps(self.plan).encode())
        return subprocess.CompletedProcess(args[0], 0)

    def inspect(self):
        with mock.patch.object(b.subprocess, 'run', side_effect=self.show):
            return b.inspect_plan(self.task, self.obj)

    def test_binary_projection_reaches_real_plan_guard_before_approval(self):
        self.inspect()
        mutations = [lambda p: p['resource_changes'][0]['change'].update(actions=['update']),
                     lambda p: p['resource_changes'][0]['change']['after'].update(label='old-gateway'),
                     lambda p: p.update(prior_state={'values': {'root_module': {'resources': [{}]}}}),
                     lambda p: p['variables']['source_commit'].update(value='c' * 40),
                     lambda p: p['variables']['deploy'].update(value='different-deploy'),
                     lambda p: p['variables']['archive_sha256'].update(value='d' * 64),
                     lambda p: p['variables']['bootstrap_public_key'].update(value='other'),
                     lambda p: p['resource_changes'][0]['change']['after'].update(authorized_keys=['other'])]
        original = copy.deepcopy(self.plan)
        for mutate in mutations:
            self.plan = copy.deepcopy(original)
            mutate(self.plan)
            with self.subTest(mutation=mutate), self.assertRaises(ValueError):
                self.inspect()

    def test_changed_binary_plan_refused_before_show(self):
        put(self.task / 'build.plan', b'different saved binary')
        with mock.patch.object(b.subprocess, 'run') as run:
            with self.assertRaisesRegex(ValueError, 'binary plan changed'):
                b.inspect_plan(self.task, self.obj)
            run.assert_not_called()

    def test_changed_source_and_extra_configuration_refused(self):
        path = self.root / 'main.tf'
        put(path, b'changed')
        with self.assertRaisesRegex(ValueError, 'source bytes changed'):
            self.inspect()
        put(path, b'reviewed root fixture')
        put(self.root / 'override.tf', b'provider override')
        with self.assertRaisesRegex(ValueError, 'unexpected replacement source'):
            self.inspect()

    def test_changed_provider_backend_and_existing_state_refused(self):
        put(self.task / 'tofu-data/providers/changed', b'changed executable')
        with self.assertRaisesRegex(ValueError, 'provider/backend data changed'):
            self.inspect()
        self.obj['tofu_data_sha256'] = b.tree_digest(self.task / 'tofu-data')
        receipt(self.task, self.obj)
        put(self.task / 'replacement.tfstate', b'nonempty or uncertain state')
        with self.assertRaisesRegex(ValueError, 'state already exists'):
            self.inspect()

    def test_secret_projection_remains_private_and_env_drops_injection(self):
        with mock.patch.dict(os.environ, {'TF_CLI_ARGS_apply': '-destroy', 'TF_VAR_linode_token': 'synthetic',
                                         'HOME': '/untrusted', 'LD_PRELOAD': '/untrusted'}):
            _, _, env = self.inspect()
        self.assertFalse(set(env) & {'TF_CLI_ARGS_apply', 'TF_VAR_linode_token', 'LD_PRELOAD'})
        self.assertEqual((self.task / 'owner-plan.private.json').stat().st_mode & 0o777, 0o600)

    def test_caller_plan_and_backend_adoption_refused(self):
        args = mock.Mock(reviewed_main='a' * 40, deploy='Deploy2059')
        for artifact in ('build.plan', 'tofu-data', 'owner-generation.started'):
            with self.subTest(artifact=artifact), tempfile.TemporaryDirectory() as name:
                task = Path(name)
                put(task / artifact, b'caller data')
                with mock.patch.object(b.subprocess, 'run') as run:
                    with self.assertRaisesRegex(ValueError, 'preexisting'):
                        b.generate_plan(task, args)
                    run.assert_not_called()

    def test_state_dispatch_admits_ledger_before_loading_archive_module(self):
        claim = dict(self.obj, issued_at=100, expires_at=200)
        body = b.canonical(claim)
        ledger = self.task / 'ledger'
        ledger.mkdir(mode=0o700)
        put(self.task / 'approval.json', body)
        args = mock.Mock(action='state-readback')
        with mock.patch.dict(b.sys.modules, {b.__name__: b}), mock.patch.object(b, 'checked_source', wraps=b.checked_source) as source:
            with self.assertRaises(FileNotFoundError):
                b.continue_state(args, self.task, ledger)
            put(ledger / 'consumed', b.consumption(self.task, body, dict(claim, deploy='Wrong')))
            with self.assertRaisesRegex(ValueError, 'no matching consumed build'):
                b.continue_state(args, self.task, ledger)
            put(ledger / 'consumed', b.consumption(self.task, body, claim))
            with self.assertRaises(FileNotFoundError):
                b.continue_state(args, self.task, ledger)
            put(ledger / 'result', b.canonical(dict(exit_code=1, build_id=b.BUILD)))
            with self.assertRaisesRegex(ValueError, 'no successful completed build'):
                b.continue_state(args, self.task, ledger)
            source.assert_not_called()
            put(ledger / 'result', b.canonical(dict(exit_code=0, build_id=b.BUILD)))
            put(self.task / 'replacement.tfstate', b'{}')
            with self.assertRaisesRegex(ValueError, 'replacement state contract refused'):
                b.continue_state(args, self.task, ledger)
            source.assert_called_once_with(self.task, claim)

    def test_generation_refuses_changed_source_before_init(self):
        (self.task / 'build.plan').unlink()
        (self.task / 'tofu-data/terraform.tfstate').unlink()
        (self.task / 'tofu-data').rmdir()
        (self.task / 'owner-generation.json').unlink()
        put(self.root / 'main.tf', b'resource with local-exec provisioner or alternate backend')
        with mock.patch.object(b.subprocess, 'run') as run:
            with self.assertRaisesRegex(ValueError, 'source bytes changed'):
                b.generate_plan(self.task, mock.Mock(reviewed_main='a' * 40, deploy='Deploy2059'))
            run.assert_not_called()

    def test_owner_generates_fixed_backend_then_exact_plan(self):
        (self.task / 'build.plan').unlink()
        (self.task / 'tofu-data/terraform.tfstate').unlink()
        (self.task / 'tofu-data').rmdir()
        (self.task / 'owner-generation.json').unlink()
        commands = []
        def generate(command, **kwargs):
            commands.append(command)
            self.assertEqual(kwargs['env']['TF_DATA_DIR'], str(self.task / 'tofu-data'))
            self.assertTrue((self.task / 'owner-generation.started').is_file())
            if 'init' in command:
                self.assertIn('-backend-config=path=' + str(self.task / 'replacement.tfstate'), command)
                put(self.task / 'tofu-data/terraform.tfstate', b.canonical({'backend': {'type': 'local', 'config': {'path': str(self.task / 'replacement.tfstate')}}}))
            else:
                self.assertIn('-out=' + str(self.task / 'build.plan'), command)
                put(self.task / 'build.plan', b'owner-produced binary with embedded reviewed config/fixed backend')
            return subprocess.CompletedProcess(command, 0)
        with mock.patch.object(b.subprocess, 'run', side_effect=generate):
            obj = b.generate_plan(self.task, mock.Mock(reviewed_main='a' * 40, deploy='Deploy2059'))
        self.assertEqual([command[2] for command in commands], ['init', 'plan'])
        b.generation_check(self.task, obj)
        with mock.patch.object(b.subprocess, 'run') as run:
            with self.assertRaisesRegex(ValueError, 'preexisting'):
                b.generate_plan(self.task, mock.Mock(reviewed_main='a' * 40, deploy='Deploy2059'))
            run.assert_not_called()

    def test_embedded_configuration_or_backend_plan_substitution_refused(self):
        for data in (b'plan with local-exec provisioner', b'plan with alternate embedded backend'):
            put(self.task / 'build.plan', data)
            # Even a caller-updated approval hash cannot replace owner origin.
            changed = dict(self.obj, binary_plan_sha256=b.digest(self.task / 'build.plan'))
            with mock.patch.object(b.subprocess, 'run') as run:
                with self.assertRaisesRegex(ValueError, 'provenance'):
                    b.inspect_plan(self.task, changed)
                run.assert_not_called()

    def test_missing_generation_receipt_refused_before_show(self):
        (self.task / 'owner-generation.json').unlink()
        with mock.patch.object(b.subprocess, 'run') as run:
            with self.assertRaises(OSError):
                b.inspect_plan(self.task, self.obj)
            run.assert_not_called()


class ToolPin(unittest.TestCase):
    def test_pinned_archive_and_extracted_binary_must_both_match(self):
        with tempfile.TemporaryDirectory() as name:
            task = Path(name)
            archive = task / 'tofu.tar.gz'
            code = b'synthetic executable bytes; never executed'
            with tarfile.open(archive, 'w:gz') as tar:
                row = tarfile.TarInfo('tofu')
                row.size = len(code)
                row.mode = 0o755
                tar.addfile(row, io.BytesIO(code))
            archive.chmod(0o600)
            put(task / 'bin/tofu', code, 0o755)
            with self.assertRaisesRegex(ValueError, 'archive digest'):
                b.checked_tofu(task)
            with mock.patch.object(b, 'TOFU_TAR_SHA256', b.digest(archive)):
                self.assertEqual(b.checked_tofu(task), task / 'bin/tofu')
                put(task / 'bin/tofu', b'changed executable', 0o755)
                with self.assertRaisesRegex(ValueError, 'executable digest'):
                    b.checked_tofu(task)

class IsolatedHome(unittest.TestCase):
    def test_only_empty_native_tool_directory_allowed(self):
        with tempfile.TemporaryDirectory() as name:
            task = Path(name)
            b.tofu_env(task)
            toolhome = task / 'empty-home/.terraform.d'
            toolhome.mkdir(mode=0o700)
            b.tofu_env(task)
            put(toolhome / 'credentials.tfrc.json', b'{}')
            with self.assertRaisesRegex(ValueError, 'nonempty tofu tool home'):
                b.tofu_env(task)
            (toolhome / 'credentials.tfrc.json').unlink()
            put(task / 'empty-home/.tofurc', b'plugin override')
            with self.assertRaisesRegex(ValueError, 'unexpected isolated'):
                b.tofu_env(task)

    def test_real_pinned_init_then_inspection_environment(self):
        # CI installs this same pin. No provider, credentials or apply involved.
        import shutil
        binary = shutil.which('tofu')
        if binary is None:
            self.skipTest('native OpenTofu supplied by CI; not installed on PATH')
        version = subprocess.run([binary, 'version', '-json'], capture_output=True, check=True)
        self.assertEqual(json.loads(version.stdout)['terraform_version'], '1.13.1')
        with tempfile.TemporaryDirectory() as name:
            task = Path(name)
            root = task / 'config'
            root.mkdir(mode=0o700)
            put(root / 'main.tf', b'terraform {' + bytes([10]) + b'  backend "local" {}' + bytes([10]) + b'}')
            env = b.tofu_env(task)
            result = subprocess.run([binary, '-chdir=' + str(root), 'init', '-input=false',
                '-backend-config=path=' + str(task / 'replacement.tfstate')],
                env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            self.assertTrue((task / 'empty-home/.terraform.d').is_dir())
            # The exact environment check called later by inspect_plan succeeds.
            self.assertEqual(b.tofu_env(task), env)


class OneBuild(unittest.TestCase):
    def test_consumed_before_effect_success_failure_and_unknown_never_retry(self):
        for outcome in (0, 1, OSError('synthetic process launch failure')):
            with self.subTest(outcome=outcome), tempfile.TemporaryDirectory() as name:
                task = Path(name) / 'task'
                ledger = Path(name) / 'ledger'
                task.mkdir(mode=0o700)
                ledger.mkdir(mode=0o700)
                obj = valid(int(time.time()))
                proof = (b.canonical(obj), obj, (task / 'bin/tofu', task / 'source/root', {}))
                def effect(*args, **kwargs):
                    self.assertTrue((ledger / 'consumed').is_file())
                    self.assertEqual(json.loads((ledger / 'consumed').read_bytes())['build_id'], 'build2059')
                    if isinstance(outcome, Exception):
                        raise outcome
                    return subprocess.CompletedProcess(args[0], outcome)
                with mock.patch.object(b, 'verify', return_value=proof), mock.patch.object(b.subprocess, 'run', side_effect=effect) as run:
                    if outcome == 0:
                        with mock.patch('builtins.print'):
                            b.apply_once(ledger, task)
                    else:
                        with self.assertRaises((ValueError, OSError)):
                            b.apply_once(ledger, task)
                    self.assertEqual(run.call_count, 1)
                    # New task cannot reset the globally consumed build ID.
                    other = Path(name) / 'different-task'
                    other.mkdir(mode=0o700)
                    with self.assertRaisesRegex(ValueError, 'already consumed'):
                        b.apply_once(ledger, other)
                    self.assertEqual(run.call_count, 1)

    def test_exclusive_consumption_and_partial_marker_fail_closed(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            obj = valid()
            b.consume(root, root, b.canonical(obj), obj)
            with self.assertRaises(FileExistsError):
                b.consume(root, root, b.canonical(obj), obj)
            (root / 'consumed').write_bytes(b'partial record')
            with self.assertRaisesRegex(ValueError, 'already consumed'):
                b.apply_once(root, root)

    def test_untrusted_custody_refuses_symlink_hardlink_and_public_secret(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            put(root / 'secret', b'synthetic')
            (root / 'link').symlink_to(root / 'secret')
            with self.assertRaises(ValueError):
                b.private_read(root / 'link', 100)
            os.link(root / 'secret', root / 'hardlink')
            with self.assertRaises(ValueError):
                b.private_read(root / 'hardlink', 100)
            put(root / 'public', b'synthetic', 0o644)
            with self.assertRaises(ValueError):
                b.private_read(root / 'public', 100)


if __name__ == '__main__':
    os.umask(0o077)
    unittest.main()
