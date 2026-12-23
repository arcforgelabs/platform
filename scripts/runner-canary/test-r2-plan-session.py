"""Offline real SigV4, synthetic parent and independent cleanup signer."""
from contextlib import nullcontext
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from github_writer_dispatch import Dispatch, ProtectedEnvironment, WriterInputs

import r2_plan_session as m


class Session(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=".")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.key = Ed25519PrivateKey.generate()
        key = self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        self.denied = ""
        self.parent = Mock(return_value=nullcontext("private-parent"))
        self.start = int(time.time())
        self.window = {"start": self.start, "end": self.start + 300}
        self.plan = "e" * 64
        self.operation = "create"
        self.run = 154
        self.provider = Mock()
        self.provider.debuglevel = 0
        response = self.provider.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = m.canonical(dict(success=True, errors=[], result=dict(
            accessKeyId="child", secretAccessKey="private-secret", sessionToken="private-session")))
        config = m.Installation(self.root, key, self.sign, self.parent, self.load, Mock())
        for p in (patch.object(m, "INSTALLATION", config), patch.object(m, "HTTPSConnection", self.provider),
                  patch.object(m, "proposal_for", return_value={}), patch.object(m, "verify_window")):
            p.start()
            self.addCleanup(p.stop)
        # Windows-mounted filesystems do not expose Linux owner-only modes.
        if m.stat.S_IMODE(self.root.lstat().st_mode) != 0o700:
            mock_config = patch.object(m, "_config", return_value=config)
            mock_config.start()
            self.addCleanup(mock_config.stop)

    def sign(self, phase, order, challenge):
        if phase == self.denied:
            return bytes(64)
        return self.key.sign(m._DOMAIN + m.canonical(dict(phase=phase, order=order, challenge=challenge)))

    def load(self):
        job = Dispatch(self.run, "a" * 40, WriterInputs(m.PILOT, self.plan, self.operation, "github"),
                       ProtectedEnvironment(5, "test"))
        receipt = dict(run=str(job.run), operation=self.operation, source=job.source, window=self.window,
                       approval=m.digest([{}, self.window, {}]), **self.window)
        return job, {}, receipt, "d" * 32

    def test_plan_only_and_no_reissue(self):
        pointer = m.issue()
        m.check_pointer(pointer, m.PILOT, self.plan)
        self.assertIn("X-Amz-Security-Token=private-session", pointer["download_url"])
        self.assertNotIn("private-secret", pointer["download_url"])
        method, path, raw, _ = self.provider.return_value.request.call_args.args
        self.assertEqual((method, path), ("POST", "/client/v4/accounts/" +
                                        m.R2_HOST.split(".")[0] + "/r2/temp-access-credentials"))
        body = json.loads(raw)
        self.assertTrue(0 < body.pop("ttlSeconds") <= 288)
        self.assertEqual(body, dict(permission="object-read-only", bucket=m.R2_BUCKET, parentAccessKeyId="d"*32,
                                    objects=[f"plans/{m.PILOT}/{self.plan}.tfplan"]))
        for run in (154, 155):
            self.run = run
            with self.assertRaises(RuntimeError):
                m.issue()
        self.parent.assert_called_once()
        self.provider.return_value.request.assert_called_once()
        for file in self.root.iterdir():
            self.assertNotIn(b"private-", file.read_bytes())

    def test_fixed_tls_trust_without_ambient_logging(self):
        logfile = self.root / "debug"
        with patch.dict(m.os.environ, SSLKEYLOGFILE=str(logfile), SSL_CERT_FILE="/missing",
                        SSL_CERT_DIR="/missing"):
            m.issue()
        ctx = self.provider.call_args.kwargs["context"]
        self.assertEqual(ctx.protocol, m.ssl.PROTOCOL_TLS_CLIENT)
        self.assertTrue(ctx.check_hostname and ctx.get_ca_certs())
        self.assertEqual(ctx.verify_mode, m.ssl.CERT_REQUIRED)
        self.assertGreaterEqual(ctx.minimum_version, m.ssl.TLSVersion.TLSv1_2)
        self.assertIsNone(ctx.keylog_filename)
        self.assertFalse(logfile.exists())
        self.provider.return_value.set_debuglevel.assert_called_once_with(0)

    def test_missing_watchdog(self):
        self.denied = "staff-approved-parent-armed"
        with self.assertRaises(RuntimeError):
            m.issue()
        self.parent.assert_not_called()
        self.provider.assert_not_called()

    def test_lost_reply_blocks_reentry_and_requires_signed_retirement(self):
        self.provider.return_value.getresponse.side_effect = OSError("private-parent")
        for _ in range(2):
            with self.assertRaises(RuntimeError) as caught:
                m.issue()
            self.assertIsNone(caught.exception.__context__)
        self.provider.return_value.request.assert_called_once()
        self.denied = "parent-retired-all-sessions-denied"
        with self.assertRaises(RuntimeError):
            m.retirement("154")
        with patch.object(m.time, "time", return_value=self.start + 310):
            with self.assertRaises(RuntimeError):
                m.retirement("154")
            self.assertFalse((self.root / "r2-retired-154").exists())
            self.denied = ""
            self.assertEqual(m.retirement("154"), m.digest(json.loads((self.root / "r2-plan-154").read_bytes())))

    def test_removal_requires_independent_child_qualification(self):
        self.operation = "remove"
        self.denied = "session-qualified"
        with self.assertRaises(RuntimeError):
            m.issue()
        self.provider.return_value.request.assert_called_once()

    def test_outside_window_never_mints(self):
        with patch.object(m.time, "time", return_value=self.start + 45):
            with self.assertRaises(RuntimeError):
                m.issue()
        self.provider.assert_not_called()


if __name__ == "__main__":
    unittest.main()
