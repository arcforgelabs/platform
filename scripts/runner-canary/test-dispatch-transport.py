"""Real TLS and supervisor sockets. No external network, keys or provider."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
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
from unittest.mock import ANY, Mock, patch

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
        self.enterContext(patch("dispatch_windows.session", return_value=Mock(end=time.monotonic() + 30)))
        self.handlers = []
        self.enterContext(patch("dispatch_launch.scoped", side_effect=lambda *_: nullcontext()))
        control = Mock()
        control.ready.return_value = True
        self.enterContext(patch.object(transport, "Control", type(control)))
        provider = Mock(address="100.64.0.1", side_effect=lambda handle: self.handlers.append(handle) or nullcontext())
        provider.current.return_value = True
        self.enterContext(patch.object(transport, "Provider", type(provider)))
        self.enterContext(patch.object(transport, "PROOF_HOST", transport.ProofHost(
            "100.64.0.1", self.server, provider, control, Mock())))
        self.server_cert = server
        self.identity = sha256(ssl.PEM_cert_to_DER_cert(self.clients[0][0].read_text())).hexdigest()
        self.installed = {"qualification": "e"*64}
        self.pin = engine.digest(self.installed)
        self.operation = "create"
        self.inputs = dict(manifest={}, receipt={}, settings={})
        self.plan, self.source = "c"*64, "b"*40
        self.scope = engine.digest(dict(source=self.source, delegation=self.pin,
            inputs=asdict(engine.WriterInputs(engine.PILOT, self.plan, "create", "github"))))
        provider.scope = self.scope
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
        client.minimum_version = ssl.TLSVersion.TLSv1_2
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

    def test_no_host_or_callback_substitution(self):
        with (ThreadPoolExecutor() as pool, patch.object(transport, "PROOF_HOST", None),
              patch.object(engine.writer_release, "DELEGATION_SHA256", self.pin),
              patch.object(engine, "dispatch_reviewed") as dispatch):
            with self.assertRaises(PermissionError):
                self.invoke(pool, 0, self.scope)
            with self.assertRaises(TypeError):
                transport.serve_one(None, self.server, self.identity, self.service, self.installed,
                                    self.source, self.operation, self.plan, self.inputs, "local-approval",
                                    evidence_scope=lambda reply: nullcontext())
            dispatch.assert_not_called()
        self.service.api.post.assert_not_called()
        self.assertFalse(self.handlers)

    def test_unqualified_or_wrong_review(self):
        with ThreadPoolExecutor() as pool, patch.object(transport, "Client") as client:
            with self.assertRaises(PermissionError):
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

    def test_listener_loss_holds_attempt(self):
        self.exercise_lease(True)

    def test_only_retained_socket_and_exact_attempt(self):
        self.exercise_lease(False)

    def exercise_lease(self, lose_listener):
        uid = os.geteuid()
        accounts = {"writer-supervisor": uid, "writer-dispatch": uid, "writer-restore": uid+1}
        bound = transport.BoundService(self.service, self.pin, self.scope, transport.PROOF_HOST)
        self.assertFalse(bound.current_attempt({}))
        with (patch.object(wire, "PATH", self.path), patch.object(wire, "account", accounts.__getitem__),
              wire.listener() as listener, ThreadPoolExecutor() as pool):
            listener.settimeout(5)
            server = []

            def serve():
                conn, _ = listener.accept()
                server.append(conn)
                wire.serve(conn, self.authority)

            serving = pool.submit(serve)
            with bound.exclusive(self.pin, self.scope) as view:
                key = dict(scope=self.scope, generation=view.generation,
                           pause_id=view.pause_id, fence=view.identity)
                for change in (dict(scope="d"*64), dict(generation=True), dict(fence="e"*64),
                               dict(pause_id="other"), dict(extra=True)):
                    self.assertFalse(bound.current_attempt(key | change))
                workers = [pool.submit(bound.current_attempt, key) for _ in range(10)]
                self.assertTrue(view.check())
                self.assertTrue(all(task.result(timeout=5) for task in workers))
                if lose_listener:
                    post, exchange = bound.api.post, bound.exchange
                    transport.PROOF_HOST.register.current.return_value = False
                    self.assertFalse(view.check())
                    transport.PROOF_HOST.register.current.return_value = True
                    for action in (post, exchange, lambda: bound.finish(key, "f"*64)):
                        with self.assertRaises(PermissionError):
                            action()
                    for action in (self.service.api.post, self.service.exchange, self.service.finish):
                        action.assert_not_called()
                else:
                    server[0].shutdown(socket.SHUT_RDWR)
                    serving.result(timeout=5)
                self.assertFalse(bound.current_attempt(key))
                self.assertFalse(view.check())
            self.assertFalse(bound.current_attempt(key))
            serving.result(timeout=5)
        with self.authority.transaction() as (db, _):
            self.assertEqual(db.execute("SELECT target,scope,released FROM attempts").fetchall(),
                             [("pilot", self.scope, None)])

    def test_replaced_lease_is_sticky(self):
        lease = Mock(generation=1, pause_id="original", identity="a"*64)
        lease.check.return_value = True
        bound = transport.BoundService(self.service, self.pin, self.scope, transport.PROOF_HOST)
        with patch.object(transport, "Client") as client:
            client.return_value.exclusive.return_value = nullcontext(lease)
            with bound.exclusive(self.pin, self.scope) as view:
                self.assertTrue(view.check())
                lease.identity = "b"*64
                self.assertFalse(view.check())
                lease.identity = "a"*64
                self.assertFalse(view.check())
            self.assertFalse(view.check())
            with self.assertRaises(PermissionError), bound.exclusive(self.pin, self.scope):
                self.fail("reacquired")
            client.return_value.exclusive.assert_called_once()

    def test_uncertain_post_or_failed_join_cannot_finish(self):
        host = transport.PROOF_HOST
        lease = Mock(generation=1, pause_id="original", identity="a"*64)
        lease.check.return_value = True
        key = dict(scope=self.scope, generation=1, pause_id="original", fence="a"*64)

        def drop():
            host.register.current.return_value = False
            return "uncertain"

        with patch.object(transport, "Client") as client:
            client.return_value.exclusive.return_value = nullcontext(lease)
            self.service.api.post.side_effect = drop
            bound = transport.BoundService(self.service, self.pin, self.scope, host)
            with bound.exclusive(self.pin, self.scope) as view:
                with self.assertRaises(PermissionError):
                    bound.api.post()
                self.assertFalse(view.check())
                with self.assertRaises(PermissionError):
                    bound.finish(key, "f"*64)
            host.register.seal.assert_not_called()
            self.service.api.post.assert_called_once()
            host.register.current.return_value = True
            host.register.seal.return_value = False
            bound = transport.BoundService(self.service, self.pin, self.scope, host)
            with bound.exclusive(self.pin, self.scope) as view:
                with self.assertRaises(PermissionError):
                    bound.finish(key, "f"*64)
                self.assertFalse(view.check())
            self.service.finish.assert_not_called()

    def test_challenge_callback_only_inside_same_lease(self):
        lease = Mock(generation=1, pause_id="original", identity="a"*64)
        lease.check.return_value = True
        from dispatch_evidence import original

        def dispatch(bound, *args):
            self.assertEqual(len(self.handlers), 1)
            key = dict(scope=self.scope, generation=1, pause_id="original", fence="a"*64)
            order = dict(source=self.source, delegation=self.pin,
                         inputs=asdict(engine.WriterInputs(engine.PILOT, self.plan, "create", "github")))
            for name, fields in [("release", dict(release="a"*64)), ("intent", dict(key=key)),
                                 ("dispatch", dict(key=key, run="123", environment={}, review="b"*64))]:
                engine.record(bound.journal, name + "-create", dict(order=order, **fields))
            with self.assertRaises(RuntimeError):
                original(bound, "create", "c"*64, self.service.sign_dispatch)
            with bound.exclusive(self.pin, self.scope):
                original(bound, "create", "c"*64, self.service.sign_dispatch)
            with self.assertRaises(RuntimeError):
                original(bound, "create", "d"*64, self.service.sign_dispatch)

        with (ThreadPoolExecutor() as pool, patch.object(transport, "Client") as client,
              patch.object(engine.writer_release, "DELEGATION_SHA256", self.pin),
              patch.object(engine, "dispatch_reviewed", side_effect=dispatch)):
            client.return_value.exclusive.return_value = nullcontext(lease)
            self.invoke(pool, 0, self.scope)
            self.service.sign_dispatch.assert_called_once()
            client.return_value.exclusive.assert_called_once()

    def test_remove(self):
        self.operation = "remove"
        self.scope = engine.digest(dict(source=self.source, delegation=self.pin,
            inputs=asdict(engine.WriterInputs(engine.PILOT, self.plan, "remove", "github"))))
        transport.PROOF_HOST.register.scope = self.scope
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
        reviewed.assert_called_once_with(ANY, self.source, self.installed, terms,
                                         1, 2, 3, receipt.reviewed_sha256)
        self.service.api.post.assert_not_called()
        with self.authority.transaction() as (db, _):
            self.assertEqual(db.execute("SELECT target,scope,released FROM attempts").fetchall(),
                             [("pilot", self.scope, None)])


if __name__ == "__main__":
    unittest.main()
