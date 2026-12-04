#!/usr/bin/python3
"""Run real build.main only through archive preparation, never Go execution."""
import hashlib,importlib.util,io,json,pathlib,sys,tarfile,tempfile,unittest,zipfile
from unittest.mock import patch
HERE=pathlib.Path(__file__).resolve().parent
TARGET=pathlib.Path(sys.argv.pop(1)) if len(sys.argv)>1 and not sys.argv[1].startswith('-') else HERE/'build.py'
spec=importlib.util.spec_from_file_location('build_under_test',TARGET);build=importlib.util.module_from_spec(spec);spec.loader.exec_module(build)
class Prepared(Exception):pass
def digest(data):return hashlib.sha256(data).hexdigest()
def core(data):
 out=io.BytesIO()
 with tarfile.open(fileobj=out,mode='w:gz') as t:
  for name,value in {'go.mod':b'module synthetic\n','go.sum':b'synthetic\n','origin.txt':data}.items():
   h=tarfile.TarInfo('opentofu-1.13.1/'+name);h.size=len(value);t.addfile(h,io.BytesIO(value))
 return out.getvalue()
def tool(data):
 out=io.BytesIO()
 with zipfile.ZipFile(out,'w') as z:
  for name,value,mode in [('bin/go',b'not-executable-test-only',0o755),('origin.txt',data,0o644)]:
   info=zipfile.ZipInfo('go/'+name);info.external_attr=mode<<16;z.writestr(info,value)
 return out.getvalue()
class ArchiveInputs(unittest.TestCase):
 def exercise(self,swapped,prepared=False):
  with tempfile.TemporaryDirectory(prefix='synthetic-r3-archive-') as tmp:
   root=pathlib.Path(tmp);here=root/'component';here.mkdir();(here/'internal/c0testnative').mkdir(parents=True)
   versions=b'  encryption {\n    synthetic = true\n  }\n}\n';(here/'customers-versions.tf').write_bytes(versions);(here/'internal/c0testnative/encryption.hcl').write_bytes(b'\n    synthetic = true\n');(here/'internal/c0testnative/customers-lock.hcl').write_bytes(b'synthetic-lock')
   cp=root/'core.tgz';gp=root/'go.zip';original_core=core(b'VERIFIED');original_go=tool(b'VERIFIED');cp.write_bytes(original_core);gp.write_bytes(original_go)
   lock={'customers_versions_sha256':digest(versions),'customers_lock_sha256':digest(b'synthetic-lock'),'core_archive_sha256':digest(original_core),'go_archive_sha256':digest(original_go),'go_mod_sha256':digest(b'module synthetic\n'),'go_sum_sha256':digest(b'synthetic\n'),'go_archive_prefix':'go','go_binary_sha256':digest(b'not-executable-test-only')};(here/'source-lock.json').write_text(json.dumps(lock));(here/'source-files.sha256').write_text(''.join(digest(f.read_bytes())+'  '+f.relative_to(here).as_posix()+'\n' for f in sorted(here.rglob('*')) if f.is_file()))
   work=root/'work';args=['build.py','--core-archive',str(cp),'--go-archive',str(gp),'--module-cache',str(root/'cache'),'--build-cache',str(root/'cache'),'--work',str(work)]
   if prepared:
    ready=root/'prepared';(ready/'bin').mkdir(parents=True);(ready/'bin/go').write_bytes(b'not-executable-test-only');(ready/'bin/go').chmod(0o755);(ready/'origin.txt').write_bytes(b'SWAPPED');(ready/'origin.txt').chmod(0o644);args+=['--verified-go-root',str(ready)]
   real=pathlib.Path.read_bytes;seen=[]
   def read(path):
    value=real(path)
    if path==cp and swapped=='core':path.write_bytes(core(b'SWAPPED'));seen.append('core')
    if path==gp and swapped=='go':path.write_bytes(tool(b'SWAPPED'));seen.append('go')
    return value
   with patch.object(build,'HERE',here),patch.object(sys,'argv',args),patch.object(pathlib.Path,'read_bytes',read),patch.object(build.shutil,'copytree',side_effect=Prepared),patch.object(build.subprocess,'run',side_effect=AssertionError('native execution is forbidden in source test')):
    if prepared:
     with self.assertRaises(SystemExit):build.main()
     self.assertFalse((work/'artifact').exists())
    else:
     with self.assertRaises(Prepared):build.main()
     self.assertEqual((work/'opentofu-1.13.1/origin.txt').read_bytes(),b'VERIFIED')
     self.assertEqual((work/'go/go/origin.txt').read_bytes(),b'VERIFIED')
   if swapped:self.assertEqual(seen,[swapped])
 def test_unchanged_control(self):self.exercise(None)
 def test_core_path_replaced_after_verification(self):self.exercise('core')
 def test_go_path_replaced_after_verification(self):self.exercise('go')
 def test_prepared_root_must_match_verified_zip_not_replacement(self):self.exercise('go',True)
if __name__=='__main__':unittest.main()
