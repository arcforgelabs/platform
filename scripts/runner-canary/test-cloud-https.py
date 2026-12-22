"""Offline HTTPS proofs. No listener, external calls or service credentials."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
import socket
import ssl
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import Mock, patch

from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, NoEncryption, PublicFormat

import cloud_jobs
import cloud_https as front
import cloud_transport as client
from cloud_server import Stream


class Boundary(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.server = "100.100.0.1"
        self.conn = Mock(family=socket.AF_INET)
        self.conn.getsockopt.return_value = socket.SOCK_STREAM
        self.conn.getpeername.return_value = ("100.100.0.2", 32000)
        self.conn.getsockname.return_value = (self.server, 9443)

    def test_endpoint(self):
        front._addresses(self.conn, self.server)
        for bad in [("100.100.0.3", 9443), (self.server, 443), ("0.0.0.0", 9443)]:
            self.conn.getsockname.return_value = bad
            with self.assertRaises(RuntimeError):
                front._addresses(self.conn, self.server)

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
        services = Mock()
        services.current.return_value = True
        services.sign.side_effect = secret.sign
        pins = {lane: f"sha256:{i:064x}" for i, lane in enumerate(client.SERVICES, 1)}
        template = cloud_jobs.requests(pins)["inspector"][1]["template"]["template"]
        order = dict(lane="inspector", network="a"*64, payload="b"*64, receipt="c"*64,
                     delegation="d"*64, identity=template["serviceAccount"],
                     execution="writer-inspector-abc")
        stream = Stream(self.root, order, "deviceid123", "123456789012345678901", "uid", pins,
                        public, bytes(32), services)
        def connect(conn):
            conn.sock = trust.wrap_socket(local, server_hostname=client.HOST)
            conn.sock.settimeout(4)
        cert_pin = sha256(cert.public_bytes(Encoding.DER)).hexdigest()
        with (patch.object(front, "_addresses"), patch.object(client.HTTPSConnection, "connect", connect),
              patch.object(client.cloud_signer, "_metadata", return_value="a.b.c"),
              patch.object(stream, "_verify") as verify, ThreadPoolExecutor(1) as pool):
            local, remote = socket.socketpair()
            choose = Mock(return_value=("challenge", None, None))
            served = pool.submit(front.serve_one, remote, self.server, ctx, stream, choose)
            self.assertEqual(client._challenge(cert_pin, public, stream.peer), stream.pin)
            self.assertIsNone(served.result(timeout=5))
            choose.assert_called_once_with("challenge", 0)
            self.assertEqual(verify.call_args.args[1], "a.b.c")
            self.assertEqual(stream.phase, "input")
            local, remote = socket.socketpair()
            callback = Mock()
            choose = Mock(return_value=("input", None, callback))
            served = pool.submit(front.serve_one, remote, self.server, ctx, stream, choose)
            with self.assertRaises(OSError):
                client._post(cert_pin, "reserve", {})
            with self.assertRaises(RuntimeError):
                served.result(timeout=5)
            callback.assert_not_called()
            self.assertEqual(stream.phase, "held")


if __name__ == "__main__":
    main()
