"""Offline Unix socket tests. Synthetic account map, real kernel credentials and SQLite."""
from contextlib import contextmanager
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import dispatch_fence as lock
import fence_socket as wire


class Socket(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.control, self.pin, self.scope = "a"*64, "b"*64, "c"*64
        args = (root, self.control, self.pin, bytes(range(32)))
        lock.provision(*args, targets=("pilot",))
        self.authority = lock.Authority(*args)

    @contextmanager
    def connection(self, role):
        uid = os.geteuid()
        accounts = {"writer-supervisor": uid, "writer-dispatch": uid+1, "writer-restore": uid+2}
        accounts[role] = uid
        path = str(self.authority.directory / "test.sock")
        self.errors = []
        with patch.object(wire, "PATH", path), patch.object(wire, "account", accounts.__getitem__), wire.listener() as server:
            def run():
                try:
                    conn, _ = server.accept()
                    wire.serve(conn, self.authority)
                except Exception as exc:
                    self.errors.append(exc)
            server.settimeout(3)
            thread = threading.Thread(target=run)
            thread.start()
            try:
                yield
            finally:
                thread.join(6)
                self.assertFalse(thread.is_alive())

    def test_dispatch(self):
        with self.connection("writer-dispatch"):
            with wire.Client().exclusive(self.pin, self.scope) as lease:
                self.assertTrue(lease.check())
                self.assertTrue(lease.check())
                self.assertEqual(lease.generation, 1)
        self.assertFalse(self.errors)
        self.assertFalse(lease.check())
        with self.assertRaises(RuntimeError), self.authority.exclusive(self.control):
            self.fail("disconnect released the lock")

    def test_restore(self):
        with self.connection("writer-restore"):
            with wire.Client().exclusive(self.control) as lease:
                self.assertTrue(lease.check())
                with self.authority.transaction() as (db, pause):
                    self.assertEqual(pause, lease.pause_id)
                    self.assertEqual(db.execute("SELECT target FROM attempts").fetchone(), ("*",))
        self.assertFalse(self.errors)

    def refused(self, role, request):
        with self.connection(role), wire.channel() as conn:
            conn.settimeout(3)
            conn.connect(wire.PATH)
            try:
                wire.send(conn, request)
                self.assertEqual(conn.recv(1024), b"")
            except ConnectionError:
                pass
        self.assertIsInstance(self.errors[0], PermissionError)
        with self.authority.transaction() as (db, _):
            self.assertEqual(db.execute("SELECT count(*) FROM attempts").fetchone(), (0,))

    def test_no_global_dispatch(self):
        self.refused("writer-dispatch", dict(op="acquire", pin=self.control))

    def test_no_null_scope(self):
        self.refused("writer-dispatch", dict(op="acquire", pin=self.control, scope=None))

    def test_no_target(self):
        self.refused("writer-dispatch", dict(op="acquire", pin=self.pin, scope=self.scope, target="console"))

    def test_no_release(self):
        self.refused("writer-restore", dict(op="release", pin=self.control))

    def test_no_observer(self):
        self.refused("writer-observer", dict(op="acquire", pin=self.control))

    def test_wrong_supervisor(self):
        with self.connection("writer-dispatch"), patch.object(wire, "account", return_value=os.geteuid()+4):
            with self.assertRaises(PermissionError), wire.Client().exclusive(self.pin, self.scope):
                self.fail("wrong server admitted")

    def test_failed_check_stays_failed(self):
        with self.connection("writer-dispatch"), wire.Client().exclusive(self.pin, self.scope) as lease:
            with patch.object(lock.Lease, "check", return_value=False):
                self.assertFalse(lease.check())
            self.assertFalse(lease.check())
        self.assertIsInstance(self.errors[0], PermissionError)


if __name__ == "__main__":
    unittest.main()
