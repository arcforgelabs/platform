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
        for name in [*MANIFEST['files'], 'tofu/customers/.terraform.lock.hcl']:
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((ROOT / name).read_bytes())
        (self.source / 'customers').mkdir()
        (self.source / 'customers/c0test.yaml').write_text(VALID)
        self.modules = self.source / 'tofu/customers/.terraform/modules/modules.json'
        self.modules.parent.mkdir(parents=True)
        dirs = {'': '.', 'gateway': '../modules/customer-gateway', 'gateway.host': '../modules/gateway-host',
                'gateway.edge': '../modules/gateway-edge', 'team_server': '../modules/team-server',
                'team_server.edge': '../modules/gateway-edge', 'team_cloud': '../modules/team-cloud',
                'team_cloud.edge': '../modules/gateway-edge'}
        self.modules.write_text(json.dumps({'Modules': [{'Key': k, 'Dir': v} for k, v in dirs.items()]}))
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

    def test_real_tofu_proves_51_and_ledger_covers_all_63(self):
        candidate, module = self.pair()
        ticket = self.prove(candidate, module)
        self.assertEqual(len(self.proof.pure['checks']), 51)
        self.assertTrue(all(c['status'] == 'pass' for c in self.proof.pure['checks']))
        self.assertEqual(len(ticket.ledger), 63)
        self.assertEqual(sum(r['proof'] == 'original-pass-exact-dependency-closure' for r in ticket.ledger), 5)
        ticket.validate(candidate)
        ticket.validate(module)
        self.assertTrue(all(c['status'] == 'unknown' for c in candidate['checks']))
        self.assertFalse(list(self.source.glob('c0test-pure-*')), 'private plans/vars cleaned after proof')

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
                ([], 0, '00000000', 0, 0, 0),
                (original[:-1], 7, '11111110', 0, 0, 0),
                (original + [{'Key': 'SECRET-KEY', 'Dir': 'SECRET-PATH'}], 9, '11111111', 1, 0, 0),
                (original + [original[0], None], 10, '11111111', 0, 1, 1),
                ({'SECRET-KEY': 'SECRET-VALUE'}, 0, '00000000', 0, 0, 0)):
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
                owner.tofu('unused', 'tofu/customers', 'plan', '-target=' + owner.C0TEST_HOST)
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
