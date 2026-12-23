"""Offline HTTPS proofs. No listener, external calls or service credentials."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
import socket
import time
import ssl
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import MagicMock, Mock, patch

from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, NoEncryption, PublicFormat

import cloud_jobs
from install_service import record
import cloud_https as front
import cloud_transport as client


class Boundary(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.server = "100.100.0.1"
        self.conn = MagicMock(family=socket.AF_INET)
        self.conn.getsockopt.return_value = socket.SOCK_STREAM
        self.conn.getpeername.return_value = ("100.100.0.2", 32000)
        self.conn.getsockname.return_value = (self.server, 9443)

    def test_endpoint(self):
        front._addresses(self.conn, self.server)
        for bad in [("100.100.0.3", 9443), (self.server, 443), ("0.0.0.0", 9443)]:
            self.conn.getsockname.return_value = bad
            with self.assertRaises(RuntimeError):
                front._addresses(self.conn, self.server)

    def exchange(self, *, trusted_key=b"d"*32, **changes):
        receipt = dict(run="13", source="a"*40)
        if not (self.root / "reserved-13").exists():
            record(self.root, "reserved-13", receipt)
        common = dict(project_number="1234", receipt=front.digest(receipt), dispatch="c"*64, delegation="d"*64, network="e"*64,
                      key=dict(generation=1, fence="f"*64, scope="1"*64,
                               pause_id="00000000-0000-0000-0000-000000000001"))
        pins = {name: f"sha256:{i:064x}" for i, name in enumerate(cloud_jobs.LANES, 1)}
        subjects = {name: str(10000000000+i) for i, name in enumerate(cloud_jobs.LANES)}
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        ctx.num_tickets = 0
        args = dict(subjects=subjects, pins=pins, dispatch_key=trusted_key, observer_key=b"o"*32)
        inventory = cloud_jobs.inventory("1234", subjects)
        identity = cloud_jobs.Identity(inventory, common["network"], "2"*64, args["dispatch_key"],
                                       args["observer_key"], common["delegation"])
        self.enterContext(patch.object(cloud_jobs, "IDENTITY", identity))
        self.enterContext(patch.object(cloud_jobs, "APPROVED_INVENTORY", inventory))
        self.enterContext(patch.object(front, "REGISTRY", front.digest([inventory, pins])))
        hub = front.Exchange(self.root, self.server, changes.pop("context", ctx), **(args | changes), **common)
        common.pop("project_number")
        services = Mock()
        services.current.return_value = True
        def proof(stream):
            relay = object.__new__(front.Relay)
            relay.stream, relay.dispatch = stream, common["dispatch"]
            relay.paths, relay.held, relay.count = [None]*9, False, 0
            return relay
        services.proof.side_effect = proof
        def worker(i):
            lane = cloud_jobs.LANES[i]
            account = cloud_jobs.requests(pins)[lane][1]["template"]["template"]["serviceAccount"]
            order = dict(common, lane=lane, voter=1, payload="9"*64, identity=account,
                         execution="writer-" + lane + "-123")
            step = front.Cleanup(self.root, receipt, order, Mock()) if lane == "cleanup" else Mock()
            return dict(lane=lane, order=order, address="100.100.0." + str(2+i),
                        device="deviceid123" + str(i), uid="uid-" + str(i), services=services,
                        next_step=step)
        return hub, worker, subjects

    def test_distinct_but_unreviewed_inventory(self):
        _, _, subjects = self.exchange()
        replaced = dict(subjects, requester="12121212121")
        pins = {lane: f"sha256:{i:064x}" for i, lane in enumerate(cloud_jobs.LANES, 42)}
        for override in (dict(subjects=replaced), dict(pins=pins),
                         dict(dispatch_key=b"x"*32), dict(observer_key=b"y"*32)):
            with self.assertRaises(RuntimeError):
                self.exchange(**override)

    def test_deployment_uses_same_registry_as_exchange(self):
        hub, _, subjects = self.exchange()
        pins = hub._pins.copy()
        with patch.object(cloud_jobs, "APPROVED_INVENTORY", "f" * 64):
            with self.assertRaises(RuntimeError):
                front.deployment("1234", subjects, pins)
        jobs = {}
        for lane, (_, request) in front.deployment("1234", subjects, pins).items():
            jobs[lane] = dict(request, name=cloud_jobs.PARENT + "/jobs/writer-" + lane,
                              generation="1", observedGeneration="1", uid="uid-" + lane,
                              terminalCondition=dict(state="CONDITION_SUCCEEDED"))
        self.assertTrue(front.readback("1234", subjects, pins, jobs))
        changed = pins | {"cleanup": "sha256:" + "a"*64}
        with self.assertRaises(RuntimeError):
            front.deployment("1234", subjects, changed)
        with self.assertRaises(RuntimeError):
            front.readback("1234", subjects, changed, jobs)
        jobs["cleanup"]["uid"] = jobs["publisher"]["uid"]
        with self.assertRaises(RuntimeError):
            front.readback("1234", subjects, pins, jobs)

    def test_five_prebound_routes(self):
        hub, worker, subjects = self.exchange()
        with patch.object(front, "serve_one") as serve:
            for i, lane in enumerate(cloud_jobs.LANES):
                args = worker(i)
                hub.bind(**args)
                self.conn.getpeername.return_value = (args["address"], 32000)
                hub.handle(self.conn, deadline=time.monotonic()+4)
                conn, server, _, stream, step = serve.call_args.args
                self.assertIs(conn, self.conn)
                self.assertEqual(server, self.server)
                self.assertIs(step, args["next_step"])
                self.assertEqual(stream.subject, subjects[lane])
                self.assertEqual(stream.peer["lane"], lane)
                self.assertEqual(stream.uid, args["uid"])
                self.assertEqual(stream.peer["device"], args["device"])
            self.conn.getpeername.return_value = ("100.100.0.99", 32000)
            with self.assertRaises(RuntimeError):
                hub.handle(self.conn, deadline=time.monotonic()+4)
            self.assertEqual(serve.call_count, 5)
            with self.assertRaises(RuntimeError):
                hub.finalize("requester")

    def test_response_suppressed_when_callback_exhausts_phase(self):
        hub, worker, _ = self.exchange()
        args = worker(0)
        hub.bind(**args)
        stream = hub._workers[args["lane"]]
        context = hub._context = MagicMock()
        sock = context.wrap_socket.return_value.__enter__.return_value
        sock.version.return_value = "TLSv1.3"
        sock.session_reused = False
        clock = [100.0]

        def late(*args):
            clock[0] = 100.25
            return b"{}"

        with (patch.object(front.time, "monotonic", side_effect=lambda: clock[0]),
              patch.object(front, "_addresses"),
              patch.object(front, "_frame", return_value=("proof-owner", "token", b"{}")),
              patch.object(stream.relay, "receive", side_effect=late) as callback,
              self.assertRaises(RuntimeError)):
            hub.handle(self.conn, deadline=100.25)
        callback.assert_called_once()
        self.conn.settimeout.assert_called_once_with(0.25)
        sock.sendall.assert_not_called()
        self.assertEqual(stream.phase, "held")

    def test_no_reassignment_or_wrong_order(self):
        hub, worker, subjects = self.exchange()
        for bad in ({}, dict.fromkeys(subjects, "10000000000")):
            with self.assertRaises(RuntimeError):
                self.exchange(subjects=bad)
        first, second = worker(0), worker(1)
        hub.bind(**first)
        for field in ("address", "uid", "device", "lane"):
            with self.assertRaises(RuntimeError):
                hub.bind(**(second | {field: first[field]}))
        for field in ("receipt", "dispatch", "network", "delegation", "identity", "key"):
            order = second["order"] | {field: "8"*64}
            with self.assertRaises(RuntimeError):
                hub.bind(**(second | dict(order=order)))
        hub.bind(**second)

    def test_exact_headers(self):
        raw = (b"POST /v1/pilot/input HTTP/1.1\r\nHost: " + client.HOST.encode() + b":9443\r\n"
               b"Content-Type: application/json\r\nAccept-Encoding: identity\r\nAuthorization: Bearer a.b.c\r\n"
               b"Content-Length: 2\r\n\r\n{}")
        self.conn.pending.return_value = 0
        self.conn.recv.side_effect = [raw[:30], raw[30:-1], raw[-1:]]
        self.assertEqual(front._request(self.conn, "input"), ("a.b.c", b"{}"))
        for body in [raw.replace(b"input", b"input?lane=other"), raw.replace(b"input", b"reserve"),
                     raw.replace(b": 2", b": 02"), raw.replace(b": 2", b": 1048577"),
                     raw + raw, raw.replace(b"Host:", b"Forwarded: abc\r\nHost:"),
                     raw.replace(b"Host:", b"Transfer-Encoding: chunked\r\nHost:"),
                     raw.replace(b"Host:", b"Authorization: Bearer a.b.c\r\nHost:")]:
            self.conn.recv.side_effect = [body]
            with self.assertRaises(RuntimeError):
                front._request(self.conn, "input")

    def test_roundtrip(self):
        secret = ed25519.Ed25519PrivateKey.generate()
        public = secret.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        now = datetime.now(timezone.utc)
        name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, client.HOST)])
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                .serial_number(1).public_key(secret.public_key()).not_valid_before(now - timedelta(minutes=1))
                .not_valid_after(now + timedelta(minutes=1))
                .add_extension(x509.SubjectAlternativeName([x509.DNSName(client.HOST)]), critical=False)
                .sign(secret, None))
        pem, key = self.root / "test.pem", self.root / "test.key"
        pem.write_bytes(cert.public_bytes(Encoding.PEM))
        key.write_bytes(secret.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
        ctx = front.server_context(pem, key)
        trust = ssl.create_default_context(cafile=str(pem))
        hub, worker, _ = self.exchange(context=ctx, trusted_key=public)
        args = worker(cloud_jobs.LANES.index("inspector"))
        args["services"].sign.side_effect = secret.sign
        choose = args["next_step"]
        choose.return_value = ("challenge", None, None)
        hub.bind(**args)
        stream = hub._workers["inspector"]
        stream.relay.paths.clear()  # This fixture starts after the nine signed reads.
        def connect(conn):
            conn.sock = trust.wrap_socket(local, server_hostname=client.HOST)
            conn.sock.settimeout(4)
        cert_pin = sha256(cert.public_bytes(Encoding.DER)).hexdigest()
        with (patch.object(front, "_addresses"), patch.object(client.HTTPSConnection, "connect", connect),
              patch.object(socket.socket, "getpeername", return_value=(args["address"], 32000)),
              patch.object(client.cloud_signer, "_metadata", return_value="a.b.c"),
              patch.object(stream, "_verify") as verify, ThreadPoolExecutor(1) as pool):
            local, remote = socket.socketpair()
            served = pool.submit(hub.handle, remote, deadline=time.monotonic()+4)
            self.assertEqual(client._challenge(cert_pin, public, stream.peer), stream.pin)
            self.assertIsNone(served.result(timeout=5))
            choose.assert_called_once_with("challenge", 0)
            self.assertEqual(verify.call_args.args[1], "a.b.c")
            self.assertEqual(stream.phase, "input")
            local, remote = socket.socketpair()
            callback = Mock()
            choose.return_value = ("input", None, callback)
            served = pool.submit(hub.handle, remote, deadline=time.monotonic()+4)
            with self.assertRaises(OSError):
                client._post(cert_pin, "reserve", {})
            with self.assertRaises(RuntimeError):
                served.result(timeout=5)
            callback.assert_not_called()
            self.assertEqual(stream.phase, "held")


if __name__ == "__main__":
    main()
