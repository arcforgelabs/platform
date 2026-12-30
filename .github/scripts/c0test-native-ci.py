#!/usr/bin/python3
"""GitHub Actions only: online public preparation, then two seccomp builds.
No credentials, providers, backends, deployment, publication or shared cache.
"""
import concurrent.futures,time
import argparse,hashlib,io,json,os,pathlib,re,subprocess,sys,tarfile,urllib.parse,urllib.request,zipfile
ROOT=pathlib.Path(__file__).resolve().parents[2]
COMPONENT=ROOT/'scripts/c0test-native'
MAX_ARCHIVE=256<<20
MAX_EXPANDED=1<<30
class Refused(RuntimeError):pass
def require(ok,message):
 if not ok:raise Refused(message)
def digest(data):return hashlib.sha256(data).hexdigest()
def hosted(env,boat=False):
 # Runner group admission is external. Also check the job identity in the guest.
 build = not boat and env.get('RUNNER_ENVIRONMENT')=='self-hosted'
 if build and env.get('GITHUB_EVENT_NAME')=='push':
  require(env.get('GITHUB_RUN_ATTEMPT')=='1' and env.get('GITHUB_REF_PROTECTED')=='true'
          and env.get('GITHUB_REPOSITORY_ID')=='1409878220' and env.get('GITHUB_REPOSITORY')=='arcforgelabs/platform'
          and env.get('GITHUB_REF')=='refs/heads/main' and env.get('GITHUB_REF_TYPE')=='branch'
          and env.get('GITHUB_WORKFLOW_REF')=='arcforgelabs/platform/.github/workflows/ci.yml@refs/heads/main'
          and re.fullmatch('[a-f0-9]{40}',env.get('GITHUB_SHA','')) and env.get('GITHUB_SHA')==env.get('GITHUB_WORKFLOW_SHA')
          and env.get('GITHUB_JOB') in ('native-build','checks-c0test-native')
          and re.fullmatch('platform-gce-main-[a-f0-9]{32}',env.get('RUNNER_NAME','')),'unexpected main worker')
 elif build:
  ref=env.get('GITHUB_REF','')
  require(env.get('GITHUB_EVENT_NAME')=='pull_request' and env.get('GITHUB_RUN_ATTEMPT')=='1'
          and env.get('GITHUB_REPOSITORY_ID')=='1409878220' and env.get('GITHUB_REPOSITORY')=='arcforgelabs/platform'
          and env.get('GITHUB_BASE_REF')=='main' and re.fullmatch(r'refs/pull/[1-9][0-9]*/merge',ref)
          and env.get('GITHUB_WORKFLOW_REF')=='arcforgelabs/platform/.github/workflows/ci.yml@'+ref
          and env.get('GITHUB_JOB') in ('native-build','checks-c0test-native')
          and re.fullmatch('platform-build-[a-f0-9]{32}',env.get('RUNNER_NAME','')),'unexpected isolated worker')
 require(env.get('GITHUB_ACTIONS')=='true' and env.get('RUNNER_ENVIRONMENT')==('self-hosted' if boat or build else 'github-hosted') and env.get('RUNNER_OS')=='Linux' and env.get('RUNNER_ARCH')=='X64','requires the selected Linux/X64 runner')
 if boat:
  require(env.get('GITHUB_JOB')=='boat' and env.get('GITHUB_REPOSITORY')=='arcforgelabs/platform' and env.get('GITHUB_WORKFLOW_REF','').startswith('arcforgelabs/platform/.github/workflows/native-boat.yml@') and len(os.sched_getaffinity(0))==8,'unexpected Boat worker')
 for key,value in env.items():
  if key.upper() in {'GH_TOKEN','GITHUB_TOKEN','ACTIONS_ID_TOKEN_REQUEST_TOKEN','AWS_ACCESS_KEY_ID','AWS_SECRET_ACCESS_KEY','GOOGLE_APPLICATION_CREDENTIALS'}:require(not value,'credentials forbidden')
def url_allowed(url):
 p=urllib.parse.urlsplit(url)
 return p.scheme=='https' and p.hostname in {'github.com','codeload.github.com','proxy.golang.org','storage.googleapis.com'} and not p.username and not p.password and p.port in (None,443) and not p.fragment
class PublicRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,req,fp,code,msg,headers,newurl):
  require(url_allowed(newurl),'public HTTPS redirect refused')
  return super().redirect_request(req,fp,code,msg,headers,newurl)
def build_proxy():
 # Only the dedicated guest uses a fixed loopback HTTPS relay. No caller-supplied proxies.
 if os.environ.get('RUNNER_ENVIRONMENT')=='self-hosted' and os.environ.get('RUNNER_NAME','').startswith('platform-build-'):
  hosted(os.environ)
  return {'https':'http://127.0.0.1:3128'}
 return {}
def download_verified(url,expected,opener=None):
 require(url_allowed(url) and re.fullmatch('[0-9a-f]{64}',expected) is not None,'invalid public archive pin')
 opener=opener or urllib.request.build_opener(urllib.request.ProxyHandler(build_proxy()),PublicRedirect())
 with opener.open(urllib.request.Request(url,headers={'User-Agent':'platform-c0test-secretless-ci'}),timeout=60) as response:
  require(url_allowed(response.geturl()) and response.status==200,'archive response refused')
  length=response.headers.get('Content-Length');require(length is None or length.isdecimal() and 0<int(length)<=MAX_ARCHIVE,'archive length refused')
  data=response.read(MAX_ARCHIVE+1);require(0<len(data)<=MAX_ARCHIVE,'archive size refused')
  require(length is None or len(data)==int(length),'truncated archive')
 require(digest(data)==expected,'archive checksum mismatch')
 return data
def regular_path(name):
 p=pathlib.PurePosixPath(name);return bool(name) and not p.is_absolute() and '..' not in p.parts and '\\' not in name and '\x00' not in name
def unpack_core(data,destination):
 # Operate on the exact authenticated bytes, never a reopened archive path.
 with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as archive:
  members=archive.getmembers();require(len(members)<=20000,'Core member count refused');total=0;seen=set()
  for member in members:
   require(regular_path(member.name) and member.name.split('/')[0]=='opentofu-1.13.1' and member.name not in seen and (member.isfile() or member.isdir() or member.issym()),'Core member refused');seen.add(member.name);total+=member.size;require(total<=MAX_EXPANDED,'Core expansion refused')
   if member.issym():
    target=pathlib.PurePosixPath(member.linkname)
    require(not target.is_absolute() and (destination/member.name).parent.joinpath(member.linkname).resolve().is_relative_to((destination/'opentofu-1.13.1').resolve()),'Core link target refused')
   tarfile.data_filter(member,str(destination))
  archive.extractall(destination,filter='data')
 return destination/'opentofu-1.13.1'
def unpack_go(data,destination,prefix):
 with zipfile.ZipFile(io.BytesIO(data)) as archive:
  members=archive.infolist();require(len(members)<=20000,'Go member count refused');total=0;seen=set()
  for member in members:
   require(regular_path(member.filename) and member.filename.startswith(prefix+'/') and member.filename not in seen and ((member.external_attr>>16)&0o170000) in (0,0o100000,0o040000),'Go member refused');seen.add(member.filename);total+=member.file_size;require(total<=MAX_EXPANDED,'Go expansion refused')
  archive.extractall(destination)
  for member in members:
   if not member.is_dir():(destination/member.filename).chmod((member.external_attr>>16)&0o777)
 return destination/prefix
def clean_env(work,go_root,modules,online):
 env={'PATH':'/usr/bin:/bin','HOME':str(work/'home'),'TMPDIR':str(work/'tmp'),'GOTOOLCHAIN':'local','GOENV':'off','GOWORK':'off','GOFLAGS':'','CGO_ENABLED':'0','GOOS':'linux','GOARCH':'amd64','GOAMD64':'v1','GOMAXPROCS':'1','GOGC':'15','GOMEMLIMIT':'350MiB','GOPATH':str(work/'gopath'),'GOCACHE':str(work/'cache'),'GOMODCACHE':str(modules),'GOPROXY':'https://proxy.golang.org' if online else 'off','GOSUMDB':'off','GONOSUMDB':'','GOPRIVATE':'','GONOPROXY':'','TZ':'UTC','LC_ALL':'C'}
 if online and (relay:=build_proxy()):env['HTTPS_PROXY']=relay['https']
 for name in ['home','tmp','cache','gopath']:(work/name).mkdir(parents=True,exist_ok=True)
 return env
def overlay(source):
 import shutil
 for part in ['internal/c0testnative','internal/c0testjson','cmd/platform-c0test-inspect']:
  require(not (source/part).exists(),'source path collision');shutil.copytree(COMPONENT/part,source/part)
 for name in ['internal/plans/planfile/c0test_wire.go','internal/states/statefile/c0test_bounds.go','internal/states/statefile/c0test_checks.go','internal/states/statefile/c0test_checks_test.go']:
  require(not (source/name).exists(),'source file collision');shutil.copyfile(COMPONENT/name,source/name)
def archives(lock):
 # Fetch the two public pins together. Neither is unpacked until both pass.
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
  futures=[pool.submit(download_verified,lock[name+'_archive_url'],lock[name+'_archive_sha256']) for name in ('core','go')]
  return tuple(f.result() for f in futures)

def public_module_request(sums):
 # Download only concrete module versions with BOTH existing upstream hashes.
 # No go.mod directives may choose an unpinned version or network VCS fallback.
 selected={}
 metadata={line.split()[0]+" "+line.split()[1] for line in sums.splitlines() if len(line.split())==3}
 for line in sums.splitlines():
  parts=line.split();require(len(parts)==3,'invalid go.sum');path,version,value=parts
  require(value.startswith('h1:'),'unsupported module sum')
  if version.endswith('/go.mod'):continue
  require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._~!/+\-]*',path) and re.fullmatch(r'v[0-9][A-Za-z0-9.+\-]*',version),'module identity refused')
  require(path+' '+version+'/go.mod' in metadata,'module metadata not pinned')
  selected[path,version]={'Path':path,'Version':version}
 require(0<len(selected)<=1000,'module count refused');return list(selected.values())
def run(command,cwd,env,log,timeout=2400):
 start=time.monotonic()
 try:
  with log.open('wb') as stream:subprocess.run(command,cwd=cwd,env=env,stdout=stream,stderr=subprocess.STDOUT,check=True,timeout=timeout)
 except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
  # Public/synthetic output only, bounded tail for an actionable CI failure.
  print(log.read_text(errors='replace')[-32768:],file=sys.stderr);raise

 finally:
  print(f'{log.stem} elapsed {time.monotonic()-start:.1f}s',flush=True)

def verify_unit_proof(log,count):
 text=log.read_text();require('Ran '+str(count)+' tests' in text and '\nOK\n' in text and 'skipped' not in text.lower(),'source/artifact unit proof missing or skipped')

def verify_proof(work):
 proof=(work/'focused-proof.log').read_text();leaf=(work/'check-enum-proof.log').read_text()
 for text in [proof,leaf]:require('--- SKIP:' not in text and '--- FAIL:' not in text and '\nFAIL' not in text,'native skipped or failed')
 for test in ['TestReviewR3CheckEnumsProcess','TestReviewR3ExplicitManifestKeysProcess','TestSealedInputCompleteExtent','TestProductionCommandSealedFD','TestProductionArchiveRefusals','TestReviewRawStateProcess','TestReviewOtherRepresentationsProcess']:
  require('--- PASS: '+test+' ' in proof,'required native process proof absent: '+test)
 require('--- PASS: TestC0TestRawCheckEnums ' in leaf,'raw enum leaf absent')
def compare(left,right):
 names={p.name for p in (left/'artifact').iterdir()};require(names=={p.name for p in (right/'artifact').iterdir()},'artifact inventory differs')
 required={'platform-c0test-inspect','manifest.json','modules.txt','c0test-host-native.json','SHA256SUMS'};require(names==required,'unexpected final artifact inventory')
 for name in names:require((left/'artifact'/name).read_bytes()==(right/'artifact'/name).read_bytes(),'reproduction differs: '+name)
 name='platform-c0test-inspect-linux-amd64.tar.gz';require((left/name).read_bytes()==(right/name).read_bytes(),'complete package reproduction differs')
 return {name:digest((left/'artifact'/name).read_bytes()) for name in sorted(names)}|{'package':digest((left/name).read_bytes())}
def verify_module_download(raw,requests,sums):
 entries=json.JSONDecoder();offset=0;seen={}
 expected={(m['Path'],m['Version']) for m in requests};pinned={tuple(line.split()[:2]):line.split()[2] for line in sums.splitlines()}
 while offset<len(raw):
  while offset<len(raw) and raw[offset].isspace():offset+=1
  if offset==len(raw):break
  entry,offset=entries.raw_decode(raw,offset);key=entry.get('Path'),entry.get('Version');require(key in expected and key not in seen and not entry.get('Error'),'downloaded module refused')
  require(entry.get('Sum')==pinned[key] and entry.get('GoModSum')==pinned[(key[0],key[1]+'/go.mod')],'module pin mismatch');seen[key]=True
 require(set(seen)==expected,'downloaded module inventory mismatch')

def verify_source(component):
 closure=(component/'source-files.sha256').read_text();listed={}
 for line in closure.splitlines():
  h,name=line.split('  ',1);require(regular_path(name) and name not in listed and re.fullmatch('[0-9a-f]{64}',h) is not None,'source closure entry refused')
  path=component/name;require(path.is_file() and not path.is_symlink() and digest(path.read_bytes())==h,'source closure mismatch');listed[name]=h
 actual={p.relative_to(component).as_posix() for p in component.rglob('*') if p.is_file() and p.name!='source-files.sha256' and '__pycache__' not in p.parts}
 require(actual==set(listed),'source closure inventory mismatch')
def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--work',type=pathlib.Path,required=True)
 parser.add_argument('--mode',choices=['build','compare'],required=True)
 parser.add_argument('--boat',action='store_true')
 args=parser.parse_args();require(not args.boat or args.mode=='build','comparison requires GitHub');hosted(os.environ,args.boat)
 if args.mode=='compare':
  verify_source(COMPONENT)
  work=args.work.resolve(strict=True)
  hashes=compare(work/'build-a',work/'build-b');(work/'proof.json').write_text(json.dumps({'native_source_closure':digest((COMPONENT/'source-files.sha256').read_bytes()),'artifacts':hashes,'status':'two independent source/toolchain/cache builds and all native tests pass; no installation/release authority'},indent=2)+'\n')
  print(json.dumps(hashes,sort_keys=True))
  return
 require(not args.work.exists(),'CI scratch must be new');args.work.mkdir(mode=0o700);work=args.work.resolve()
 verify_source(COMPONENT);lock=json.loads((COMPONENT/'source-lock.json').read_bytes());core,tool=archives(lock)
 cp=work/'core.tgz';gp=work/'go.zip';cp.write_bytes(core);gp.write_bytes(tool)
 prep=work/'online-preparation';prep.mkdir();source=unpack_core(core,prep);go_root=unpack_go(tool,prep/'toolchain',lock['go_archive_prefix']);require(digest((go_root/'bin/go').read_bytes())==lock['go_binary_sha256'],'Go executable pin mismatch')
 for name,key in [('go.mod','go_mod_sha256'),('go.sum','go_sum_sha256')]:require(digest((source/name).read_bytes())==lock[key],'Core metadata pin mismatch')
 sums=(source/'go.sum').read_text();overlay(source);modules=work/'public-modules';modules.mkdir();env=clean_env(prep,go_root,modules,True)
 # Overlap network waits for pinned modules. The offline compiler keeps its CPU limit.
 env.update(GOMAXPROCS='8',GOGC='100',GOMEMLIMIT='1500MiB')
 request=prep/'modules.json';request.write_text(json.dumps(public_module_request(sums)))
 # Explicit versions avoid executing module-selected toolchains and direct VCS.
 requests=json.loads(request.read_text())
 run([str(go_root/'bin/go'),'mod','download','-json',*[m['Path']+'@'+m['Version'] for m in requests]],source,env,prep/'download.log',900)
 verify_module_download((prep/'download.log').read_text(),requests,sums)
 run(['/usr/bin/python3',str(COMPONENT/'offline.py'),'/usr/bin/python3','-I',str(COMPONENT/'test-build-inputs.py')],ROOT,clean_env(work/'python-driver',go_root,modules,False),work/'archive-tests.log',120)
 verify_unit_proof(work/'archive-tests.log',4)
 # Native build.py additionally Hash1-verifies ALL consumed module trees offline.
 build=work/'build';cache=work/'cache';cache.mkdir();base=clean_env(work/'driver',go_root,modules,False)
 try:
  run(['/usr/bin/python3',str(COMPONENT/'offline.py'),'/usr/bin/python3',str(ROOT/'.github/scripts/c0test-parallel.py'),'--core-archive',str(cp),'--go-archive',str(gp),'--module-cache',str(modules),'--build-cache',str(cache),'--work',str(build),'--test'],ROOT,base,work/'build.log')
 except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
  for name in ('focused-proof.log','check-enum-proof.log'):
   log=build/name
   if log.is_file():print(log.read_text(errors='replace')[-8192:],file=sys.stderr)
  raise
 require('AF_INET and AF_INET6 socket denied (EPERM), inherited across exec' in (work/'build.log').read_text(),'offline kernel guard receipt absent')
 verify_proof(build)
 run(['/usr/bin/python3',str(COMPONENT/'offline.py'),'/usr/bin/python3',str(COMPONENT/'test-artifact.py')],ROOT,base,work/'artifact.log',120)
 verify_unit_proof(work/'artifact.log',10)
if __name__=='__main__':main()
