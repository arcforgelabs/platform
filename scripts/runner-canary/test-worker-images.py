"""Private local files and synthetic public keys. No build, upload or sign-in."""
from importlib import import_module
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

import worker_images as renderer


class Test(unittest.TestCase):
    def setUp(self):
        self.context = context = import_module("test-cloud-images").Context()
        self.addCleanup(context.doCleanups)
        context.setUp()
        self.out, self.mapping = context.out, context.mapping
        self.identity = renderer.cloud_jobs.Identity(renderer.cloud_jobs.APPROVED_INVENTORY,
            context.args[-1], "e"*64, b"a"*32, b"b"*32, "c"*64)
        self.record = renderer.Reviewed(self.identity, "d"*64, b"e"*32,b"f"*32)

    def test_unapproved(self):
        with patch.object(renderer,"APPROVED",None), self.assertRaises(RuntimeError):
            renderer.render(self.out,self.mapping)
        self.assertFalse(self.out.exists())

    def test_mismatched_release(self):
        with patch.object(renderer,"APPROVED",self.record), patch.object(
                renderer.writer_release,"ISSUER_QUALIFICATION","9"*64), self.assertRaises(RuntimeError):
            renderer.render(self.out,self.mapping)
        self.assertFalse(self.out.exists())

    def test_duplicate_key(self):
        with patch.object(renderer,"APPROVED",self.record._replace(owner=self.identity.dispatch)), patch.object(
                renderer.writer_release,"ISSUER_QUALIFICATION","d"*64), patch.object(
                renderer.writer_release,"DELEGATION_SHA256","c"*64), self.assertRaises(RuntimeError):
            renderer.render(self.out,self.mapping)
        self.assertFalse(self.out.exists())

    def test_five_qualified_images(self):
        # Model an independently reviewed source in a disposable, offline tree.
        src = self.out.parent/"src"
        src.mkdir()
        for name, data in renderer.cloud_images.modules().items():
            (src/(name+".py")).write_bytes(data)
        shutil.copytree(renderer.cloud_images.ROOT/"openbao",src/"openbao")
        release = src/"writer_release.py"
        body = release.read_text().replace("ISSUER_QUALIFICATION = None",'ISSUER_QUALIFICATION = "d"*64')
        release.write_text(body.replace("DELEGATION_SHA256 = None",'DELEGATION_SHA256 = "c"*64'))
        with patch.object(renderer,"APPROVED",self.record), patch.object(
                renderer.writer_release,"ISSUER_QUALIFICATION","d"*64), patch.object(
                renderer.writer_release,"DELEGATION_SHA256","c"*64), patch.object(
                renderer.cloud_images,"ROOT",src):
            result = renderer.render(self.out,self.mapping)
        self.assertEqual(len(result),5)
        for lane in result:
            root = self.out/("writer-"+lane)
            self.assertNotIn('entry["DISPATCH_KEY"] is None or ',(root/"Dockerfile").read_text())
            self.assertEqual((root/"modules/writer_release.py").read_bytes(),release.read_bytes())
            subprocess.run([sys.executable,"-IB","-c","""
import sys, runpy
sys.path.insert(0,sys.argv[1])
entry = runpy.run_path("entry.py")
assert entry["qualified"]() == sys.argv[2]
assert entry["writer_release"].ISSUER_QUALIFICATION == "d"*64
assert not entry["writer_release"].RELEASES
""",str(root/"modules"),self.identity.network],cwd=root,check=True,timeout=10)


if __name__ == "__main__":
    unittest.main()
