"""Offline proofs only. No authorized run, network, real image, mount or billing fixture."""
import io
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import apt_pkg
import yaml
import image
import safeio
import snapshot
import stage

H = 'a'*64
STATUS = b'Package: fixture-base\nStatus: install ok installed\nArchitecture: amd64\nVersion: 1\nDescription: fixture\n\n'


class TestStage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name)
        apt_pkg.init_system()

    def test_workflow_and_plan(self):
        p = stage.plan()
        self.assertEqual(15,len(p['assets']))
        self.assertEqual(safeio.digest(stage.HERE/'plan.json'), stage.PLAN)
        wf = stage.HERE.parents[4]/'.github/workflows/gateway-stage-deps-1634-once.yml'
        y=yaml.load(wf.read_text(),Loader=yaml.BaseLoader)
        self.assertEqual(y['on'],{'push':{'branches':['proof/1634-stage-deps-once']}})
        self.assertEqual(y['permissions'],{'contents':'read'})
        self.assertEqual(list(y['jobs']),['stage'])
        j=y['jobs']['stage']
        self.assertIn('github.event.created',j['if']); self.assertIn("github.run_attempt == '1'",j['if'])
        self.assertEqual(j['runs-on'],'ubuntu-24.04'); self.assertEqual(j['timeout-minutes'],'30')
        self.assertEqual(len(j['steps']),4)
        self.assertEqual(j['steps'][1]['with']['persist-credentials'],'false')
        self.assertEqual(j['steps'][-1]['with']['retention-days'],'1')
        self.assertEqual(j['steps'][-1]['with']['archive'],'false')
        with self.assertRaisesRegex(ValueError,'wrong staging invocation'):
            stage.main()

    def test_bounds_and_origins(self):
        for url in ['https://pypi.org.example.org/x','http://pypi.org/x','https://user@pypi.org/x','file:///tmp/x']:
            with self.assertRaises(ValueError): safeio.safe_url(url,{'pypi.org'})
        for data,limit,size,h in [(b'abcdef',5,None,None),(b'abc',5,4,None),(b'abc',3,3,H),(b'',4,None,None)]:
            dst = self.d/'out'
            with self.assertRaises(ValueError): safeio.copy_checked(io.BytesIO(data),dst,limit,h,size)
            dst.unlink(missing_ok=True)
        with patch('safeio.free',return_value=2*safeio.G):
            with self.assertRaises(ValueError): safeio.room(self.d,1)
        with self.assertRaises(ValueError): safeio.scratch_admit(self.d,self.d)

    def test_exact_archive(self):
        root=self.d/'payload'; root.mkdir(); src=root/'foo'; src.write_bytes(b'data')
        allow={'foo':safeio.digest(src)}
        with ZipFile(stage.archive(self.d,root,allow)) as z:
            self.assertEqual(z.namelist(),['foo']); self.assertEqual(z.read('foo'),b'data')
        for name in ('source','seed','key','image','raw.log'):
            (root/name).write_text('exclude')
            with self.assertRaises(ValueError): safeio.seal(root,allow)
            (root/name).unlink()
        (root/'link').symlink_to(src)
        with self.assertRaises(ValueError): safeio.seal(root,allow)
        (root/'link').unlink(); os.link(src,self.d/'link')
        with self.assertRaises(ValueError): safeio.seal(root,allow)
        (self.d/'link').unlink()
        with patch('safeio.G',1):
            with self.assertRaises(ValueError): safeio.seal(root,allow)
        src.write_text('changed')
        with self.assertRaises(ValueError): safeio.seal(root,allow)

    def test_before_image_parser(self):
        f=self.d/'img'; f.write_bytes(b'not image')
        with patch('image.header',side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError,'image pin'): image.extract(self.d,f,H,self.d/'status')
        h=bytearray(104); h[:4]=b'QFI\xfb'; struct.pack_into('>IQIIQI',h,4,3,0,0,16,1<<20,0)
        f.write_bytes(h); self.assertEqual(image.header(f),1<<20)
        for index in (15,19,35,63,79):
            bad=bytearray(h); bad[index]=1; f.write_bytes(bad)
            with self.assertRaises(ValueError): image.header(f)

    def test_raw_gpt_ext4(self):
        # Files only. sfdisk never talks to the kernel; mke2fs -d populates
        # synthetic ext4 from a synthetic directory without mounting it.
        fs=self.d/'fs'; disk=self.d/'disk'; tree=self.d/'tree'; (tree/'var/lib/dpkg').mkdir(parents=True)
        (tree/'var/lib/dpkg/status').write_bytes(STATUS)
        with fs.open('wb') as f: f.truncate(12*safeio.M)
        subprocess.run(['/usr/sbin/mke2fs','-q','-F','-t','ext4','-L','cloudimg-rootfs','-d',tree,fs],check=True)
        with disk.open('wb') as f: f.truncate(16*safeio.M)
        subprocess.run(['/usr/sbin/sfdisk','--quiet','--no-reread','--no-tell-kernel',disk],
                       input=b'label: gpt\nstart=2048,size=1024,type=U\nstart=4096,size=24576,type=L\n',check=True)
        with fs.open('rb') as src, disk.open('r+b') as dst:
            dst.seek(4096*512); shutil.copyfileobj(src,dst)
        with disk.open('r+b') as f:
            f.seek(-512,2); b=f.read(1); f.seek(-512,2); f.write(b'!')
        with self.assertRaises(ValueError): image.gpt(disk,disk.stat().st_size)
        with disk.open('r+b') as f: f.seek(-512,2); f.write(b)
        out=self.d/'out'
        self.assertEqual(image.raw_status(self.d,disk,out)['partition_start'],4096)
        self.assertEqual(out.read_bytes(),STATUS)

    def test_provenance_and_solver(self):
        pkg='fixture-pkg'; ver='2:3-1'; path=self.d/'main_Packages'
        row=f'Package: {pkg}\nVersion: {ver}\nArchitecture: all\nFilename: pool/main/f/{pkg}/{pkg}_3-1_all.deb\nSize: 4\nSHA256: {H}\nDescription: fixture\n\n'
        path.write_text(row); sources={path:{'component':'main'}}
        status=self.d/'status'; status.write_bytes(STATUS)
        ops = snapshot.resolve(self.d,status,sources,[pkg,'fixture-base'],[])
        self.assertEqual(ops,{pkg:(ver,'all')})
        lock,origin=snapshot.selection(sources,ops); self.assertEqual(next(iter(lock.values()))['version'],ver)
        self.assertEqual(next(iter(origin.values()))['size'],4)
        with self.assertRaises((ValueError,KeyError)): snapshot.resolve(self.d,status,[],[pkg],[])
        for bad in (row.replace('/main/f/','/main/../'),row+row.replace(H,'b'*64),row.replace('Architecture: all','Architecture: i386')):
            path.write_text(bad)
            with self.assertRaises(ValueError): snapshot.selection(sources,ops)

    def test_index_pins(self):
        name='main/binary-amd64/Packages.xz'
        row=f'Origin: Ubuntu\nSuite: resolute\nCodename: resolute\nArchitectures: amd64\nComponents: main\nDate: Sat, 07 Nov 2026 12:00:00 +0000\nSHA256:\n {H} 40 {name}\n'
        self.assertEqual(snapshot.index_pin(row,'resolute',name),(H,40))
        for bad in (row.replace('Origin: Ubuntu','Origin: other'),row.replace('07 Nov','12 Nov'),row+f' {H} 40 {name}\n',row.replace('amd64/Packages','i386/Packages')):
            with self.assertRaises(ValueError): snapshot.index_pin(bad,'resolute',name)

    def test_pinned_local_deb_closure(self):
        def deb(name, dep=''):
            root = self.d/(name+'-src'); (root/'DEBIAN').mkdir(parents=True)
            (root/'DEBIAN/control').write_text(f'Package: {name}\nVersion: 1\nArchitecture: amd64\n'
                'Maintainer: Fixture <synthetic@example.invalid>\nDescription: local fixture\n'+dep)
            out=self.d/(name+'_1_amd64.deb')
            subprocess.run(['dpkg-deb','--build',root,out],check=True,stdout=subprocess.DEVNULL)
            return out
        dep=deb('fixture-provider','Provides: fixture-virtual\n')
        cf=deb('fixture-pinned','Depends: fixture-virtual\n')
        src=self.d/'isolated_Packages'
        src.write_text('Package: fixture-provider\nVersion: 1\nArchitecture: amd64\nProvides: fixture-virtual\n'
            f'Filename: pool/main/f/fixture-provider/{dep.name}\nSize: {dep.stat().st_size}\nSHA256: {safeio.digest(dep)}\n'
            'Description: fixture\n\n')
        status=self.d/'status'; status.write_bytes(STATUS)
        first=snapshot.resolve(self.d,status,[src],['fixture-base'],[cf])
        self.assertEqual(set(first),{'fixture-pinned','fixture-provider'})
        stage.deb_id(self.d,cf,dict(name='fixture-pinned',version='1',architecture='amd64'))
        self.assertEqual(first,snapshot.resolve(self.d,status,[],['fixture-base'],[dep,cf]))
        with self.assertRaises(ValueError): snapshot.resolve(self.d,status,[],['fixture-base'],[cf])

    def test_real_signatures_synthetic_authority(self):
        # Transient synthetic signing key, never an operational trust root.
        # Substitutions here apply to this test process only, including owner
        # of the fixture file. No production trust override exists.
        home=self.d/'gnupg'; home.mkdir(mode=0o700)
        self.addCleanup(subprocess.run,['gpgconf','--homedir',home,'--kill','gpg-agent'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        cmd=['gpg','--homedir',home,'--batch','--no-tty','--pinentry-mode','loopback','--passphrase','']
        def gpg(*args):
            return subprocess.check_output([*cmd,*args],stderr=subprocess.DEVNULL,timeout=15)
        gpg('--quick-generate-key','Synthetic <fixture@example.invalid>','ed25519','sign','1d')
        ring=self.d/'ring.gpg'; ring.write_bytes(gpg('--export'))
        msg=self.d/'message'; msg.write_bytes(b'Origin: Fixture\n')
        sg=self.d/'message.sig'; gpg('--output',sg,'--detach-sign',msg)
        ir=self.d/'InRelease'; gpg('--output',ir,'--clearsign',msg)
        ring.chmod(0o600); actual=ring.lstat()
        with patch('image.ARCHIVE',str(ring)), patch('image.checked_bytes'):
            self.assertEqual(image.signed(self.d,str(ring),ir),msg.read_bytes())
            image.signed(self.d,str(ring),msg,sg)
            msg.write_bytes(b'Origin: Tampered\n')
            with self.assertRaises(ValueError): image.signed(self.d,str(ring),msg,sg)

    def test_unsigned_metadata_refused(self):
        f=self.d/'InRelease'; f.write_text('No signature')
        with patch('image.ARCHIVE','/usr/share/keyrings/ubuntu-archive-keyring.gpg'), patch('image.checked_bytes'), self.assertRaises(ValueError):
            image.signed(self.d,image.ARCHIVE,f)


if __name__=='__main__': unittest.main()
