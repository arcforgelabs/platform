"""Exercise installed approval, accepted execution, relay and GitHub projections together."""
from importlib import import_module
import os
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import cloud_jobs
import cloud_readers as binding
import cloud_transport
import github_evidence
from install_service import record
from supervised_install import canonical, digest


class Installed(unittest.TestCase):
    def test_independent_preflight(self):
        f = import_module("test-cloud-assignment").Bridge()
        self.addCleanup(f.doCleanups)
        f.setUp()
        lane = "inspector"
        receipt = f.launch(lane)
        trust = cloud_jobs.identity()
        proof = binding.cloud_proof
        keys = [Ed25519PrivateKey.generate() for _ in range(2)]
        owner, repo = [k.public_key().public_bytes_raw() for k in keys]
        for module in (proof, binding.cloud_responder):
            self.enterContext(patch.multiple(module, OWNER_KEY=owner, GITHUB_KEY=repo))
        self.enterContext(patch.multiple(binding.cloud_relay, OWNER_KEY=owner, REPO_KEY=repo))
        self.enterContext(patch.multiple(binding.cloud_release, READ=None, GET=None))
        endpoints = []
        for i, kind in enumerate(("owner", "github")):
            f.reader()
            local = SimpleNamespace(**vars(f.client), kind=kind, directory=f.directory(), sign=keys[i].sign)
            with patch.multiple(binding.launch, AUTHORITY=None, READER=local):
                local.repository_token = lambda: "synthetic"
                if kind == "owner":
                    with self.assertRaises(RuntimeError):
                        binding.responder()
                    del local.repository_token
                endpoints.append(binding.responder())
        job = f.local.dispatch
        reserved = dict(run=str(job.run), source=job.source, operation=job.inputs.operation)
        record(f.local.journal, "reserved-" + str(job.run), reserved)
        account = f.task(lane, "create")["template"]["serviceAccount"]
        execution = receipt["name"].split("/")[-1]
        order = dict(lane=lane, key=f.key, network=trust.network, delegation=trust.delegation,
                     identity=account, execution=execution, voter=1, payload="f"*64,
                     dispatch=receipt["scope"], receipt=digest(reserved))
        services = SimpleNamespace(current=lambda pin: pin == digest(order), order=order,
                                   owner_reader=endpoints[0], github_reader=endpoints[1])
        stream = binding.Stream(f.directory(), order, "syntheticid", "12345678900", receipt["uid"],
                                f.local.pins, trust.dispatch, trust.observer, services)
        with patch.object(stream, "uid", "other"), self.assertRaises(RuntimeError):
            binding.proof(stream)
        relay = binding.proof(stream)
        stream._verify = Mock()
        def post(cert, action, body):
            import json
            return json.loads(relay.receive(None, None, action, canonical(body)))
        def fetch(token, path):
            self.assertEqual(token, "synthetic")
            return f.worker.fixture.api.get(path)
        self.enterContext(patch.dict(os.environ, CLOUD_RUN_EXECUTION=execution))
        self.enterContext(patch.object(proof.cloud_signer, "_identity", return_value=account))
        self.enterContext(patch.object(cloud_transport, "_post", side_effect=post))
        api = self.enterContext(patch.object(github_evidence, "_read", side_effect=fetch))
        with cloud_transport._joined(trust.certificate, stream.peer):
            ready = binding.cloud_release.preflight(lane)
            self.assertEqual(ready[0], f.worker.approval)
            self.assertEqual(api.call_count, 8)
            self.assertEqual(relay.count, 9)
            stream.phase = "loaded"
            with binding.cloud_release.bind(ready, f.worker.service):
                self.assertEqual(relay.count, 10)
            f.key = dict(f.key, generation=2)
            with self.assertRaises(RuntimeError):
                ready[2].read(lane)
            self.assertTrue(relay.held)


if __name__ == "__main__":
    unittest.main()
