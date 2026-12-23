"""Temporary directories only. Reuse the staged installer fixture and simulated manager."""
from pathlib import Path
import runpy
import unittest

import claimed_expiry as c


fixture = runpy.run_path(str(Path(c.stage.__file__).with_name("test-install-expiry.py")))["Install"].setUp


@unittest.skipUnless(c.os.getuid() == 0, "root-owned files fixture")
class Claimed(unittest.TestCase):
    def setUp(self):
        fixture(self)
        self.owner.claimed_idle.return_value = True
        self.owner.cancel_claimed_once.return_value = True
        for key in ("original_boot_custody", "no_provider_use", "no_outstanding_admission",
                    "no_enablement_links", "pickup_deadline_matches"):
            getattr(self.owner, key).return_value = True
        self.owner.staff_history.return_value = "never-admitted"
        c.expiry._claim("pickup", c.expiry.service._line(dict(
            controller=103, ticks=47, reservation="e"*64, utc=10**9, elapsed=12, mono=12,
            package=c.expiry.PACKAGE, staff=c.expiry.STAFF_SHA256, boot=c.expiry._boot())))

        def show(op, *args):
            if op == "show":
                return f"Names={args[-1]}\nDropInPaths=\nNeedDaemonReload=no\n".encode()
            self.assertEqual(op, "daemon-reload")
        c.inverse._run.side_effect = show

    def test_missing(self):
        self.assertTrue(c.reconcile_claimed(self.owner, self.files))
        self.owner.cancel_claimed_once.assert_called_once()
        with self.assertRaises(RuntimeError):
            c.reconcile_claimed(self.owner, self.files)
        self.owner.cancel_claimed_once.assert_called_once()

    def test_linked(self):
        link = c.stage._link()
        link.symlink_to(c.expiry.UNITS / c.inverse._TIMER)
        self.owner.only_enablement_link.return_value = True
        self.owner.created_exact.side_effect = lambda path, info: path != link
        with self.assertRaises(RuntimeError):
            c.reconcile_claimed(self.owner, self.files)
        self.assertTrue(link.is_symlink())
        self.owner.cancel_claimed_once.assert_not_called()
        self.owner.created_exact.side_effect = None
        self.assertTrue(c.reconcile_claimed(self.owner, self.files))
        self.assertFalse(link.is_symlink())

    def test_incomplete_evidence(self):
        for key in ("original_boot_custody", "no_provider_use", "no_outstanding_admission",
                    "no_enablement_links", "pickup_deadline_matches"):
            check = getattr(self.owner, key)
            check.return_value = None
            with self.assertRaises(RuntimeError):
                c.reconcile_claimed(self.owner, self.files)
            check.return_value = True
        self.owner.staff_history.return_value = "one-spent-closed"
        with self.assertRaises(RuntimeError):
            c.reconcile_claimed(self.owner, self.files)
        self.owner.cancel_claimed_once.assert_not_called()

    def test_bad_pickup(self):
        row = c.inactive_pickup(self.owner)
        for change in ({"ticks": False}, {"reservation": "x"}, {"staff": "e"*64}, {"extra": 0}):
            (c.expiry.STATE/"pickup").write_bytes(c.expiry.service._line(dict(row, **change)))
            for func in (c.reconcile_claimed, c.stage.reconcile_before_start):
                with self.assertRaises(RuntimeError):
                    func(self.owner, self.files)
        self.owner.cancel_unstarted_once.assert_not_called()
        self.owner.cancel_claimed_once.assert_not_called()

    def test_pickup_preclaim(self):
        self.assertTrue(c.stage.reconcile_before_start(self.owner, self.files))
        self.assertTrue((c.expiry.STATE/"pickup").exists())

    def test_unknown_or_seen(self):
        self.owner.claimed_idle.return_value = None
        with self.assertRaises(RuntimeError):
            c.reconcile_claimed(self.owner, self.files)
        self.owner.claimed_idle.return_value = True
        for marker in ("watching", "picked", "deadline", "seen"):
            c.expiry._claim(marker, b"held\n")
            for func in (c.reconcile_claimed, c.stage.reconcile_before_start):
                with self.assertRaises(RuntimeError):
                    func(self.owner, self.files)
            (c.expiry.STATE/marker).unlink()
        self.owner.cancel_unstarted_once.assert_not_called()
        self.owner.cancel_claimed_once.assert_not_called()
        self.assertTrue(all(p.exists() for p in self.data))


if __name__ == "__main__":
    unittest.main()
