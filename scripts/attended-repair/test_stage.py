import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import stage


class Staging(unittest.TestCase):
    def test_transfer(self):
        content = b"exit 1\n"
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            stage, "EXPECTED", hashlib.sha256(content).hexdigest()
        ):
            with self.assertRaises(ValueError):
                stage.stage(tmp, content + b"\n")
            self.assertEqual(list(Path(tmp).iterdir()), [])
            first = stage.stage(tmp, content)
            self.assertEqual(first.read_bytes(), content)
            self.assertEqual(first.stat().st_mode & 0o777, 0o400)
            self.assertEqual(first.parent.stat().st_mode & 0o777, 0o700)
            self.assertNotEqual(first, stage.stage(tmp, content))

    def test_wrong_target(self):
        host = "prod-gw-b00001-02"
        key = "SHA256:" + "A" * 43
        with patch("stage.os.geteuid", return_value=0), \
                patch("stage.os.uname", return_value=SimpleNamespace(nodename=host)), \
                patch("stage.subprocess.check_output", return_value=f"256 {key} x (ED25519)".encode()), \
                patch("stage.stage") as save:
            for label, fingerprint in [(host[:-1] + "1", key), (host, key[:-1] + "B")]:
                with self.assertRaises(ValueError):
                    stage.receive(label, fingerprint, io.BytesIO(b"sample"))
            save.assert_not_called()
            stage.receive(host, key, io.BytesIO(b"sample"))
            save.assert_called_once_with("/run", b"sample")

    def test_wrong_revision(self):
        with patch("stage.subprocess.check_output", return_value=b"a" * 40):
            for revision in ("main", "a"*7, "b"*40):
                with self.assertRaises(ValueError):
                    stage.prepare(revision)
