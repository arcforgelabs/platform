"""Typed worker input and authenticated channel checks, isolated from providers."""
from base64 import b64encode
from hashlib import sha256
import os
import unittest
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

import cloud_entry as entry
import cloud_connect as adapter
from supervised_install import canonical, digest


class Connect(unittest.TestCase):
    def setUp(self):
        self.call = Mock(return_value=True)
        self.plan = sha256(b"saved").hexdigest()
        self.installed = dict(cluster="cluster", entity="entity", subject="subject", store="store",
                              qualification="a"*64, proof="b"*64, approval="c"*64, accessors={},
                              keys=dict.fromkeys(entry.SERVICES, "public"))
        self.pin = digest(self.installed)
        self.enterContext(patch.multiple(entry.writer_release, DELEGATION_SHA256=self.pin,
                                        ISSUER_QUALIFICATION="a"*64))
        self.enterContext(patch.object(entry.time, "time", return_value=101))

    def data(self, op="create"):
        inputs = entry.asdict(adapter.gh.WriterInputs(adapter.PILOT, self.plan, op, "github"))
        dispatch = dict(run=13, source="e"*40, inputs=inputs,
                        environment=dict(id=1, updated_at="2026-01-01T00:00:00Z"))
        window = dict(start=100, end=400, entity="entity", cluster="cluster", subject="subject",
                      inventory="d"*64, deploy=1)
        receipt = dict(start=100, end=400, window=window, run="13", operation=op, source="e"*40,
                       store="store", cluster="cluster", approval="a"*64, proof="b"*64)
        key = dict(fence="f"*64, generation=1, pause_id="11111111-1111-1111-1111-111111111111",
                   scope=digest(dict(source="e"*40, delegation=self.pin, inputs=inputs)))
        return dict(dispatch=dispatch, node=1, receipt=receipt, key=key, installed=self.installed)

    def test_actual_entry_and_channel(self):
        key = Ed25519PrivateKey.generate()
        pub = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        releases = ((adapter.PILOT, self.plan, "create", "github", 1, "a"*64, 90, 410),)
        self.enterContext(patch.multiple(entry, DISPATCH_KEY=pub, CERT_PIN="a"*64, NETWORK_PIN="c"*64))
        self.enterContext(patch.object(entry.writer_release, "RELEASES", releases))
        self.enterContext(patch.dict(os.environ, CLOUD_RUN_EXECUTION="writer-inspector-xyz"))
        self.enterContext(patch.object(entry.cloud_transport.cloud_signer, "_identity", return_value="identity"))
        from contextlib import nullcontext
        self.enterContext(patch.object(entry.cloud_transport.cloud_network, "connected",
                                       side_effect=lambda *_: nullcontext("device")))
        data = self.data()
        with adapter.connect("inspector", data, self.call) as worker:
            order = entry._order(worker, "inspector", "writer-inspector-xyz", "identity")
        calls = []

        def post(cert, action, request):
            calls.append(action)
            if action == "challenge":
                row = dict(request, order=digest(order))
                sig = key.sign(b"writer-2059/cloud-bootstrap\0" + canonical(row))
                return dict(statement=row, signature=b64encode(sig).decode())
            if action == "current":
                self.assertEqual(request["data"], digest(order))
            return dict(request=digest([action, request]), result=data if action == "input" else True)

        self.enterContext(patch.object(entry.cloud_transport, "_post", post))
        worker = self.enterContext(patch.object(entry.signer_runtime, "execute",
            return_value=digest([data["receipt"], self.installed["proof"]])))
        entry._run("inspector")
        self.assertEqual(calls, ["challenge", "input", "current", "pending"])
        data["key"]["generation"] += 1
        with self.assertRaises(RuntimeError):
            entry._run("inspector")
        worker.assert_called_once()
        self.assertEqual(calls[-2:], ["challenge", "input"])

    def test_fixed_lanes(self):
        data = self.data()
        pin = digest(data["receipt"])
        bundle = {"receipt": pin}
        admission = dict(operation="create", run="13", source="e"*40, approval="a"*64,
                         plan_sha256=self.plan, staff_sha256="d"*64, bundle_sha256=digest(bundle))
        for lane in ("verifier", "publisher"):
            selected = dict(data, admission=admission)
            if lane == "publisher":
                selected.update(bundle=bundle, settings={})
            with adapter.connect(lane, selected, self.call) as worker:
                self.assertTrue(worker.confirm(lane, pin, digest(admission)))
                self.assertTrue(worker.reserve(lane, "13", pin))
                self.assertFalse(hasattr(worker, "authorize"))
                self.assertEqual(hasattr(worker, "bundle"), lane == "publisher")
            with self.assertRaises(Exception):
                worker.reserve(lane, "13", pin)
        with patch.object(adapter, "JOURNAL", None), adapter.connect("cleanup", data, self.call) as worker:
            self.assertIs(type(worker.journal), adapter.CleanupChannel)
            worker.ready(pin)
            self.call.return_value = {"receipt": pin}
            self.assertEqual(worker.evidence(data["receipt"]), {"receipt": pin})
            self.call.assert_called_with("get", {"cleanup_evidence": pin})

    def test_requester(self):
        self.enterContext(patch.multiple(adapter, JOURNAL=object(), INSPECT_SAVED=Mock(),
                                         CHECKOUT=object(), CREATE_PLAN=object()))
        for op in ("create", "remove"):
            data = self.data(op)
            data["inputs"] = (dict(manifest={}, plan_receipt={}) if op == "create" else
                              dict(created={}, observed={"run":"12"}, state={}, plan={},
                                   saved=b64encode(b"saved").decode(), expires=200))
            with adapter.connect("requester", data, self.call) as worker:
                if op == "create":
                    self.assertIs(worker.inputs["plan_path"], adapter.CREATE_PLAN)
                else:
                    self.assertEqual(worker.inputs["saved"], b"saved")
                pin = digest(data["receipt"])
                self.assertTrue(worker.authorize(pin, {}, "accessor"))
                self.assertTrue(worker.retain(pin, b"proof"))
            data["inputs"]["journal"] = "untrusted"
            with self.assertRaises(Exception), adapter.connect("requester", data, self.call):
                pass

    def test_no_input_privilege_or_replay(self):
        for bad in (dict(node=True), dict(call="code"), dict(bundle={}), dict(journal="/tmp")):
            with self.assertRaises(Exception), adapter.connect("inspector", self.data() | bad, self.call):
                pass
        with adapter.connect("inspector", self.data(), self.call) as worker:
            with self.assertRaises(Exception):
                worker.get("commits/other")
            self.call.assert_not_called()
            self.call.return_value = 1
            for _ in range(2):
                with self.assertRaises(Exception):
                    worker.current("a"*64)
            self.call.assert_called_once()


if __name__ == "__main__":
    unittest.main()
