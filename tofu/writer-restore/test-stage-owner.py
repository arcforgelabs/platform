"""Offline real staging path, ephemeral files, simulated R2 and authority."""
from contextlib import nullcontext
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import Mock, patch

import stage_owner as owner

stage = owner.delivery


class Owner(unittest.TestCase):
    def setUp(self):
        body = runpy.run_path(str(stage.HERE / "prepare-bundle.py"))["payload"]()
        self.digest = hashlib.sha256(body).hexdigest()
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.auth = Mock()
        self.retirement = Mock()
        self.retirement.verified.return_value = True
        for name in ("reserve", "exclusive", "boot_verified", "absent"):
            getattr(self.auth, name).return_value = True
        self.auth.credentials.return_value = nullcontext(("fixture", "fixture"))
        self.plan = Mock(return_value=True)
        self.enterContext(patch.multiple(owner, ROOT=self.root, SOURCE="a"*40, DIGEST=self.digest,
                                         PRIVATE_PLAN=self.plan, AUTHORITY=self.auth, RETIREMENT=self.retirement))
        # Unprivileged temporary directories have non-production ancestors.
        def fixture(fd):
            self.assertTrue(os.path.samestat(os.fstat(fd), self.root.lstat()))
        self.enterContext(patch.object(owner, "_directory", fixture))
        self.http = self.enterContext(patch("http.client.HTTPSConnection")).return_value
        self.http.getresponse.return_value.status = 200
        self.http.getresponse.return_value.read.return_value = body
        self.deny = self.enterContext(patch.object(stage, "_request", return_value=(404,)))
        self.obj = self.enterContext(patch.object(stage, "_Object")).return_value
        self.obj.ticket.return_value = dict(session_token="r"*32, key_id="b"*32, signature="c"*64,
            issued=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.events = []
        self.etag = '"' + "d"*32 + '"'

        def send(method, headers=None, data=None):
            self.events.append(method)
            if method == "PUT":
                self.assertEqual(headers["If-None-Match"], "*")
                self.assertEqual(data, body)
                self.nonce = headers[stage.OWNER]
                return (200, None, self.etag, b"")
            if method == "DELETE" and headers["If-Match"] != self.etag:
                self.events[-1] = "PROBE"
                evidence = json.loads((self.root / "probe").read_bytes())
                self.assertEqual(evidence["mismatch"], headers["If-Match"])
                self.assertEqual(evidence["etag"], self.etag)
                self.assertEqual(evidence["nonce"], self.nonce)
                self.assertFalse((self.root / "qualified").exists())
                return (412,)
            if method == "DELETE":
                self.assertTrue((self.root / "deleting").exists())
                self.assertEqual(json.loads((self.root / "qualified").read_bytes())["status"], 412)
                self.assertEqual(headers, {"If-Match": self.etag})
                return (204,)
            if "DELETE" in self.events:
                return (404,)
            return 200, self.nonce, self.etag, body
        self.obj.send.side_effect = send

    def refused(self):
        with self.assertRaisesRegex(RuntimeError, "Never retry"):
            owner.deliver()

    def test_happy_and_durable(self):
        self.assertTrue(owner.deliver())
        self.assertEqual(self.events, ["PUT", "GET", "PROBE", "GET", "GET", "DELETE", "GET"])
        attempt = self.auth.reserve.call_args.args[0]
        self.auth.credentials.assert_called_once_with(attempt)
        self.retirement.verified.assert_called_once_with(attempt)
        self.assertTrue((self.root / "credentials-retired").exists())
        self.assertEqual(attempt.path, stage.PREFIX + self.digest + ".json")
        self.assertEqual(attempt.nonce, self.nonce)
        for record in self.root.iterdir():
            self.assertNotIn("c"*64, record.read_text())
        self.refused()
        self.auth.credentials.assert_called_once()

    def test_no_conditional_proof(self):
        original = self.obj.send.side_effect
        def lost(*args):
            result = original(*args)
            if self.events[-1] == "PROBE":
                raise TimeoutError("private")
            return result
        self.obj.send.side_effect = lost
        self.refused()
        self.refused()
        self.assertEqual(self.events, ["PUT", "GET", "PROBE"])
        self.assertTrue((self.root / "probe").exists())
        self.assertFalse((self.root / "qualified").exists())
        self.assertFalse((self.root / "deleting").exists())
        self.obj.ticket.assert_not_called()
        self.plan.assert_not_called()
        self.auth.reserve.assert_called_once()
        self.retirement.verified.assert_called_once()

    def test_failed_probe_record_stops_before_delete(self):
        original = owner._Owner._record
        def fail(instance, name, **fields):
            if name == "probe":
                raise OSError("disk")
            original(instance, name, **fields)
        with patch.object(owner._Owner, "_record", fail):
            self.refused()
        self.refused()
        self.assertEqual(self.events, ["PUT", "GET"])
        self.retirement.verified.assert_called_once()
        self.obj.ticket.assert_not_called()

    def test_lost_issuance_persisted_before_call(self):
        seen = []
        def issue(attempt):
            seen.append(json.loads((self.root / "intent").read_bytes()))
            raise TimeoutError("private")
        self.auth.credentials.side_effect = issue
        self.retirement.verified.return_value = None
        self.refused()
        self.refused()
        attempt = self.auth.reserve.call_args.args[0]
        self.assertEqual(seen, [vars(attempt)])
        self.auth.credentials.assert_called_once_with(attempt)
        self.retirement.verified.assert_called_once_with(attempt)
        self.assertFalse(self.events)
        self.assertFalse((self.root / "credentials-retired").exists())

    def test_missing_retirement(self):
        self.retirement.verified.return_value = None
        self.refused()
        self.refused()
        self.assertTrue((self.root / "object-absent").exists())
        self.assertFalse((self.root / "credentials-retired").exists())
        self.auth.credentials.assert_called_once()

    def test_ownership_lost_at_retirement(self):
        def revoke(attempt):
            self.auth.exclusive.return_value = False
            return True
        self.retirement.verified.side_effect = revoke
        self.refused()
        self.assertFalse((self.root / "credentials-retired").exists())

    def test_issuance_requires_durable_reservation(self):
        with patch.object(owner.os, "fsync", side_effect=[None, OSError("disk")]):
            self.refused()
        self.refused()
        self.auth.credentials.assert_not_called()
        self.auth.reserve.assert_not_called()

    def test_lost_custody(self):
        def lose(*args):
            self.auth.exclusive.return_value = False
            return True
        self.plan.side_effect = lose
        self.refused()
        self.plan.assert_called_once()
        self.assertNotIn("DELETE", self.events)
        self.assertFalse((self.root / "object-absent").exists())

    def test_plan_failure_cleans_without_success(self):
        self.plan.side_effect = TimeoutError("private")
        self.refused()
        self.assertTrue((self.root / "object-absent").exists())
        self.assertFalse((self.root / "boot-verified").exists())
        self.refused()
        self.plan.assert_called_once()

    def test_absence_requires_independent_proof(self):
        self.auth.absent.return_value = False
        self.refused()
        self.assertIn("DELETE", self.events)
        self.assertFalse((self.root / "object-absent").exists())

    def test_unconfirmed_boot_is_not_success(self):
        self.auth.boot_verified.return_value = False
        self.refused()
        self.assertTrue((self.root / "object-absent").exists())
        self.assertFalse((self.root / "boot-verified").exists())

    def test_directory_flows_cannot_overlap(self):
        def check(*args):
            self.refused()
            return True
        self.plan.side_effect = check
        self.assertTrue(owner.deliver())
        self.assertEqual(self.events.count("PUT"), 1)
        self.auth.reserve.assert_called_once()

    def test_replaced_record(self):
        def replace(*args):
            path = self.root / "intent"
            path.rename(self.root / "previous")
            path.write_bytes((self.root / "previous").read_bytes())
            return True
        self.auth.reserve.side_effect = replace
        self.refused()
        self.assertFalse(self.events)


if __name__ == "__main__":
    unittest.main()
