"""Offline root-owned fixture with simulated independent evidence and manager."""
from pathlib import Path
import os
import runpy
import unittest
from unittest.mock import Mock, patch
from tempfile import TemporaryDirectory
import release_records as r


class MountIdentity(unittest.TestCase):
    def test_local_mount_only(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/"entry"
            path.touch()
            info = path.lstat()
            original = r._stat_identity

            def read(child, parent):
                def view(name, st):
                    return (*original(name, st)[:2], child if name == path else parent)
                with patch.object(r, "_stat_identity", view):
                    return r._birth(path, info)

            self.assertEqual(read(17, 17), read(42, 42))
            with self.assertRaises(RuntimeError):
                read(42, 17)
            moved = Path(folder)/"new"
            moved.mkdir()
            before = r._birth(path, info)
            new = path.rename(moved/path.name)
            self.assertNotEqual(before, r._birth(new, new.lstat()))


@unittest.skipUnless(os.getuid() == 0, "root fixture")
class RecordsTest(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(TemporaryDirectory(dir="/root")))
        self.enterContext(patch.object(r, "ROOT", tmp/"receipt"))
        self.evidence = Mock()
        for name in ("original_boot_unstarted", "claimed_idle", "pickup_deadline_matches",
                     "original_boot_custody", "no_provider_use", "no_outstanding_admission"):
            getattr(self.evidence, name).return_value = True
        self.evidence.staff_history.return_value = "never-admitted"
        base = runpy.run_path(str(Path(r.install.__file__).with_name("test-install-expiry.py")))
        original = r.install.stage

        def stage(owner, files, data):
            self.record = r.Records(files, "e"*64, self.evidence)
            for name in ("reserve_once", "created", "staged", "created_exact", "staged_exact",
                         "original_boot_unstarted", "cancel_unstarted_once", "claimed_idle",
                         "commit_start_once", "cancel_claimed_once"):
                setattr(owner, name, getattr(self.record, name))
            return original(owner, files, data)

        with patch.object(r.install, "stage", stage):
            base["Install"].setUp(self)
        self.paths = self.record.paths
        self.owner.pickup_deadline_matches.return_value = True
        self.owner.only_enablement_link.return_value = True
        self.owner.original_boot_custody.return_value = True
        self.owner.no_provider_use.return_value = True
        self.owner.no_outstanding_admission.return_value = True
        self.owner.staff_history.return_value = "never-admitted"
        r.expiry.prepare_pickup(self.record.reservation)

    def test_cancel(self):
        self.assertTrue(r.install.reconcile_before_start(self.owner, self.files))
        with self.assertRaises((RuntimeError, OSError)):
            self.record.commit_start_once()

    def test_stage(self):
        with self.assertRaises(FileExistsError):
            self.record.reserve_once(self.paths)
        self.assertTrue(self.record.commit_start_once())
        with self.assertRaises(FileExistsError):
            self.record.commit_start_once()
        with self.assertRaises(RuntimeError):
            self.record.cancel_unstarted_once(self.paths)
        link = r.install._link()
        link.symlink_to(r.expiry.UNITS / r.inverse._TIMER)
        self.assertTrue(self.record.created(link, link.lstat()))
        row = r.claimed.inactive_pickup(self.owner)
        info = link.lstat()
        identity = (info.st_dev, info.st_ino, info.st_ctime_ns)
        self.evidence.claimed_idle.return_value = False
        with self.assertRaises(RuntimeError):
            self.record.claimed_idle(self.paths, row, identity)
        self.evidence.claimed_idle.return_value = True
        self.assertTrue(self.record.cancel_claimed_once(self.paths, row, identity, "never-admitted"))
        with self.assertRaises(FileExistsError):
            self.record.cancel_claimed_once(self.paths, row, identity, "never-admitted")

    def test_substitute(self):
        path = next(iter(self.paths))
        other = path.with_name("other")
        other.write_bytes(path.read_bytes())
        other.chmod(0o644)
        other.replace(path)
        with self.assertRaises(RuntimeError):
            self.record.staged_exact(self.paths)


if __name__ == "__main__":
    unittest.main()
