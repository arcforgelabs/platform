#!/usr/bin/python3
"""Bounded offline owner/scope tests; no network, native compiler or providers."""
import importlib.util,io,json,pathlib,tarfile,tempfile,unittest,zipfile,subprocess,sys,textwrap
from unittest.mock import patch
HERE=pathlib.Path(__file__).resolve().parent
ROOT=HERE.parents[1]
def load(name,path):
 spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
c=load('c0test_ci',HERE/'c0test-native-ci.py');scope=load('ci_scope',HERE/'ci-scope.py')
class Response(io.BytesIO):
 status=200
 def __init__(self,data,url='https://github.com/opentofu/opentofu/archive/refs/tags/v1.13.1.tar.gz',length=None):super().__init__(data);self.url=url;self.headers={'Content-Length':str(len(data) if length is None else length)}
 def geturl(self):return self.url
class Opener:
 def __init__(self,response):self.response=response
 def open(self,*args,**kw):return self.response
class PublicInputs(unittest.TestCase):
 def test_both_public_archives_must_verify(self):
  lock={k+'_archive_'+field:k+field for k in ['core','go'] for field in ['url','sha256']}
  with patch.object(c,'download_verified',side_effect=lambda url,sha:(url,sha)):
   self.assertEqual(c.archives(lock),(('coreurl','coresha256'),('gourl','gosha256')))
  with patch.object(c,'download_verified',side_effect=c.Refused('mismatch')):
   with self.assertRaises(c.Refused):c.archives(lock)
 def test_exact_verified_download(self):
  data=b'public synthetic';self.assertEqual(c.download_verified('https://github.com/a',c.digest(data),Opener(Response(data))),data)
 def test_core_safe_links_and_escape_refusal(self):
  for target,accepted in [('source',True),('../source',True),('/outside',False),('../../outside',False)]:
   with self.subTest(target=target),tempfile.TemporaryDirectory() as tmp:
    root=pathlib.Path(tmp);buffer=io.BytesIO()
    with tarfile.open(fileobj=buffer,mode='w:gz') as tar:
     item=tarfile.TarInfo('opentofu-1.13.1/dir/link');item.type=tarfile.SYMTYPE;item.linkname=target;tar.addfile(item)
    if accepted:
     c.unpack_core(buffer.getvalue(),root);self.assertTrue((root/'opentofu-1.13.1/dir/link').is_symlink())
    else:
     with self.assertRaises(c.Refused):c.unpack_core(buffer.getvalue(),root)
     self.assertEqual(list(root.iterdir()),[])
 def test_mismatch_refuses(self):
  with self.assertRaises(c.Refused):c.download_verified('https://github.com/a','0'*64,Opener(Response(b'bad')))
 def test_downloader_refuses_nonhttps_and_unapproved_host_before_open(self):
  for url in ['http://github.com/a','https://evil.invalid/a','https://user:pass@github.com/a']:
   with self.assertRaises(c.Refused):c.download_verified(url,'0'*64,Opener(None))
 def test_redirect_refuses_other_host(self):
  with self.assertRaises(c.Refused):c.PublicRedirect().redirect_request(None,None,302,'',{},'http://evil.invalid/a')
 def test_truncated_or_oversize_refuses(self):
  for response in [Response(b'bad',length=4),Response(b'bad',length=c.MAX_ARCHIVE+1),Response(b'bad',url='https://evil.invalid/a')]:
   with self.assertRaises(c.Refused):c.download_verified('https://github.com/a',c.digest(b'bad'),Opener(response))
 def test_preparation_extracts_verified_buffer_not_replaced_path(self):
  for archive in ['core','go']:
   with self.subTest(archive=archive),tempfile.TemporaryDirectory() as tmp:
    root=pathlib.Path(tmp);buffer=io.BytesIO()
    if archive=='core':
     with tarfile.open(fileobj=buffer,mode='w:gz') as tar:
      member=tarfile.TarInfo('opentofu-1.13.1/origin');member.size=8;tar.addfile(member,io.BytesIO(b'VERIFIED'))
    else:
     with zipfile.ZipFile(buffer,'w') as z:
      member=zipfile.ZipInfo('go/origin');member.external_attr=0o100644<<16;z.writestr(member,b'VERIFIED')
    data=buffer.getvalue();path=root/'mutable';path.write_bytes(data);verified=c.download_verified('https://github.com/a',c.digest(data),Opener(Response(data)));path.write_bytes(b'REPLACED')
    target=c.unpack_core(verified,root/'unpacked') if archive=='core' else c.unpack_go(verified,root/'unpacked','go');self.assertEqual((target/'origin').read_bytes(),b'VERIFIED')
 def test_traversal_refuses_before_extraction(self):
  buf=io.BytesIO()
  with tarfile.open(fileobj=buf,mode='w:gz') as t:m=tarfile.TarInfo('../escape');m.size=1;t.addfile(m,io.BytesIO(b'x'))
  with tempfile.TemporaryDirectory() as tmp:
   with self.assertRaises(c.Refused):c.unpack_core(buf.getvalue(),pathlib.Path(tmp))
 def test_module_selection_requires_existing_metadata_pin(self):
  sums='example.org/public v1.2.3 h1:abc\nexample.org/public v1.2.3/go.mod h1:def\n';self.assertEqual(c.public_module_request(sums),[{'Path':'example.org/public','Version':'v1.2.3'}])
  with self.assertRaises(c.Refused):c.public_module_request(sums.splitlines()[0])
 def test_environment_selection_refuses_selfhosted_or_credentials(self):
  env={'GITHUB_ACTIONS':'true','RUNNER_ENVIRONMENT':'github-hosted','RUNNER_OS':'Linux','RUNNER_ARCH':'X64'};c.hosted(env)
  for change in [{'RUNNER_ENVIRONMENT':'self-hosted'},{'GH_TOKEN':'SYNTHETIC'},{'GITHUB_ACTIONS':'false'}]:
   with self.assertRaises(c.Refused):c.hosted(env|change)
 def test_downloaded_module_identity_hash_and_inventory_refusal(self):
  requests=[{'Path':'example.org/public','Version':'v1.2.3'}];sums='example.org/public v1.2.3 h1:abc\nexample.org/public v1.2.3/go.mod h1:def\n'
  entry={'Path':'example.org/public','Version':'v1.2.3','Sum':'h1:abc','GoModSum':'h1:def'};c.verify_module_download(json.dumps(entry),requests,sums)
  for bad in [entry|{'Sum':'h1:wrong'},entry|{'GoModSum':'h1:wrong'},entry|{'Error':'synthetic refusal'},entry|{'Version':'v9.9.9'}]:
   with self.assertRaises(c.Refused):c.verify_module_download(json.dumps(bad),requests,sums)
  for raw in ['',json.dumps(entry)+json.dumps(entry)]:
   with self.assertRaises(c.Refused):c.verify_module_download(raw,requests,sums)
 def test_source_closure_rejects_substitution_and_extra_file(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=pathlib.Path(tmp);(root/'source').write_bytes(b'verified');(root/'source-files.sha256').write_text(c.digest(b'verified')+'  source\n');c.verify_source(root)
   (root/'source').write_bytes(b'swapped')
   with self.assertRaises(c.Refused):c.verify_source(root)
   (root/'source').write_bytes(b'verified');(root/'extra').write_bytes(b'extra')
   with self.assertRaises(c.Refused):c.verify_source(root)
 def test_independent_clean_build_env_has_no_credentials_or_module_fallback(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=pathlib.Path(tmp);a=c.clean_env(root/'a',root/'go',root/'modules',False);b=c.clean_env(root/'b',root/'go',root/'modules',False)
   self.assertNotEqual(a['GOCACHE'],b['GOCACHE']);self.assertEqual(a['GOPROXY'],'off');self.assertEqual(a['GOSUMDB'],'off');self.assertEqual(a['GOTOOLCHAIN'],'local');self.assertNotIn('GITHUB_TOKEN',a)
class ScopeAndProof(unittest.TestCase):
 def setUp(self):self.workflow=(ROOT/'.github/workflows/ci.yml').read_text();self.parts=scope.split_workflow(self.workflow);self.assertIsNotNone(self.parts);self.scopes=self.parts[2];self.lane='checks-c0test-native'
 def test_native_and_owner_paths_select_lane(self):
  for name in ['scripts/c0test-package/verify.py','scripts/c0test-package/pins.json','scripts/c0test-native/source-files.sha256','scripts/c0test-native/internal/c0testnative/inspect.go','.github/scripts/c0test-native-ci.py','.github/scripts/test-c0test-native-ci.py','.github/scripts/c0test-route.py','.github/scripts/c0test-parallel.py','.github/workflows/native-boat.yml']:
   self.assertTrue(any(scope.regex(glob).match(name) for glob in self.scopes[self.lane]),name)
  self.assertFalse(any(scope.regex(glob).match('docs/unrelated.md') for glob in self.scopes[self.lane]))
 def test_package_tests_run_in_existing_lane(self):
  job=self.parts[1][self.lane]
  self.assertIn('python3 -B -I scripts/c0test-package/test-verify.py',self.parts[1]['native-build'])
  self.assertIn('python3 -B -I scripts/c0test-package/verify.py',job)
  self.assertLess(job.index('Verify reproduced package against source pins'),job.index('Retain the verified native package and proof'))
 def test_selection_requires_real_job_in_existing_gate(self):
  self.assertIn(self.lane,scope.selected_jobs(self.workflow,self.scopes,{self.lane}));gate=self.parts[1]['ci-gate'];self.assertIn('- checks-c0test-native',gate)
 def test_fingerprint_changes_for_entire_source_and_ci_owner(self):
  part=scope.lane_parts(self.workflow,self.scopes)[self.lane]
  names=['scripts/c0test-package/verify.py','scripts/c0test-package/pins.json','scripts/c0test-native/source-lock.json','scripts/c0test-native/internal/c0testnative/schema.go','.github/scripts/c0test-native-ci.py','.github/scripts/test-c0test-native-ci.py','.github/scripts/c0test-route.py','.github/scripts/c0test-parallel.py','.github/workflows/native-boat.yml','.github/scripts/ci-scope.py']
  original=[('blob1',name) for name in names];before=scope.fingerprint(self.scopes[self.lane],original,part)
  for name in names:self.assertNotEqual(before,scope.fingerprint(self.scopes[self.lane],[('blob2' if p==name else h,p) for h,p in original],part),name)
  self.assertNotEqual(before,scope.fingerprint(self.scopes[self.lane],original,part+'# changed owner job'))
 def test_two_builds_are_required_before_comparison(self):
  build=self.parts[1]['native-build'];verify=self.parts[1][self.lane]
  self.assertIn('copy: [a, b]',build)
  self.assertIn('name: build-${{ matrix.copy }}',build)
  self.assertLess(build.index('--mode build'),build.index('Verify this package against source pins'))
  self.assertLess(build.index('Verify this package against source pins'),build.index('actions/upload-artifact@'))
  self.assertIn('needs: [preflight, native-build]',verify)
  self.assertIn('--mode compare',verify)
  self.assertIn('native-build',scope.selected_jobs(self.workflow,self.scopes,{self.lane}))
  self.assertIn('- native-build',self.parts[1]['ci-gate'])
 def test_disposable_native_worker_requires_the_exact_pr_route(self):
  env=dict(GITHUB_ACTIONS='true',RUNNER_ENVIRONMENT='self-hosted',RUNNER_OS='Linux',RUNNER_ARCH='X64',
           GITHUB_REF='refs/pull/7/merge',GITHUB_RUN_ATTEMPT='1',GITHUB_JOB='native-build',GITHUB_EVENT_NAME='pull_request',
           GITHUB_BASE_REF='main',GITHUB_REPOSITORY_ID='1409878220',GITHUB_REPOSITORY='arcforgelabs/platform',
           GITHUB_WORKFLOW_REF='arcforgelabs/platform/.github/workflows/ci.yml@refs/pull/7/merge',RUNNER_NAME='platform-build-'+'a'*32)
  c.hosted(env)
  c.hosted(env|dict(GITHUB_JOB='checks-c0test-native'))
  with patch.dict(c.os.environ,env|dict(HTTPS_PROXY='http://untrusted.invalid'),clear=True), tempfile.TemporaryDirectory() as td:
   self.assertEqual(c.build_proxy(),{'https':'http://127.0.0.1:3128'})
   args=(pathlib.Path(td),pathlib.Path(td),pathlib.Path(td))
   self.assertNotIn('HTTPS_PROXY',c.clean_env(*args,False))
   self.assertEqual(c.clean_env(*args,True)['HTTPS_PROXY'],'http://127.0.0.1:3128')
  for key in env:
   with self.assertRaises(c.Refused):c.hosted(env|{key:'unexpected'})
  for other in [dict(RUNNER_NAME='platform-pr-'+'a'*32),dict(GITHUB_TOKEN='SYNTHETIC'),dict(GITHUB_RUN_ATTEMPT='2')]:
   with self.assertRaises(c.Refused):c.hosted(env|other)
 def test_gce_main_identity(self):
  env=dict(GITHUB_ACTIONS='true',RUNNER_ENVIRONMENT='self-hosted',RUNNER_OS='Linux',RUNNER_ARCH='X64',
           GITHUB_REF='refs/heads/main',GITHUB_REF_TYPE='branch',GITHUB_REF_PROTECTED='true',GITHUB_RUN_ATTEMPT='1',
           GITHUB_SHA='b'*40,GITHUB_WORKFLOW_SHA='b'*40,GITHUB_JOB='native-build',GITHUB_EVENT_NAME='push',
           GITHUB_REPOSITORY_ID='1409878220',GITHUB_REPOSITORY='arcforgelabs/platform',
           GITHUB_WORKFLOW_REF='arcforgelabs/platform/.github/workflows/ci.yml@refs/heads/main',
           RUNNER_NAME='platform-gce-main-'+'a'*32)
  c.hosted(env)
  c.hosted(env|dict(GITHUB_JOB='checks-c0test-native'))
  for key in env:
   with self.assertRaises(c.Refused,msg=key):c.hosted(env|{key:'unexpected'})
  with self.assertRaises(c.Refused):c.hosted(env|dict(GH_TOKEN='SYNTHETIC'))
 def test_job_is_hosted_or_restricted_readonly_no_shared_cache_or_secrets(self):
  for job in (self.parts[1][self.lane],self.parts[1]['native-build']):
   route=job.split('    runs-on: >-',1)[1].split('    timeout-minutes:',1)[0]
   self.assertIn("github.event_name == 'push' && github.ref == 'refs/heads/main' && github.ref_protected",route)
   self.assertIn("github.event.before == vars.PLATFORM_CI_GCE_BASE",route)
   label='google-native-{0}' if job==self.parts[1]['native-build'] else 'google-{0}'
   self.assertIn("""fromJSON(format('["self-hosted","linux","x64","platform-gce-main","%s"]', github.run_id))"""%label,route)
   self.assertIn("vars.PLATFORM_CI_GOOGLE == 'on' && github.actor_id == '7961255' && github.triggering_actor == github.actor",route)
   self.assertIn("github.event.repository.private && github.run_attempt == 1",route)
   self.assertTrue(route.strip().endswith("'ubuntu-latest' }}"))
   job=job.replace(route,'')
   self.assertNotIn("platform-disposable-build",job)
   self.assertIn('persist-credentials: false',job);self.assertIn('contents: read',job)
   for forbidden in ['secrets.','self-hosted\",','actions/cache','GH_TOKEN:','GITHUB_TOKEN:','id-token:']:self.assertNotIn(forbidden,job)
 def test_upload_retains_only_successful_verified_package_and_proof(self):
  job=self.parts[1][self.lane]
  marker='    - name: Retain the verified native package and proof'
  self.assertEqual(job.count('actions/upload-artifact@'),1)
  build=job.index('    - name: Compare every file and the complete packages')
  upload=job.index(marker);self.assertGreater(upload,build)
  step=job[upload:]
  self.assertIn('actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9',step)
  self.assertIn('name: c0test-native-${{ github.sha }}',step)
  self.assertIn('if-no-files-found: error',step);self.assertIn('retention-days: 7',step)
  self.assertNotIn('if:',step)
  paths=[line.strip() for line in step.split('        path: |',1)[1].split('        if-no-files-found:',1)[0].splitlines() if line.strip()]
  self.assertEqual(paths,['${{ runner.temp }}/c0test-native-proof/build-a/platform-c0test-inspect-linux-amd64.tar.gz','${{ runner.temp }}/c0test-native-proof/proof.json'])
 def test_actual_gate_rejects_selected_native_skip(self):
  code=self.workflow.split('- name: Every selected lane passed',1)[1].split("python3 -I -c '",1)[1].split("\n        '\n",1)[0]
  for state,expected in [('skipped',False),('success',True)]:
   needs={'preflight':{'result':'success','outputs':{'selected_jobs':'["checks-c0test-native"]'}},'checks-c0test-native':{'result':state}}
   result=subprocess.run([sys.executable,'-I','-c',textwrap.dedent(code)],env={'NEEDS':json.dumps(needs)},capture_output=True)
   self.assertEqual(result.returncode==0,expected)
 def test_skip_and_missing_native_proof_are_failures(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=pathlib.Path(tmp);(root/'focused-proof.log').write_text('--- SKIP: TestReviewR3CheckEnumsProcess\n');(root/'check-enum-proof.log').write_text('')
   with self.assertRaises(c.Refused):c.verify_proof(root)
 def test_reproduction_compares_all_actual_files_and_package(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=pathlib.Path(tmp)
   for label in ['a','b']:
    d=root/label/'artifact';d.mkdir(parents=True)
    for name in ['platform-c0test-inspect','manifest.json','modules.txt','c0test-host-native.json','SHA256SUMS']:(d/name).write_bytes(name.encode())
    (root/label/'platform-c0test-inspect-linux-amd64.tar.gz').write_bytes(b'package')
   result=c.compare(root/'a',root/'b');self.assertEqual(len(result),6);(root/'b/artifact/modules.txt').write_bytes(b'wrong')
   with self.assertRaises(c.Refused):c.compare(root/'a',root/'b')
route=load('route',HERE/'c0test-route.py')
parallel=load('parallel',HERE/'c0test-parallel.py')

class Boat(unittest.TestCase):
 def setUp(self):
  self.env=dict(GITHUB_RUN_ATTEMPT="1",GITHUB_REPOSITORY=route.REPO,GITHUB_EVENT_NAME="push",
                HEAD_REPO=route.REPO,GITHUB_RUN_ID="42",GITHUB_SHA="abcdef",COPY="a")
  self.worker=dict(name="boat 42 abcdef a",labels=["boat-large"],status="completed",conclusion="success",
                   steps=[dict(name=s,conclusion="success") for s in ("Check exact source",route.BUILD,route.VERIFY,route.STAGE)])
 def test_optional_pr_filter_covers_native_inputs_and_selector(self):
  workflow=(ROOT/".github/workflows/native-boat.yml").read_text()
  pr,push=workflow.split("  push:"+chr(10),1)
  self.assertNotIn("paths:",push.split("permissions:",1)[0])
  filters=[line.strip()[3:-1] for line in pr.splitlines() if line.strip().startswith("- '")]
  scopes=scope.split_workflow((ROOT/".github/workflows/ci.yml").read_text())[2]
  for path in [*scopes[scope.NATIVE],*scope.CI_FILES]:
   self.assertTrue(any(path==g or (g.endswith("/**") and path.startswith(g[:-2])) for g in filters),path)
 def test_failed_preflight_stops_optional_polling(self):
  for verdict in ("failure","skipped","cancelled"):
   with patch.object(route,"jobs",return_value=[dict(name="preflight",conclusion=verdict)]):
    self.assertIs(route.requested(42),False)
  with patch.object(route,"jobs",return_value=[dict(name="preflight",conclusion="success")]):
   self.assertIsNone(route.requested(42))
 def receive(self,worker,env=None):
  with patch.dict(route.os.environ,env or self.env,clear=True),patch.object(route,"peer",return_value=123),patch.object(route,"jobs",return_value=[worker]),patch.object(route.time,"monotonic",side_effect=[0,1,46]),patch.object(route.time,"sleep"):
   return route.route(False)
 def test_retry_lookup_and_ignore_old_run(self):
  with patch.dict(route.os.environ,self.env,clear=True),patch.object(route,"peer",side_effect=[OSError(),122,123]),patch.object(route,"jobs",side_effect=[[],[self.worker]]),patch.object(route.time,"sleep"):
   self.assertEqual(route.route(False),123)
 def test_running_worker_deadline(self):
  with patch.dict(route.os.environ,self.env,clear=True),patch.object(route,"peer",return_value=123),patch.object(route,"jobs",return_value=[self.worker|dict(status="in_progress")]),patch.object(route.time,"monotonic",side_effect=[0,1,2,303]),patch.object(route.time,"sleep"):
   self.assertIsNone(route.route(False))
 def test_provider_already_skipped(self):
  with patch.dict(route.os.environ,self.env,clear=True),patch.object(route,"peer",return_value=123),patch.object(route,"jobs",return_value=[dict(name="boat unresolved",conclusion="skipped")]),patch.object(route.time,"sleep",side_effect=AssertionError):
   self.assertIsNone(route.route(False))
 def test_wait_for_superseded_ci_cancellation(self):
  with patch.dict(route.os.environ,self.env,clear=True),patch.object(route,"peer",return_value=42),patch.object(route,"jobs",side_effect=[[],[dict(name="native-build (a)",status="queued")]]),patch.object(route.time,"monotonic",side_effect=[0,1,2,305]),patch.object(route.time,"sleep"):
   self.assertEqual(route.route(True),42)
 def test_queued_and_unavailable(self):
  for status in ("queued","waiting"):
   self.assertIsNone(self.receive(self.worker|dict(status=status)))
  self.assertIsNone(self.receive(self.worker|dict(conclusion="failure",steps=[])))
 def test_only_same_run_and_copy(self):
  self.assertEqual(self.receive(self.worker),123)
  for key in ("GITHUB_RUN_ATTEMPT","HEAD_REPO","GITHUB_RUN_ID","GITHUB_SHA","COPY"):
   self.assertIsNone(self.receive(self.worker,self.env|{key:"other"}))
  with self.assertRaises(ValueError):self.receive(self.worker|dict(labels=["other"]))
 def test_red_checks_do_not_fall_back(self):
  for name in (route.BUILD,route.VERIFY):
   with self.assertRaises(SystemExit):
    self.receive(self.worker|dict(conclusion="failure",steps=[dict(name=name,conclusion="failure")]))
 def test_raw_shards_partition_all_cases(self):
  import re
  cases=parallel.patterns([parallel.RAW,"TestNew"])
  self.assertIn("^TestNew$",cases)
  for char in "abcdefghijklmnopqrstuvwxyz_012ABC":
   self.assertEqual(sum(bool(re.match(p.split("/")[1],char)) for p in cases if "/" in p),1)
 def test_runner_boundary(self):
  env=self.env|dict(GITHUB_ACTIONS="true",RUNNER_ENVIRONMENT="self-hosted",RUNNER_OS="Linux",RUNNER_ARCH="X64",GITHUB_JOB="boat",GITHUB_WORKFLOW_REF=route.REPO+"/.github/workflows/native-boat.yml@refs/heads/main")
  with patch.object(c.os,"sched_getaffinity",return_value=set(range(8))):
   c.hosted(env,True)
   for change in [dict(GITHUB_JOB="other"),dict(GITHUB_WORKFLOW_REF="other"),dict(GH_TOKEN="dummy")]:
    with self.assertRaises(c.Refused):c.hosted(env|change,True)
 def test_worker_source_and_no_credentials(self):
  worker=(ROOT/".github/workflows/native-boat.yml").read_text().split("  boat:"+chr(10),1)[1]
  for required in ["runs-on: boat-large","copy: [a, b]","persist-credentials: false","--mode build --boat",route.BUILD,route.VERIFY,route.STAGE]:self.assertIn(required,worker)
  for forbidden in ["github.token","secrets.","actions/cache","write-all","actions: write"]:self.assertNotIn(forbidden,worker)

if __name__=='__main__':unittest.main(verbosity=2)
