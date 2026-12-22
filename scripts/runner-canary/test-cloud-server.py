"""Offline service identity, channel and irreversible reservation checks."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock, patch

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.rsa import generate_private_key
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

import cloud_jobs
import cloud_peer
import cloud_server
import cloud_transport
from supervised_install import canonical, digest


class Boundary(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.signer = Ed25519PrivateKey.generate()
        self.observer = Ed25519PrivateKey.generate()
        self.services = Mock()
        self.services.current.return_value = True
        self.services.read_token.return_value = "synthetic"
        self.services.sign.side_effect = self.signer.sign
        self.services.observe.side_effect = self.observe
        self.device = "deviceid123"
        self.uid = "uid"
        self.subject = "123456789012345678901"
        self.pins = {name: f"sha256:{index:064x}" for index, name in enumerate(cloud_jobs.LANES, 1)}
        self.template = cloud_jobs.requests(self.pins)["inspector"][1]["template"]["template"]
        self.account = self.template["serviceAccount"]
        self.execution = "writer-inspector-abc"
        self.order = dict(lane="inspector", network="a"*64, payload="b"*64, receipt="c"*64,
                          delegation="d"*64, identity=self.account, execution=self.execution)
        self.stream = self.open()
        self.server = Mock(server_side=True)
        self.server.version.return_value = "TLSv1.3"
        self.server.getsockname.return_value = ("100.110.1.1", 9443)
        self.server.getpeername.return_value = ("100.110.1.2", 3000)
        self.node = dict(StableID=self.device, Tags=["tag:writer-signers"], Addresses=["100.110.1.2/32"],
                         Hostinfo=dict(Hostname=self.execution))
        self.enterContext(patch.object(cloud_peer.subprocess, "run",
            side_effect=lambda *a, **k: Mock(stdout=canonical(dict(Node=self.node)))))
        parent = cloud_jobs.PARENT + "/jobs/writer-inspector"
        self.row = dict(name=parent + "/executions/" + self.execution, uid=self.uid, job=parent,
                        generation="1", observedGeneration="1", startTime="time", template=self.template,
                        taskCount=1, parallelism=1, runningCount=1)
        self.private = generate_private_key(public_exponent=65537, key_size=2048)
        self.kid = "a"*40
        self.jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.private.public_key()))
        self.jwk.update(alg="RS256", kid=self.kid, use="sig")
        now = int(time.time())
        self.claims = dict(iss=cloud_peer.ISSUER, aud=cloud_transport.AUDIENCE, iat=now, exp=now+300,
                           sub=self.subject, email_verified=True, email=self.account)
        self.enterContext(patch.object(cloud_peer, "_get", side_effect=self.get))
        self.enterContext(patch.dict(os.environ, CLOUD_RUN_EXECUTION=self.execution))
        self.enterContext(patch.object(cloud_transport.cloud_signer, "_identity", return_value=self.account))
        from contextlib import nullcontext
        self.enterContext(patch.object(cloud_transport.cloud_network, "connected",
                                       side_effect=lambda *_: nullcontext(self.device)))
        self.enterContext(patch.object(cloud_transport, "_post", side_effect=self.post))
        self.actions = []
        self.change = {}

    def open(self):
        return cloud_server.Stream(self.root, self.order, self.device, self.subject, self.uid, self.pins,
            self.signer.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw),
            self.observer.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw), self.services)

    def get(self, host, path, token=None):
        if host == "www.googleapis.com":
            self.assertEqual((path, token), ("/oauth2/v3/certs", None))
            return dict(keys=[self.jwk])
        self.assertEqual((host, token), ("run.googleapis.com", "synthetic"))
        return self.row

    def observe(self, challenge):
        statement = dict(challenge, peer=self.stream.peer, order=self.stream.pin, exit_code=0,
                         task_count=1, attempts=1, execution_ended=True, device_absent=True)
        raw = canonical(statement | self.change)
        return raw, self.observer.sign(b"writer-2059/cloud-retired\0" + raw)

    def token(self):
        return jwt.encode(self.claims, self.private, algorithm="RS256", headers=dict(kid=self.kid))

    def post(self, cert, action, body):
        expected = {"challenge": None, "input": None, "current": self.stream.pin, "record": self.stream.phase,
                    "reserve": self.order["receipt"], "pending": self.order["receipt"]}[action]

        def local():
            self.actions.append(action)
            return True

        return json.loads(self.stream.receive(self.server, self.token(), "/v1/pilot/" + action, canonical(body),
                           action=action, expected=expected, local=None if action in ("pending", "challenge") else local))

    def run_stream(self, fail=""):
        with cloud_transport.connected("inspector", self.order["network"], "e"*64,
                                       self.stream.dispatch_key) as channel:
            channel.call("input", None)
            channel.bind(self.order)
            channel.call("current", self.stream.pin)
            if fail == "sequence":
                channel.sequence -= 1
            for phase in ("current", "starting"):
                channel.call("record", phase)
            if fail == "scope":
                channel.call("reserve", "wrong")
            channel.call("reserve", self.order["receipt"])
            channel.call("record", "reserved")
            channel.call("pending", self.order["receipt"])
        self.row.update(completionTime="time", runningCount=0, succeededCount=1,
                        conditions=[dict(type="Completed", state="CONDITION_SUCCEEDED")])

    def test_end_to_end(self):
        self.run_stream()
        self.assertEqual(self.actions.count("reserve"), 1)
        self.assertEqual(self.stream.finalize(), self.order["receipt"])
        with self.assertRaises(RuntimeError):
            self.stream.finalize()
        with self.assertRaises(FileExistsError):
            self.open()

    def test_pinned_google_claims(self):
        for field in ("iss", "aud", "sub", "email", "email_verified", "exp"):
            with patch.dict(self.claims, {field: 1 if field == "exp" else "wrong"}):
                with self.assertRaises((RuntimeError, jwt.InvalidTokenError)):
                    cloud_peer.google(self.token(), self.subject, self.account)

    def test_wrong_peer(self):
        self.node["StableID"] = "other"
        with self.assertRaises(RuntimeError):
            self.run_stream()
        self.services.sign.assert_not_called()

    def test_execution_override(self):
        self.row["template"]["maxRetries"] = 1
        with self.assertRaises(RuntimeError):
            self.run_stream()
        self.services.sign.assert_not_called()

    def test_duplicate_sequence(self):
        with self.assertRaises(RuntimeError):
            self.run_stream("sequence")
        self.assertEqual(self.actions, ["input", "current"])

    def test_wrong_input(self):
        with self.assertRaises(RuntimeError):
            self.run_stream("scope")
        self.assertNotIn("reserve", self.actions)
        with self.assertRaises(FileExistsError):
            self.open()

    def test_provider_not_done(self):
        self.run_stream()
        self.row.pop("completionTime")
        with self.assertRaises(RuntimeError):
            self.stream.finalize()
        self.services.observe.assert_not_called()

    def test_wrong_signature(self):
        self.private = generate_private_key(public_exponent=65537, key_size=2048)
        with self.assertRaises(RuntimeError):
            self.run_stream()
        self.services.sign.assert_not_called()

    def test_absence_missing(self):
        self.run_stream()
        self.change = dict(device_absent=False)
        with self.assertRaises(RuntimeError):
            self.stream.finalize()
        self.assertFalse(list(self.root.glob("*retired")))


if __name__ == "__main__":
    unittest.main()
