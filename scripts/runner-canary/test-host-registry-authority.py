"""Synthetic signed data, no live authority, real Linux credential frames."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from importlib.util import spec_from_file_location, module_from_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from threading import Lock
import os
import socket
import unittest
from cryptography.exceptions import InvalidSignature

import host_registry_authority as auth
import host_registry as reg
import fence_socket as wire

spec = spec_from_file_location("fixture", Path(__file__).with_name("test-host-registry.py"))
fixture = module_from_spec(spec)
spec.loader.exec_module(fixture)


class Test(unittest.TestCase):
    close = fixture.Test.close
    def setUp(self):
        fixture.Test.setUp(self)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.server = Path(tmp.name)
        self.pins = self.local.pins

    @contextmanager
    def connected(self, enroll, failure=False):
        a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        for s in a,b:
            s.setsockopt(socket.SOL_SOCKET,socket.SO_PASSCRED,1)
        with patch.object(auth,"_identity",side_effect=lambda sock, server: wire.peer(sock)), ThreadPoolExecutor(1) as pool:
            future = pool.submit(auth.serve,a,self.server,self.pins,enroll=enroll)
            with b, patch.object(reg,"INSTALLATION",auth.Client(b,self.path,self.pins)):
                yield reg.INSTALLATION
            if failure:
                with self.assertRaises((RuntimeError, OSError, InvalidSignature)):
                    future.result()
            else:
                future.result()

    def complete(self):
        with self.connected(True):
            with reg.reserve() as job:
                digest = job.install_once(self.raw,self.sig)
            self.assertEqual(reg.load(),self.row)
        return digest

    def test_persist(self):
        self.complete()
        with self.connected(False):
            self.assertEqual(reg.load(), self.row)
            self.assertEqual(reg.load(), self.row)
            with self.assertRaises((RuntimeError, OSError)):
                reg.load()
        for file in self.path.iterdir():
            file.unlink()
        with self.connected(True,True), patch.object(reg,"_ONCE",Lock()):
            with self.assertRaises((RuntimeError,OSError)), reg.reserve():
                self.fail()

    def test_read_cannot_enroll(self):
        with self.connected(False,True) as client:
            with self.assertRaises((RuntimeError,OSError)):
                client.claim_once(auth._scope(self.pins))
        self.assertFalse(list(self.server.iterdir()))

    def test_commit_verified_by_supervisor(self):
        with self.connected(True,True) as client:
            client.claim_once(auth._scope(self.pins))
            with self.assertRaises((RuntimeError,OSError)):
                client._call("commit",reg._digest(self.raw),bytes(64)+self.raw)
        self.assertEqual(os.listdir(self.server),["reserved"])

    def test_abort(self):
        with self.connected(True):
            with self.assertRaises(EOFError), reg.reserve():
                raise EOFError
        self.assertEqual(set(os.listdir(self.server)),{"reserved","aborted"})

    def test_interruption(self):
        with self.connected(True,True) as client:
            client.claim_once(auth._scope(self.pins))
        self.assertEqual(os.listdir(self.server),["reserved"])

    def test_partial_reader(self):
        self.complete()
        with self.connected(False,True):
            self.assertEqual(reg.load(), self.row)

    def test_tamper(self):
        self.complete()
        (self.server/"signed").write_bytes(self.sig+self.raw+b" ")
        with self.connected(False,True):
            with self.assertRaises((RuntimeError,OSError)):
                reg.load()


if __name__ == "__main__":
    unittest.main()
