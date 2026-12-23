"""Temporary root-owned fixtures only. No host action."""
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import patch, Mock
from tempfile import TemporaryDirectory
from hashlib import sha256
import os
import time
import package_expiry as x


class Check(TestCase):
    def setUp(self):
        if os.getuid() != 0:
            self.skipTest("root ownership fixture")
        root = Path(self.enterContext(TemporaryDirectory(dir="/root")))
        staff = root / "access"
        staff.write_bytes(b"fixed")
        state = root / "state"
        state.mkdir(mode=0o700)
        self.enterContext(patch.multiple(x, STATE=state, STAFF=staff,
            STAFF_SHA256=sha256(b"fixed").hexdigest(), PACKAGE="a"*64, FRAGMENT="b"*64,
            TIMER="c"*64, EXPIRY="d"*64, _manager=Mock(), _shutdown=Mock(), _stopped=Mock()))
        self.enterContext(patch.object(x.service,"_CONTROL",root/"control"))
        self.local = SimpleNamespace(package_sha256=x.PACKAGE, unit_sha256=x.FRAGMENT,
                      window=SimpleNamespace(end=int(time.time())+1199,check=lambda _: "f"*64), attempt=1)
        with self.assertRaises(RuntimeError):
            x.arm(self.local)
        staff.unlink()
        self.local.reservation="d"*64
        x.prepare_pickup(self.local.reservation)
        x._pickup_tick()
        x.picked(self.local.reservation)
        x.arm(self.local)

    def test_reappeared(self):
        x.STAFF.write_bytes(b"fixed")
        with self.assertRaises(RuntimeError):
            x._open(x._plan())

    def test_ack(self):
        with self.assertRaises(FileNotFoundError):
            x.admitted(self.local)
        x._claim("seen", x._beat(x._plan()))
        self.assertIs(x.admitted(self.local), True)
        with patch.object(x,"_owner",return_value=-1), self.assertRaises(RuntimeError):
            x.admitted(self.local)
        x._fence()
        with self.assertRaises(RuntimeError):
            x.admitted(self.local)

    def test_twice(self):
        self.assertIs(x.emergency(),True)
        self.assertIs(x.emergency(),True)
        self.assertFalse(x.STAFF.exists())
        x._shutdown.assert_called_once()

    def test_prior(self):
        x.service._CONTROL.mkdir()
        (x.service._CONTROL / "withdraw").touch()
        x.emergency()
        x._shutdown.assert_not_called()
        x._stopped.assert_called_once()

    def test_mismatch(self):
        x.STAFF.write_bytes(b"unrelated")
        with self.assertRaises(RuntimeError):
            x.emergency()
        x._shutdown.assert_called_once()
        self.assertEqual(x.STAFF.read_bytes(),b"unrelated")

    def test_timer_record(self):
        scope = x.STATE/"group"
        scope.write_text("0::/system.slice/writerstage-expiry.service\n")
        with patch.object(x,"CUSTODY",scope),patch.object(os,"getppid",return_value=1),patch.object(os,"getgroups",return_value=[]):
            x.expire()
            self.assertIs(x.admitted(self.local), True)
            os.utime(x.STATE/"seen", (1,1))
            with self.assertRaises(RuntimeError):
                x.admitted(self.local)
            x.expire()
            self.assertIs(x.admitted(self.local), True)
            with patch.object(x,"_owner",return_value=-1):
                x.expire()
            x._shutdown.assert_called_once()
            for name in ("denied","stop-claimed","stop-confirmed"):
                self.assertEqual((x.STATE/name).read_bytes(),b"held\n")
            with self.assertRaises(RuntimeError):
                x.admitted(self.local)

    def test_full_disk(self):
        with patch.object(x,"_claim",side_effect=OSError):
            with self.assertRaises(OSError):
                x.emergency()
        x._shutdown.assert_called_once()
        self.assertFalse(x.STAFF.exists())


if __name__ == "__main__":
    main()
