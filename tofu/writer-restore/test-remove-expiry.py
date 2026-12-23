"""Fixture-only inverse, no real unit or account management."""
from hashlib import sha256
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from pathlib import Path
import os
from unittest import TestCase, main
from unittest.mock import patch, Mock

import remove_expiry as r


class Check(TestCase):
    def setUp(self):
        if os.getuid()!=0:
            self.skipTest("root file ownership")
        root = Path(self.enterContext(TemporaryDirectory(dir="/root")))
        self.pkg,self.units,self.receipts = [root/name for name in ("payload","units","records")]
        for p in (self.pkg,self.units,self.receipts):
            p.mkdir(mode=0o700)
        self.owner = Mock()
        for name in ("owns_expiry","staff_denied","provider_denials","package_removed",
                     "no_pending_dispatch","expiry_denied"):
            getattr(self.owner,name).return_value=True
        self.enterContext(patch.multiple(r,_PATH=self.pkg,_run=Mock(),
            _state=Mock(return_value=dict(LoadState="not-found",ActiveState="inactive")),_quiet=Mock()))
        self.enterContext(patch.object(r,"_links"))
        self.enterContext(patch.object(r,"_settled"))
        (self.receipts/"stop-confirmed").write_bytes(b"held\n")
        (self.receipts/"stop-confirmed").chmod(0o600)
        digest=sha256(b"approved").hexdigest()
        self.enterContext(patch.multiple(r.expiry,STATE=self.receipts,UNITS=self.units,
            PACKAGE="a"*64,FRAGMENT="b"*64,STAFF_SHA256="c"*64,TIMER=digest,
            EXPIRY=digest,_stopped=Mock()))
        for name in r._FILES:
            (self.pkg/name).write_bytes(b"approved")
            (self.pkg/name).chmod(0o644)
        for name in (r._TIMER,r._SERVICE):
            (self.units/name).write_bytes(b"approved")
        self.files = dict.fromkeys(r._FILES,digest)

    def test_ok(self):
        self.assertTrue(r.remove(self.files,self.owner))
        self.assertFalse(self.pkg.exists())
        self.assertFalse(os.listdir(self.units))
        self.assertEqual((self.receipts/"expiry-removed").read_text(),"held\n")
        self.assertEqual(r._run.call_count,2)

    def test_no_retirement(self):
        self.owner.provider_denials.return_value=False
        with self.assertRaises(RuntimeError):
            r.remove(self.files,self.owner)
        r._run.assert_not_called()
        self.assertTrue(self.pkg.exists())

    def test_other_files(self):
        (self.pkg/"other").touch()
        with self.assertRaises(RuntimeError):
            r.remove(self.files,self.owner)
        self.assertTrue((self.pkg/"other").exists())
        r._run.assert_not_called()



class Settlement(TestCase):
    def test_draining(self):
        with patch.object(r,"_state",side_effect=[dict(ActiveState="activating"),
                                                   dict(ActiveState="inactive")]), patch.object(
                r,"_quiet") as final,patch.object(r.time,"sleep") as wait:
            r._settled()
            final.assert_called_once_with(r._SERVICE)
            wait.assert_called_once()


if __name__ == "__main__":
    main()
