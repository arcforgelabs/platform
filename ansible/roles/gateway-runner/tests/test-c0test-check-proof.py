#!/usr/bin/env python3
"""Real provider-free OpenTofu semantics + strict ledger boundary fixtures.

PLATFORM_TEST_TOFU selects an already installed binary. No provider/backend,
credentials, package install, apply or external request occurs in this suite.
Provider context rows below are synthetic boundary evidence, NOT live proof.
"""
import copy
import hashlib
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

FILES = Path(__file__).resolve().parent.parent / 'files'
ROOT = FILES.parents[3]
loader = importlib.machinery.SourceFileLoader('c0test_proof', str(FILES / 'platform-c0test-check-proof'))
proof_module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(proof_module)
MANIFEST = json.loads((FILES / 'c0test-check-projection.json').read_text())
# The retired stack must not widen the old reset manifest.
# Keep its exact reviewed test input for historical positive cases only.
FROZEN_PLAN_TEST = Path(__file__).parent / 'fixtures/c0test-proof/plan.tftest.hcl'
PLAN_TEST = 'tofu/customers/tests/plan.tftest.hcl'
# Provider input changes must not rewrite the stopped reset proof contract.
FROZEN_PROVIDER_INPUTS = {
    'tofu/customers/versions.tf', 'tofu/customers/.terraform.lock.hcl',
    'tofu/modules/customer-gateway/versions.tf', 'tofu/modules/gateway-edge/versions.tf',
    'tofu/modules/team-server/versions.tf', 'tofu/modules/team-cloud/versions.tf',
}

VALID = '''login: arcforge
agent_name: Synthetic
support_email: support@example.invalid
'''


class ExactProof(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        binary = os.environ.get('PLATFORM_TEST_TOFU') or shutil.which('tofu')
        if not binary:
            raise unittest.SkipTest('real installed OpenTofu required: PLATFORM_TEST_TOFU')
        cls.old_umask = os.umask(0o077)
        cls.tools = tempfile.TemporaryDirectory(prefix='c0test-proof-tools-')
        cls.binary = Path(cls.tools.name) / 'tofu'
        shutil.copyfile(binary, cls.binary)
        cls.binary.chmod(0o700)
        cls.manifest = Path(cls.tools.name) / 'manifest.json'
        cls.manifest.write_bytes((FILES / 'c0test-check-projection.json').read_bytes())

    @classmethod
    def tearDownClass(cls):
        cls.tools.cleanup()
        os.umask(cls.old_umask)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='c0test-proof-fixture-')
        self.addCleanup(self.tmp.cleanup)
        self.source = Path(self.tmp.name)
        for name in [*MANIFEST['files'], *MANIFEST['test_files'], 'tofu/customers/.terraform.lock.hcl']:
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            frozen = FROZEN_PLAN_TEST.parent / Path(name).name
            # Shared modules can evolve independently of the reset's accepted
            # source. Keep the historical bytes in the positive test fixture.
            frozen_source = FROZEN_PLAN_TEST.parent / 'source-inputs' / name
            source = (FROZEN_PLAN_TEST.parent / 'provider-inputs' / name if name in FROZEN_PROVIDER_INPUTS else
                      frozen_source if frozen_source.is_file() else
                      FROZEN_PLAN_TEST if name == PLAN_TEST else
                      frozen if name in {'tofu/customers/tests/team-server-host.tftest.hcl', 'tofu/customers/tests/team-server.tftest.hcl'} else
                      frozen if name in {'tofu/customers/main.tf', 'tofu/customers/variables.tf', 'tofu/customers/warp.tf'} else ROOT / name)
            path.write_bytes(source.read_bytes())
        (self.source / 'customers').mkdir()
        (self.source / 'customers/c0test.yaml').write_text(VALID)
        self.modules = self.source / 'tofu/customers/.terraform/modules/modules.json'
        self.modules.parent.mkdir(parents=True)
        self.modules.write_text(json.dumps({'Modules': MANIFEST['modules']}))
        self.state = {'lineage': 'fixture-lineage', 'serial': 9, 'resources': []}
        self.proof = self.new_proof()
        values = {'state_passphrase': 'SYNTHETIC-ONLY-' * 3, 'linode_token': 'SYNTHETIC-ONLY',
                  'vultr_api_key': 'unset', 'tailscale_oauth_client': 'SYNTHETIC-ONLY',
                  'gateway_ssh_public_key': 'SYNTHETIC-ONLY', 'customers_dir': '../../customers',
                  'shared_state_boxes': ['c0test'], 'account_id': 'SYNTHETIC-ACCOUNT',
                  'zone_name': 'example.invalid', 'team_name': 'synthetic'}
        self.base = {'terraform_version': '1.13.1', 'variables': {k: {'value': v} for k, v in values.items()},
                     'checks': [], 'configuration': {'root_module': {'fixture': 'fixed source'}}}

    def new_proof(self):
        proof = proof_module.Proof(self.source, self.binary, self.manifest,
                                   state_reader=lambda: copy.deepcopy(self.state))
        proof.start_context()
        return proof

    def prove(self, candidate, module):
        return self.proof.prove(self.proof.acquire(lambda: candidate),
                                self.proof.acquire(lambda: module))

    def pair(self):
        pure = self.proof.evaluate(self.base)
        out = pure['planned_values']['outputs']
        expansion = out['expansion']['value']
        counts = dict(out['root_counts']['value'], build=out['build_counts']['value'])
        candidate = copy.deepcopy(self.base)
        candidate['checks'] = [{'address': i['address'], 'status': 'unknown'} for i in MANIFEST['inventory']]
        module = copy.deepcopy(candidate)
        for row, item in zip(module['checks'], MANIFEST['inventory']):
            instances = self.proof.instances(item, item['address'], expansion, counts)
            if 'projected' not in item and instances:
                row.update(status='pass', instances=[{'address': a, 'status': 'pass'} for a in instances])
        deps = {}
        for item in MANIFEST['inventory']:
            for address, fields in item.get('provider_closure', {}).items():
                deps.setdefault(address, {}).update({field: ['SYNTHETIC-IDP'] if field == 'result' else 'SYNTHETIC-ONLY'
                                                    for field in fields})
        resources = [{'address': a, 'values': values, 'sensitive_values': {}} for a, values in deps.items()]
        for plan in (candidate, module):
            plan['prior_state'] = {'values': {'root_module': {'resources': copy.deepcopy(resources)}}}
            plan['planned_values'] = {'root_module': {'resources': copy.deepcopy(resources)}}
            plan['resource_changes'] = [{'address': r['address'], 'change': {'actions': ['no-op'],
                'before': copy.deepcopy(r['values']), 'after': copy.deepcopy(r['values']),
                'after_unknown': {}, 'before_sensitive': {}, 'after_sensitive': {}}} for r in resources]
        return candidate, module

    def test_real_tofu_proves_54_and_ledger_covers_all_63(self):
        candidate, module = self.pair()
        ticket = self.prove(candidate, module)
        self.assertEqual(len(self.proof.pure['checks']), 54)
        self.assertTrue(all(c['status'] == 'pass' for c in self.proof.pure['checks']))
        self.assertEqual(len(ticket.ledger), 63)
        self.assertEqual(sum(r['proof'] == 'original-pass-exact-dependency-closure' for r in ticket.ledger), 4)
        ticket.validate(candidate)
        ticket.validate(module)
        self.assertTrue(all(c['status'] == 'unknown' for c in candidate['checks']))
        self.assertFalse(list(self.source.glob('c0test-pure-*')), 'private plans/vars cleaned after proof')

    def tofu_fixture(self, root, *args, success=True):
        env = {'PATH': '/usr/bin:/bin', 'HOME': str(self.source),
               'CHECKPOINT_DISABLE': '1', 'TF_IN_AUTOMATION': '1', 'TF_WORKSPACE': 'default'}
        done = subprocess.run([str(self.binary), '-chdir=' + str(root), *args], env=env,
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
        if success:
            self.assertEqual(done.returncode, 0, done.stderr.decode())
        else:
            self.assertNotEqual(done.returncode, 0)
        return done

    def test_actual_projection_staff_passes_with_opaque_unknown_id_not_prior_data(self):
        candidate, module = self.pair()
        pure = self.proof.pure
        opaque = next(r for r in pure['resource_changes'] if r['address'] == 'terraform_data.opaque_identity_provider')
        self.assertEqual(opaque['change']['actions'], ['create'])
        self.assertTrue(opaque['change']['after_unknown']['output'])
        staff = next(r for r in pure['resource_changes'] if r['address'].endswith('.terraform_data.staff_proof'))
        self.assertTrue(staff['change']['after_unknown']['input'][0]['oidc']['identity_provider_id'])
        self.assertNotIn('identity_provider_id', staff['change']['after']['input'][0]['oidc'])
        row = next(c for c in pure['checks'] if c['address']['to_display'] == 'module.gateway.module.edge.terraform_data.staff_proof')
        self.assertEqual(row['status'], 'pass')
        self.assertEqual([i['status'] for i in row['instances']], ['pass'])
        # No IDP provider read/prior/after row exists in either original plan.
        self.assertFalse(any('identity_provider' in r['address'] for r in candidate['resource_changes']))
        ticket = self.prove(candidate, module)
        staff_proof = next(r for r in ticket.ledger if r['address']['to_display'].endswith('access_group.staff')
                           and r['address'].get('module') == 'module.gateway.module.edge')
        self.assertEqual(staff_proof['proof'], 'exact-source-pure')
        # Pure proof can discharge unknowns, NEVER failures or unhealthy originals.
        for side in (0, 1):
            for status in ('fail', 'error'):
                pair = [copy.deepcopy(candidate), copy.deepcopy(module)]
                original = next(c for c in pair[side]['checks'] if c['address'] == staff_proof['address'])
                original['status'] = status
                with self.subTest(side=side, status=status), self.assertRaises(proof_module.Refused):
                    self.prove(*pair)
            for marker in ('errored', 'complete', 'deferred_changes', 'action_invocations'):
                pair = [copy.deepcopy(candidate), copy.deepcopy(module)]
                pair[side][marker] = False if marker == 'complete' else True
                with self.subTest(side=side, marker=marker), self.assertRaises(proof_module.Refused):
                    self.prove(*pair)
        row['status'] = 'unknown'
        with self.assertRaisesRegex(proof_module.Refused, 'unproved pure check'):
            self.prove(candidate, module)

    def test_real_staff_preconditions_empty_conflict_and_email_positive(self):
        # Direct edge boundary isolates both original preconditions from the
        # upstream arcforge/no-staff validations; no copied condition expression.
        root = self.source / 'edge-fixture'
        (root / 'edge').mkdir(parents=True)
        data = self.proof.verify_source()
        pieces = MANIFEST['recipes']['gateway/edge/main.tf']
        (root / 'edge/main.tf').write_bytes(b''.join(p['literal'].encode() if 'literal' in p
            else data[p['file']][p['start']:p['end']] for p in pieces))
        for claim, emails, domain, expected in (
                ('c0test', [], '', None), ('', ['staff@example.invalid'], '', None),
                ('', [], 'example.invalid', None),
                ('', [], '', 'an empty group would let nobody in'),
                ('c0test', ['staff@example.invalid'], '', 'Do not add staff addresses'),
                ('c0test', [], 'example.invalid', 'Do not add staff addresses')):
            (root / 'main.tf').write_text('resource "terraform_data" "opaque" { input = "" }\n'
                'module "edge" {\n source = "./edge"\n hostname = "example.invalid"\n'
                'widget_hostname = "widgets.example.invalid"\n'
                'identity_provider_id = terraform_data.opaque.output\n'
                f'account_claim = {json.dumps(claim)}\nstaff_emails = {json.dumps(emails)}\n'
                f'staff_email_domain = {json.dumps(domain)}\n}}\n')
            if not (root / '.terraform').exists():
                self.tofu_fixture(root, 'init', '-backend=false', '-input=false', '-no-color')
            done = self.tofu_fixture(root, 'plan', '-refresh=false', '-input=false', '-no-color',
                                     '-out=staff.tfplan', success=expected is None)
            with self.subTest(claim=claim, emails=emails, domain=domain):
                if expected:
                    self.assertIn(expected, ' '.join(done.stderr.decode().split()))
                else:
                    pure = json.loads(self.tofu_fixture(root, 'show', '-json', 'staff.tfplan').stdout)
                    row = next(c for c in pure['checks'] if c['address']['to_display'] == 'module.edge.terraform_data.staff_proof')
                    self.assertEqual(row['status'], 'pass')
                    opaque = next(r for r in pure['resource_changes'] if r['address'] == 'terraform_data.opaque')
                    self.assertTrue(opaque['change']['after_unknown']['output'])

    def test_real_builtin_managed_target_has_noop_after_without_apply(self):
        root = self.source / 'target-fixture'
        root.mkdir()
        (root / 'main.tf').write_text('resource "terraform_data" "host" { input = "host" }\n'
            'resource "terraform_data" "shared" { input = "shared" }\n'
            'resource "terraform_data" "policy" { input = terraform_data.shared.id }\n'
            'variable "proof" {\n default = "ok"\n validation {\n condition = var.proof == "ok"\n error_message = "not ok"\n }\n}\n')
        state = {'version': 4, 'terraform_version': '1.13.1', 'serial': 1,
                 'lineage': 'synthetic-managed-target', 'outputs': {}, 'resources': []}
        for name in ('host', 'shared'):
            value = {'value': name, 'type': 'string'}
            state['resources'].append({'mode': 'managed', 'type': 'terraform_data', 'name': name,
                'provider': 'provider["terraform.io/builtin/terraform"]', 'instances': [{
                    'schema_version': 0, 'attributes': {'id': 'synthetic-' + name, 'input': value,
                    'output': value, 'triggers_replace': None}, 'sensitive_attributes': []}]})
        state_path = root / 'terraform.tfstate'
        state_path.write_text(json.dumps(state))
        self.proof.state_reader = lambda: json.loads(state_path.read_bytes())
        self.proof.context = None
        self.proof.start_context()
        self.tofu_fixture(root, 'init', '-backend=false', '-input=false', '-no-color')
        def plan(*args):
            def generate():
                self.tofu_fixture(root, 'plan', '-refresh=false', '-input=false', '-no-color',
                                  *args, '-out=target.tfplan')
                return json.loads(self.tofu_fixture(root, 'show', '-json', 'target.tfplan').stdout)
            return self.proof.acquire(generate)
        for replace in (True, False):
            targets = ['-target=terraform_data.host']
            if replace: targets.insert(0, '-replace=terraform_data.host')
            omitted = plan(*targets)
            with self.assertRaisesRegex(proof_module.Refused, 'candidate after dependency absent'):
                self.proof.field(omitted.plan, 'terraform_data.shared', 'id')
            candidate = plan(*targets, '-target=terraform_data.shared')
            # Refresh-only and refresh=false are incompatible; use the builtin
            # provider's actual bounded refresh, with no network or apply.
            def refresh():
                self.tofu_fixture(root, 'plan', '-refresh-only', '-input=false', '-no-color',
                                  '-target=terraform_data.policy', '-out=refresh.tfplan')
                return json.loads(self.tofu_fixture(root, 'show', '-json', 'refresh.tfplan').stdout)
            module = self.proof.acquire(refresh)
            row = next(r for r in candidate.plan['resource_changes'] if r['address'] == 'terraform_data.shared')
            self.assertEqual(row['change']['actions'], ['no-op'])
            self.assertEqual(row['change']['after']['id'], 'synthetic-shared')
            self.assertEqual(self.proof.field(candidate.plan, 'terraform_data.shared', 'id'),
                             self.proof.field(module.plan, 'terraform_data.shared', 'id', refresh=True))
            self.proof.acquired_plan(candidate)
            self.proof.acquired_plan(module)
        self.assertEqual(json.loads(state_path.read_bytes()), state, 'plans never apply or change saved state')

    def test_build_token_dependency_changes_unknown_missing_and_sensitive_refuse(self):
        candidate, module = self.pair()
        address = 'cloudflare_zero_trust_access_service_token.build[0]'
        for side in (0, 1):
            for kind in ('changed', 'unknown', 'sensitive', 'missing', 'write', 'prior-mismatch'):
                plans = [copy.deepcopy(candidate), copy.deepcopy(module)]
                plan = plans[side]
                row = next(r for r in plan['resource_changes'] if r['address'] == address)
                obj = next(r for r in plan['planned_values']['root_module']['resources'] if r['address'] == address)
                if kind == 'changed': row['change']['after']['id'] = 'changed'
                elif kind == 'unknown': row['change']['after_unknown']['id'] = True
                elif kind == 'sensitive': row['change']['after_sensitive']['id'] = True
                elif kind == 'write': row['change']['actions'] = ['update']
                elif kind == 'prior-mismatch': obj['values']['id'] = 'changed'
                else:
                    plan['resource_changes'].remove(row)
                    plan['planned_values']['root_module']['resources'].remove(obj)
                    if side == 1:
                        # Refresh prior-only is allowed, but cannot invent a
                        # missing provider dependency on the refresh side.
                        plan['prior_state']['values']['root_module']['resources'] = [
                            r for r in plan['prior_state']['values']['root_module']['resources'] if r['address'] != address]
                with self.subTest(side=side, kind=kind), self.assertRaises(proof_module.Refused):
                    self.prove(*plans)
        # Sensitivity is part of equality, not a declassification mechanism.
        bad = copy.deepcopy(module)
        for section in (bad['prior_state']['values'], bad['planned_values']):
            next(r for r in section['root_module']['resources'] if r['address'] == address)['sensitive_values']['id'] = True
        next(r for r in bad['resource_changes'] if r['address'] == address)['change']['after_sensitive']['id'] = True
        with self.assertRaisesRegex(proof_module.Refused, 'cross-context provider dependency'):
            self.prove(candidate, bad)

    def test_staff_source_and_projection_recipe_tamper_refuse_not_laundered(self):
        # Original full-file identity remains immutable, even when an attacker
        # adjusts slice and rendered hashes to match altered source.
        path = self.source / 'tofu/modules/gateway-edge/access.tf'
        original = path.read_bytes()
        path.write_bytes(original.replace(b'length(local.staff_include) > 0', b'length(local.staff_include) >= 0'))
        for name, pieces in self.proof.manifest['recipes'].items():
            for piece in pieces:
                if piece.get('file') == 'tofu/modules/gateway-edge/access.tf':
                    piece['sha256'] = hashlib.sha256(path.read_bytes()[piece['start']:piece['end']]).hexdigest()
            rendered = b''.join(piece['literal'].encode() if 'literal' in piece else
                (self.source / piece['file']).read_bytes()[piece['start']:piece['end']] for piece in pieces)
            self.proof.manifest['rendered_sha256'][name] = hashlib.sha256(rendered).hexdigest()
        with self.assertRaisesRegex(proof_module.Refused, 'source bytes changed'):
            self.proof.evaluate(self.base)
        path.write_bytes(original)
        for kind in ('slice', 'rendered', 'scaffold'):
            self.proof = self.new_proof()
            recipe = self.proof.manifest['recipes']['gateway/edge/main.tf']
            if kind == 'slice': recipe[-1]['sha256'] = '0' * 64
            elif kind == 'rendered': self.proof.manifest['rendered_sha256']['gateway/edge/main.tf'] = '0' * 64
            else: recipe[-2]['literal'] += '# unreviewed\n'
            with self.subTest(kind=kind), self.assertRaises(proof_module.Refused):
                self.proof.evaluate(self.base)

    def test_real_init_with_all_committed_tests_loads_exact_28_modules(self):
        # The old eight-row handwritten fixture missed normal init's test-run
        # module trees. Use actual 1.13.1 metadata, not a mocked init response.
        tests = self.source / 'tofu/customers/tests'
        shutil.copytree(ROOT / 'tofu/customers/tests', tests, dirs_exist_ok=True)
        for name in ('plan.tftest.hcl', 'team-server-host.tftest.hcl', 'team-server.tftest.hcl'):
            (tests / name).write_bytes((FROZEN_PLAN_TEST.parent / name).read_bytes())
        # copytree preserves checkout modes, unlike the private fixture writes.
        # Keep proof inputs private even when the checkout itself is group-writable.
        for path in (tests, *tests.rglob('*')):
            path.chmod(0o700 if path.is_dir() else 0o600)
        self.modules.unlink()
        plugins = self.source / 'empty-plugins'
        plugins.mkdir()
        env = {'PATH': '/usr/bin:/bin', 'HOME': str(self.source),
               'CHECKPOINT_DISABLE': '1', 'TF_IN_AUTOMATION': '1', 'TF_WORKSPACE': 'default'}
        version = subprocess.run([str(self.binary), 'version', '-json'], env=env,
                                 stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=True)
        self.assertEqual(json.loads(version.stdout)['terraform_version'], '1.13.1')
        done = subprocess.run([str(self.binary), '-chdir=' + str(self.source / 'tofu/customers'),
                               'init', '-backend=false', '-input=false', '-no-color',
                               '-plugin-dir=' + str(plugins)], env=env,
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
        self.assertNotEqual(done.returncode, 0, 'empty plugin directory must refuse provider init')
        self.assertIn(b'Failed to query available provider packages', done.stderr)
        self.assertEqual(b' '.join(done.stderr.split()).count(b'not found in any of the search locations'), 5)
        rows = json.loads(self.modules.read_bytes())['Modules']
        self.assertEqual(len(rows), 28)
        self.assertEqual(sum(not row['Key'].startswith('test.') for row in rows), 8)
        self.assertEqual(sum(row['Key'].startswith('test.tests.') for row in rows), 20)
        self.proof.verify_modules()
        candidate, module = self.pair()
        ticket = self.prove(candidate, module)
        self.assertEqual(len(ticket.ledger), 63)
        ticket.validate(candidate)

    def test_retirement_source_and_test_changes_remain_refused(self):
        # Positive historical fixtures do not admit the new retired stack.
        path = self.source / PLAN_TEST
        path.write_bytes((ROOT / PLAN_TEST).read_bytes())
        with self.assertRaisesRegex(proof_module.Refused, 'loaded test bytes changed'):
            self.proof.verify_source()
        path.write_bytes(FROZEN_PLAN_TEST.read_bytes())
        retired = 'tofu/customers/retired-c0test.tf'
        (self.source / retired).write_bytes((ROOT / retired).read_bytes())
        with self.assertRaisesRegex(proof_module.Refused, 'loaded source inventory changed'):
            self.proof.verify_source()

    def test_loaded_test_bytes_and_inventory_refuse_before_and_after_ticket(self):
        candidate, module = self.pair()
        ticket = self.prove(candidate, module)
        path = self.source / 'tofu/customers/tests/plan.tftest.hcl'
        saved = path.read_bytes()
        cases = ('source', 'missing', 'symlink', 'extra-hcl', 'extra-json', 'extra-root')
        for kind in cases:
            with self.subTest(kind=kind):
                extra = self.source / 'tofu/customers/tests/extra.tftest.hcl'
                try:
                    if kind == 'source':
                        path.write_bytes(saved.replace(b'../modules/customer-gateway', b'../modules/team-server'))
                    elif kind == 'missing': path.unlink()
                    elif kind == 'symlink': path.unlink(); path.symlink_to(ROOT / 'tofu/customers/tests/plan.tftest.hcl')
                    else:
                        if kind == 'extra-json': extra = extra.with_suffix('.json')
                        elif kind == 'extra-root': extra = self.source / 'tofu/customers/extra.tftest.hcl'
                        extra.write_text('{}')
                    with self.assertRaises(proof_module.Refused): self.new_proof()
                    with self.assertRaises(proof_module.Refused): ticket.validate(candidate)
                finally:
                    if path.is_symlink(): path.unlink()
                    path.write_bytes(saved)
                    if extra.exists(): extra.unlink()

    def test_full_module_inventory_rejects_unreviewed_rows_and_aliases(self):
        original = json.loads(self.modules.read_bytes())['Modules']
        # Exercise both ordinary and alternate test roots/children. Count alone
        # cannot admit an arbitrary test.* key, duplicate, source or path alias.
        for index in (1, 2, 8, 9, 26, 27):
            for kind in ('key', 'duplicate', 'dir', 'dir-alias', 'absolute-dir', 'source',
                         'source-alias', 'version', 'empty-version', 'missing-source', 'malformed'):
                rows = copy.deepcopy(original)
                row = rows[index]
                if kind == 'key': row['Key'] = 'test.tests.unreviewed.run'
                elif kind == 'duplicate': row['Key'] = rows[0]['Key']
                elif kind == 'dir': row['Dir'] = '..'
                elif kind == 'dir-alias': row['Dir'] += '/.'
                elif kind == 'absolute-dir': row['Dir'] = str((self.source / 'tofu/customers' / row['Dir']).resolve())
                elif kind == 'source': row['Source'] = 'https://example.invalid/module'
                elif kind == 'source-alias': row['Source'] += '/.'
                elif kind == 'version': row['Version'] = '1.0.0'
                elif kind == 'empty-version': row['Version'] = ''
                elif kind == 'missing-source': row.pop('Source')
                else: rows[index] = None
                self.modules.write_text(json.dumps({'Modules': rows}))
                with self.subTest(index=index, kind=kind), self.assertRaises(proof_module.Refused):
                    self.proof.verify_modules()
        # Ordering is not identity; rows remain an exact set.
        self.modules.write_text(json.dumps({'Modules': list(reversed(original))}))
        self.proof.verify_modules()

    def test_fail_error_unknown_missing_duplicate_and_typed_identity_refuse(self):
        candidate, module = self.pair()
        variants = []
        for status in ('fail', 'error', 'unsupported'):
            bad = copy.deepcopy(candidate); bad['checks'][0]['status'] = status; variants.append(bad)
        bad = copy.deepcopy(candidate); bad['checks'].pop(); variants.append(bad)
        bad = copy.deepcopy(candidate); bad['checks'].append(bad['checks'][0]); variants.append(bad)
        bad = copy.deepcopy(candidate); bad['checks'][0]['address'] = dict(bad['checks'][0]['address'], mode='managed'); variants.append(bad)
        for bad in variants:
            with self.subTest(case=len(bad['checks'])), self.assertRaises(proof_module.Refused):
                self.prove(bad, module)
        bad = copy.deepcopy(module)
        active = next(c for c in bad['checks'] if c['status'] == 'pass')
        active['status'] = 'unknown'; active.pop('instances')
        with self.assertRaisesRegex(proof_module.Refused, 'unproved active obligation'):
            self.prove(candidate, bad)
        for edit in ('fail', 'unknown', 'duplicate', 'wrong-key'):
            bad = copy.deepcopy(module)
            row = next(c for c in bad['checks'] if c['status'] == 'pass')
            if edit in ('fail', 'unknown'): row['instances'][0]['status'] = edit
            elif edit == 'duplicate': row['instances'].append(row['instances'][0])
            else: row['instances'][0]['address']['instance_key'] = '0'
            with self.subTest(edit=edit), self.assertRaises(proof_module.Refused):
                self.prove(candidate, bad)

    def test_cross_context_inputs_configuration_and_effective_after_refuse(self):
        candidate, module = self.pair()
        for field in ('variables', 'configuration'):
            bad = copy.deepcopy(module); bad[field]['extra'] = 'SYNTHETIC-SECRET-DO-NOT-LOG'
            with self.assertRaises(proof_module.Refused) as error: self.prove(candidate, bad)
            self.assertNotIn('SYNTHETIC-SECRET-DO-NOT-LOG', str(error.exception))
        for edit in ('after', 'unknown', 'sensitive', 'absent', 'planned', 'prior'):
            bad = copy.deepcopy(candidate)
            row = bad['resource_changes'][0]
            name = next(iter(row['change']['after']))
            if edit == 'after': row['change']['after'][name] = 'CHANGED'
            elif edit == 'unknown': row['change']['after_unknown'][name] = True
            elif edit == 'sensitive': row['change']['after_sensitive'][name] = True
            elif edit == 'planned': bad['planned_values']['root_module']['resources'][0]['values'][name] = 'CHANGED'
            elif edit == 'prior': bad['prior_state']['values']['root_module']['resources'][0]['values'][name] = 'CHANGED'
            else:
                bad['resource_changes'].pop(0); bad['planned_values']['root_module']['resources'].pop(0)
            with self.subTest(edit=edit), self.assertRaises(proof_module.Refused): self.prove(bad, module)

    def test_source_inventory_lock_module_and_customer_tamper_refuse(self):
        for kind in ('byte', 'missing', 'extra', 'json', 'lock', 'customer', 'symlink', 'module'):
            with self.subTest(kind=kind):
                path = self.source / next(iter(MANIFEST['files']))
                saved = path.read_bytes()
                extra = self.source / 'tofu/customers/extra.tf'
                customer = self.source / 'customers/c0test.yaml'
                original = customer.read_bytes()
                module_bytes = self.modules.read_bytes()
                lock = self.source / 'tofu/customers/.terraform.lock.hcl'
                lock_bytes = lock.read_bytes()
                try:
                    if kind == 'byte': path.write_bytes(saved + b'#changed')
                    elif kind == 'missing': path.unlink()
                    elif kind == 'extra': extra.write_text('check "new" {}')
                    elif kind == 'json': extra = extra.with_suffix('.tf.json'); extra.write_text('{}')
                    elif kind == 'lock': lock.write_bytes(lock_bytes + b'#changed')
                    elif kind == 'customer': customer.write_bytes(original + b'id: wrong')
                    elif kind == 'symlink': customer.unlink(); customer.symlink_to(path)
                    else:
                        data = json.loads(module_bytes); data['Modules'][1]['Dir'] = '..'; self.modules.write_text(json.dumps(data))
                    with self.assertRaises(proof_module.Refused): self.proof.evaluate(self.base)
                finally:
                    path.write_bytes(saved)
                    if extra.exists(): extra.unlink()
                    if customer.is_symlink(): customer.unlink()
                    customer.write_bytes(original); self.modules.write_bytes(module_bytes); lock.write_bytes(lock_bytes)

    def test_root_binding_and_path_semantics_are_not_guessed(self):
        for edit in ('missing', 'extra', 'absolute', 'different-relative', 'unknown'):
            bad = copy.deepcopy(self.base)
            if edit == 'missing': bad['variables'].pop('linode_token')
            elif edit == 'extra': bad['variables']['undeclared'] = {'value': 'x'}
            elif edit == 'unknown': bad['variables']['customers_dir'] = {'unknown': True}
            else: bad['variables']['customers_dir']['value'] = '/tmp/customers' if edit == 'absolute' else '../customers'
            with self.subTest(edit=edit), self.assertRaises(proof_module.Refused): self.proof.evaluate(bad)

    def test_real_tofu_detects_global_check_failure_even_when_plan_exits_zero(self):
        customer = self.source / 'customers/c0test.yaml'
        for text in (VALID + 'id: wrong', VALID + '''support_access:
  until: 2027-01-01
'''):
            customer.write_text(text)
            self.proof = self.new_proof()
            candidate, module = self.pair()
            self.assertTrue(any(c['status'] == 'fail' for c in self.proof.pure['checks']))
            with self.assertRaises(proof_module.Refused): self.prove(candidate, module)

    def test_real_tofu_enforces_variable_validations_and_nullable_defaults(self):
        customer = self.source / 'customers/c0test.yaml'
        customer.write_text(VALID + 'instance: invalid')
        self.proof = self.new_proof()
        with self.assertRaisesRegex(proof_module.Refused, 'evaluator refused'): self.proof.evaluate(self.base)
        customer.write_text('''login: arcforge
support_email: support@example.invalid
boxes:
  b12345:
    agent_name: Synthetic
    build: team-cloud
''')
        self.proof = self.new_proof()
        # Full pure proof expands the nullable=false team-cloud default without
        # a provider. Reset ledger still refuses that unrelated active context.
        base = copy.deepcopy(self.base); base['variables']['shared_state_boxes']['value'] = ['b12345']
        pure = self.proof.evaluate(base)
        self.assertTrue(all(c['status'] == 'pass' for c in pure['checks']))
        with self.assertRaisesRegex(proof_module.Refused, 'workspace expansion'): self.prove(base, base)

    def test_tickets_reject_plan_input_and_state_reuse(self):
        candidate, module = self.pair()
        ticket = self.prove(candidate, module)
        changed = copy.deepcopy(candidate); changed['timestamp'] = 'different'
        with self.assertRaises(proof_module.Refused): ticket.validate(changed)
        self.state['serial'] += 1
        with self.assertRaises(proof_module.Refused): ticket.validate(candidate)
        self.proof.start_context(advance=True)
        with self.assertRaises(proof_module.Refused): ticket.validate(candidate)
        self.state['lineage'] = 'different'
        with self.assertRaises(proof_module.Refused): self.proof.start_context(advance=True)

    def test_advance_cannot_reprove_old_candidate_or_module(self):
        candidate, module = self.pair()
        old_candidate = self.proof.acquire(lambda: copy.deepcopy(candidate))
        old_module = self.proof.acquire(lambda: copy.deepcopy(module))
        ticket = self.proof.prove(old_candidate, old_module)
        self.state.update(serial=10, resources=[{'synthetic': 'output-apply'}])
        self.proof.start_context(advance=True)
        fresh_candidate = self.proof.acquire(lambda: copy.deepcopy(candidate))
        fresh_module = self.proof.acquire(lambda: copy.deepcopy(module))
        # Fresh plans can be byte-identical. Acquisition, not JSON equality,
        # must distinguish old evidence on either side of the pair.
        for a, b in ((old_candidate, fresh_module), (fresh_candidate, old_module),
                     (old_candidate, old_module), (candidate, module)):
            with self.subTest(candidate=type(a).__name__, module=type(b).__name__):
                with self.assertRaisesRegex(proof_module.Refused, 'not acquired'):
                    self.proof.prove(a, b)
        with self.assertRaises(proof_module.Refused): ticket.validate(candidate)
        self.proof.prove(fresh_candidate, fresh_module).validate(candidate)

    def test_acquisition_checks_state_before_and_after_actual_generator(self):
        candidate, module = self.pair()
        calls = []
        self.state['resources'] = [{'synthetic': 'same-serial-state-change'}]
        with self.assertRaisesRegex(proof_module.Refused, 'state context changed'):
            self.proof.acquire(lambda: calls.append('must-not-run') or candidate)
        self.assertEqual(calls, [])
        self.state['resources'] = []
        for field, value in (('serial', 10), ('resources', [{'synthetic': 'changed-during-plan'}])):
            original = copy.deepcopy(self.state)
            def generate():
                calls.append('plan+show')
                self.state[field] = value
                return candidate
            with self.subTest(field=field), self.assertRaisesRegex(proof_module.Refused, 'state context changed'):
                self.proof.acquire(generate)
            self.state = original
        self.assertEqual(calls, ['plan+show', 'plan+show'])
        captured = self.proof.acquire(lambda: copy.deepcopy(candidate))
        other = self.proof.acquire(lambda: module)
        captured.plan['timestamp'] = 'tampered-after-show'
        with self.assertRaisesRegex(proof_module.Refused, 'acquired plan changed'):
            self.proof.prove(captured, other)

    def test_module_inventory_refusal_exports_only_fixed_facts(self):
        original = json.loads(self.modules.read_bytes())['Modules']
        for rows, count, bitmap, unknowns, duplicates, malformed in (
                ([], 0, '0' * 28, 0, 0, 0),
                (original[:8], 8, '1' * 8 + '0' * 20, 0, 0, 0),
                (original[:-1], 27, '1' * 27 + '0', 0, 0, 0),
                (original + [{'Key': 'SECRET-KEY', 'Dir': 'SECRET-PATH'}], 29, '1' * 28, 1, 0, 0),
                (original + [original[0], None], 30, '1' * 28, 0, 1, 1),
                ({'SECRET-KEY': 'SECRET-VALUE'}, 0, '0' * 28, 0, 0, 0)):
            with self.subTest(rows=count, bitmap=bitmap):
                self.modules.write_text(json.dumps({'Modules': rows}))
                raw = self.modules.read_bytes()
                with self.assertRaises(proof_module.Refused) as caught:
                    self.proof.verify_modules()
                message = str(caught.exception)
                self.assertNotIn('SECRET', message)
                facts = json.loads(message.split('module inventory changed ', 1)[1])
                self.assertEqual(facts, {'list': isinstance(rows, list), 'rows': count,
                    'known_bitmap': bitmap, 'unknown_keys': unknowns,
                    'duplicate_known_keys': duplicates, 'malformed_rows': malformed,
                    'manifest_sha256': hashlib.sha256(raw).hexdigest()})

    def test_ticket_rechecks_loaded_module_resolution_at_use(self):
        candidate, module = self.pair()
        ticket = self.prove(candidate, module)
        data = json.loads(self.modules.read_bytes())
        data['Modules'][1]['Dir'] = '..'
        self.modules.write_text(json.dumps(data))
        for plan in (candidate, module):
            with self.assertRaisesRegex(proof_module.Refused, 'module resolution changed'):
                ticket.validate(plan)

    def test_real_owner_output_apply_reacquires_host_and_module(self):
        path = FILES.parent / 'tests/test-c0test-reset.py'
        loader = importlib.machinery.SourceFileLoader('acquired_reset_boundary', str(path))
        tests = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(tests)
        owner = tests.ra
        candidate, module = self.pair()
        host = tests.Reset().host(after=True)
        candidate.update({k: v for k, v in host.items() if k not in
                          ('checks', 'prior_state', 'planned_values', 'resource_changes')})
        candidate['resource_changes'].insert(0, host['resource_changes'][0])
        module['configuration'] = copy.deepcopy(candidate['configuration'])
        output, before, expected, saved = tests.Reset().output(changed=True)
        module['prior_state']['values']['outputs'] = output['prior_state']['values']['outputs']
        module['prior_state']['values']['root_module']['child_modules'] = [output['prior_state']['values']['root_module']]
        module['planned_values']['outputs'] = output['planned_values']['outputs']
        module['output_changes'] = output['output_changes']
        steady = copy.deepcopy(module)
        del steady['output_changes']
        del steady['planned_values']['outputs']
        converged = copy.deepcopy(saved)
        converged['gateways']['value'] = expected
        calls = []
        selected = None
        def boundary(dest, stack, *args, **kw):
            nonlocal selected
            calls.append((self.state['serial'], args[0], args))
            if args[0] == 'plan':
                selected = (module if self.state['serial'] == 9 else steady) if '-refresh-only' in args else candidate
            if args[0] == 'apply':
                self.state.update(serial=10, resources=[{'synthetic': 'outputs-applied'}])
            value = selected if args[0] == 'show' else (saved if self.state['serial'] == 9 else converged)
            return subprocess.CompletedProcess([], 0, stdout=json.dumps(value))
        def fresh_host():
            def generate():
                owner.tofu('unused', 'tofu/customers', 'plan', '-target=' + owner.C0TEST_HOST,
                           '-target=' + owner.C0TEST_BUILD_TOKEN)
                return json.loads(owner.tofu('unused', 'tofu/customers', 'show', '-json', owner.PLAN).stdout)
            return self.proof.acquire(generate)
        with patch.object(owner, 'tofu', side_effect=boundary):
            old_host = fresh_host()
            prepared = owner.c0test_reset_module_plan('unused', checks=self.proof)
            owner.c0test_reset_outputs('unused', before, expected, apply=True, checks=self.proof,
                                       host=old_host, host_plan=fresh_host, prepared=prepared)
        self.assertEqual(sum(op == 'apply' for _, op, _ in calls), 1)
        post_plans = [args for serial, op, args in calls if serial == 10 and op == 'plan']
        self.assertEqual(len(post_plans), 2)
        self.assertIn('-target=' + owner.C0TEST_HOST, post_plans[0])
        self.assertIn('-target=' + owner.C0TEST_BUILD_TOKEN, post_plans[0])
        self.assertIn('-refresh-only', post_plans[1])
        self.assertIn('-target=' + owner.C0TEST_MODULE, post_plans[1])
        with self.assertRaisesRegex(proof_module.Refused, 'not acquired'):
            self.proof.prove(old_host, prepared[1])
        self.assertTrue(all(c['status'] == 'unknown' for c in candidate['checks']))

    def test_real_proof_ticket_integrates_without_weakening_mutation_or_output_guards(self):
        path = FILES.parent / 'tests/test-c0test-reset.py'
        loader = importlib.machinery.SourceFileLoader('exact_reset_boundary', str(path))
        tests = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(tests)
        owner = tests.ra
        candidate, module = self.pair()
        host = tests.Reset().host()
        candidate.update({k: v for k, v in host.items() if k not in
                          ('checks', 'prior_state', 'planned_values', 'resource_changes')})
        candidate['resource_changes'].insert(0, host['resource_changes'][0])
        module['configuration'] = copy.deepcopy(candidate['configuration'])
        output, before, expected, saved = tests.Reset().output(changed=False)
        # Keep actual provider-bound context rows; use the existing exact
        # root-output fixture for the independently guarded output contract.
        module['prior_state']['values']['outputs'] = output['prior_state']['values']['outputs']
        module['prior_state']['values']['root_module']['child_modules'] = [output['prior_state']['values']['root_module']]
        ticket = self.prove(candidate, module)
        with self.assertRaises(owner.Refused): owner.c0test_reset_complete(candidate)
        self.assertEqual(owner.c0test_reset_host_check(candidate, replacement=True, proof=ticket), owner.C0TEST_OLD_ID)
        self.assertFalse(owner.c0test_reset_output_check(module, before, expected, saved, proof=ticket))
        # A valid checks ledger cannot admit an unrelated mutation.
        changed = copy.deepcopy(candidate)
        changed['resource_changes'].append({'address': 'unrelated.resource', 'mode': 'managed',
                                            'change': {'actions': ['update'], 'before': {}, 'after': {}}})
        other_ticket = self.prove(changed, module)
        with self.assertRaises(owner.Refused):
            owner.c0test_reset_host_check(changed, replacement=True, proof=other_ticket)


if __name__ == '__main__':
    unittest.main()
