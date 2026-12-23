"""Synthetic public inventory and ephemeral fixture signer only."""
from dataclasses import replace
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

import worker_registration as w


class Test(unittest.TestCase):
    def setUp(self):
        self.signer = Ed25519PrivateKey.generate()
        self.images = {lane: f"sha256:{index:064x}" for index, lane in enumerate(w.jobs.LANES, 1)}
        self.subjects = {lane: str(1234567890+i) for i, lane in enumerate(w.jobs.LANES)}
        self.number = "12345"
        inventory = w.jobs.inventory(self.number, self.subjects)
        vals = {k: sha256(k.encode()).hexdigest() for k in w.registry.Pins.__annotations__}
        vals["source"] = vals["source"][:40]
        vals.update({k: bytes.fromhex(vals[k]) for k in w.registry._KEYS})
        vals["signer"] = self.signer.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        h = self.host = w.registry.Pins(**vals)
        identity = w.jobs.Identity(inventory, h.network, h.certificate, h.dispatch, h.observer, h.delegation)
        reviewed = w.worker_images.Reviewed(identity, h.qualification, h.owner, h.github)
        for ctx in (patch.object(w.registry, "INVENTORY", inventory),
                    patch.object(w.jobs, "APPROVED_INVENTORY", inventory),
                    patch.object(w.worker_images, "APPROVED", reviewed),
                    patch.object(w.worker_images.writer_release, "DELEGATION_SHA256", h.delegation),
                    patch.object(w.worker_images.writer_release, "ISSUER_QUALIFICATION", h.qualification)):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.enterContext(patch.object(w, "APPROVED", w.digest([w.registry._fixed(h), self.images])))
        self.rows = {lane: dict(name=f"{w.jobs.PARENT}/jobs/writer-{lane}", generation="1",
                                observedGeneration="1", terminalCondition=dict(state="CONDITION_SUCCEEDED"),
                                uid="uid-"+lane, etag="tag-"+lane, **body)
                     for lane, (_, body) in w.jobs.requests(self.images).items()}
        self.inputs = (h, self.images, self.number, self.subjects, self.rows)

    def test_body_and_recheck(self):
        raw = w.prepare(*self.inputs)
        parsed = json.loads(raw)
        self.assertEqual(parsed, dict(w.registry._fixed(self.host), pins=self.images,
                                      jobs={lane: "uid-"+lane for lane in w.jobs.LANES}))
        sig = self.signer.sign(w.registry.DOMAIN+raw)
        self.assertEqual(w.verify_signed(*self.inputs, raw, sig), sha256(raw).hexdigest())
        with self.assertRaises(InvalidSignature):
            w.verify_signed(*self.inputs, raw, self.signer.sign(raw))
        self.rows["cleanup"]["uid"] = "different"
        with self.assertRaises(RuntimeError):
            w.verify_signed(*self.inputs, raw, sig)

    def test_invalid_job(self):
        for change in (dict(executionCount=1), dict(executionCount=False), dict(uid="uid-cleanup"),
                       dict(latestCreatedExecution={}), dict(etag=""), dict(observedGeneration="2")):
            with patch.dict(self.rows["inspector"], change), self.assertRaises(RuntimeError):
                w.prepare(*self.inputs)
        self.rows["publisher"]["template"]["template"]["maxRetries"] = 1
        with self.assertRaises(RuntimeError):
            w.prepare(*self.inputs)

    def test_unreviewed_or_changed_inputs(self):
        with patch.object(w, "APPROVED", None), self.assertRaises(RuntimeError):
            w.prepare(*self.inputs)
        with patch.dict(self.subjects, inspector="99999999999"), self.assertRaises(RuntimeError):
            w.prepare(*self.inputs)
        with self.assertRaises(RuntimeError):
            w.prepare(replace(self.host, bundle="f"*64), *self.inputs[1:])
        self.images["cleanup"] = "sha256:"+"a"*64
        self.rows["cleanup"].update(w.jobs.requests(self.images)["cleanup"][1])
        with self.assertRaises(RuntimeError):
            w.prepare(*self.inputs)


if __name__ == "__main__":
    unittest.main()
