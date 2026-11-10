#!/usr/bin/env python3
"""Renewal receipt and redaction contract through the real shell entry point.

SSH returns synthetic API fields. No production host or credential is used.
The real gateway/SSH/token lookup path remains deployment acceptance.
"""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).with_name("transit-check.sh")


class TransitCheck(unittest.TestCase):
    def run_check(self, fields, args=(), ssh_rc=0):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "id").write_text("#!/bin/sh\nprintf '0\\n'\n")
            (root / "ssh").write_text(
                "#!/bin/sh\ncat >/dev/null\nprintf '%s' \"$API_FIXTURE\"\nexit \"$SSH_RC\"\n")
            for name in ("id", "ssh"):
                (root / name).chmod(0o755)
            return subprocess.run(
                ["bash", str(SCRIPT), *args], text=True, capture_output=True,
                env={**os.environ, "PATH": f"{tmp}:{os.environ['PATH']}",
                     "API_FIXTURE": json.dumps(fields), "SSH_RC": str(ssh_rc)},
                timeout=5)

    def fixture(self):
        return dict(creation_time=1700000000, last_renewal_time=1700003600,
                    expire_time="2030-01-01T00:00:00Z", ttl=86000,
                    period=86400, orphan=True, policies=["openbao-autounseal"],
                    id="synthetic-never-print", accessor="synthetic-never-print")

    def test_valid_receipt_prints_only_allowed_fields(self):
        r = self.run_check(self.fixture())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("synthetic-never-print", r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout.splitlines()[0]), dict(
            creation_time=1700000000, last_renewal_time=1700003600,
            expire_time="2030-01-01T00:00:00Z", ttl=86000, period=86400))

    def test_unrenewed_expired_or_wrong_identity_cannot_authorize_restart(self):
        for patch in ({"last_renewal_time": None}, {"last_renewal_time": 1700000000},
                      {"last_renewal_time": 9999999999}, {"ttl": 0},
                      {"ttl": "86000"}, {"period": 3600}, {"orphan": False},
                      {"policies": ["root"]}, {"expire_time": ""}):
            with self.subTest(patch=patch):
                r = self.run_check({**self.fixture(), **patch})
                self.assertNotEqual(r.returncode, 0)
                self.assertEqual(r.stdout, "")
                self.assertIn("do not restart", r.stderr)
                self.assertNotIn("synthetic-never-print", r.stderr)

    def test_transport_failure_and_extra_options_fail_without_receipt(self):
        for args, rc in (((), 1), (("--renew",), 0)):
            r = self.run_check(self.fixture(), args=args, ssh_rc=rc)
            self.assertNotEqual(r.returncode, 0)
            self.assertEqual(r.stdout, "")


if __name__ == "__main__":
    unittest.main()
