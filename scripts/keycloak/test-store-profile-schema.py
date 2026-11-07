#!/usr/bin/env python3
"""Real filesystem capture regression; only fixed-root and root uid are simulated."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("capture", HERE / "store-profile-schema.py")
capture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(capture)
RAW = (HERE.parent.parent / "tofu/keycloak/tests/fixtures/keycloak-26.8.1-user-profile.json").read_bytes()


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        # Map the fixed /var/lib descriptor open into our private test root,
        # preserving all real nofollow/open/link/fsync/file-mode operations.
        original_open, original_fstat = os.open, os.fstat
        def opened(path, flags, *args, **kwargs):
            if path == "/":
                return original_open(self.root, flags, *args, **kwargs)
            if path in ("var", "lib"):
                return original_open(".", flags, *args, **kwargs)
            return original_open(path, flags, *args, **kwargs)
        def inspected(fd):
            value = original_fstat(fd)
            values = list(value)
            values[4] = 0  # owner-only simulation, not permissions or file type
            return os.stat_result(values)
        self.enterContext(mock.patch.object(capture.os, "open", side_effect=opened))
        self.enterContext(mock.patch.object(capture.os, "fstat", side_effect=inspected))
        self.directory = self.root / capture.DIRECTORY

    def test_raw_complete_extensions_retained_and_idempotent(self):
        profile = json.loads(RAW)
        profile["futureSchema"] = {"custom": [1, True, {"unfamiliar": "keep-private"}]}
        raw = json.dumps(profile, indent=2).encode() + b"\n"
        path, digest = capture.store(raw)
        artifact = self.directory / (digest + ".json")
        self.assertEqual(digest, hashlib.sha256(raw).hexdigest())
        self.assertEqual(path, "/var/lib/platform-keycloak-profile/" + artifact.name)
        self.assertEqual(artifact.read_bytes(), raw)
        self.assertEqual(stat.S_IMODE(artifact.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.directory.stat().st_mode), 0o700)
        self.assertEqual(capture.store(raw), (path, digest))
        self.assertEqual(list(self.directory.iterdir()), [artifact])

    def test_invalid_json_or_nonprofile_never_creates_artifact(self):
        for raw in (b"not-json", b"[]", b'{"access_token":"synthetic"}', b'{"attributes":[],"attributes":[]}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                capture.store(raw)
            self.assertFalse(self.directory.exists())

    def test_unsafe_directory_and_existing_destinations_refused(self):
        self.directory.mkdir(mode=0o700)
        name = hashlib.sha256(RAW).hexdigest() + ".json"
        artifact = self.directory / name
        outside = self.root / "unrelated"
        outside.write_text("unchanged")
        artifact.symlink_to(outside)
        with self.assertRaises(OSError):
            capture.store(RAW)
        self.assertEqual(outside.read_text(), "unchanged")
        artifact.unlink()
        artifact.write_bytes(b"different")
        artifact.chmod(0o600)
        with self.assertRaises(ValueError):
            capture.store(RAW)
        self.assertEqual(artifact.read_bytes(), b"different")
        artifact.unlink()
        self.directory.chmod(0o755)
        with self.assertRaises(ValueError):
            capture.store(RAW)
        self.assertEqual(list(self.directory.iterdir()), [])
        self.directory.rmdir()
        self.directory.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(OSError):
            capture.store(RAW)

    def test_cli_refuses_nonroot_and_any_arguments(self):
        for uid, argv in ((1000, ["capture"]), (0, ["capture", "/arbitrary"])):
            with mock.patch.object(capture.os, "geteuid", return_value=uid), mock.patch.object(capture.sys, "argv", argv):
                with self.assertRaises(ValueError):
                    capture.main()


if __name__ == "__main__":
    unittest.main()
