"""Offline signal verification with real mTLS, ephemeral credentials and files."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import os
from pathlib import Path
import socket
import ssl
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import dispatch_windows as w
from dispatch_transport import server_context, PROTOCOL, serve_one
from pilot_engine import digest
from dataclasses import asdict
from github_writer_dispatch import WriterInputs
from job_delegation import PILOT

certificate = __import__("test-dispatch-transport").certificate


class Windows(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(w.launch, "STATE", root))
        server, key = certificate(root, "dispatcher")
        client, private = certificate(root, "workstation")
        context = server_context(server, key, client)
        self.client = ssl.create_default_context(cafile=str(server))
        self.client.load_cert_chain(client, private)
        self.client.set_alpn_protocols([PROTOCOL])
        fingerprint = sha256(ssl.PEM_cert_to_DER_cert(client.read_text())).hexdigest()
        service = Mock(journal=root)
        service.approved.return_value = True
        source, plan = "d"*40, "a"*64
        inputs = asdict(WriterInputs(PILOT, plan, "create", "github"))
        self.scope = digest(dict(inputs=inputs, delegation=digest({}), source=source))
        pin = SimpleNamespace(receiver=os.getpid(), scope=self.scope, delegation=digest({}), address="100.65.1.2")
        runtime = w.launch.Runtime(SimpleNamespace(operation="create", pin=pin), None, None, None)
        self.job = w.Installation(runtime, sha256(b"workstation").hexdigest(), context, fingerprint,
                                  service, {}, source, plan, {}, object())
        self.enterContext(patch.object(w, "INSTALLATION", self.job))
        self.enterContext(patch.object(w.launch, "INSTALLATION", runtime))
        self.enterContext(patch.object(w.transport.engine.writer_release, "DELEGATION_SHA256", pin.delegation))
        self.path = root / "signal-create"

    def test_identity(self):
        sock = Mock()
        sock.getpeername.return_value = (w._WINDOWS, 65500)
        with patch.object(w, "_local"), patch.object(w.transport, "_node") as node:
            node.return_value = ("workstation", w._TAGS)
            w._peer(sock, self.job, time.monotonic()+1)
            for result in (("other", w._TAGS), ("workstation", w._TAGS + ("tag:extra",))):
                node.return_value = result
                with self.assertRaises(PermissionError):
                    w._peer(sock, self.job, time.monotonic()+1)
            sock.getpeername.return_value = ("100.64.0.3", 65500)
            node.return_value = ("workstation", w._TAGS)
            with self.assertRaises(PermissionError):
                w._peer(sock, self.job, time.monotonic()+1)

    def test_frame(self):
        job = self.job
        with ThreadPoolExecutor() as pool, patch.object(w, "_peer"), patch.object(w.launch, "scoped", side_effect=StopIteration) as start:
            def client(sock, extra):
                with self.client.wrap_socket(sock, server_hostname="dispatcher") as conn:
                    conn.settimeout(2)
                    conn.sendall((self.scope + "\n" + extra).encode())
                    if not extra:
                        with conn.unwrap():
                            pass
            for extra in ("x", ""):
                server, peer = socket.socketpair()
                future = pool.submit(client, peer, extra)
                token = w._ACTIVE.set(w.Session(job, server.fileno(), time.monotonic()+3))
                try:
                    with self.assertRaises(PermissionError if extra else StopIteration):
                        serve_one(server, job.context, job.fingerprint, job.service, job.installed,
                                  job.source, "create", job.plan, job.inputs, job.approval)
                finally:
                    w._ACTIVE.reset(token)
                future.result()
                self.assertEqual(self.path.is_file(), not extra)
            start.assert_called_once()
            with self.assertRaises(PermissionError):
                w._current(job, time.monotonic()+1)


if __name__ == "__main__":
    unittest.main()
