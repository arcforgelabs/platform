"""Local file fixtures only. No real system manager or account commands."""
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import stage_package as p
import stage_sdk


class Package(unittest.TestCase):
    def test_build(self):
        unit, files = p.build()
        self.assertEqual((unit, files), p.build())
        self.assertEqual({k.name for k in files if k.parent == p.unit.BASE},
                         {"launch", *p.unit.ROLES})
        for path, data in files.items():
            compile(data, str(path), "exec")
        self.assertNotIn(p.inverse.LIB / "stage_withdraw.py", files)
        self.assertNotIn(p.inverse.LIB / "stage_package.py", files)
        body = {}
        exec(files[p.inverse.LIB / "prepare-bundle.py"], body)
        raw = body["payload"]()
        self.assertEqual(raw, p.runpy.run_path(str(Path(p.__file__).with_name("prepare-bundle.py")))["payload"]())

    def fixture(self):
        if os.getuid() != 0:
            self.skipTest("root file ownership fixture")
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)

        def replace(obj, **values):
            mocked = patch.multiple(obj, **values)
            mocked.start()
            self.addCleanup(mocked.stop)

        replace(p.pwd, getpwall=Mock(return_value=[]))
        ids = {role: 800 + i for i, role in enumerate(p.unit.ROLES)}
        self.local = SimpleNamespace(worker_uids=ids, worker_gids=ids)
        replace(p, RECEIPTS=root / "receipts", RESERVE=root / "reserve",
                _run=Mock(), _account=Mock())
        replace(p.inverse, LIB=root / "lib", SCRATCH=root / "scratch")
        replace(p.service, _CONTROL=root / "control", INSTALLATION=self.local)
        replace(p.unit, BASE=root / "entries", FRAGMENT=root / "unit", HOLD=root / "hold",
                _trusted=Mock(), _host=Mock(), _manager=Mock(return_value=dict(
                    p.unit._QUIET, LoadState="not-found")), _quiet=Mock(), _retired=Mock(),
                _reserved=Mock(), admit=Mock(return_value=True))
        self.auth = Mock()
        self.auth.staff_denied.return_value = self.auth.armed.return_value = True
        wheel = b"fixture"
        replace(stage_sdk, LIB=p.inverse.LIB, PINS={"fixture.whl": sha256(wheel).hexdigest()})
        (root / "fixture.whl").write_bytes(wheel)
        self.unit, self.files = p.build(root)
        self.local.unit_sha256 = sha256(self.unit).hexdigest()
        self.local.entry_hashes = {k.name: sha256(v).hexdigest()
                                   for k, v in self.files.items() if k.parent == p.unit.BASE}
        self.local.package_sha256 = p._proof(self.local, p.manifest(self.files))

    def test_missing_or_changed_wheel(self):
        self.fixture()
        path = p.inverse.LIB / "fixture.whl"
        self.files[path] = b"changed"
        with self.assertRaises(Exception):
            self.install()
        del self.files[path]
        with self.assertRaises(Exception):
            self.install()
        self.assertFalse(p.RECEIPTS.exists())

    def install(self):
        return p.install(self.local, self.unit, self.files, self.auth)

    def test_install_no_start(self):
        self.fixture()
        self.assertIs(self.install(), True)
        self.assertEqual(p._account.call_count, 5)
        p._run.assert_called_once_with(*p.service._ARGS, "daemon-reload")
        with self.assertRaises(RuntimeError):
            self.install()
        self.assertEqual(p._account.call_count, 5)
        (p.RECEIPTS / "broker").unlink()
        with self.assertRaises(FileNotFoundError):
            p.installed(self.local, p.manifest(self.files))

    def test_prior_state_and_pin(self):
        self.fixture()
        p.RESERVE.mkdir()
        with self.assertRaises(RuntimeError):
            self.install()
        p.RESERVE.rmdir()
        self.files[p.inverse.LIB / "stage_service.py"] += b"\n"
        with self.assertRaises(RuntimeError):
            self.install()
        self.assertFalse(p.RECEIPTS.exists())
        p._account.assert_not_called()

    def test_orphan_group_and_mask(self):
        self.fixture()
        p.pwd.getpwall.return_value = [SimpleNamespace(pw_gid=800, pw_uid=5000)]
        with self.assertRaises(RuntimeError):
            self.install()
        p._account.assert_not_called()
        p.unit.FRAGMENT.symlink_to("/dev/null")
        with self.assertRaises(RuntimeError):
            p._publish(self.unit)
        self.assertEqual(os.readlink(p.unit.FRAGMENT), "/dev/null")

    def test_interruption(self):
        self.fixture()
        self.auth.armed.side_effect = [True, True, False]
        with self.assertRaises(RuntimeError):
            self.install()
        self.assertTrue((p.RECEIPTS / "owner").is_file())
        self.assertFalse((p.RECEIPTS / "installed").exists())
        self.assertFalse(p.unit.FRAGMENT.exists())
        p._run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
