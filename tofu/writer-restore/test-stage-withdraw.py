"""Linux temporary files only. All service, deployment and identity APIs mocked."""
from contextlib import ExitStack
import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import stage_withdraw as w


class Withdraw(unittest.TestCase):
    def setUp(self):
        if os.getuid() != 0:
            self.skipTest("root ownership fixture")
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        root = Path(self.stack.enter_context(TemporaryDirectory()))
        self.other = root / "owner"
        self.other.write_bytes(b"preserve")

        def replace(obj, **values):
            self.stack.enter_context(patch.multiple(obj, **values))

        self.control = root / "control"
        self.control.mkdir(mode=0o700)
        self.digest = hashlib.sha256(b"empty").hexdigest()
        ids = {name: index for index, name in enumerate(w.unit.ROLES)}
        ids["broker"] = os.getuid()
        self.local = SimpleNamespace(worker_uids=ids, worker_gids=ids,
                                     unit_sha256=self.digest, entry_hashes={})
        self.authority = Mock()
        self.authority.staff_denied.return_value = True
        self.authority.owns.return_value = True
        self.authority.retire_once.return_value = True
        replace(w.service, _CONTROL=self.control, INSTALLATION=self.local)
        replace(w, LIB=root / "lib", SCRATCH=root / "scratch")
        replace(w.pwd, getpwall=Mock(return_value=[]))
        replace(w.unit, BASE=root / "entries", FRAGMENT=root / "unit", HOLD=root / "hold",
                _trusted=Mock(), _host=Mock(), _effective=Mock(), _manager=Mock(),
                _quiet=Mock(), _retired=Mock(), _locked=Mock(), stopped=Mock(return_value=True),
                removed=Mock(return_value=True))
        w.unit.FRAGMENT.symlink_to("/dev/null")
        w.unit.HOLD.mkdir(mode=0o700)
        with w.service._locked() as fd:
            w.service._claim(fd, "withdraw", b"held\n")
        w.SCRATCH.mkdir(mode=0o700)
        self.files = {}
        for path, names in ((w.unit.BASE, ("launch", *w.unit.ROLES)), (w.LIB, ("main.py",))):
            path.mkdir()
            path.chmod(0o755)
            for name in names:
                file = path / name
                file.write_bytes(b"empty")
                file.chmod(0o644)
                self.files[file] = (0o644, self.digest)
                if path == w.unit.BASE:
                    self.local.entry_hashes[name] = self.digest

    def remove(self, hold=None):
        return w.remove(self.local, self.files, self.authority, hold)

    def test_completed(self):
        for name in ("hold", "cutoff-empty"):
            (w.unit.HOLD / name).write_bytes(b"empty")
        with w.service._locked() as fd:
            w.service._claim(fd, "start", w.service._line(dict(pin="pin")))
            w.service._claim(fd, "observed", w.service._line(dict(hold=self.digest, pin="pin")))
        self.assertIs(self.remove(self.digest), True)
        self.assertEqual(self.authority.retire_once.call_count, 5)
        self.assertEqual((w.unit.HOLD / "hold").read_bytes(), b"empty")
        self.assertEqual(self.other.read_bytes(), b"preserve")
        self.assertEqual(os.readlink(w.unit.FRAGMENT), "/dev/null")
        self.assertFalse(any(p.exists() for p in (w.unit.BASE, w.LIB, w.SCRATCH)))
        w.unit.removed.assert_called_once()

    def test_never_started(self):
        self.assertIs(self.remove(), True)
        w.unit.removed.assert_not_called()

    def test_drift_before_any_deletion(self):
        self.authority.staff_denied.return_value = False
        self.assertRaises(RuntimeError, self.remove)
        self.authority.staff_denied.return_value = True
        self.authority.owns.return_value = None
        self.assertRaises(RuntimeError, self.remove)
        self.authority.owns.return_value = True
        with w.service._locked() as fd:
            w.service._claim(fd, "start", w.service._line(dict(pin="pin")))
        self.assertRaises(RuntimeError, self.remove)
        self.assertRaises(FileNotFoundError, self.remove, self.digest)
        self.assertTrue(all(p.exists() for p in self.files))
        self.authority.retire_once.assert_not_called()

    def test_extras_and_substitution(self):
        extra = w.SCRATCH / "extra"
        extra.touch()
        self.assertRaises(RuntimeError, self.remove)
        extra.unlink()
        target = w.LIB / "main.py"
        target.write_bytes(b"new")
        self.assertRaises(RuntimeError, self.remove)
        target.unlink()
        target.symlink_to(self.other)
        self.assertRaises(RuntimeError, self.remove)
        self.assertTrue((w.unit.BASE / "launch").exists())
        self.assertEqual(self.other.read_bytes(), b"preserve")

    def test_partial_retirement_keeps_hold(self):
        self.authority.retire_once.side_effect = [True, False]
        self.assertRaises(RuntimeError, self.remove)
        self.assertTrue((self.control / "inverse").exists())
        self.assertEqual(os.readlink(w.unit.FRAGMENT), "/dev/null")
        self.assertRaises(RuntimeError, self.remove)
        self.assertRaises(FileNotFoundError, w.verified, self.local, self.authority, None)
        self.assertEqual(self.authority.retire_once.call_count, 2)


if __name__ == "__main__":
    unittest.main()
