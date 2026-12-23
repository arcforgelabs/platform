"""Synthetic manager and process records only."""
import unittest
from unittest.mock import Mock, patch
import stage_unit as unit


class UnitChecks(unittest.TestCase):
    def test_worker_access(self):
        path = Mock()
        with patch.object(unit.os, "listxattr", return_value=[]) as attrs:
            for mode, directory in ((0o644, False), (0o755, True)):
                path.lstat.return_value.st_mode = mode
                unit._readable(path, directory)
                path.lstat.return_value.st_mode = mode & 0o700
                with self.assertRaises(RuntimeError):
                    unit._readable(path, directory)
            attrs.return_value = ["system.posix_acl_access"]
            path.lstat.return_value.st_mode = 0o644
            with self.assertRaises(RuntimeError):
                unit._readable(path)

    def test_admission(self):
        row = dict(unit._QUIET, **unit._EXPECTED, ExecStart=(
            "{ path=/usr/bin/python3 ; argv[]=/usr/bin/python3 -I -B "
            "/usr/libexec/writerstage/launch ; ignore_errors=no ; pid=0 }"))
        unit._effective(row, False)
        for key, value in (("Restart", "always"), ("ExecStart", row["ExecStart"] * 2),
                           ("ExecStartPre", "extra"), ("KillMode", "process"),
                           ("RuntimeMaxUSec", "infinity"), ("DelegateSubgroup", "extra"),
                           ("DropInPaths", "override"), ("NeedDaemonReload", "yes"),
                           ("Job", "10"), ("StandardOutput", "journal")):
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                unit._effective(dict(row, **{key: value}), False)
        del row["KillSignal"]
        with self.assertRaises(RuntimeError):
            unit._effective(row, False)

    def test_mask(self):
        row = dict(unit._QUIET, LoadState="masked", UnitFileState="masked")
        unit._effective(row, True)
        for change in (dict(LoadState="not-found"), dict(MainPID="14"),
                       dict(ExecStart="launch"), dict(UnitFileState="masked-runtime")):
            with self.assertRaises(RuntimeError):
                unit._effective(dict(row, **change), True)

    def test_survivor(self):
        uids = {10, 11, 12, 13, 14}
        root = b"Uid:\t0 0 0 0\nGid: 0 0 0 0\nGroups:\n"
        unit._process(root, b"0::/init.scope", uids, uids)
        for status, group in ((root, b"0::/system.slice/writerstage.service/supervisor"),
                              (b"Uid:\t0 0 13 0\n", b"0::/elsewhere"), (root, b"")):
            with self.assertRaises(RuntimeError):
                unit._process(status, group, uids, uids)


if __name__ == "__main__":
    unittest.main()
