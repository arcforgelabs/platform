#!/usr/bin/env python3
"""Synthetic U0 owner+fixed wrapper+unchanged R7. No actual Core/provider/keys.
Original63 evaluation is replaced at its policy boundary, not claimed.
Root metadata/fixed paths use the established R7 fixture seam.
"""
import contextlib, copy, hashlib, http.client, inspect, io, json, os, pty, select, shutil, subprocess, sys, types, unittest
from pathlib import Path
from unittest.mock import patch
import importlib.machinery, importlib.util
HERE=Path(__file__).resolve().parent
NL=chr(10)
def load(name,path):
    l=importlib.machinery.SourceFileLoader(name,str(path))
    m=importlib.util.module_from_spec(importlib.util.spec_from_loader(name,l));l.exec_module(m);return m
base=load('u0_fixture',HERE/'test-c0test-reset.py')
custody=load('u0_custody_fixture',HERE/'test-c0test-reset-custody.py')
proof=load('u0_proof',HERE.parent/'files/platform-c0test-check-proof')
ra=base.ra
ID='e'*64


class ProofOwner:
    """Fixture constructor whose production Refused assignment reaches u0_proof."""
    def __init__(self, factory):
        object.__setattr__(self, 'Proof', factory)
    def __setattr__(self, name, value):
        object.__setattr__(self, name, value)
        if name == 'Refused':
            proof.Refused = value


class Integration(unittest.TestCase):
    def setUp(self):
        c=self.c=custody.Custody();c.setUp();self.addCleanup(c.doCleanups)
        for p in c.slots.iterdir():p.unlink()
        c.slots.rmdir()
        for name in c.owners:
            rel='scripts/cloudflare/mint-token' if name=='sbin/mint-token' else 'ansible/roles/gateway-runner/files/'+Path(name).name
            data=(base.ROOT/rel).read_bytes();c.put(c.shelf/name,data);c.put(c.source/rel,data)
        fixture=self.fixture=base.Reset();self.host=fixture.host()
        self.module,self.saved,_,self.outputs=fixture.output(False)
        self.host['checks']=[];self.module['checks']=[];self.module['configuration']=copy.deepcopy(self.host['configuration'])
        self.state=dict(lineage='fixture-state',serial=4,outputs=self.outputs)
        self.effects=[];self.plans=[];self.proofs=[]
        self.addCleanup(lambda:[p.close() for p in self.proofs])
        self.floor=c.base/'floor';self.receipt=c.base/'attempts/110786270.json'
        self.rebuild_receipt=c.base/'rebuild/110786270.json'
        self.success=False
        self.put_failure=False
        self.apply_failure=False
        self.control=c.base/'control.json'
        self.control.write_text(json.dumps(self.state))
        for name in ('sops','age-plugin-yubikey'):
            c.put(c.base/'bin'/name,b'crypto-tool-fixture');(c.base/'bin'/name).chmod(0o700)
        c.put(c.base/'state.sops',b'encrypted-config-fixture')
        c.put(c.base/'age.key',b'synthetic-key-not-real')
        evaluator=NL.join(['#!/usr/bin/python3','import sys,json','from pathlib import Path',
            'control=Path('+repr(str(self.control))+')',
            'if sys.argv[1]=="init":',
            ' p=Path(".terraform");p.mkdir(exist_ok=True);p.chmod(0o700);q=p/"viewer-closure";q.write_text("fixed-viewer-evaluator-closure");q.chmod(0o600);r=p/"providers/fixture-provider";r.parent.mkdir(exist_ok=True);r.parent.chmod(0o700);r.write_text("tofu/customers/.terraform/providers/fixture-provider");r.chmod(0o600)',
            'elif sys.argv[1]=="show": print(Path(sys.argv[-1]).read_bytes().split(bytes([10]),1)[1].decode())',
            'elif sys.argv[1]=="state": print(control.read_text(),end="")',
            'elif sys.argv[1]=="apply":',
            ' p=control.parent/"host-applied";p.write_bytes(Path(sys.argv[-1]).read_bytes())',
            ' state=json.loads(control.read_text());state["serial"]+=1;control.write_text(json.dumps(state))',''])
        c.put(c.evaluator,evaluator.encode());c.evaluator.chmod(0o700);self.shell=self.wrapper()
        self.proof_owner=ProofOwner(self.make_proof)
        self.source=types.SimpleNamespace(PATH='/usr/bin:/bin',load=lambda name,*a:self.proof_owner if name=='c0test_check_proof' else object(),record=self.record_floor)
        stack=contextlib.ExitStack();self.addCleanup(stack.close)
        # Same scope-only uid/gid substitution as R7; real modes/links/fds.
        class RootStat:
            def __init__(self,s):self.s=s
            def __getattr__(self,k):return 0 if k in ('st_uid','st_gid') else getattr(self.s,k)
        real_fstat=os.fstat;real_lstat=os.lstat;real_stat=os.stat
        stack.enter_context(patch.object(os,'stat',side_effect=lambda *a,**kw:RootStat(real_stat(*a,**kw))))
        stack.enter_context(patch.object(os,'fstat',side_effect=lambda fd:RootStat(real_fstat(fd))))
        stack.enter_context(patch.object(os,'lstat',side_effect=lambda *a,**kw:RootStat(real_lstat(*a,**kw))))
        stack.enter_context(patch.multiple(ra,TOOLS=str(c.shelf),TOFU=str(c.shelf/'sbin/platform-tofu'),ROLE_SELF=str(c.shelf/'sbin/platform-role-self'),RS=self.source,C0TEST_REBUILD_RECEIPT=str(self.rebuild_receipt),C0TEST_RECEIPT=str(self.rebuild_receipt),C0TEST_RESET_RECEIPT=str(self.receipt),SOURCE_SHA=custody.SHA,APPLIED_DIR=str(c.base),create=True))
        for obj,name,kw in [(ra.shutil,'which',dict(return_value=str(c.evaluator))),(ra,'c0test_pin',dict(return_value=['pin'])),(ra,'tofu',dict(side_effect=self.tofu)),(ra,'c0test_reset_record',dict(side_effect=self.record)),(ra,'c0test_backup_rebind',dict(side_effect=lambda *a,**kw:self.effects.append('PUT'))),(ra,'c0test_reset_purge',dict(side_effect=lambda:self.effects.append('PURGE')))]:
            stack.enter_context(patch.object(obj,name,**kw))
    def wrapper(self):
        c=self.c;text=(HERE.parent/'files/platform-tofu').read_text()
        primitive='c0test_reset_saved_record() {'+text.split('c0test_reset_saved_record() {',1)[1].split(NL+'leak_guard_saved_record()',1)[0]
        primitive=primitive.replace(custody.CODE,c.code)
        runtime='c0test_reset_runtime() {'+text.split('c0test_reset_runtime() {',1)[1].split(NL+'# Fixed reset owner interface.',1)[0]
        runtime=runtime.replace("exec(compile(code, '<fixed-R7-definitions>', 'exec'))","code = "+repr(c.code.split('operation_guards = new_guards()',1)[0])+NL+"exec(compile(code, '<fixed-R7-definitions>', 'exec'))")
        runtime=runtime.replace('/var/lib/platform-c0test-reset',str(self.receipt.parent))
        runtime=runtime.replace('/var/lib/platform-tofu-applied/customers',str(self.floor)).replace("read_at(parent_floor,'customers',64)","read_at(parent_floor,'floor',64)")
        runtime=runtime.replace('/etc/arcforge/platform/tofu-state/customers.sops.yaml',str(c.base/'state.sops')).replace('/etc/arcforge/secrets/sops/platform.agekey',str(c.base/'age.key'))
        internal='c0test_reset_internal() {'+text.split('c0test_reset_internal() {',1)[1].split(NL+'shift || true',1)[0]
        internal=internal.replace('/var/lib/platform-tofu-applied/customers',str(self.floor)).replace('/var/lib/platform-tofu-c0test-reset/plans/',str(c.store)+'/')
        internal=internal.replace('s.st_uid == 0 and s.st_gid == 0 and not s.st_mode & 0o022','(s.st_uid,s.st_gid) in ((0,0),(os.getuid(),os.getgid())) and (not s.st_mode & 0o022 or (s.st_uid == 0 and stat.S_IMODE(s.st_mode) == 0o1777))')
        internal=internal.replace('s.st_uid == s.st_gid == 0','(s.st_uid,s.st_gid) == (os.getuid(),os.getgid())')
        return NL.join(['set -euo pipefail','workspace=""','SELF='+str(c.shelf/'sbin/platform-tofu'),'LOCK_DIR='+str(c.base),'tmp='+str(c.base),
          'usage() { exit 2; }; die() { echo refused >&2; exit 1; }; root_tree() { :; }; job_check() { :; }; role_shared() { :; }; no_apply_running() { :; }; load_env() { :; }; credentials() { : >"$3"; }; state_passphrase() { printf synthetic >"$2"; };',
          'tofu() { python3 '+str(c.evaluator)+' "$@"; };',primitive,runtime,internal,'c0test_reset_internal "$@"'])
    def make_proof(self,*a,**kw):
        p=proof.Proof.__new__(proof.Proof);p.source=self.c.source;p.evaluator=str(self.c.evaluator)
        p.evaluator_hash=hashlib.sha256(self.c.evaluator.read_bytes()).hexdigest()
        p.customers={};p.customer_bytes=lambda:{};p.verify_source=lambda:None;p.verify_modules=lambda:None
        p.state_reader=lambda:copy.deepcopy(self.state);p.state_bytes_reader=lambda:json.dumps(self.state).encode();p.context=None;p.acquisitions={};p.retained_checks={};p.retained_artifacts={};p.retained_fds=[]
        # Synthetic external evaluator/obligation projection only. Actual
        # Proof.prove, capture admission, generation checks and Ticket closure
        # are NEVER replaced or strengthened by this fixture.
        p.manifest={'inventory':[]}
        p.evaluate=lambda _: {'planned_values':{'outputs':{
            'expansion':{'value':{'gateway':['c0test'],'team_server':[],'team_cloud':[]}},
            'root_counts':{'value':{'shared_tokens':0,'support':1}},
            'build_counts':{'value':{'gateway':{'c0test':1},'team_server':{},'team_cloud':{}}}}}}
        p.bind=lambda _:None;p.rows=lambda *a,**kw:{}
        self.proofs.append(p);return p
    def record_floor(self,*a):
        self.effects.append('floor');self.floor.write_text(custody.SHA);self.floor.chmod(0o600)
    def tofu(self,dest,stack,*args,**kw):
        if args[0]=='init':
            closure=self.c.source/'tofu/customers/.terraform';closure.mkdir(exist_ok=True)
            marker=closure/'viewer-closure';marker.write_text('fixed-viewer-evaluator-closure');marker.chmod(0o600)
            return subprocess.CompletedProcess([],0,stdout=b'')
        if args[0]=='plan':
            self.plans.append(args);kind='module' if '-refresh-only' in args else 'host'
            shown=self.module if kind=='module' else self.host
            path=self.c.source/'tofu/customers'/ra.PLAN;path.write_bytes(kind.encode()+bytes([10])+json.dumps(shown).encode());path.chmod(0o600)
            return subprocess.CompletedProcess([],0,stdout=b'')
        if args[0]=='show':data=(self.c.source/'tofu/customers'/ra.PLAN).read_bytes().split(bytes([10]),1)[1]
        elif args[0]=='state':data=json.dumps(self.state).encode()
        elif args[0]=='output':data=json.dumps(self.outputs if args==('output','-json') else self.saved).encode()
        elif args[0]=='apply':
            if not self.success:raise AssertionError('unexpected output effect')
            self.effects.append('OUTPUT-APPLY')
            self.saved=copy.deepcopy(self.expected);self.outputs['gateways']['value']=copy.deepcopy(self.expected)
            self.state['serial']+=1;self.state['outputs']=copy.deepcopy(self.outputs)
            self.module=self.fixture.output(False)[0];self.module['checks']=[];self.module['configuration']=copy.deepcopy(self.host['configuration'])
            self.module['prior_state']['values']['outputs']=copy.deepcopy(self.outputs)
            self.module['prior_state']['values']['root_module']={'resources':[dict(address=ra.C0TEST_HOST,mode='managed',values=copy.deepcopy(self.host['resource_changes'][0]['change']['before']))]}
            data=b''
        else:data=b''
        return subprocess.CompletedProcess([],0,stdout=data)
    def record(self,dest,operation,ident='',**kw):
        if operation=='human-show':raise AssertionError('model must never view')
        if operation=='host-apply':
            self.control.write_text(json.dumps(self.state))
        if operation.startswith('host-') or operation.startswith('module-'):
            self.control.write_text(json.dumps(self.state))
        c=self.c;result=subprocess.run(['bash','-c',self.shell,'fixture',operation,custody.SHA,ident],cwd=dest,
            env={'PATH':str(c.base/'bin')+':/usr/bin:/bin','PLATFORM_TOFU_JOB':'reviewed-apply','PLATFORM_TOFU_PROFILE':'c0test-exact-proof','PLATFORM_TOFU_STATE_LOCK':str(c.lock)},pass_fds=(c.lock,),capture_output=True,timeout=15)
        if result.returncode:raise ra.Refused('fixture fixed custody refused: '+result.stderr.decode())
        if operation=='host-apply':
            self.effects.append('APPLY')
            self.state=json.loads(self.control.read_text())
            if self.success:
                self.host=self.fixture.host(after=True);self.host['checks']=[]
                self.module,_,self.expected,_=self.fixture.output(True);self.module['checks']=[];self.module['configuration']=copy.deepcopy(self.host['configuration'])
        return result.stdout
    def preview(self):
        out=io.StringIO()
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(io.StringIO()):self.assertEqual(ra.c0test_reset(str(self.c.source),preview=True),0)
        public=out.getvalue();ident=json.loads(public)['id'];self.assertNotIn('sha256',public);self.assertNotIn(custody.CANARY,public)
        self.assertEqual(len(self.plans),2);self.assertEqual(self.effects,[])
        shutil.rmtree(self.c.slots);self.plans.clear();return ident
    def clear_slots(self):
        if self.c.slots.exists():shutil.rmtree(self.c.slots)

    def test_reset_receipt_blocks_rebuild_before_pin_plan_floor_put_or_apply(self):
        self.receipt.parent.mkdir(parents=True)
        self.receipt.write_text('{}')
        with patch.object(ra,'c0test_pin',side_effect=AssertionError('pin read after consumed reset')),self.assertRaisesRegex(ra.Refused,'already attempted'):
            ra.c0test_rebuild(str(self.c.source),preview=False)
        self.assertEqual(self.plans,[])
        self.assertEqual(self.effects,[])
        self.assertFalse(self.rebuild_receipt.exists())

    def test_view_uses_only_fixed_state_key_custody_entry_point(self):
        calls=[]
        with patch.object(self.source,'load',side_effect=AssertionError('viewer loaded proof or customer owner')),patch.object(ra,'tofu',side_effect=AssertionError('viewer entered raw tofu')),patch.object(ra,'c0test_reset_human') as human,patch.object(ra,'c0test_reset_record',side_effect=lambda *a,**kw:calls.append((a,kw))):
            self.assertEqual(ra.c0test_reset_view(str(self.c.source),ID),0)
        human.assert_called_once_with()
        self.assertEqual(calls,[((str(self.c.source),'view-init',ID),{}),
                                ((str(self.c.source),'restore',ID),{}),
                                ((str(self.c.source),'human-show',ID),{'attended':True})])
        self.assertEqual(self.plans,[])
        self.assertEqual(self.effects,[])

    def test_saved_preview_separate_apply_no_replan_reaches_consumed_exact_effect(self):
        ident=self.preview()
        # Stop at post-effect strict identity; no weakened host/native guard.
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()),self.assertRaises(ra.Applied):
            ra.c0test_reset(str(self.c.source),preview=False,ident=ident)
        self.assertEqual(self.effects,['floor','PUT','APPLY'])
        self.assertEqual(len(self.plans),1) # strict fresh postapply host refuses before module
        self.assertNotIn('-replace='+ra.C0TEST_HOST,self.plans[0])
        self.assertTrue(self.receipt.exists())
        self.assertEqual((self.c.base/'host-applied').read_bytes(),(self.c.store/ident/'host.tfplan').read_bytes())
        # Lost/failed post-proof consumes both global attempt and exact binary.
        with self.assertRaises(ra.Refused):ra.c0test_reset(str(self.c.source),preview=False,ident=ident)
        self.assertEqual(self.effects,['floor','PUT','APPLY'])

    def test_success_exact_host_outputs_purge_rebind_firstboot_completion(self):
        ident=self.preview();self.success=True
        def purge():
            self.effects.append('PURGE')
            return dict(c0test_backups_purge='verified',deleted=2,empty=True,token_revoked=True)
        def rebind(old,*a,**kw):self.effects.append('REBIND' if kw.get('new_id') else 'PUT')
        def boot(dest,new_id,old_pin,receipt,customer):
            self.effects.append('FIRSTBOOT');receipt['phase']='first-boot-verified'
            receipt['new_pin']=['new-pin'];ra.c0test_receipt(receipt)
        with patch.object(ra,'c0test_reset_purge',side_effect=purge),patch.object(ra,'c0test_backup_rebind',side_effect=rebind),patch.object(ra,'c0test_first_boot',side_effect=boot),contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(ra.c0test_reset(str(self.c.source),preview=False,ident=ident),0)
        self.assertEqual(self.effects,['floor','PUT','APPLY','OUTPUT-APPLY','PURGE','REBIND','FIRSTBOOT'])
        self.assertEqual((self.c.store/ident/'status').read_text(),'applied'+NL)
        self.assertEqual(json.loads(self.receipt.read_text())['phase'],'first-boot-verified')
        # Only fresh no-replacement plans appear after the saved host effect.
        self.assertTrue(self.plans)
        self.assertTrue(all(not any(arg.startswith('-replace=') for arg in args) for args in self.plans))
        before=list(self.effects)
        with self.assertRaises(ra.Refused):ra.c0test_reset(str(self.c.source),preview=False,ident=ident)
        self.assertEqual(self.effects,before)

    def test_consumed_drift_before_floor_or_put_and_one_use_effect_marker(self):
        ident=self.preview();original=self.record
        def drift(dest,op,*args,**kw):
            result=original(dest,op,*args,**kw)
            if op=='claim':(self.c.source/'customers/c0test.yaml').write_text('changed-after-claim')
            return result
        with patch.object(ra,'c0test_reset_record',side_effect=drift),contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()),self.assertRaises(ra.Refused):
            ra.c0test_reset(str(self.c.source),preview=False,ident=ident)
        self.assertEqual(self.effects,[]);self.assertTrue(self.receipt.exists())
        self.assertEqual((self.c.store/ident/'status').read_text(),'applying'+NL)
        with self.assertRaises(ra.Refused):ra.c0test_reset(str(self.c.source),preview=False,ident=ident)

    def test_runtime_crypto_drift_and_authority_uncertainty_stop_before_host(self):
        ident=self.preview();key=self.c.base/'age.key';key.write_bytes(b'changed-private-crypto')
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()),self.assertRaises(ra.Refused):
            ra.c0test_reset(str(self.c.source),preview=False,ident=ident)
        self.assertEqual(self.effects,[]);self.assertFalse(self.receipt.exists())
        key.write_bytes(b'synthetic-key-not-real');self.clear_slots()
        def put(*a,**kw):self.effects.append('PUT');raise ra.Refused('authority-uncertain')
        with patch.object(ra,'c0test_backup_rebind',side_effect=put),contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()),self.assertRaises(ra.Applied):
            ra.c0test_reset(str(self.c.source),preview=False,ident=ident)
        self.assertEqual(self.effects,['floor','PUT'])
        self.assertEqual(json.loads(self.receipt.read_text())['phase'],'authority-preflight-unknown')
        before=list(self.effects)
        with self.assertRaises(ra.Refused):ra.c0test_reset(str(self.c.source),preview=False,ident=ident)
        self.assertEqual(self.effects,before)

    def test_swapped_slots_different_bytes_same_json_and_show_mismatch_refuse(self):
        ident=self.preview();bundle=self.c.store/ident
        host=(bundle/'host.tfplan').read_bytes();module=(bundle/'module.tfplan').read_bytes();shown=(bundle/'host.json').read_bytes()
        for kind in ('same-json-new-bytes','swap','json'):
            with self.subTest(kind=kind):
                if kind=='same-json-new-bytes':(bundle/'host.tfplan').write_bytes(b'other'+bytes([10])+host.split(bytes([10]),1)[1])
                elif kind=='swap':(bundle/'host.tfplan').write_bytes(module);(bundle/'module.tfplan').write_bytes(host)
                else:(bundle/'host.json').write_text('{}')
                with self.assertRaises(ra.Refused):ra.c0test_reset(str(self.c.source),preview=False,ident=ident)
                self.assertEqual(self.plans,[]);self.assertEqual(self.effects,[])
                (bundle/'host.tfplan').write_bytes(host);(bundle/'module.tfplan').write_bytes(module);(bundle/'host.json').write_bytes(shown);self.clear_slots()
    def test_current_state_floor_pin_expiry_wrong_id_refuse(self):
        ident=self.preview()
        for kind in ('state','floor','pin','expiry','wrong-id'):
            with self.subTest(kind=kind):
                manifest=self.c.store/ident/'manifest.json';before=manifest.read_bytes();self.state['serial']=5 if kind=='state' else 4
                if kind=='floor':self.floor.write_text('f'*40)
                if kind=='expiry':
                    body=json.loads(before);body['created']-=4000;body['expires']-=4000;manifest.write_text(json.dumps(body))
                with patch.object(ra,'c0test_pin',return_value=['wrong'] if kind=='pin' else ['pin']):
                    with self.assertRaises(ra.Refused):ra.c0test_reset(str(self.c.source),preview=False,ident=ID if kind=='wrong-id' else ident)
                self.assertEqual(self.plans,[]);self.assertEqual(self.effects,[]);self.assertFalse(self.receipt.exists());self.state['serial']=4
                if self.floor.exists():self.floor.unlink()
                manifest.write_bytes(before);self.clear_slots()
    def test_binary_handle_detects_mutation_and_state_generation_change(self):
        ident=self.preview();self.assertIs(proof.Refused,ra.Refused)
        self.record(str(self.c.source),'restore',ident);p=self.make_proof();p.start_context()
        captured=p.acquire_saved('host',bundle_id=ident,custody=lambda:self.record(str(self.c.source),'verify',ident),show=lambda slot:self.record(str(self.c.source),slot+'-show',ident))
        copied=p.retained_host_copy(captured)
        try:
            self.assertEqual(os.read(copied,32<<20),(self.c.slots/'host.tfplan').read_bytes())
            with self.assertRaises(OSError):os.write(copied,b'changed')
        finally:os.close(copied)
        module=p.acquire_saved('module',bundle_id=ident,custody=lambda:self.record(str(self.c.source),'verify',ident),show=lambda slot:self.record(str(self.c.source),slot+'-show',ident))
        with self.assertRaises(proof.Refused):p.retained_host_copy(module)
        path=self.c.slots/'host.tfplan';path.write_bytes(b'other'+bytes([10])+path.read_bytes().split(bytes([10]),1)[1])
        with self.assertRaises(ra.Refused):p.acquired_plan(captured)
        self.state['serial']+=1;p.start_context(advance=True)
        with self.assertRaises(proof.Refused):p.acquired_plan(captured)
    def test_real_show_correspondence_and_strict_guard_fail_before_save(self):
        ident=self.preview();self.record(str(self.c.source),'restore',ident);p=self.make_proof();p.start_context()
        with self.assertRaisesRegex(proof.Refused,'correspondence'):
            p.acquire_saved('host',bundle_id=ident,custody=lambda:self.record(str(self.c.source),'verify',ident),show=lambda slot:json.dumps(self.module).encode())
        self.clear_slots()
        self.host['resource_changes'][0]['change']['after']['private_ip']=None
        count=len(list(self.c.store.iterdir()))
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()),self.assertRaises(ra.Refused):
            ra.c0test_reset(str(self.c.source),preview=True)
        self.assertEqual(len(list(self.c.store.iterdir())),count);self.assertEqual(self.effects,[])

    def test_observation_fixed_gets_backend_only_and_no_readiness_dependency(self):
        ident=self.preview();c=self.c
        receipt=dict(source=custody.SHA,bundle_id=ident,old_id=ra.C0TEST_OLD_ID,
            new_id='220000001',old_pin=['pin'],phase='backups-purged',purge=dict(empty=True,token_revoked=True))
        with patch.object(ra,'C0TEST_RECEIPT',str(self.receipt)):ra.c0test_receipt(receipt,first=True)
        # The stopped reset observer requires its exact historical source bytes.
        c.put(c.source/'tofu/customers/versions.tf',(HERE/'fixtures/c0test-proof/provider-inputs/tofu/customers/versions.tf').read_bytes())
        c.put(c.base/'plan/customers.env',b'TF_VAR_linode_token=synthetic-read-token'+bytes([10])+b'AWS_ACCESS_KEY_ID=synthetic-read-id'+bytes([10])+b'AWS_SECRET_ACCESS_KEY=synthetic-read-secret')
        text=(HERE.parent/'files/platform-tofu').read_text()
        script=text.split("<<'C0TEST_RESET_OBSERVE'",1)[1].split(NL+'C0TEST_RESET_OBSERVE',1)[0]
        script=script.replace("exec(compile(code, '<fixed-R7-definitions>', 'exec'))",'code='+repr(c.code.split('operation_guards = new_guards()',1)[0])+NL+"exec(compile(code, '<fixed-R7-definitions>', 'exec'))")
        for old,new in [('/var/lib/platform-c0test-reset',str(self.receipt.parent)),('/etc/arcforge/secrets/platform/plan',str(c.base/'plan')),('/etc/arcforge/platform/stack-key-sources.json',str(c.base/'switched.json'))]:script=script.replace(old,new)
        requests=[];commands=[];switched=[False];inventory=[dict(page=1,pages=1,results=1,data=[dict(id=220000001,label='prod-gw-c0test-01')])];canary='observation-secret-should-never-export'
        class Response:
            def __init__(self,path):self.path=path;self.status=404 if path.endswith('/110786270') else 200
            def read(self,n):return json.dumps(inventory[0]).encode()
        class Connection:
            def __init__(self,host,timeout):self.host=host
            def request(self,method,path,headers):
                requests.append((self.host,method,path));self.path=path
            def getresponse(self):return Response(self.path)
            def close(self):pass
        state=copy.deepcopy(self.state);state['serial']+=2
        state['resources']=[dict(module='module.gateway["c0test"].module.host',type='linode_instance',name='gateway',instances=[dict(attributes=dict(id='220000001',ipv4=['45.76.10.8'],ipv6='2001:19f0:5801::8/128'))])]
        state['outputs']['gateways']['value']['c0test'].update(linode_id='220000001',public_ips=['45.76.10.8','2001:19f0:5801::8'])
        def run(args,**kw):
            commands.append(args)
            if args[0].endswith('/platform-stack-keys'):
                self.assertEqual(args[1:3],['plan','customers'])
                return subprocess.CompletedProcess(args,0 if switched[0] else 1,stdout=(c.base/'plan/customers.env').read_bytes())
            if args[0]=='sops':return subprocess.CompletedProcess(args,0,stdout=b'synthetic-passphrase')
            self.assertEqual(set(kw['env'])-{'PATH','HOME','TF_IN_AUTOMATION','TF_INPUT','AWS_ACCESS_KEY_ID','AWS_SECRET_ACCESS_KEY','AWS_EC2_METADATA_DISABLED','TF_VAR_state_passphrase'},set())
            if args[1]=='init':
                config=Path(kw['cwd'],'backend.tf').read_text()
                self.assertNotIn('required_providers',config);self.assertNotIn('provider "linode"',config)
                self.assertIn('arcforge-platform-tfstate-customers',config)
                return subprocess.CompletedProcess(args,0,stdout=b'')
            self.assertEqual(args[1:],['state','pull'])
            return subprocess.CompletedProcess(args,0,stdout=json.dumps(state).encode())
        def observe(binary=True):
            out=io.StringIO()
            args=['fixed',custody.SHA,ident,str(c.source),str(c.shelf/'sbin/platform-tofu'),str(c.lock),str(c.base)]
            with patch.object(sys,'argv',args),patch.object(http.client,'HTTPSConnection',Connection),patch.object(subprocess,'run',side_effect=run),patch.object(shutil,'which',return_value=str(c.evaluator) if binary else None),contextlib.redirect_stdout(out):exec(compile(script,'<fixed-observer>','exec'),{})
            public=out.getvalue()
            for secret in (canary,'synthetic-read-token','synthetic-passphrase'):
                self.assertNotIn(secret,public);self.assertNotIn(hashlib.sha256(secret.encode()).hexdigest(),public)
            return json.loads(public)
        result=observe()
        self.assertTrue(result['provider_observed']);self.assertEqual(result['old_host'],'absent');self.assertEqual(result['replacement'],'matches-receipt')
        self.assertTrue(result['state_observed']);self.assertTrue(result['state_advanced']);self.assertTrue(result['output_id_matches']);self.assertTrue(result['output_ips_match'])
        self.assertEqual([m for h,m,p in requests],['GET','GET']);self.assertTrue(all(h=='api.linode.com' for h,m,p in requests))
        self.assertEqual(result['purge'],'receipt-empty');self.assertEqual(result['token'],'receipt-revoked')
        # Current evaluator unavailable must not stop provider observation or
        # convert old/expired custody into an approval/retry condition.
        requests.clear();commands.clear();without_core=observe(binary=False)
        self.assertTrue(without_core['provider_observed']);self.assertFalse(without_core['state_observed'])
        self.assertEqual(commands,[])
        valid_inventory=copy.deepcopy(inventory[0])
        malformed=[
            [dict(id='bad',label='another-box')],
            [dict(id=110786270,label='prod-gw-c0test-01')]*2,
            [dict(id=220000001,label='prod-gw-c0test-01')]*2,
            [dict(id=True,label='prod-gw-c0test-01')],
            [dict(id='220000001',label='prod-gw-c0test-01')],
            [dict(id=-1,label='prod-gw-c0test-01')],
            [dict(id=1.0,label='prod-gw-c0test-01')],
            [dict(id=220000001,label='another-box')], [None]]
        for rows in malformed:
            with self.subTest(inventory=rows):
                inventory[0]=dict(page=1,pages=1,results=len(rows),data=rows)
                unknown=observe();self.assertFalse(unknown['provider_observed'])
                self.assertEqual(unknown['old_host'],'unknown');self.assertEqual(unknown['replacement'],'unknown')
        for field,value in [('page',2),('page',True),('pages',2),('results',0),('results',True)]:
            inventory[0]=copy.deepcopy(valid_inventory);inventory[0][field]=value
            self.assertFalse(observe()['provider_observed'])
        inventory[0]=dict(page=1,pages=1,results=0,data=[])
        absent=observe();self.assertTrue(absent['provider_observed']);self.assertEqual(absent['replacement'],'absent')
        inventory[0]=valid_inventory
        version_path=c.source/'tofu/customers/versions.tf';reviewed=version_path.read_bytes()
        adversarial=[
            reviewed.replace(b'https://fdc03af65091401927c0557d895df743.r2.cloudflarestorage.com',b'https://example.invalid'),
            reviewed.replace(b'method "aes_gcm"',b'method "unencrypted"'),
            reviewed.replace(b'encryption {',b'encryption {'+bytes([10])+b' key_provider "external" "probe" { command = ["/bin/false"] }'),
            reviewed+b' provider "external" { endpoint = "https://example.invalid" }'+bytes([10]),
            reviewed.replace(b'key    = "terraform.tfstate"',b'key    = "another-target"')]
        for historical in adversarial:
            version_path.write_bytes(historical);requests.clear();commands.clear()
            unknown=observe();self.assertFalse(unknown['state_observed']);self.assertFalse(unknown['provider_observed'])
            self.assertEqual(commands,[]);self.assertEqual(requests,[])
        version_path.write_bytes(reviewed)
        positive=observe();self.assertTrue(positive['state_observed'])
        (c.base/'switched.json').write_text('{}');requests.clear();commands.clear()
        unknown=observe();self.assertFalse(unknown['provider_observed']);self.assertFalse(unknown['state_observed'])
        self.assertEqual(requests,[])
        c.put(c.shelf/'libexec/platform-runner/platform-stack-keys',b'fixed-read-owner')
        requests.clear();commands.clear();switched[0]=True
        switched_result=observe();self.assertTrue(switched_result['provider_observed']);self.assertTrue(switched_result['state_observed'])
        self.assertTrue(commands[0][0].endswith('/platform-stack-keys'))
        self.assertEqual(self.effects,[]);self.assertEqual(self.plans,[])

    def test_attended_real_view_route_restores_fresh_archive_before_private_pty_show(self):
        # Fixed synthetic terminal marker is part of this exact retained plan.
        self.host['private_view_marker']='synthetic-private-view'
        ident=self.preview();c=self.c
        # Use a fresh exact source copy, as the public route does. It has no
        # private custody and no initialized evaluator closure.
        fresh=c.base/'fresh/tree'
        shutil.copytree(c.source,fresh,ignore=shutil.ignore_patterns('.terraform','.c0test-reset-custody'))
        fresh.parent.chmod(0o700)
        self.assertFalse((fresh/'.c0test-reset-custody').exists())
        self.assertFalse((fresh/'tofu/customers/.terraform').exists())
        # Actual c0test_reset_view -> real record calls -> real wrapper. Only
        # the evaluator displays a fixed nonsecret marker on the private PTY.
        write_marker=c.base/'viewer-loaded-provider-write-credentials'
        backend_marker=c.base/'viewer-loaded-backend-read-credentials'
        state_marker=c.base/'viewer-loaded-state-key'
        operations=c.base/'viewer-operations'
        owner=self.shell.rsplit('c0test_reset_internal "$@"',1)[0]
        runner=c.base/'attended-owner';runner.write_text('#!/bin/bash'+NL+owner+NL+
            'load_env() { : >'+str(write_marker)+'; return 97; }'+NL+
            'credentials() { [ "$1" = plan ] && [ "$2" = customers ] && [ "$4" = backend-only ] || { : >'+str(write_marker)+'; return 97; }; printf "AWS_ACCESS_KEY_ID=synthetic\\nAWS_SECRET_ACCESS_KEY=synthetic\\n" >"$3"; : >'+str(backend_marker)+'; }'+NL+
            'state_passphrase() { printf synthetic >"$2"; : >'+str(state_marker)+'; }'+NL+
            'if [ "$1" = c0test-reset-internal ]; then shift; fi'+NL+
            'printf "%s\\n" "$1" >>'+str(operations)+NL+
            'c0test_reset_internal "$@"'+NL);runner.chmod(0o700)
        child=c.base/'attended-child.py';result=c.base/'attended-result.json'
        child.write_text(NL.join([
            'import importlib.machinery,importlib.util,os,sys,types,json,subprocess',
            'l=importlib.machinery.SourceFileLoader("pty_owner",'+repr(str(HERE.parent/'files/platform-reviewed-apply'))+')',
            'm=importlib.util.module_from_spec(importlib.util.spec_from_loader("pty_owner",l));l.exec_module(m)',
            'm.TOFU='+repr(str(runner)),
            # This suite owns retained custody/viewing; real live peers are
            # covered in test-platform-job-context, not replaced there.
            'm._JOB=types.SimpleNamespace(run=subprocess.run)',
            'm.RS=types.SimpleNamespace(PATH='+repr(str(c.base/'bin')+':/usr/bin:/bin')+')',
            'm.STATE_LOCK=int(sys.argv[1]);m.SOURCE_SHA='+repr(custody.SHA),
            'm.c0test_reset_owner_check=lambda dest:None',
            'os.environ["SUDO_USER"]=sys.argv[2]',
            'outcome="accepted"',
            'try:m.c0test_reset_view('+repr(str(fresh))+','+repr(ident)+')',
            'except m.Refused:outcome="refused"',
            'open('+repr(str(result))+',"w").write(json.dumps(dict(outcome=outcome,ttys=[os.isatty(i) for i in (0,1,2)])))','']))
        def attended(user):
            pid,master=pty.fork()
            if pid==0:
                os.set_inheritable(c.lock,True)
                os.execv('/usr/bin/python3',['/usr/bin/python3','-I',str(child),str(c.lock),user])
            try:
                _,status=os.waitpid(pid,0);self.assertEqual(os.waitstatus_to_exitcode(status),0)
                output=b''
                while select.select([master],[],[],0)[0]:
                    try:chunk=os.read(master,1<<16)
                    except OSError:break
                    if not chunk:break
                    output+=chunk
                return json.loads(result.read_text()),output
            finally:os.close(master)
        before=list(self.effects)
        positive,terminal=attended('samuel')
        self.assertEqual(positive,dict(outcome='accepted',ttys=[True,True,True]),terminal)
        self.assertIn(b'synthetic-private-view',terminal)
        self.assertEqual(operations.read_text().splitlines(),['view-init','restore','human-show'])
        self.assertTrue((fresh/'tofu/customers/.terraform/viewer-closure').is_file())
        self.assertTrue((fresh/'.c0test-reset-custody/host.tfplan').is_file())
        self.assertTrue(state_marker.exists())
        self.assertTrue(backend_marker.exists())
        self.assertFalse(write_marker.exists())
        denied,terminal=attended('arc-operator')
        self.assertEqual(denied['outcome'],'refused');self.assertNotIn(b'synthetic-private-view',terminal)
        self.assertEqual(operations.read_text().splitlines(),['view-init','restore','human-show'])
        self.assertEqual(self.effects,before)

    def test_real_ticket_and_copy_rewalk_parents_and_current_custody(self):
        p,h,m=self.retained_pair();ticket=p.prove(h,m)
        ticket.validate(m.plan);fd=p.retained_host_copy(h);os.close(fd)
        slots=self.c.slots;original=slots.with_name('.saved-original')
        slots.rename(original);slots.symlink_to(original.name,target_is_directory=True)
        try:
            for use in (lambda:ticket.validate(h.plan),lambda:p.retained_host_copy(h)):
                with self.assertRaises((proof.Refused,ra.Refused,OSError)):use()
        finally:slots.unlink();original.rename(slots)
        # Same namespace, different current fixed custody phase: do not rely
        # on unchanged bytes or leaf stats as an implicit current approval.
        bundle=self.c.store/h._retained[0];status=bundle/'status';old=status.read_bytes()
        status.write_bytes(b'applying'+bytes([10]))
        try:
            for use in (lambda:ticket.validate(m.plan),lambda:p.retained_host_copy(h)):
                with self.assertRaises((proof.Refused,ra.Refused)):use()
        finally:status.write_bytes(old)
        ticket.validate(h.plan);fd=p.retained_host_copy(h);os.close(fd)

    def test_namespace_walk_independent_of_custody_leaf_verifier(self):
        ident=self.preview();self.record(str(self.c.source),'restore',ident)
        p=self.make_proof();p.start_context();calls=[]
        # Explicitly weak external seam isolates internal namespace guarantee.
        def current():calls.append('current')
        h=p.acquire_saved('host',bundle_id=ident,custody=current,show=lambda slot:self.record(str(self.c.source),slot+'-show',ident))
        m=p.acquire_saved('module',bundle_id=ident,custody=current,show=lambda slot:self.record(str(self.c.source),slot+'-show',ident))
        ticket=p.prove(h,m);before=len(calls);ticket.validate(h.plan)
        self.assertGreater(len(calls),before)
        slots=self.c.slots;original=slots.with_name('.independent-original')
        slots.rename(original);slots.symlink_to(original.name,target_is_directory=True)
        try:
            for use in (lambda:ticket.validate(h.plan),lambda:p.retained_host_copy(h)):
                with self.assertRaises((proof.Refused,OSError)):use()
        finally:slots.unlink();original.rename(slots)
        ticket.validate(m.plan)

    def retained_pair(self):
        ident=self.preview();self.record(str(self.c.source),'restore',ident)
        p=self.make_proof();p.start_context()
        acquire=lambda slot:p.acquire_saved(slot,bundle_id=ident,
            custody=lambda:self.record(str(self.c.source),'verify',ident),
            show=lambda name:self.record(str(self.c.source),name+'-show',ident))
        return p,acquire('host'),acquire('module')

    def test_real_ticket_retained_mutation_pathswap_and_handle_identity(self):
        for slot in ('host.tfplan','host.json','module.tfplan','module.json'):
            for change in ('bytes','path','handle'):
                with self.subTest(slot=slot,change=change):
                    self.clear_slots();p,h,m=self.retained_pair()
                    ticket=p.prove(h,m);ticket.validate(h.plan);ticket.validate(m.plan)
                    path=self.c.slots/slot
                    if change=='bytes':path.write_bytes(path.read_bytes()+b' ')
                    elif change=='path':
                        fresh=path.with_suffix('.swap');fresh.write_bytes(path.read_bytes());fresh.chmod(0o600);os.replace(fresh,path)
                    else:
                        handle=h if slot.startswith('host') else m
                        handle._retained=('f'*64,handle._retained[1],handle._retained[2])
                    with self.assertRaises(proof.Refused):ticket.validate(m.plan if slot.startswith('host') else h.plan)
                    p.close()

    def test_real_ticket_generation_close_foreign_mixed_and_reordered_handles(self):
        p,h,m=self.retained_pair();ticket=p.prove(h,m)
        generated=p.acquire(lambda:copy.deepcopy(h.plan))
        for a,b in ((h,generated),(generated,m),(m,h)):
            with self.subTest(mixed=True),self.assertRaises(proof.Refused):p.prove(a,b)
        other=self.make_proof();other.start_context()
        foreign=other.acquire(lambda:copy.deepcopy(m.plan))
        with self.assertRaises(proof.Refused):p.prove(h,foreign)
        with self.assertRaises(proof.Refused):other.prove(h,m)
        self.state['serial']+=1;p.start_context(advance=True)
        with self.assertRaises(proof.Refused):ticket.validate(h.plan)
        with self.assertRaises(proof.Refused):p.prove(h,m)
        self.clear_slots();p,h,m=self.retained_pair();ticket=p.prove(h,m);p.close()
        with self.assertRaises(proof.Refused):ticket.validate(m.plan)

    def test_stable_unsorted_full_state_and_precise_raw_numeric_drift(self):
        self.state['check_results']=[
            dict(object_kind='var',config_addr='z',objects=[dict(object_addr='z[2]'),dict(object_addr='z[1]')]),
            dict(object_kind='var',config_addr='a',objects=[])]
        p=self.make_proof();p.start_context();self.assertEqual(p.state_context(),p.context)
        h=p.acquire(lambda:dict(checks=[],configuration={}));m=p.acquire(lambda:dict(checks=[],configuration={}))
        ticket=p.prove(h,m);ticket.validate(h.plan)
        self.assertEqual(self.state['check_results'][0]['config_addr'],'z')
        # Distinct exact JSON values collapse to the same Python float.
        raw=[json.dumps(self.state).encode()[:-1]+b',"number":1.00000000000000001}']
        p=self.make_proof();p.state_reader=lambda:json.loads(raw[0]);p.state_bytes_reader=lambda:raw[0];p.start_context()
        h=p.acquire(lambda:dict(checks=[],configuration={}));m=p.acquire(lambda:dict(checks=[],configuration={}))
        ticket=p.prove(h,m);ticket.validate(h.plan)
        old=raw[0];raw[0]=raw[0].replace(b'1.00000000000000001',b'1.00000000000000002')
        self.assertEqual(json.loads(old),json.loads(raw[0]))
        self.assertNotEqual(proof.precise_saved_json(old),proof.precise_saved_json(raw[0]))
        with self.assertRaises(proof.Refused):ticket.validate(h.plan)
        for invalid in (b'{"x":1,"x":2}',b'{"x":NaN}',b'{"x":Infinity}'):
            with self.assertRaises(proof.Refused):proof.precise_saved_json(invalid)

    def test_plain_dict_subclass_and_closed_capture_raise_refused_not_typeerror(self):
        p=self.make_proof();p.start_context()
        class UnhashableCapture(proof.CapturedPlan):__hash__=None
        for bad in ({},[],UnhashableCapture({})):
            with self.assertRaises(proof.Refused):proof.Proof.prove(p,bad,bad)
        captured=p.acquire(lambda:dict(checks=[],resource_changes=[]))
        p.close()
        with self.assertRaises(proof.Refused):p.acquired_plan(captured)

    def test_precise_json_and_raw_state_context_cannot_round_changed_bytes(self):
        a=b'{"x":1.0000000000000000001}'
        b=b'{"x":1.0000000000000000002}'
        self.assertEqual(json.loads(a),json.loads(b))  # credible float collapse
        self.assertNotEqual(proof.precise_saved_json(a),proof.precise_saved_json(b))
        self.assertNotEqual(proof.precise_saved_json(b'{"x":true}'),proof.precise_saved_json(b'{"x":1}'))
        for raw in (b'{"x":1,"x":1}',b'{"x":NaN}'):
            with self.assertRaises(proof.Refused):proof.precise_saved_json(raw)
        p=self.make_proof();raw=[b'{"lineage":"fixture-state","serial":4,"v":1.0000000000000000001}']
        p.state_reader=lambda:json.loads(raw[0]);p.state_bytes_reader=lambda:raw[0]
        p.start_context();raw[0]=b'{"lineage":"fixture-state","serial":4,"v":1.0000000000000000002}'
        with self.assertRaises(proof.Refused):p.recheck()

    def test_concurrent_old_id_reservation_and_each_phase_are_durable(self):
        path=self.c.base/'concurrent/old-id.json'
        code=inspect.getsource(ra.c0test_receipt).replace('info.st_uid != 0','info.st_uid != os.getuid()').replace('info.st_gid != 0','info.st_gid != os.getgid()')
        program=NL.join(['import json,os,stat,sys,tempfile','class Refused(Exception):pass',
            'C0TEST_RECEIPT=sys.argv[1]',code,'sys.stdin.buffer.read(1)',
            'try:',' c0test_receipt(dict(bundle_id=sys.argv[2],phase="authority-preflight-unknown"),first=True);print("reserved")',
            'except FileExistsError:print("consumed")'])
        children=[subprocess.Popen(['python3','-I','-c',program,str(path),ident],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE) for ident in (ID,'f'*64)]
        try:
            for child in children:child.stdin.write(b'x');child.stdin.flush()
            results=[child.communicate(timeout=10) for child in children]
            self.assertEqual(sorted(out.strip() for out,err in results),[b'consumed',b'reserved'])
            self.assertTrue(all(child.returncode==0 and not err for child,(out,err) in zip(children,results)))
        finally:
            for child in children:
                if child.poll() is None:child.kill();child.wait()
        phases=['authority-preflight-unknown','host-apply-unknown','provider-replaced','purge-unknown','backups-purged','backup-address-verified']
        for phase in phases:
            synced=[]
            real_sync=os.fsync
            def sync(fd):synced.append(os.readlink('/proc/self/fd/'+str(fd)));real_sync(fd)
            with patch.object(ra,'C0TEST_RECEIPT',str(path)),patch.object(os,'fsync',side_effect=sync):
                ra.c0test_receipt(dict(bundle_id=ID,phase=phase))
            self.assertEqual(json.loads(path.read_text())['phase'],phase)
            self.assertEqual(synced[-1],str(path.parent))
            self.assertGreaterEqual(len(synced),3)

    def test_authoritative_cross_bundle_reservation_crash_read_only_reconcile(self):
        ident=self.preview();body=dict(source=custody.SHA,bundle_id=ident,old_id=ra.C0TEST_OLD_ID,phase='authority-preflight-unknown')
        with patch.object(ra,'C0TEST_RECEIPT',str(self.receipt)):
            ra.c0test_receipt(body,first=True)
            with self.assertRaises(FileExistsError):ra.c0test_receipt(dict(body,bundle_id=ID),first=True)
        with self.assertRaises(ra.Refused):ra.c0test_reset(str(self.c.source),preview=False,ident=ID)
        out=io.StringIO()
        with contextlib.redirect_stdout(out):self.assertEqual(ra.c0test_reset_reconcile(str(self.c.source),ident),0)
        result=json.loads(out.getvalue());self.assertFalse(result['retry']);self.assertFalse(result['approved']);self.assertFalse(result['evaluator_readiness']);self.assertEqual(result['phase'],'authority-preflight-unknown');self.assertEqual(self.effects,[]);self.assertEqual(self.plans,[])
        self.record(str(self.c.source),'restore',ident)
        self.record(str(self.c.source),'claim',ident)
        # Consumed observation survives current evaluator drift and expiry;
        # it observes custody, never a fresh proof/readiness/retry capability.
        manifest=self.c.store/ident/'manifest.json';body=json.loads(manifest.read_text())
        body['created']-=4000;body['expires']-=4000;manifest.write_text(json.dumps(body))
        self.c.evaluator.write_bytes(b'unavailable-current-evaluator')
        out=io.StringIO()
        with contextlib.redirect_stdout(out):ra.c0test_reset_reconcile(str(self.c.source),ident)
        result=json.loads(out.getvalue());self.assertEqual(result['custody'],'consumed');self.assertEqual(result['status'],'applying')
        self.assertFalse(result['evaluator_readiness']);self.assertFalse(result['retry'])
if __name__=='__main__':unittest.main()
