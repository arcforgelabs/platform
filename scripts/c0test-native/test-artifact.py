#!/usr/bin/python3
"""Synthetic local binary identity proof, NOT installed root ownership proof."""
import hashlib, importlib.util, os, pathlib, stat, tempfile, types, unittest
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('native_artifact',pathlib.Path(__file__).with_name('artifact.py'))
a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)
class Predicate(unittest.TestCase):
    def test_fixed_namespace(self):
        for shelf in ('/tmp/arbitrary','/opt/platform-tools/current','/opt/platform-tools/releases/'+'a'*40+'/../b'):
            with self.assertRaises(a.Refused): a.acquire(shelf,'a'*64)
    def test_root_mode_predicate(self):
        for uid,gid,mode,ok in ((0,0,0o755,True),(0,0,0o644,True),(1000,0,0o755,False),(0,1000,0o755,False),(0,0,0o775,False),(0,0,0o777,False),(0,0,0o4755,False)):
            s=types.SimpleNamespace(st_uid=uid,st_gid=gid,st_mode=stat.S_IFREG|mode)
            if ok:a._check(s)
            else:
                with self.assertRaises(a.Refused):a._check(s)
class Bytes(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='c0test-native-production-identity-',dir='/tmp')
        self.path=pathlib.Path(self.tmp.name);self.root=os.open(self.path,os.O_RDONLY|os.O_DIRECTORY)
        self.data=b'\x7fELF\x02\x01\x01\x00\xff\xfe'+bytes(range(256))
        self.f=self.path/'platform-c0test-inspect';self.f.write_bytes(self.data);self.f.chmod(0o755)
        # Only the root-owner predicate is synthetic here. Descriptor, bytes,
        # namespace and mutation checks use actual kernel files and fds.
        def synthetic_owner(s,mode=None):
            if s.st_mode & 0o7022 or (mode is not None and stat.S_IMODE(s.st_mode)!=mode):a._refuse()
        self.p=patch.object(a,'_check',synthetic_owner);self.p.start()
        self.fd=a._open(self.f.name,self.root)
        self.handle=a._Artifact([(None,'synthetic',self.root,a._identity(os.fstat(self.root)))],[(self.f.name,self.fd,a._identity(os.fstat(self.fd)),hashlib.sha256(self.data).hexdigest(),0o755,128<<20)],{})
    def tearDown(self):
        self.handle.close();self.p.stop();self.tmp.cleanup()
    def test_raw_non_utf8_and_nul_identity(self):self.assertEqual(self.handle.helper_fd(),self.fd)
    def test_mutation_after_acquisition(self):
        self.f.write_bytes(self.data[:-1]+b'x')
        with self.assertRaises(a.Refused):self.handle.helper_fd()
    def test_hash_not_text_or_stat(self):
        self.f.write_bytes(self.data[:-1]+b'x')
        # Refresh the synthetic observation identity to isolate byte hashing.
        x=list(self.handle._files[0]);x[2]=a._identity(os.fstat(self.fd));self.handle._files[0]=tuple(x)
        with self.assertRaises(a.Refused):self.handle.helper_fd()
    def test_name_replacement_same_bytes(self):
        self.f.unlink();self.f.write_bytes(self.data);self.f.chmod(0o755)
        with self.assertRaises(a.Refused):self.handle.helper_fd()
    def test_symlink_refused(self):
        (self.path/'link').symlink_to(self.f.name)
        with self.assertRaises(OSError):a._open('link',self.root)
    def test_hardlink_refused(self):
        os.link(self.f,self.path/'hard')
        with self.assertRaises(a.Refused):a._open('hard',self.root)
    def test_permission_change(self):
        self.f.chmod(0o777)
        with self.assertRaises(a.Refused):self.handle.helper_fd()
    def test_directory_permissions_refused(self):
        self.path.chmod(0o777)
        try:
            with self.assertRaises(a.Refused):self.handle.helper_fd()
        finally:self.path.chmod(0o700)
if __name__=='__main__':unittest.main(verbosity=2)
