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

    def test_customer_gets_no_passphrase_and_an_old_one_is_kept(self):
        with tempfile.TemporaryDirectory() as home:
            path = Path(home) / ".openclaw/secrets.json"
            self.assertEqual(self.merge(home, PROVIDER).returncode, 0)
            data = json.loads(path.read_text())
            self.assertNotIn("passphrase", data["storage"]["offsite"])  # the customer holds it
            data["storage"]["offsite"]["passphrase"] = "synthetic-older-run"
            data["memory"] = {"openaiKey": "synthetic-person-added"}
            path.write_text(json.dumps(data))
            result = self.merge(home, {**PROVIDER, "r2_secret_access_key": "synthetic-new-writer"})
            self.assertEqual(result.returncode, 0, result.stderr)
            after = json.loads(path.read_text())
            self.assertEqual(after["storage"]["offsite"]["passphrase"], "synthetic-older-run")
            self.assertEqual(after["memory"], data["memory"])

if __name__ == "__main__":
    unittest.main()
