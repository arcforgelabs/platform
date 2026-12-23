"""Synthetic client with the actual ticket, reservation and usage journals."""
from hashlib import sha256
import json
import ssl
import unittest
from unittest.mock import Mock

import test_prepaid_ticket as fixture
import test_router_runtime as router
from wallet_bridge import Bridge


class Private(unittest.TestCase):
    def setUp(self):
        self.fx = f = fixture.TicketProof("test_durable_binding_and_one_signature")
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.a = f.a
        self.auth = f.authority
        self.auth.classify.return_value = "dedicated"
        self.auth.quote.return_value = (self.a.job, 1, f.q)
        self.auth.authenticated_observation.side_effect = lambda p: router.sign(dict(p["event"], nonce="usage"))
        self.sock = Mock(spec=ssl.SSLSocket)
        self.sock.server_side = True
        self.sock.context.verify_mode = ssl.CERT_REQUIRED
        self.sock.getpeercert.return_value = b"peer"
        self.bridge = Bridge(f.t, self.auth, sha256(b"peer").hexdigest())
        self.ident = dict(account=self.a.job["account"], policy="box_one", generation="one",
                          credentialId="id1")
        self.p = dict(self.ident, resource="box1", requestId="request1", catalog="openai/model.1",
                      model="model.1", input="hello", outputLimit=32)
        self.n = 0

    def call(self, path="admit", payload=None, code=200, skew=0):
        self.n += 1
        msg = dict(nonce=f"{self.n:032x}", at=self.fx.q["reservedAt"] + skew,
                   payload=self.p if payload is None else payload)
        status, raw = self.bridge.post(self.sock, "/v1/" + path, json.dumps(msg).encode())
        self.assertEqual(status, code)
        result = json.loads(raw)
        if status == 200:
            self.assertEqual(result.pop("nonce"), msg["nonce"])
        else:
            self.assertEqual(result, {})
        return result

    def test_funds_and_usage(self):
        self.assertEqual(self.call("classify", self.ident), dict(mode="dedicated"))
        ticket = self.call()["ticket"]
        self.assertEqual(set(ticket), {"claim", "priceId", "maximumE8", "signature", "sha256"})
        self.assertEqual(ticket["signature"], "00" * 64)
        self.assertEqual(self.call(), dict(status="duplicate"))
        self.assertEqual(self.a.w.available_e8(self.a.job, 1, "ai"), 62950)
        e = self.a.f.event(self.a.job)
        del e["nonce"]
        p = dict(status="observed", event=e, sha256=ticket["sha256"], providerRequest="req_test")
        self.call("observe", dict(p, sha256="0"*64), 503)
        self.call("observe", dict(p, event=dict(e, cached=e["input"] + 1)), 503)
        self.call("observe", dict(p, event=dict(e, customer="wrong")), 503)
        self.a.r.usage_ceiling_micros.return_value = 200
        for _ in range(2):
            self.assertEqual(self.call("observe", p), dict(status="recorded"))
        self.assertEqual(self.a.w.available_e8(self.a.job, 1, "ai"), 70000)
        self.call("observe", dict(p, providerRequest="req_other"), 503)
        self.auth.sign_ed25519_once.assert_called_once()

    def test_transport_and_replay(self):
        self.a.r.authoritative_time.return_value = False
        self.call(code=503)
        self.a.r.authoritative_time.return_value = True
        self.call(skew=-5001, code=503)
        self.call("classify", self.ident)
        self.n -= 1
        self.call(code=503)
        self.call(payload=dict(self.p, maximumE8=1), code=503)
        self.sock.getpeercert.return_value = b"other"
        self.call(code=503)
        self.auth.quote.assert_not_called()

    def test_insufficient_and_no_fallback(self):
        self.auth.classify.return_value = "legacy"
        self.call(code=503)
        self.auth.classify.return_value = "dedicated"
        self.a.g.update(remaining=0)
        self.assertEqual(self.call(), dict(status="insufficient"))
        self.auth.sign_ed25519_once.assert_not_called()

    def test_unknown_send(self):
        self.auth.sign_ed25519_once.side_effect = TimeoutError
        self.call(code=503)
        self.assertEqual(self.call(), dict(status="duplicate"))
        self.assertEqual(self.a.w.available_e8(self.a.job, 1, "ai"), 62950)
