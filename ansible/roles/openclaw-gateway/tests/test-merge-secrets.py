#!/usr/bin/env python3
"""Filesystem contract: independent recovery survives target loss; no silent rotation."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "files/merge-secrets.py"
PROVIDER = {"tunnel_token": "synthetic-tunnel", "r2_access_key_id": "synthetic-id",
            "r2_secret_access_key": "synthetic-writer"}


class MergeSecretsTests(unittest.TestCase):
    def merge(self, home, given):
        result = subprocess.run([sys.executable, "-I", str(SCRIPT)], input=json.dumps(given),
                                env={"HOME": str(home), "PATH": os.defpath}, capture_output=True, text=True)
        for value in given.values():
            if isinstance(value, str):
                self.assertNotIn(value, result.stdout + result.stderr)
        return result

    def test_independent_custody_survives_target_loss_and_refuses_mismatch_without_writes(self):
        given = {**PROVIDER, "backup_passphrase": "synthetic-independent-recovery"}
        for _ in range(2):  # two empty target filesystems, same separately held custody
            with tempfile.TemporaryDirectory() as home:
                path = Path(home) / ".openclaw/secrets.json"
                result = self.merge(home, given)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(path.read_text())["storage"]["offsite"]["passphrase"],
                                 "synthetic-independent-recovery")
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                before = path.read_bytes()
                self.assertFalse(json.loads(self.merge(home, given).stdout)["changed"])
                result = self.merge(home, {**given, "backup_passphrase": "synthetic-conflicting-recovery"})
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(path.read_bytes(), before)
                self.assertEqual(list(path.parent.glob(".secrets.*")), [])

    def test_refuses_without_custody_and_keeps_unrelated_secrets(self):
        with tempfile.TemporaryDirectory() as home:
            self.assertNotEqual(self.merge(home, PROVIDER).returncode, 0)
            self.assertFalse((Path(home) / ".openclaw/secrets.json").exists())
            given = {**PROVIDER, "backup_passphrase": "synthetic-custody"}
            self.assertEqual(self.merge(home, given).returncode, 0)
            path = Path(home) / ".openclaw/secrets.json"
            data = json.loads(path.read_text())
            data["memory"] = {"openaiKey": "synthetic-person-added"}
            path.write_text(json.dumps(data))
            self.assertEqual(self.merge(home, {**given, "r2_secret_access_key": "synthetic-new-writer"}).returncode, 0)
            self.assertEqual(json.loads(path.read_text())["memory"], data["memory"])

    def test_new_custody_replaces_a_host_made_passphrase_once(self):
        with tempfile.TemporaryDirectory() as home:
            path = Path(home) / ".openclaw/secrets.json"
            path.parent.mkdir()
            path.write_text(json.dumps({"storage": {"offsite": {"passphrase": "synthetic-host-made"}}}))
            given = {**PROVIDER, "backup_passphrase": "synthetic-custody"}
            self.assertNotEqual(self.merge(home, given).returncode, 0)  # custody already existed: refuse
            result = self.merge(home, {**given, "backup_passphrase_created": True})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(path.read_text())["storage"]["offsite"]["passphrase"], "synthetic-custody")

if __name__ == "__main__":
    unittest.main()
