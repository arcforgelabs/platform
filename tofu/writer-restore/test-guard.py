"""Local clock and receipt fixtures. No service actions."""
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, main, skipUnless
from unittest.mock import patch, Mock
from tempfile import TemporaryDirectory
from hashlib import sha256
import os
import time
import package_expiry as x


@skipUnless(os.getuid()==0,"ownership fixture")
class Guard(TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory(dir="/root")))
        state = root/"state"
        state.mkdir(mode=0o700)
        self.enterContext(patch.multiple(x,STATE=state,STAFF=root/"permit",
            STAFF_SHA256=sha256(b"permit").hexdigest(),PACKAGE="a"*64,FRAGMENT="b"*64,
            TIMER="c"*64,EXPIRY="d"*64,_manager=Mock(),_shutdown=Mock(),_stopped=Mock()))
        self.enterContext(patch.object(x.service,"_CONTROL",root/"control"))
        self.enterContext(patch.object(os,"getgroups",return_value=[]))
        self.enterContext(patch.object(os,"getppid",return_value=1))
        scope=root/"group"
        scope.write_text("0::/system.slice/writerstage-expiry.service\n")
        self.enterContext(patch.object(x,"CUSTODY",scope))
        self.pin="e"*64
        x.prepare_pickup(self.pin)

    def test_two_phases(self):
        with self.assertRaises(FileNotFoundError):
            x.guarded(self.pin)
        x.expire()
        self.assertTrue(x.guarded(self.pin))
        local=SimpleNamespace(reservation=self.pin,package_sha256=x.PACKAGE,unit_sha256=x.FRAGMENT,
            attempt=1,window=SimpleNamespace(end=int(time.time())+1199,check=lambda _: "f"*64))
        with self.assertRaises(RuntimeError):
            x.arm(local)
        x.picked(self.pin)
        local.reservation = "b"*64
        with self.assertRaises(RuntimeError):
            x.arm(local)
        local.reservation = self.pin
        x.arm(local)
        x.expire()
        self.assertTrue(x.admitted(local))
        with self.assertRaises(RuntimeError):
            x.guarded(self.pin)
        with self.assertRaises(RuntimeError):
            x.arm(local)

    def test_lost_before_claim(self):
        x.expire()
        x.STAFF.write_bytes(b"permit")
        with patch.object(x,"_owner",return_value=-1):
            x.expire()
        x._shutdown.assert_called_once()
        self.assertFalse(x.STAFF.exists())

    def test_late_grant(self):
        x.expire()
        x.STAFF.write_bytes(b"permit")
        with patch.object(x,"_clock",return_value=tuple(v+61*x._SEC for v in x._clock())):
            x.expire()
        self.assertFalse(x.STAFF.exists())
        x._shutdown.assert_called_once()


if __name__=="__main__":
    main()
