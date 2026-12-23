"""Offline signer entrypoint checks. No API calls or provider credentials."""
from contextlib import nullcontext
import os
from base64 import b64encode
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import cloud_entry as entry
from github_writer_dispatch import Dispatch, ProtectedEnvironment, WriterInputs
from supervised_install import canonical, digest


class Signer(unittest.TestCase):
    def setUp(self):
        self.private = Ed25519PrivateKey.generate()
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        public = self.private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        self.installed = dict(qualification="a"*64, proof="b"*64)
        self.service = SimpleNamespace(node=1, installed=self.installed,
            current=Mock(return_value=True), finish=Mock(return_value=True),
            get=Mock(), reserve=Mock(), record=Mock())
        self.change = {}
        self.enterContext(patch.multiple(entry, DISPATCH_KEY=public, CERT_PIN="a"*64, NETWORK_PIN="c"*64,
                                        CONNECT=lambda *args: nullcontext(self.service)))
        self.enterContext(patch.multiple(entry.writer_release, DELEGATION_SHA256=digest(self.installed),
                                        ISSUER_QUALIFICATION="a"*64, REMOVAL_DATABASE_SHA256="d"*64))
        self.enterContext(patch.object(entry.writer_release, "REMOVAL_OBSERVATION_SHA256", "c"*64, create=True))
        self.enterContext(patch.object(entry.time, "time", return_value=101))
        self.enterContext(patch.dict(os.environ))
        self.enterContext(patch.object(entry.cloud_transport.cloud_signer, "_identity", return_value="identity"))
        self.enterContext(patch.object(entry.cloud_transport.cloud_network, "connected",
                                       side_effect=lambda *_: nullcontext("device")))
        self.enterContext(patch.object(entry.cloud_transport, "_post", self.post))
        self.workers = [self.enterContext(patch.object(module, "execute", autospec=True))
                        for module in (entry.signer_requester, entry.signer_publication, entry.signer_runtime)]
        self.setup_job("create")

    def setup_job(self, operation):
        service = self.service
        inputs = WriterInputs(entry.writer_release.PILOT, "1"*64, operation, "github")
        self.enterContext(patch.object(entry.writer_release, "RELEASES",
            ((inputs.grant, inputs.plan_sha256, operation, "github", 1, "a"*64, 90, 410),)))
        service.dispatch = Dispatch(12345, "e"*40, inputs, ProtectedEnvironment(1, "time"))
        service.receipt = dict(start=100, operation=operation, run="12345", source=service.dispatch.source)
        service.key = dict(fence="f"*64, generation=1, pause_id="11111111-1111-1111-1111-111111111111",
            scope=digest(dict(source=service.dispatch.source, delegation=digest(self.installed),
                              inputs=entry.asdict(inputs))))
        self.select("inspector")

    def select(self, lane):
        self.lane = lane
        self.execution = os.environ["CLOUD_RUN_EXECUTION"] = "writer-" + lane + "-123"
        self.order = entry._order(self.service, lane, self.execution, "identity")

    def post(self, cert, action, request):
        if action == "challenge":
            changed = self.order | {k:v for k,v in self.change.items() if k in self.order}
            row = dict(request, order=digest(changed))
            if "nonce" in self.change:
                row["nonce"] = self.change["nonce"]
            signature = self.private.sign(b"writer-2059/cloud-bootstrap\0" + canonical(row))
            return dict(statement=row, signature=b64encode(signature).decode())
        if action == "pending":
            self.service.finish(request["order"], request["data"])
        return dict(request=digest([action, request]), result=True)

    def test_fixed_lanes(self):
        for operation in ("create", "remove"):
            self.setup_job(operation)
            for lane, index, fields in [
                ("requester", 0, ["inputs", "authorize", "retain"]),
                ("publisher", 1, ["admission", "confirm", "settings", "bundle"]),
                ("verifier", 1, ["admission", "confirm"]),
                ("cleanup", 2, ["journal", "ready", "evidence"]),
                ("inspector", 2, []),
            ]:
                service = self.service
                for field in fields:
                    setattr(service, field, {})
                if lane == "requester":
                    service.inputs = dict(manifest={}, plan_receipt={}, created={}, observed={}, state={},
                                          plan={}, saved=b"state", expires=200)
                self.select(lane)
                worker = self.workers[index]
                worker.return_value = (digest([service.receipt, self.installed["proof"]])
                                       if lane == "inspector" else digest(service.receipt))
                entry._run(lane)
                self.assertEqual(set(worker.call_args.kwargs), set(fields))
                service.finish.assert_called_with(digest(self.order), worker.return_value)
                for field in fields:
                    delattr(service, field)

    def test_signed_mismatch(self):
        for field in (*self.order, "nonce"):
            self.change = {field: "wrong"}
            with self.assertRaises(RuntimeError):
                entry._run("inspector")
        for worker in self.workers:
            worker.assert_not_called()

    def test_changed_private_payload(self):
        self.service.admission = {"plan": "approved"}
        self.select("verifier")
        self.service.admission["plan"] = "changed"
        with self.assertRaises(RuntimeError):
            entry._run("verifier")
        self.workers[1].assert_not_called()

    def test_wrong_key_and_lost_fence(self):
        with patch.object(entry, "DISPATCH_KEY", bytes(32)):
            with self.assertRaises(RuntimeError):
                entry._run("inspector")
        self.service.current.return_value = False
        with self.assertRaises(RuntimeError):
            entry._run("inspector")
        self.workers[2].assert_not_called()
        self.service.finish.assert_not_called()

    def test_immutable_qualification(self):
        with self.assertRaises(RuntimeError):
            entry.qualified()
        identity = entry.cloud_jobs.Identity("1"*64, entry.NETWORK_PIN, entry.CERT_PIN, entry.DISPATCH_KEY,
                                             b"o"*32, entry.writer_release.DELEGATION_SHA256)
        with patch.object(entry.cloud_jobs, "IDENTITY", identity), patch.object(entry, "_TRUST", identity), \
                patch.object(entry.writer_release, "RELEASES", ()), \
                patch.multiple(entry.cloud_release.cloud_proof, OWNER=Mock(), GITHUB=Mock(),
                               OWNER_KEY=b"a"*32, GITHUB_KEY=b"b"*32):
            self.assertEqual(entry.qualified(), entry.NETWORK_PIN)
            for name in ("GITHUB", "OWNER"):
                with patch.object(entry.cloud_release.cloud_proof, name, None), self.assertRaises(RuntimeError):
                    entry.qualified()
            with patch.object(entry, "CERT_PIN", "2"*64), self.assertRaises(RuntimeError):
                entry.qualified()

    def test_image_path_and_args(self):
        path = "/opt/writer/writer-cleanup"
        with patch.object(entry, "__file__", path), patch.object(entry, "_run") as run, patch.object(entry, "qualified"), \
                patch.object(entry.sys, "flags", SimpleNamespace(isolated=1, dont_write_bytecode=1)):
            with patch.object(entry.sys, "argv", [path, "--other"]):
                with self.assertRaises(SystemExit):
                    entry.main()
                run.assert_not_called()
            with patch.object(entry.sys, "argv", [path]):
                entry.main()
                run.assert_called_once_with("cleanup")

    def test_expired_window(self):
        with patch.object(entry.time, "time", return_value=145):
            with self.assertRaises(RuntimeError):
                entry._run("inspector")
        self.service.finish.assert_not_called()


if __name__ == "__main__":
    unittest.main()
