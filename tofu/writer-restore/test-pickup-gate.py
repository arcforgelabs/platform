"""Isolated fixtures with no real permission files."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main, skipUnless
from unittest.mock import Mock,patch
from hashlib import sha256
import os
import pickup_gate as g


@skipUnless(os.getuid()==0, "root-owned files")
class Gate(TestCase):
    def setUp(self):
        self.path=Path(self.enterContext(TemporaryDirectory(dir="/root")))
        staff=self.path/"permit"
        staff.write_bytes(b"fixture")
        self.enterContext(patch.multiple(g.expiry,STAFF=staff, STAFF_SHA256=sha256(b"fixture").hexdigest(),
            TIMER="a"*64,EXPIRY="b"*64,FRAGMENT="c"*64,PACKAGE="d"*64))
        self.enterContext(patch.object(g,"ROOT",self.path))
        self.owner=Mock()
        for k in ("pickup_owned","retirement_armed","staff_denied","logins_retired","retirement_observed"):
            getattr(self.owner,k).return_value=True
        self.pin="e"*64
        self.enterContext(patch.object(g.expiry, "guarded",return_value=True))
        self.enterContext(patch.object(g.expiry, "picked"))
        self.gate=g.Pickup(self.pin,self.owner)

    def test_consumed(self):
        self.assertTrue(self.gate.close_admission_once(self.pin,os.getpid()))
        self.assertFalse(g.expiry.STAFF.exists())
        with self.assertRaises(RuntimeError):
            self.gate.close_admission_once(self.pin,os.getpid())
        self.assertTrue(self.gate.logins_retired(self.pin))
        self.owner.retirement_observed.return_value=False
        self.assertFalse(self.gate.record_retirement(self.pin,"linode",False))
        self.assertIn(b'"command_accepted":false',(self.path/"linode").read_bytes())
        with self.assertRaises(RuntimeError):
            self.gate.pickup_current(self.pin,os.getpid())

    def test_independent_denial_required(self):
        self.owner.staff_denied.return_value=False
        with self.assertRaises(RuntimeError):
            self.gate.close_admission_once(self.pin,os.getpid())
        self.assertFalse(g.expiry.STAFF.exists())
        self.assertFalse((self.path/"closed").exists())

    def test_unknown_file(self):
        g.expiry.STAFF.write_bytes(b"other")
        with self.assertRaises(RuntimeError):
            self.gate.close_admission_once(self.pin,os.getpid())
        self.assertEqual(g.expiry.STAFF.read_bytes(),b"other")


if __name__=="__main__":
    main()
