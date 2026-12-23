"""Relay the exact signed worker requests without dispatching any jobs."""
from base64 import b64decode
from dataclasses import asdict
from importlib import import_module
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, Mock

import cloud_relay as host
import cloud_proof as proof
import cloud_release as release


class Exchange(unittest.TestCase):
    def setUp(self):
        f = self.fixture = import_module("test-cloud-proof").Evidence()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.enterContext(patch.multiple(host, OWNER_KEY=proof.OWNER_KEY, REPO_KEY=proof.GITHUB_KEY))
        self.stream = s = Mock(root=Path(self.enterContext(TemporaryDirectory())), prefix="lane-",
                               phase="challenge", pin="f"*64, peer=dict(lane="inspector",
                               identity="writer-inspector", execution=os.environ["CLOUD_RUN_EXECUTION"]))
        self.relay = host.Relay(s, f.fixture.service.dispatch, asdict(f.fixture.approval),
                                proof.OWNER, proof.GITHUB)
        self.enterContext(patch.multiple(proof, OWNER=lambda body: self.exchange("owner", body),
                                         GITHUB=lambda body: self.exchange("github", body)))

    def exchange(self, lane, body):
        self.last = body
        data = json.loads(self.relay.receive(None, None, "proof-"+lane, body))
        return b64decode(data["raw"], validate=True), b64decode(data["signature"], validate=True)

    def test_preflight_and_refresh(self):
        prepared = release.preflight("inspector")
        self.assertEqual(self.relay.paths, [])
        self.assertEqual(self.stream._verify.call_count, 9)
        self.stream.phase = "loaded"
        with release.bind(prepared, self.fixture.fixture.service):
            self.assertEqual(self.stream._verify.call_count, 10)
        with self.assertRaises(FileExistsError):
            self.exchange("owner", self.last)
        self.assertTrue(self.relay.held)

    def test_unbound(self):
        self.stream.phase = "loaded"
        with self.assertRaises(RuntimeError):
            release.preflight("inspector")
        self.assertFalse(self.fixture.seen)
        self.assertTrue(self.relay.held)


if __name__ == "__main__":
    unittest.main()
