"""Public registry frame only. No job signal, endpoint or client key."""
from hashlib import sha256
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
from pathlib import Path
import socket
import ssl
import struct
import time
from tempfile import TemporaryDirectory
from threading import Lock
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

import host_registration as wire
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


class Frame(unittest.TestCase):
    def setUp(self):
        self.conn = c = Mock(server_side=True, suppress_ragged_eofs=False, session_reused=False)
        c.context.verify_mode = ssl.CERT_REQUIRED
        c.version.return_value = "TLSv1.3"
        c.selected_alpn_protocol.return_value = wire.PROTOCOL
        c.getpeercert.return_value = b"client fixture"
        self.job = SimpleNamespace(context=c.context, fingerprint=sha256(b"client fixture").hexdigest())

    def frame(self, data):
        self.conn.recv.side_effect = data
        return wire._frame(self.conn, self.job, time.monotonic()+1, self.job.context)

    def test_only_one_record(self):
        parts = [struct.pack("!I", 2), b"{", b"}", b"x"*64]
        self.assertEqual(self.frame(parts+[b""]), (b"{}", b"x"*64))
        for bad in (parts+[b"x"], parts+[ssl.SSLEOFError()], [struct.pack("!I", 16385)],
                    [struct.pack("!I", 0)], [b""]):
            with self.assertRaises((RuntimeError, PermissionError, ssl.SSLEOFError)):
                self.frame(bad)

    def test_no_signal_or_other_client(self):
        self.conn.selected_alpn_protocol.return_value = "writer-pilot-2059/1"
        with self.assertRaises((RuntimeError,PermissionError)):
            self.frame([])
        self.conn.selected_alpn_protocol.return_value = wire.PROTOCOL
        self.conn.getpeercert.return_value = b"another client"
        with self.assertRaises((RuntimeError,PermissionError)):
            self.frame([])
        self.conn.recv.assert_not_called()


class LocalLeaf(unittest.TestCase):
    def setUp(self):
        certificate = __import__("test-dispatch-transport").certificate
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.cert, self.key = certificate(self.root, "dispatcher")
        self.client, self.private = certificate(self.root, "workstation")
        self.der = ssl.PEM_cert_to_DER_cert(self.cert.read_text())
        self.pins = SimpleNamespace(server_certificate_sha256=sha256(self.der).hexdigest())
        self.job = wire.Endpoint("100.64.0.1", "a"*64,
            sha256(ssl.PEM_cert_to_DER_cert(self.client.read_text())).hexdigest(),
            self.root, sha256(self.client.read_bytes()).hexdigest())
        self.cert = self.cert.rename(self.root/"server.pem")
        self.client = self.client.rename(self.root/"client-ca.pem")
        self.key = self.key.rename(self.root/"server.key")
        self.key.chmod(0o600)
        # Synthetic trust boundary for the temporary directory and public files.
        def directory(stack, path):
            self.assertEqual(path, self.root)
            fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
            stack.callback(os.close, fd)
            return fd
        original = os.fstat
        def metadata(fd):
            info = original(fd)
            if info.st_ino in (self.cert.stat().st_ino, self.client.stat().st_ino):
                return SimpleNamespace(st_uid=0, st_mode=0o100644, st_size=info.st_size, st_nlink=1)
            return info
        self.enterContext(patch.object(wire, "_directory", directory))
        self.enterContext(patch.object(os, "fstat", metadata))

    def _signed(self):
        registry = wire.host_registry
        def digest(name):
            return sha256(name.encode()).hexdigest()
        signing = Ed25519PrivateKey.generate()
        values = {name:digest(name) for name in registry.Pins.__annotations__}
        values.update({name:bytes.fromhex(values[name]) for name in registry._KEYS})
        values.update(source=digest("source")[:40], device_sha256=self.job.device_sha256,
                      client_certificate_sha256=self.job.fingerprint,
                      server_certificate_sha256=self.pins.server_certificate_sha256,
                      signer=signing.public_key().public_bytes(serialization.Encoding.Raw,
                                                             serialization.PublicFormat.Raw))
        self.pins = registry.Pins(**values)
        row = dict(registry._fixed(self.pins), jobs={k:"job-"+k for k in registry.LANES},
                   pins={k:"sha256:"+digest(k) for k in registry.LANES})
        body = registry._canonical(row)
        signature = signing.sign(registry.DOMAIN+body)
        receipt = sha256(body).hexdigest()
        local = SimpleNamespace(directory=Path(self.enterContext(TemporaryDirectory())),
            pins=self.pins, current=lambda: True, claim_once=lambda _: True,
            close_once=lambda result: True, closed=lambda value: value == receipt)
        self.enterContext(patch.object(registry, "INSTALLATION", local))
        self.enterContext(patch.object(registry, "_identity"))
        self.enterContext(patch.object(registry, "_ONCE", Lock()))
        return row, body, signature, receipt, local.directory

    def test_actual_mtls_leaf(self):
        registry = wire.host_registry
        row, body, signature, receipt, _ = self._signed()
        server = wire._context(self.job, self.pins)
        client = ssl.create_default_context(cafile=str(self.cert))
        client.load_cert_chain(self.client, self.private)
        client.set_alpn_protocols([wire.PROTOCOL])
        # Replacing the path cannot change an already constructed context.
        self.cert.write_bytes(self.client.read_bytes())
        def send(sock):
            with client.wrap_socket(sock, server_hostname="dispatcher") as conn:
                self.assertEqual(conn.getpeercert(binary_form=True), self.der)
                conn.sendall(struct.pack("!I", len(body)) + body + signature)
                conn.unwrap().close()
        left, right = socket.socketpair()
        with left, right, ThreadPoolExecutor(1) as pool, registry.reserve() as attempt:
            left.settimeout(3)
            right.settimeout(3)
            future = pool.submit(send, right)
            with server.wrap_socket(left, server_side=True, suppress_ragged_eofs=False) as conn:
                parsed = wire._frame(conn, self.job, time.monotonic()+2, server)
                self.assertEqual(attempt.install_once(*parsed), receipt)
                conn.unwrap().close()
            future.result()
        self.assertEqual(registry.load(), row)

    def _transport(self):
        _, body, signature, receipt, directory = self._signed()
        listener, sock, conn = MagicMock(), MagicMock(), MagicMock()
        context = MagicMock()
        context.wrap_socket.return_value.__enter__.return_value = conn
        listener.__enter__.return_value.accept.return_value = (sock, None)
        for p in (patch.object(wire, "_ONCE", Lock()), patch.object(wire, "INSTALLATION", self.job),
                  patch.object(wire, "account", return_value=os.getuid()),
                  patch.object(wire.windows, "INSTALLATION", None),
                  patch.object(wire.windows, "_private", return_value=True),
                  patch.object(wire.windows, "_local"), patch.object(wire, "_peer"),
                  patch.object(wire, "_context", return_value=context),
                  patch.object(wire.socket, "socket", return_value=listener),
                  patch.object(wire, "_frame", return_value=(body, signature))):
            self.enterContext(p)
        return conn.unwrap.return_value.close, receipt, directory

    def test_late_shutdown_never_closes_registry(self):
        close, _, directory = self._transport()
        clock = SimpleNamespace(monotonic=Mock(return_value=10))
        close.side_effect = lambda: setattr(clock.monotonic, "return_value", 18)
        with patch.object(wire, "time", clock), self.assertRaises(PermissionError):
            wire.serve()
        self.assertEqual(set(os.listdir(directory)), {"reserved", "signed"})
        with self.assertRaises(RuntimeError):
            wire.host_registry.load()

    def test_transport_drift_at_shutdown(self):
        close, _, directory = self._transport()
        close.side_effect = lambda: setattr(wire.windows, "INSTALLATION", object())
        with self.assertRaises(PermissionError):
            wire.serve()
        self.assertFalse((directory/"closed").exists())

    def test_committed_readback_required(self):
        _, _, directory = self._transport()
        with patch.object(wire.host_registry, "load", return_value={}) as read, \
                self.assertRaises(PermissionError):
            wire.serve()
        read.assert_called_once_with()
        self.assertTrue((directory/"closed").exists())

    def test_serve_returns_authenticated_receipt(self):
        _, receipt, _ = self._transport()
        with patch.object(wire.host_registry, "load", wraps=wire.host_registry.load) as read:
            self.assertEqual(wire.serve(), receipt)
        read.assert_called_once_with()

    def test_drift_before_handshake(self):
        with self.assertRaises(PermissionError):
            wire._context(self.job, SimpleNamespace(server_certificate_sha256="b"*64))
        with self.assertRaises(PermissionError):
            wire._context(replace(self.job, client_ca_sha256="c"*64), self.pins)
        self.key.write_bytes(self.private.read_bytes())
        with self.assertRaises(ssl.SSLError):
            wire._context(self.job, self.pins)
        self.cert.write_bytes(self.cert.read_bytes()+self.client.read_bytes())
        with self.assertRaises((ValueError, PermissionError)):
            wire._context(self.job, self.pins)


if __name__ == "__main__":
    unittest.main()
