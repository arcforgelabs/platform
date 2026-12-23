"""Offline cleanup protocol. Real signatures, durable journal and worker checks."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

import cloud_jobs
import cloud_server
import cloud_transport as wire
import job_delegation as jobs
import pilot_owner
from cloud_cleanup import Cleanup
from install_service import record
from supervised_install import canonical, digest


class Protocol(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.row = dict(run="13", source="e"*40, approval="a"*64, cluster="pilot",
                        store="store", start=100, end=400)
        self.pin = digest(self.row)
        record(self.root, "reserved-13", self.row)
        pins = {lane: f"sha256:{i:064x}" for i, lane in enumerate(cloud_jobs.LANES, 1)}
        account = cloud_jobs.requests(pins)["cleanup"][1]["template"]["template"]["serviceAccount"]
        self.order = dict(lane="cleanup", identity=account, execution="writer-cleanup-abc",
                          payload="a"*64, network="b"*64, receipt=self.pin, delegation="c"*64)
        key, observer = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
        pub = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        services = Mock()
        services.sign.side_effect = key.sign
        services.current.return_value = True
        self.stream = cloud_server.Stream(self.root, self.order, "deviceid123", "10000000001", "uid",
            pins, pub, observer.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw), services)
        self.stream._verify = Mock()
        self.stream.phase, self.stream.seq = "reserved", 1
        self.channel = wire._Channel("cert", self.stream.peer, self.stream.pin, dispatch_key=pub)
        self.channel.phase = "unbound"
        self.channel.bind(self.order)
        self.issuer = Cleanup(self.root, self.row, self.order, self.schedule)
        self.now = 100
        self.failure = ""
        self.deleted = []
        self.keys = self.issuer.keys
        date = lambda n: datetime.fromtimestamp(n, timezone.utc).isoformat()
        self.meta = dict(current_metadata_version=0, current_version=1,
                         versions={"1": dict(destroyed=False, created_time=date(104), deletion_time=date(190))})
        self.proof = dict(receipt=self.pin, providers_revoked=True, closed=True, store="store",
                          metadata={p: digest(self.meta) for p in self.keys})

        def observe(challenge):
            raw = canonical(dict(challenge, peer=self.stream.peer, order=self.stream.pin, exit_code=0,
                                 task_count=1, attempts=1, execution_ended=True,
                                 device_absent=self.failure != "observer"))
            return raw, observer.sign(b"writer-2059/cloud-retired\0" + raw)
        services.observe.side_effect = observe
        self.enterContext(patch.dict(os.environ, CLOUD_RUN_EXECUTION=self.order["execution"]))
        self.enterContext(patch.object(wire, "_post", self.post))
        self.enterContext(patch.object(cloud_server.cloud_peer, "execution"))
        self.enterContext(patch("time.time", side_effect=lambda: self.now))
        self.enterContext(patch("time.sleep", side_effect=lambda seconds: setattr(self, "now", self.now + seconds)))

    def schedule(self, phase, sequence):
        if phase == "consumed":
            return "pending", self.pin, None
        if self.issuer.index == 0:
            return "checkpoint", None, None
        if self.issuer.index == 2:
            return "ready", [self.pin], self.ready
        if self.issuer.index == 3:
            return "get", {"cleanup_evidence": self.pin}, lambda: self.proof
        return "record", ["cleanup", "13", "consumed", {}], lambda: True

    def ready(self):
        self.assertTrue((self.root / "watching-13").exists())
        record(self.root, "staged-13", self.row)
        if self.failure == "uncertain":
            record(self.root, "uncertain-13", self.row)
        return True

    def post(self, cert, action, data):
        wanted, expected, local = self.issuer(self.stream.phase, self.stream.seq)
        raw = self.stream.receive(None, "token", "/v1/pilot/" + action, canonical(data),
                                  action=wanted, expected=expected, local=local)
        reply = json.loads(raw)
        if action == "checkpoint" and expected["step"] == "deleting":
            if self.failure == "lost":
                raise OSError("reply lost")
            if self.failure == "signature":
                reply["result"] = "AAAA"
        return reply

    def request(self, method, path, body):
        if path == "sys/health":
            return 200, dict(version=pilot_owner.QUALIFIED_VERSION, cluster_id="pilot",
                             initialized=True, sealed=False, standby=False, server_time_utc=self.now)
        if method == "DELETE":
            self.assertTrue((self.root / ("deleting-" + digest(path))).is_file())
            self.deleted.append(path)
            return 204, None
        if path in self.deleted or self.now == 100:
            return 404, {"errors": []}
        return 200, dict(data=self.meta)

    def execute(self):
        call = self.channel.call
        jobs.supervise(self.row, jobs.CleanupChannel(call, self.pin), self.request,
                       lambda ack: call("ready", [ack]),
                       lambda row: call("get", {"cleanup_evidence": digest(row)}))
        self.assertEqual(self.deleted, self.keys)
        self.assertFalse((self.root / "retired-13").exists())
        call("record", ["cleanup", "13", "consumed", {}])
        call("pending", self.pin)
        self.stream.finalize()
        self.issuer.retire(self.stream)

    def test_existing_filesystem_supervisor(self):
        with self.assertRaisesRegex(RuntimeError, "blocked"):
            def evidence(row):
                raise RuntimeError("blocked")
            jobs.supervise(self.row, self.root, self.request, lambda ack: self.ready(), evidence)
        self.assertTrue((self.root / "reconcile-13").exists())
        self.assertFalse((self.root / "retired-13").exists())
        self.assertEqual(self.deleted, [])

    def test_success(self):
        self.execute()
        self.assertEqual(json.loads((self.root / "retired-13").read_bytes()), self.row)

    def hold(self, failure):
        self.failure = failure
        with self.assertRaises(Exception):
            self.execute()
        self.assertFalse((self.root / "retired-13").exists())
        self.assertTrue((self.root / "cleanup-bound-13").exists())
        with self.assertRaises(FileExistsError if failure != "uncertain" else RuntimeError):
            Cleanup(self.root, self.row, self.order, self.schedule)

    def test_lost_reply(self):
        self.hold("lost")
        self.assertEqual(self.deleted, [])
        self.assertTrue((self.root / ("deleting-" + digest(self.keys[0]))).exists())

    def test_bad_signature(self):
        self.hold("signature")
        self.assertEqual(self.deleted, [])
        self.assertEqual(self.channel.phase, "closed")

    def test_uncertain(self):
        self.hold("uncertain")
        self.assertEqual(self.deleted, [])
        self.assertEqual(self.stream.phase, "held")

    def test_missing_independent_retirement(self):
        self.hold("observer")
        self.assertEqual(self.deleted, self.keys)
        self.assertEqual(self.stream.phase, "held")

    def test_remote_path_refused(self):
        with self.assertRaises(RuntimeError):
            self.channel.call("checkpoint", dict(receipt=self.pin, step="reserved", path="other"))
        self.assertEqual(self.stream.phase, "held")


if __name__ == "__main__":
    main()
