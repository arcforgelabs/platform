"""Temporary files and a simulated service manager. No user or system changes."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main, skipUnless
from unittest.mock import Mock, patch
from hashlib import sha256
import install_expiry as m


@skipUnless(os.getuid()==0, "root-owned directory fixture")
class Install(TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory(dir="/root")))
        self.owner = Mock()
        for check in ("no_enablement_links", "owns_expiry", "staff_denied", "no_pending_dispatch", "no_provider_access",
                      "reserve_once","created","created_exact","staged","staged_exact","expiry_denied",
                      "deadline_matches","original_boot_unstarted","cancel_unstarted_once"):
            getattr(self.owner,check).return_value = True
        digest = sha256(b"offline").hexdigest()
        self.files = dict.fromkeys(m.inverse._FILES,digest)
        self.enterContext(patch.multiple(m.x, STATE=root/"records", STAFF=root/"staff", UNITS=root,
            PACKAGE="a"*64, FRAGMENT="b"*64, TIMER=digest, EXPIRY=digest, STAFF_SHA256="c"*64))
        self.enterContext(patch.multiple(m.unit, FRAGMENT=root/"main",GROUP=root/"group"))
        self.enterContext(patch.object(m.x.service,"_CONTROL",root/"control"))
        self.enterContext(patch.multiple(m.inverse,_PATH=root/"payload",_run=Mock(),_quiet=Mock(),
            _state=Mock(return_value=dict(ActiveState="inactive",LoadState="not-found"))))
        m._link().parent.mkdir()
        self.data = dict.fromkeys(m._paths(self.files),b"offline")
        self.assertTrue(m.stage(self.owner,self.files,self.data))

    def test_retire_before_activation(self):
        self.assertTrue(m.reconcile_before_start(self.owner,self.files))
        self.assertTrue(m.x.STATE.exists())
        self.assertFalse(any(p.exists() for p in self.data))

    def test_unproven_owner(self):
        self.owner.created_exact.return_value = False
        with self.assertRaises(RuntimeError):
            m.reconcile_before_start(self.owner,self.files)
        self.owner.cancel_unstarted_once.assert_not_called()
        self.assertTrue(all(p.exists() for p in self.data))

    def test_no_boot_link_before_claim(self):
        self.owner.commit_start_once.return_value = False
        self.owner.pickup_deadline_matches.return_value = True
        with patch.object(m.x,"prepare_pickup"), patch.object(m.x,"_pickup_record",return_value=({},0)):
            with self.assertRaises(RuntimeError):
                m.start_guard(self.owner,self.files,"f"*64)
        self.owner.commit_start_once.assert_called_once()
        self.assertFalse(m._link().is_symlink())

    def test_refuse_existing_enablement(self):
        m._link().symlink_to(m.x.UNITS/m.inverse._TIMER)
        with self.assertRaises(RuntimeError):
            m.reconcile_before_start(self.owner,self.files)
        self.assertTrue(m._link().is_symlink())
        self.owner.cancel_unstarted_once.assert_not_called()


if __name__ == "__main__":
    main()
