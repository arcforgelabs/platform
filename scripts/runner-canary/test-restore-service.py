"""Offline end-to-end control flow with disposable signatures and no network."""
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlencode
from uuid import uuid4

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

import restore_service as service
import writer_control as control
from install_service import QUALIFIED_VERSION
from job_delegation import LANES


def sign(key, purpose, row):
    raw = service.canonical(row)
    return raw, key.sign(b"writer-2059/" + purpose + b"\0" + raw)


class Restore(unittest.TestCase):
    identity = "exclusive"
    pause_id = "pause"

    def setUp(self):
        self.clock = 1000
        self.saved = dict(subject=str(uuid4()), entity=str(uuid4()), cluster=str(uuid4()), proof="a"*64,
                          accessors={name: f"auth_jwt_{i}" for i, name in enumerate(LANES)})
        self.plan = dict(installation=self.saved, deploy=42, source="b"*40, address="100.64.0.9",
                         restore_address="100.64.0.10")
        self.pin = service.digest(self.plan)
        self.audit_key, self.staff_key = (Ed25519PrivateKey.generate() for _ in range(2))
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.calls = []
        self.policy = None
        self.failure = None
        for target, attr, fn in ((time, "time", lambda: self.clock), (time, "monotonic", lambda: self.clock),
                                 (time, "sleep", self.sleep), (control, "api", self.api)):
            mock = patch.object(target, attr, fn)
            mock.start()
            self.addCleanup(mock.stop)

    def sleep(self, seconds):
        self.clock += seconds

    def exclusive(self, pin):
        self.assertEqual(pin, self.pin)
        return nullcontext(self)

    def check(self):
        if self.failure == "lock" and self.calls:
            raise RuntimeError
        return self.failure != "false"

    def address(self):
        return self.plan["restore_address"]

    def audit(self, pin, nonce, fence):
        coverage = {name: dict(since=999, through=self.clock, paused=True, complete=True)
                    for name in service.CHANNELS}
        row = dict(installation=pin, nonce=nonce, fence=fence, pause_id="pause", since=999,
                   as_of=self.clock, coverage=coverage, policy_absent=True, pending=[], uncertain=[],
                   last_expiry=dict(assertions=1020, sessions=1050, providers=1500))
        if self.failure in coverage:
            del coverage[self.failure]
        if self.failure == "gap" and self.clock > 1200:
            coverage["cleanup"]["since"] += 1
        if self.failure == "pending" and "poll" in self.calls:
            row["pending"].append("unknown")
        if self.failure == "replay":
            row["nonce"] = "old"
        return sign(self.staff_key if self.failure == "key" else self.audit_key, b"isolation", row)

    def approve(self, challenge):
        self.assertEqual(self.clock, 1502)
        if self.failure == "challenge":
            challenge["nonce"] = "old"
        event = dict(action="restore", accessors=self.saved["accessors"], cluster=self.saved["cluster"],
                     entity=self.saved["entity"], deploy=42, source=self.plan["source"], start=self.clock,
                     end=self.clock+60, nonce="c"*64, node=1, installation=self.saved["proof"],
                     paused_at=999, evidence=challenge["evidence"])
        if self.failure == "early":
            event["start"] -= 1
        return sign(self.staff_key, b"approval", dict(challenge=challenge, event=event))

    def read(self, method, path, body):
        self.assertEqual(method, "GET")
        if path == "sys/health":
            return 200, dict(cluster_id=self.saved["cluster"], version=QUALIFIED_VERSION, initialized=True,
                             sealed=False, standby=False, server_time_utc=self.clock)
        self.assertEqual(path, control.TARGET)
        if self.policy is None:
            return 404, {"errors": []}
        return 200, dict(data=dict(name=path.split("/")[-1], policy=self.policy, version=1,
                                   modified="2026-12-01T00:00:00+00:00", cas_required=False,
                                   allow_slashes_in_identity_templates=False,
                                   allow_wildcards_in_identity_templates=False))

    def api(self, node, method, path, token, body):
        self.assertEqual((node, method), (1, "POST"))
        self.calls.append(path.split("/")[-1])
        if path.endswith("/auth_url"):
            query = urlencode(dict(client_id=control.CLIENT, state="state", max_age=1,
                                   redirect_uri=body["redirect_uri"], response_type="code"))
            url = control.STAFF_ISSUER + "/protocol/openid-connect/auth?" + query
            return 200, dict(data=dict(auth_url=url, state="state", poll_interval=2))
        if path.endswith("/poll"):
            policies = [control.NAME + "-restore"]
            return 200, dict(auth=dict(client_token="fixture", entity_id=self.saved["entity"],
                                       policies=policies, token_policies=policies, lease_duration=60,
                                       token_type="service"))
        self.assertEqual(token, "fixture")
        if path == control.TARGET:
            self.assertEqual(body, dict(cas=0, policy=control.rules(self.saved["accessors"])[path]))
            self.policy = body["policy"]
            if self.failure == "lost":
                raise RuntimeError
        else:
            self.assertEqual(path, "auth/token/revoke-self")
        return 204, None

    def display(self, action, approved, url):
        self.assertEqual(action, "restore")

    def confirm(self, check):
        self.assertEqual(self.calls[-1], "revoke-self")
        return sign(self.audit_key, b"retirement", dict(check, policy_verified=True,
                    session_denied=self.failure != "denial", unrelated_preserved=True,
                    dispatch_held=True, pending=[], uncertain=[]))

    def execute(self):
        keys = [key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
                for key in (self.audit_key, self.staff_key)]
        return service.restore(self.plan, self.pin, *keys, self.root, self)

    def test_restore_once(self):
        self.assertEqual(len(self.execute()), 64)
        self.assertEqual(self.calls, ["auth_url", "poll", control.TARGET.split("/")[-1], "revoke-self"])
        with self.assertRaises(FileExistsError):
            service.reserve(self.root, [self.pin, "pause"])

    def test_signed_wrong_pause_on_first_sample(self):
        self.pause_id = "different"
        with self.assertRaises(RuntimeError):
            self.execute()
        self.assertEqual(self.clock, 1000)
        self.assertFalse(self.calls)
        self.assertFalse(list(self.root.iterdir()))

    def test_pause_changes_during_fetch(self):
        fetch = self.audit

        def changed(*args):
            reply = fetch(*args)
            self.pause_id = "changed"
            return reply

        with patch.object(self, "audit", changed), self.assertRaises(RuntimeError):
            self.execute()
        self.assertEqual(self.clock, 1000)
        self.assertFalse(self.calls)

    def test_before_login(self):
        for self.failure in (*service.CHANNELS, "false", "gap", "replay", "key", "challenge", "early"):
            self.clock = 1000
            with self.subTest(failure=self.failure), self.assertRaises((RuntimeError, InvalidSignature)):
                self.execute()
            self.assertFalse(self.calls)

    def test_lock_lost_before_poll(self):
        self.failure = "lock"
        with self.assertRaises(RuntimeError):
            self.execute()
        self.assertEqual(self.calls, ["auth_url"])

    def test_pending_before_write(self):
        self.failure = "pending"
        with self.assertRaises(RuntimeError):
            self.execute()
        self.assertIsNone(self.policy)
        self.assertEqual(self.calls[-1], "revoke-self")

    def uncertain(self, reason):
        self.failure = reason
        with self.assertRaises(RuntimeError):
            self.execute()
        self.assertIsNotNone(self.policy)
        self.assertEqual(self.calls[-1], "revoke-self")
        with self.assertRaises(RuntimeError):
            service.reserve(self.root, [self.pin, "another"])

    def test_lost_response(self):
        self.uncertain("lost")

    def test_no_denial_proof(self):
        self.uncertain("denial")


if __name__ == "__main__":
    unittest.main()
