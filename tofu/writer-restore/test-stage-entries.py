"""Local-only receipt and inert defaults. No host or manager calls."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import stage_entries as entries
import stage_launch as launch


class EntryTests(unittest.TestCase):
    def test_fixed_files(self):
        files = entries.entries()
        self.assertEqual(len(set(files.values())), 6)
        self.assertIsNone(entries.INSTALLATION)
        for role, data in files.items():
            self.assertIn(b"stage_entries.enter(" + repr(role).encode() + b")", data)
            self.assertEqual(subprocess.run([sys.executable, "-I", "-B", "-", "other"],
                                            input=data, capture_output=True).returncode, 1)

    def test_receipt(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(launch.cutoff, "_HOLD", tmp):
            window = SimpleNamespace(end=int(time.time()) + 30, check=lambda a: "b"*64)
            fd = os.pidfd_open(os.getpid())
            try:
                broker = launch.Party(os.getpid(), os.getuid(), os.getgid(), fd)
                pins = SimpleNamespace(window=window, attempt=None, broker=broker, owner=broker, watch=broker, issuer=broker,
                                       deadline_ns=time.monotonic_ns()+20_000_000_000)
                hold = Path(tmp, "hold")
                hold.write_bytes(b"bad")
                hold.chmod(0o600)
                with patch.object(launch.os, "fstat", self._root_metadata):
                    with self.assertRaises(Exception):
                        launch._publish(pins, 123, fd, broker, broker)
                    self.assertEqual(os.listdir(tmp), ["hold"])
                    row = dict(pin="b"*64, end=window.end, deadline_ns=pins.deadline_ns)
                    hold.write_bytes(launch.wire.encode(row)+b"\n")
                    launch._publish(pins, 123, fd, broker, broker)
                    row.update(launcher=os.getpid(), watchdog=123, planner=os.getpid(), **{role:os.getpid() for role in launch.WORKERS})
                    self.assertEqual(Path(tmp, "armed").read_bytes(), launch.wire.encode(row)+b"\n")
                    with self.assertRaises(Exception):
                        launch._publish(pins, 123, fd, broker, broker)
            finally:
                os.close(fd)

    @staticmethod
    def _root_metadata(fd, original=os.fstat):
        metadata = original(fd)
        return SimpleNamespace(st_uid=0, st_mode=metadata.st_mode, st_nlink=metadata.st_nlink)


if __name__ == "__main__":
    unittest.main()
