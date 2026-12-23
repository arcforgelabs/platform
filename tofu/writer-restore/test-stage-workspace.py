"""No network, credentials, public files or real jobs."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
import stage_workspace as workspace


class Check(unittest.TestCase):
    @unittest.skipUnless(os.getresuid() == os.getresgid() == (0,)*3, "root file ownership fixture")
    def test_paths(self):
        self.enterContext(patch.object(workspace.SourceOwner, "strict_main"))
        original = Path.cwd(),os.environ.get("HOME")
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        job = root / "writer-restore.abc123"
        plan = job / "tree/tofu/writer-restore"
        for path in job,job/"tree",job/"tree/tofu",plan,job/"home":
            path.mkdir(mode=0o700)
        marker = job/"tree/.platform-approved-source"
        source = "1"*40
        marker.write_text(source+"\n")
        (plan/"versions.tf").write_bytes(b"fixture")
        auth = workspace.SourceOwner(None,None,source,None)
        auth.strict_main.return_value = True
        with patch.object(workspace,"_ROOT", root),patch.object(workspace.unit,"_trusted"), \
                patch.object(workspace.native,"VERSIONS",workspace.native.digest(b"fixture")), \
                patch.object(workspace.native,"locked",return_value=9),patch.object(os,"getgroups",return_value=[]):
            with self.assertRaises(TimeoutError),workspace.workspace(job, source, auth):
                self.assertEqual((Path.cwd(),os.environ["HOME"]),(plan,str(job/"home")))
                raise TimeoutError()
            self.assertEqual((Path.cwd(),os.environ.get("HOME")),original)
            auth.strict_main.return_value = False
            with self.assertRaises(RuntimeError),workspace.workspace(job,source,auth):
                self.fail()
            auth.strict_main.return_value = True
            marker.write_text("2"*40+"\n")
            with self.assertRaises(RuntimeError),workspace.workspace(job,source,auth):
                self.fail()

if __name__ == "__main__":
    unittest.main()
