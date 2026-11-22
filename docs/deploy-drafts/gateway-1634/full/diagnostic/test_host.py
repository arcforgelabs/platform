"""Offline tests for the boundary between diagnostic source, seed, one-use route and receipt."""
import ast
import base64
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import host
from host import admit, diagnostic_seed
import yaml


class Diagnostic(unittest.TestCase):
    def test_seed_closed_contents_and_actions(self):
        nonce = 'c'*32
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            diagnostic_seed.build(work, nonce)
            self.assertEqual({p.name for p in work.iterdir()}, {'user-data','meta-data','network-config'})
            cfg = yaml.safe_load((work/'user-data').read_bytes())
            self.assertEqual(yaml.safe_load((work/'network-config').read_bytes()), {'version':2, 'ethernets':{}})
            self.assertEqual(yaml.safe_load((work/'meta-data').read_bytes()),
                             {'instance-id':'iid-1634-diagnostic-01','local-hostname':'rehearsal-1634'})
        root = '/run/admission-diagnostic-1634/'
        here = host.HERE
        expected = {root+'admission.py': diagnostic_seed.sites.instrument((here.parent/'driver/admission.py').read_bytes()),
                    root+'probe.py': (here/'probe.py').read_bytes(), root+'codes.py': (here/'codes.py').read_bytes(),
                    root+'challenge': nonce.encode()}
        for item in cfg.pop('write_files'):
            self.assertEqual(expected.pop(item.pop('path')), base64.b64decode(item.pop('content'), validate=True))
            self.assertEqual(item, {'owner':'root:root','permissions':'0600','encoding':'b64'})
        self.assertFalse(expected)
        self.assertEqual(cfg, dict(users=[], disable_root=True, ssh_pwauth=False, allow_public_ssh_keys=False,
                                   cloud_init_modules=['set_hostname','write_files'], cloud_config_modules=['runcmd'],
                                   cloud_final_modules=['scripts_user','power_state_change'],
                                   runcmd=[['/usr/bin/python3','-IB',root+'probe.py']],
                                   power_state=dict(mode='poweroff', delay='now', timeout=30)))
        with patch.object(diagnostic_seed, 'ADMISSION_SHA', '0'*64), self.assertRaises(ValueError):
            diagnostic_seed.inputs()

    def test_tag_erasure_restores_original_checker(self):
        class Erase(ast.NodeTransformer):
            def visit_Call(self,n):
                if isinstance(n.func,ast.Name) and n.func.id=='_at':
                    n.func=n.args[1]; n.args=n.args[2:]
                return self.generic_visit(n)
        tree=ast.parse(diagnostic_seed.inputs()['admission.py'])
        self.assertEqual([n.name for n in tree.body[-2:]],['_InputFailure','_at'])
        del tree.body[-2:]
        original=ast.parse((host.HERE.parent/'driver/admission.py').read_bytes())
        self.assertEqual(ast.dump(Erase().visit(tree)),ast.dump(original))

    def test_mutually_exclusive_routes(self):
        head = 'a'*40
        for diag, ref in [(True, admit.DIAGNOSTIC), (False, admit.REF)]:
            env = dict(GITHUB_EVENT_NAME='push', GITHUB_REF=ref, GITHUB_RUN_ATTEMPT='1', GITHUB_RUN_NUMBER='1',
                       RUNNER_ENVIRONMENT='github-hosted', GITHUB_REPOSITORY=admit.REPO,
                       GITHUB_REPOSITORY_ID=str(admit.REPO_ID), GITHUB_SHA=head)
            event = dict(ref=ref, created=True, deleted=False, forced=False, before='0'*40, after=head,
                         repository=dict(id=admit.REPO_ID,full_name=admit.REPO,private=True))
            admit.check(env, event, diagnostic=diag)
            with self.assertRaises(ValueError): admit.check(env, event, diagnostic=not diag)
            for field in env:
                with self.assertRaises(ValueError): admit.check(env | {field:'other'},event,diagnostic=diag)
            for field in event.keys()-{'repository'}:
                with self.assertRaises(ValueError): admit.check(env,event | {field:'other'},diagnostic=diag)
            for field in event['repository']:
                with self.assertRaises(ValueError):
                    admit.check(env,event | {'repository':event['repository'] | {field:'other'}},diagnostic=diag)
        wf = host.HERE.parents[4]/'.github/workflows/gateway-admission-diagnostic-1634-02.yml'
        route = yaml.load(wf.read_bytes(), Loader=yaml.BaseLoader)
        self.assertEqual(route['on'], {'push':{'branches':['proof/1634-admission-diagnostic-02']}})
        self.assertEqual(set(route['jobs']),{'diagnose'})
        job=route['jobs']['diagnose']
        self.assertNotIn('strategy',job); self.assertNotIn('uses',job)
        self.assertEqual(job['timeout-minutes'],'25')
        self.assertEqual([s['uses'] for s in job['steps'] if 'uses' in s],
                         ['actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1'])
        self.assertNotEqual(route['name'],'CI')  # the sole workflow_run follower watches CI
        old='refs/heads/proof/1634-admission-diagnostic-01'
        with self.assertRaises(ValueError):
            admit.check(env | {'GITHUB_REF':old},event | {'ref':old},diagnostic=True)
        self.assertEqual(route['permissions'], {'contents':'read'})

    def test_receipt_from_diagnostic_only(self):
        nonce = 'a'*32
        for reason in ('mount-policy', 'no-refusal', 'malformed'):
            with self.subTest(reason=reason), tempfile.TemporaryDirectory() as d:
                def standin(work, build, parse):
                    self.assertIs(build, diagnostic_seed.build)
                    return parse(b'PRIVATE NOISE\nADMISSION_1634_DIAG '+nonce.encode()+b' '+reason.encode()+b'\r\n', nonce)
                out = io.StringIO()
                with patch.object(host.admit, 'hosted') as gate, patch.object(host.sys, 'argv', ['host.py']), \
                     patch.object(host.job, 'boot_once', side_effect=standin) as boot, redirect_stdout(out), \
                     patch.dict(os.environ, GITHUB_SHA='b'*40, GITHUB_RUN_ID='13', RUNNER_TEMP=d), patch.object(os,'umask'):
                    if reason == 'malformed':
                        with self.assertRaises(ValueError): host.main()
                        self.assertFalse(out.getvalue())
                    else:
                        host.main()
                        self.assertEqual(json.loads(out.getvalue()), dict(schema='admission-diagnostic-v1',
                            scope='diagnostic-only', parent=host.PARENT, head='b'*40, run_id='13', attempt=1,
                            image_sha256=host.boot_tcg.IMAGE_SHA, image_signer=host.image.IMAGE_SIGNER, reason=reason))
                    gate.assert_called_once_with(diagnostic=True)
                    boot.assert_called_once()
                self.assertFalse(list(Path(d).iterdir()))
