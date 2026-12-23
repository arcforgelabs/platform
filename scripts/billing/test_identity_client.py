"""Test credential isolation and signature checks without making live requests."""
import json
import unittest
from unittest.mock import Mock, patch

from identity_client import IdentityClient, Held, wire


class Control(unittest.TestCase):
    def setUp(self):
        self.a = a = Mock()
        a.now_ms.return_value = 10000
        a.authoritative_time.return_value = a.authorize_identity.return_value = True
        a.verify_router_signature.return_value = a.identity_evidence_verified.return_value = True
        a.verified_predecessor.return_value = (None, 0, "b"*64)
        a.sign_identity.return_value = bytes(64)
        a.verify_stored_version.return_value = "c"*64
        self.client = IdentityClient(a)
        self.account = "c00001"
        self.changes = {}
        transport = patch("identity_client._post", side_effect=self.reply)
        self.post = transport.start()
        self.addCleanup(transport.stop)

    def reply(self, creds, action, raw):
        self.assertEqual(action, "identity")
        req = json.loads(raw)
        cmd = req.pop("payload")["command"]
        self.a.sign_identity.assert_called_with(wire("command", cmd))
        body = dict(op=cmd["op"], account=self.account, nonce=cmd["nonce"], provider="openai", at=10000)
        body.update(self.changes)
        return dict(req, result=dict(receipt=body, signature="1"*128))

    def test_replace_transmits_only_metadata(self):
        self.client.freeze_and_drain(self.account, "a"*64)
        job = dict(account=self.account, project="proj_fixture", customer="cust", contract="con",
                   grantId="grant", purchase="purchase", keyRef="id1", serviceAccountId="svc",
                   version=1, secretRef="prod/openai/c00001/v1", provider="openai")
        self.client.replace(job, "opaque-value", expected_revision=0, freeze_id="a"*64)
        self.assertEqual(self.post.call_count, 2)
        raw = self.post.call_args.args[2]
        self.assertNotIn(b"opaque-value", raw)
        self.assertEqual(json.loads(raw)["payload"]["command"]["binding"], job)
        args = (job, 1, "a"*64, [{"policy": "box_b00001"}], 20000)
        self.a.resume_approved.return_value = False
        self.assertRaises(Held, self.client.resume, *args)
        self.assertEqual(self.post.call_count, 2)
        self.a.resume_approved.return_value = True
        self.changes = dict(binding=job, revision=1, freezeId=args[2], routes=args[3],
                            frozen=False, leaseExpires=20000, exclusive=True, identityVerified=True)
        self.client.resume(*args)
        self.changes["leaseExpires"] = 9999
        self.assertRaises(Held, self.client.resume, *args)

    def test_no_retry_or_mismatched_reply(self):
        for fields in [dict(account="c00002"), dict(op="freeze"), dict(at=0), dict(nonce="d"*64)]:
            self.changes = fields
            self.assertRaises(Held, self.client.read, self.account, "a"*64)
        self.changes = {}
        self.a.verify_router_signature.return_value = False
        self.assertRaises(Held, self.client.read, self.account, "a"*64)
        self.a.authorize_identity.return_value = False
        self.assertRaises(Held, self.client.read, self.account, "a"*64)
        self.assertEqual(self.post.call_count, 5)
