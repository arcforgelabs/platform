"""Offline transport checks. Synthetic keys and local mocks only."""
from base64 import b64encode
from contextlib import contextmanager
from hashlib import sha256
import os
import unittest
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

import cloud_transport as transport
from supervised_install import canonical, digest


class Transport(unittest.TestCase):
    def setUp(self):
        self.private = Ed25519PrivateKey.generate()
        self.key = self.private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        self.cert = sha256(b"leaf").hexdigest()
        self.order = dict(receipt="c"*64)
        self.events = []
        self.enterContext(patch.dict(os.environ, CLOUD_RUN_EXECUTION="writer-cleanup-abc"))
        self.enterContext(patch.object(transport.cloud_signer, "_identity", return_value="cleanup-identity"))
        self.enterContext(patch.object(transport.cloud_network, "connected", self.network))
        self.post = self.enterContext(patch.object(transport, "_post", side_effect=self.reply))
        self.invalid = ""

    @contextmanager
    def network(self, *args):
        self.events.append("join")
        try:
            yield "device"
        finally:
            self.events.append("logout")
            if self.invalid == "logout":
                raise RuntimeError("private failure")

    def reply(self, cert, action, request):
        self.events.append(action)
        if self.invalid == action:
            raise TimeoutError("private failure")
        if action == "challenge":
            statement = dict(request, order=digest(self.order))
            if self.invalid == "peer":
                statement["device"] = "other"
            signature = self.private.sign(b"writer-2059/cloud-bootstrap\0" + canonical(statement))
            return dict(statement=statement, signature=b64encode(signature).decode())
        return dict(request=digest([action, request]), result=True)

    def submit(self):
        with transport.connected("cleanup", "b"*64, self.cert, self.key) as channel:
            channel.call("input", None)
            channel.bind(self.order)
            channel.call("current", None)
            channel.call("pending", self.order["receipt"])
        return channel

    def test_no_access_before_authentication_or_after_logout(self):
        channel = self.submit()
        self.assertEqual(self.events, ["join", "challenge", "input", "current", "pending", "logout"])
        with self.assertRaises(RuntimeError):
            channel.call("reserve", None)
        self.assertEqual(self.events[-1], "logout")

    def test_failed_challenge_lost_reply_or_logout_stays_unresolved(self):
        for failure in ("challenge", "peer", "input", "current", "pending", "logout"):
            self.events.clear()
            self.invalid = failure
            with self.assertRaisesRegex(RuntimeError, "Private task incomplete"):
                self.submit()
            self.assertEqual(self.events.count("logout"), 1)
            if failure in ("challenge", "peer"):
                self.assertNotIn("input", self.events)
            self.assertLessEqual(self.events.count("pending"), 1)

    def test_no_writes_until_bound(self):
        with self.assertRaises(RuntimeError):
            with transport.connected("cleanup", "b"*64, self.cert, self.key) as channel:
                channel.call("input", None)
                channel.call("reserve", None)
        self.assertNotIn("reserve", self.events)

    def test_retirement_requires_exact_exit_and_device(self):
        peer = dict(execution="writer-cleanup-abc", device="device")
        pending = dict(peer=peer, order=digest(self.order))
        changes = {}

        def observe(challenge):
            row = dict(challenge, peer=peer, order=digest(self.order), execution_ended=True,
                       device_absent=True, attempts=1, task_count=1, exit_code=0)
            raw = canonical(row | changes)
            return raw, self.private.sign(b"writer-2059/cloud-retired\0" + raw)

        self.assertTrue(transport.retirement(self.key, bytes(32), pending, observe))
        for changes in (dict(execution_ended=False), dict(device_absent=False), dict(attempts=2),
                        dict(exit_code=1), dict(peer=dict(peer, device="other")), dict(nonce="old")):
            with self.assertRaises(RuntimeError):
                transport.retirement(self.key, bytes(32), pending, observe)
        with self.assertRaises(RuntimeError):
            transport.retirement(self.key, self.key, pending, observe)


class Tunnel(unittest.TestCase):
    def test_only_pinned_peer_gets_exact_audience(self):
        with patch.object(transport, "HTTPSConnection") as client, \
                patch.object(transport.cloud_signer, "_metadata", return_value="abc.def.ghi") as token:
            conn = client.return_value
            conn.sock.getpeercert.return_value = b"leaf"
            conn.getresponse.return_value = Mock(status=200, read=Mock(return_value=b"{}"))
            with self.assertRaises(RuntimeError):
                transport._post("f"*64, "challenge", {})
            token.assert_not_called()
            conn.request.assert_not_called()
            transport._post(sha256(b"leaf").hexdigest(), "challenge", {})
            self.assertEqual(client.call_args.args, ("127.0.0.1", 1055))
            self.assertEqual(conn.set_tunnel.call_args.args, ("prod-writer-restore.tail652898.ts.net", 9443))
            self.assertEqual(conn.auto_open, 0)
            token.assert_called_once_with("instance/service-accounts/default/identity?audience="
                                          "https%3A%2F%2Fprod-writer-restore.tail652898.ts.net%3A9443%2Fv1%2Fpilot")
            self.assertEqual(conn.request.call_args.args[:2], ("POST", "/v1/pilot/challenge"))
            self.assertEqual(conn.request.call_count, 1)


if __name__ == "__main__":
    unittest.main()
