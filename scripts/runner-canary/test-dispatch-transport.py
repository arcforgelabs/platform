"""Real TLS and supervisor sockets. No external network, keys or provider."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from hashlib import sha256
import os
from pathlib import Path
import socket
import ssl
import subprocess
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock, patch

import dispatch_fence as lock
import dispatch_transport as transport
import fence_socket as wire
import pilot_engine as engine
import release_snapshot as rs


def certificate(root, name):
    cert, key = root / (name + ".crt"), root / (name + ".key")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ed25519", "-nodes",
                    "-subj", "/CN=" + name, "-addext", "subjectAltName=DNS:" + name,
                    "-days", "1", "-out", cert, "-keyout", key], check=True, capture_output=True)
    return cert, key


class Boundary(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        server, key = certificate(root, "dispatcher")
        self.clients = [certificate(root, name) for name in ("allowed", "other")]
        trust = root / "trust.pem"
        trust.write_bytes(b"".join(cert.read_bytes() for cert, _ in self.clients))
        self.server = transport.server_context(server, key, trust)
        self.server_cert = server
        self.identity = sha256(ssl.PEM_cert_to_DER_cert(self.clients[0][0].read_text())).hexdigest()
        self.installed = {"qualification": "e"*64}
        self.pin = engine.digest(self.installed)
        self.operation = "create"
        self.inputs = dict(manifest={}, receipt={}, settings={})
        self.plan, self.source = "c"*64, "b"*40
        self.scope = engine.digest(dict(source=self.source, delegation=self.pin,
            inputs=asdict(engine.WriterInputs(engine.PILOT, self.plan, "create", "github"))))
        self.service = Mock()
        self.service.journal = root / "journal"
        self.service.journal.mkdir()
        self.service.approved.return_value = True
        db = root / "authority"
        db.mkdir(mode=0o700)
        args = db, "a"*64, self.pin, bytes(range(32))
        lock.provision(*args, targets=("pilot",))
        self.authority = lock.Authority(*args)
        self.path = str(root / "test.sock")

    def invoke(self, pool, who, scope):
        client = ssl.create_default_context(cafile=str(self.server_cert))
        client.load_cert_chain(*self.clients[who])
        client.set_alpn_protocols([transport.PROTOCOL])
        left, right = socket.socketpair()
        future = pool.submit(transport.serve_one, left, self.server, self.identity, self.service,
                             self.installed, self.source, self.operation, self.plan,
                             self.inputs, "local-approval")
        right.settimeout(5)
        with client.wrap_socket(right, server_hostname="dispatcher") as conn:
            conn.sendall((scope + "\n").encode())
            future.result(timeout=6)

    def test_denied_before_approval(self):
        with ThreadPoolExecutor() as pool:
            for who, scope in ((1, self.scope), (0, "d"*64)):
                with self.assertRaises(PermissionError):
                    self.invoke(pool, who, scope)
        self.service.approved.assert_not_called()
        self.service.reviewed_release.assert_not_called()
        self.service.api.post.assert_not_called()

    def test_unqualified_or_wrong_review(self):
        with ThreadPoolExecutor() as pool, patch.object(transport, "Client") as client:
            with self.assertRaises(RuntimeError):
                self.invoke(pool, 0, self.scope)
            self.service.approved.assert_not_called()
            self.service.reviewed_release.assert_not_called()
            with (patch.object(engine.writer_release, "DELEGATION_SHA256", self.pin),
                  patch.object(engine.writer_release, "ISSUER_QUALIFICATION", self.installed["qualification"])):
                for receipt in (None, rs.Review("f"*64, 1, 2, 3, "c"*64, None)):
                    self.service.reviewed_release.return_value = receipt
                    with self.assertRaises(RuntimeError):
                        self.invoke(pool, 0, self.scope)
                self.service.reviewed_release.assert_called_with(self.scope)
            self.service.api.get.assert_not_called()
            self.service.api.post.assert_not_called()
            client.assert_not_called()
            self.assertFalse(list(self.service.journal.iterdir()))

    def test_create(self):
        self.allowed()

    def test_remove(self):
        self.operation = "remove"
        self.scope = engine.digest(dict(source=self.source, delegation=self.pin,
            inputs=asdict(engine.WriterInputs(engine.PILOT, self.plan, "remove", "github"))))
        with self.authority.transaction() as (db, pause):
            # Synthetic predecessor. Only the transport and current lease are under test.
            db.execute("INSERT INTO sqlite_sequence(name,seq) VALUES (?,?)", ("attempts", 1))
        created = {"plan_sha256": "f"*64}
        observed = dict(run="123", effect="example", provider_id=1)
        engine.record(self.service.journal, "complete-create", dict(
            observed, order={"delegation": self.pin}, created=engine.digest(created),
            generation=1, pause_id=pause, plan=created["plan_sha256"]))
        self.inputs = dict(created=created, observed=observed, saved={}, state={}, inspect_saved=None)
        self.service.previous_verified.return_value = True
        self.allowed()

    def allowed(self):
        start = int(time.time()) - 1
        removal = self.operation == "remove"
        if not removal:
            self.inputs.update(manifest=dict(deploy=1), settings=dict(deploy=1, runtime_sha=self.source))
        release = rs.Release(self.source, self.pin, self.operation, self.plan, 1, self.installed["qualification"],
                             start, start + 60, "d"*64 if removal else None,
                             engine.digest(self.inputs["observed"]) if removal else None)
        # Repository provenance is exercised by test-release-snapshot. This
        # transport fixture stops at the authenticated supervisor boundary.
        receipt = rs.Review(self.scope, 1, 2, 3, engine.digest(asdict(release)), release.database)
        self.service.reviewed_release.return_value = receipt
        uid = os.geteuid()
        accounts = {"writer-supervisor": uid, "writer-dispatch": uid, "writer-restore": uid+1}
        def accept():
            conn, _ = listener.accept()
            wire.serve(conn, self.authority)
        class StopBeforeProvider(Exception):
            pass
        with (patch.object(wire, "PATH", self.path), patch.object(wire, "account", accounts.__getitem__),
              patch.object(engine.writer_release, "DELEGATION_SHA256", self.pin),
              patch.object(engine.writer_release, "ISSUER_QUALIFICATION", self.installed["qualification"]),
              patch.object(rs, "reviewed", return_value=release) as reviewed,
              patch.object(engine, "dispatch_" + self.operation, side_effect=StopBeforeProvider),
              wire.listener() as listener, ThreadPoolExecutor() as pool):
            listener.settimeout(5)
            serving = pool.submit(accept)
            with self.assertRaises(StopBeforeProvider):
                self.invoke(pool, 0, self.scope)
            serving.result(timeout=6)
        self.service.approved.assert_called_once_with(self.scope, "local-approval")
        self.service.reviewed_release.assert_called_with(self.scope)
        terms = engine.WriterInputs(engine.PILOT, self.plan, self.operation, "github")
        reviewed.assert_called_once_with(self.service.api.get, self.source, self.installed, terms,
                                         1, 2, 3, receipt.reviewed_sha256)
        self.service.api.post.assert_not_called()
        with self.authority.transaction() as (db, _):
            self.assertEqual(db.execute("SELECT target,scope,released FROM attempts").fetchall(),
                             [("pilot", self.scope, None)])


if __name__ == "__main__":
    unittest.main()
