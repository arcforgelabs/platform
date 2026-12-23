"""Offline proof transport at the membership and first dispatch boundary."""
from base64 import b64encode
from contextlib import contextmanager
from importlib import import_module
import time
import unittest
from unittest.mock import patch

import cloud_jobs
import cloud_proof
import cloud_release
import cloud_transport as wire
from supervised_install import canonical
import writer_release


class Wire(unittest.TestCase):
    def setUp(self):
        owner, github = cloud_proof.OWNER, cloud_proof.GITHUB
        fixture = self.fixture = import_module("test-cloud-proof").Evidence()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.enterContext(patch.multiple(cloud_proof, OWNER=owner, GITHUB=github))
        self.enterContext(patch.object(wire.cloud_network, "connected", self.network))
        self.enterContext(patch.object(wire, "_post", self.post))
        self.enterContext(patch.object(wire, "_challenge", self.challenge))
        self.events = []
        self.fault = None
        pins = cloud_jobs.identity()
        self.args = "inspector", pins.network, pins.certificate, pins.dispatch

    @contextmanager
    def network(self, lane, pin):
        self.events.append("joined")
        try:
            yield "device"
        finally:
            self.events.append("closed")

    def post(self, cert, action, body):
        self.assertEqual(cert, self.args[2])
        self.assertEqual(action, "proof-" + body["kind"])
        self.events.append(action)
        raw, sig = self.fixture.respond(canonical(body))
        reply = dict(raw=b64encode(raw).decode(), signature=b64encode(sig).decode())
        if self.fault == "padding":
            reply["signature"] = reply["signature"][:-3] + "B=="
        if self.fault == "extra":
            reply["stream"] = {}
        return reply

    def challenge(self, *_):
        self.events.append("challenge")
        return "a"*64

    def test_order_and_refresh(self):
        with wire.worker(*self.args) as (channel, prepared):
            self.assertEqual(self.events, ["joined", "proof-owner"] + ["proof-github"]*8 + ["challenge"])
            with cloud_release.bind(prepared, self.fixture.fixture.service):
                job = self.fixture.fixture.service.dispatch
                bound = writer_release.current(job.source, dispatch=job)
                bound.check(writer_release.PILOT, job.inputs.plan_sha256, "create", "github", time.time())
                self.assertEqual(self.events[-2:], ["proof-owner"]*2)
                self.fixture.fault = "stale"
                with self.assertRaises(RuntimeError):
                    bound.check(writer_release.PILOT, job.inputs.plan_sha256, "create", "github", time.time())
                self.fixture.fault = None
                count = len(self.events)
                with self.assertRaises(RuntimeError):
                    bound.check(writer_release.PILOT, job.inputs.plan_sha256, "create", "github", time.time())
                self.assertEqual(count, len(self.events))
            channel.phase = "pending"
        self.assertEqual(self.events[-1], "closed")
        with self.assertRaises(RuntimeError):
            cloud_proof.OWNER(canonical(self.fixture.seen[0]))

    def test_failure_closes_before_challenge(self):
        for self.fault in ("padding", "extra", "stale"):
            self.fixture.fault = self.fault if self.fault == "stale" else None
            self.events.clear()
            with self.assertRaises(RuntimeError), wire.worker(*self.args):
                self.fail("dispatch opened")
            self.assertEqual(self.events, ["joined", "proof-owner", "closed"])

    def test_no_bypass_or_account_substitution(self):
        with self.assertRaises(RuntimeError), wire.connected(*self.args):
            self.fail("transport fixture reached")
        self.assertEqual(self.events, [])
        with patch.object(wire.cloud_signer, "_identity", side_effect=["writer-inspector", "writer-cleanup"]):
            with self.assertRaises(RuntimeError), wire.worker(*self.args):
                self.fail("wrong account")
        self.assertEqual(self.events, ["joined", "closed"])


if __name__ == "__main__":
    unittest.main()
