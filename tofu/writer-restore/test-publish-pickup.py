"""All paths are isolated fixtures. Check syntax using the local parser only."""
from tempfile import TemporaryDirectory
from pathlib import Path
from hashlib import sha256
import os
from unittest import TestCase, main, skipUnless
from unittest.mock import Mock,patch
import publish_pickup as job


@skipUnless(os.getuid()==0,"root ownership fixture")
class Permit(TestCase):
    def setUp(self):
        root=Path(self.enterContext(TemporaryDirectory(dir="/root")))
        self.state=root/"state"
        self.state.mkdir(mode=0o700)
        entry=root/"entry"
        entry.write_bytes(b"fixture")
        entry.chmod(0o700)
        self.enterContext(patch.object(job,"ENTRY",entry))
        self.enterContext(patch.object(job.pickup,"ROOT",root))
        self.enterContext(patch.multiple(job.expiry,STAFF=root/"test-permit",STATE=self.state,
                          STAFF_SHA256=sha256(job.RULE).hexdigest(),guarded=Mock(return_value=True)))
        self.owner=Mock()
        for key in ("hardware_operator","staff_denied","ready","exact_command_only"):
            getattr(self.owner,key).return_value=True
        self.args=self.owner,"f"*64,sha256(b"fixture").hexdigest()

    def test_permit(self):
        self.assertTrue(job.publish_once(*self.args))
        self.assertEqual(job.expiry.STAFF.read_bytes(),job.RULE)
        job.expiry._staff_off()
        with self.assertRaises(FileExistsError):
            job.publish_once(*self.args)

    def test_denied(self):
        self.owner.exact_command_only.return_value=False
        with self.assertRaises(RuntimeError):
            job.publish_once(*self.args)
        self.assertFalse(job.expiry.STAFF.exists())

    def test_interrupted_publication(self):
        original=job._publish
        def race(folder):
            job.expiry._cancel_publication()
            job.expiry._staff_off()
            original(folder)
        with patch.object(job,"_publish",side_effect=race), self.assertRaises(RuntimeError):
            job.publish_once(*self.args)
        self.assertFalse(job.expiry.STAFF.exists())
        self.assertFalse(job.expiry._pending().exists())

    def test_stopped(self):
        job.expiry.guarded.return_value=False
        with self.assertRaises(RuntimeError):
            job.publish_once(*self.args)
        self.assertFalse(job.expiry.STAFF.exists())


if __name__=="__main__":
    main()
