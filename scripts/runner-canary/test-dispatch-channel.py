"""Offline TLS socket pairs and isolated temporary test identities."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import replace
from hashlib import sha256
from importlib import import_module
import os
import json
import socket
import ssl
from threading import Event
import time
import unittest
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from unittest.mock import Mock, patch

import dispatch_channel as wire
import dispatch_transport as transport
import github_release as gate
import writer_release as pins


class Channel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(cls.signer.public_key()))
        cls.public.update(use="sig", alg="RS256", kid="test")

    def issue(self, audience):
        now = int(time.time())
        source = self.case.args[1]
        fields = dict(iss=wire.ISSUER, aud=audience, sub=self.enrollment.subject, iat=now,
                      exp=now+300, nbf=now, run_id=self.enrollment.run, run_attempt="1",
                      repository="arcforgelabs/platform", repository_id="1409878220",
                      repository_owner_id="283047083", ref="refs/heads/main", sha=source,
                      event_name="workflow_dispatch", runner_environment="github-hosted",
                      workflow_ref="arcforgelabs/platform/.github/workflows/runner-canary-write.yml@refs/heads/main",
                      workflow_sha=source)
        if self.enrollment.job == "writer":
            fields["environment"] = "runner-canary-writer-production"
        self.token = jwt.encode(fields | self.change, self.signer, algorithm="RS256",
                                headers={"kid": "test"}).encode()
        return self.token

    def setUp(self):
        self.case = import_module("test-dispatch-evidence").Evidence()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.case.begin("create")
        self.fixture = self.case.fixture
        self.cert, key = import_module("test-dispatch-transport").certificate(self.case.local.journal, wire.HOST)
        self.host = "100.64.0.1"
        self.peer = "100.64.0.2"
        self.server = wire.server_context(self.cert, key)
        fingerprint = sha256(ssl.PEM_cert_to_DER_cert(self.cert.read_text())).hexdigest()
        self.install = wire.Pins(self.host, fingerprint, *self.case.keys, pins.DELEGATION_SHA256)
        self.env = self.fixture.env | dict(WRITER_EVIDENCE_TOKEN="fake")
        self.enrollment = wire.Enrollment("node-a", ("tag:runner-canary-plan", "tag:writer-proof"),
            "writer", "repo:arcforgelabs@283047083/platform@1409878220:environment:runner-canary-writer-production",
            str(self.case.args[0]), "create", self.case.review.scope, "c"*64)
        self.enterContext(patch.multiple(gate, READ=None, GET=None))
        self.enterContext(patch.object(wire, "INSTALLATION", self.install))
        self.change = {}
        self.enterContext(patch.object(wire, "_device", return_value="node-a"))
        self.issue_mock = self.enterContext(patch.object(wire, "_issue", side_effect=self.issue))
        def keys(url):
            self.assertEqual(url, "https://token.actions.githubusercontent.com/.well-known/jwks")
            return {"keys": [self.public]}
        self.enterContext(patch.object(wire, "_metadata", side_effect=keys))

    def test_private_addresses(self):
        sock = Mock(family=socket.AF_INET)
        sock.getsockopt.return_value = socket.SOCK_STREAM
        sock.getsockname.return_value = (self.host, 9444)
        sock.getpeername.return_value = (self.peer, 30000)
        self.assertEqual(wire._addresses(sock, self.host, True), (self.peer, 30000))
        for bad in [(self.host, 9443), ("127.0.0.1", 9444), ("203.0.113.1", 9444)]:
            sock.getsockname.return_value = bad
            with self.assertRaises(RuntimeError):
                wire._addresses(sock, bad[0], True)

    def test_no_partial_registration(self):
        with self.assertRaises(RuntimeError):
            gate.configure_job(self.env | dict(WRITER_EVIDENCE_TOKEN="invalid token"))
        self.assertIsNone(gate.READ)
        self.assertIsNone(gate.GET)
        for install in [replace(self.install, address="127.0.0.1"),
                        replace(self.install, delegation="a"*64),
                        replace(self.install, owner=self.install.dispatch)]:
            with patch.object(wire, "INSTALLATION", install), self.assertRaises(RuntimeError):
                gate.configure_job(dict(self.env))
            self.assertIsNone(gate.READ)
            self.assertIsNone(gate.GET)
        with self.assertRaises(RuntimeError):
            gate.configure_job(self.env | dict(GITHUB_JOB="other"))
        self.assertIsNone(gate.READ)

    def observe(self, endpoint, nonce, deadline):
        self.assertEqual(endpoint, (self.peer, 30000))
        self.assertLess(time.monotonic(), deadline)
        return nonce, endpoint, (self.enrollment,)

    def exchange(self, observe, success=True, handler=None):
        client = wire._context()
        client.load_verify_locations(cafile=self.cert)
        left, right = socket.socketpair()
        def connect(sock, address):
            self.assertEqual(address, self.host)
            os.dup2(right.fileno(), sock.fileno())
            right.close()

        def review(nonce):
            return self.case.fetch(self.case.review.scope, nonce)

        with (left, right, ThreadPoolExecutor() as pool,
              patch.object(wire, "_connect", side_effect=connect) as dial,
              patch.object(wire, "_context", return_value=client),
              patch.object(wire, "_addresses", return_value=(self.peer, 30000))):
            if handler is None:
                server = pool.submit(wire.serve_one, left, self.host, self.server,
                                     self.enrollment, self.case.args[1], observe, self.case.dispatch, review)
            else:
                server = pool.submit(handler, left)
            if success:
                self.assertEqual(gate.READ(*self.case.args), self.fixture.approval)
                server.result(timeout=5)
            else:
                with self.assertRaisesRegex(RuntimeError, "^Private proof unavailable$"):
                    gate.READ(*self.case.args)
                self.assertIsNotNone(server.exception(timeout=5))
            dial.assert_called_once()

    def test_host_bridge(self):
        gate.configure_job(self.env)
        handlers = []
        assigned = self.enrollment
        local = self.case.local
        local.pin, local.scope = pins.DELEGATION_SHA256, self.case.review.scope
        def control(nonce, deadline):
            return (nonce, ((assigned.job, assigned.run, self.case.args[1],
                             assigned.operation, assigned.scope, assigned.fence),))

        control.ready = lambda: True
        self.enterContext(patch.object(transport, "Control", type(control)))
        provider = Mock(address=self.host, side_effect=lambda handle: handlers.append(handle) or nullcontext())
        provider.current.return_value = True
        provider.owns.return_value = True
        self.enterContext(patch.object(transport, "Provider", type(provider)))
        config = transport.ProofHost(self.host, self.server, provider, control, self.case.fetch)
        node = dict(StableID="node-a", Addresses=[self.peer + "/32"], Tags=list(assigned.tags))
        with patch.object(transport, "PROOF_HOST", config), patch.object(transport.subprocess, "run") as who:
            who.return_value.stdout = json.dumps({"Node": node}).encode()
            with transport.proof_scope(local, "create", self.case.dispatch):
                self.exchange(None, handler=handlers[0])
                provider.admit.assert_called_once_with(self.enrollment)
                self.assertEqual(who.call_args.args[0], ["/usr/bin/tailscale", "whois", "--json",
                                                         self.peer + ":30000"])
                for changed in (replace(self.enrollment, job="release"), replace(self.enrollment, run="42"),
                                replace(self.enrollment, operation="remove"), replace(self.enrollment, fence="a"*64)):
                    assigned = changed
                    self.exchange(None, False, handlers[0])
                assigned = self.enrollment
                node["StableID"] = "wrong-device"
                who.return_value.stdout = json.dumps({"Node": node}).encode()
                self.exchange(None, False, handlers[0])
                node["StableID"] = "node-a"
                who.return_value.stdout = json.dumps({"Node": node}).encode()
                with patch.object(local, "current_attempt", return_value=False):
                    self.exchange(None, False, handlers[0])
                node["Tags"].append("tag:other")
                who.return_value.stdout = json.dumps({"Node": node}).encode()
                self.exchange(None, False, handlers[0])
            who.reset_mock()
            self.exchange(None, False, handlers[0])
            who.assert_not_called()

    def test_both_job_registrations(self):
        for name in ("writer", "release"):
            if name == "release":
                self.enrollment = replace(self.enrollment, job=name, tags=("tag:writer-proof",),
                    subject="repo:arcforgelabs@283047083/platform@1409878220:ref:refs/heads/main")
            with patch.multiple(gate, READ=None, GET=None):
                env = self.env | dict(GITHUB_JOB=name)
                gate.configure_job(env)
                self.assertNotIn("WRITER_EVIDENCE_TOKEN", env)
                self.exchange(self.observe)

    def test_revoke_before_reply(self):
        gate.configure_job(self.env)
        calls = iter((True, True, False))
        self.exchange(lambda *args: self.observe(*args) if next(calls) else None, False)

    def test_replay_and_untrusted_claims_never_sign(self):
        gate.configure_job(self.env)
        self.exchange(self.observe)
        self.case.dispatch = Mock()
        with patch.object(wire, "_issue", return_value=self.token):
            self.exchange(self.observe, False)
        for self.change in [dict(iss="other"), dict(sub="other"), dict(aud="other"),
                            dict(run_attempt="2"), dict(run_id="43"), dict(repository_id="1"),
                            dict(workflow_sha="e"*40), dict(runner_environment="self-hosted"),
                            dict(environment="wrong"), dict(exp=1), dict(sha="f"*40)]:
            self.exchange(self.observe, False)
        self.case.dispatch.assert_not_called()

    def test_wrong_signed_attempt(self):
        gate.configure_job(self.env)
        self.enrollment = replace(self.enrollment, fence="e"*64)
        self.exchange(self.observe, False)

    def test_no_ip_only_stale_or_ambiguous_admission(self):
        e = self.enrollment
        for candidate in (True, (), (e, e), (replace(e, run="1"),), (replace(e, job="release"),),
                          (replace(e, scope="f"*64),), (replace(e, fence="d"*64),),
                          (replace(e, device="other"),), (replace(e, operation="remove"),)):
            with self.assertRaises(RuntimeError):
                wire._authorize(lambda addr, nonce, deadline: (nonce, addr, candidate),
                                (self.peer, 30000), e, time.monotonic()+1)
        for change in (dict(subject="other"), dict(operation="verify"), dict(tags=("tag:writer-proof",))):
            with self.assertRaises(RuntimeError):
                replace(e, **change).validate()

    def test_stalled_observer_blocks_admission(self):
        unblock = Event()
        try:
            with patch.object(wire, "_LIMIT", 0.05), self.assertRaises(RuntimeError):
                wire._authorize(lambda *args: unblock.wait(3), (self.peer, 30000),
                                self.enrollment, time.monotonic()+5)
            with self.assertRaises(RuntimeError):
                wire._authorize(self.observe, (self.peer, 30000), self.enrollment, time.monotonic()+5)
        finally:
            unblock.set()
            self.assertTrue(wire._OBSERVER.acquire(timeout=1))
            wire._OBSERVER.release()

    def test_wrong_tls_pin(self):
        with patch.object(wire, "INSTALLATION", replace(self.install, certificate="0"*64)):
            gate.configure_job(self.env)
            self.exchange(self.observe, False)
            self.issue_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
