"""Real Linux peer credentials, handoff, PID termination and durable local hold."""
import multiprocessing
import os
from pathlib import Path
import socket
import ssl
import tempfile
from threading import Lock
import time
import unittest
from unittest.mock import Mock, patch

import dispatch_handoff as handoff
import dispatch_launch as launch
import dispatch_socket
import dispatch_transport as transport
import fence_socket as ipc
import writer_release


def order(sender, receiver):
    pin = handoff.Handoff("100.64.0.8", "a"*64, "b"*64, sender, receiver)
    return launch.Order(pin, "create")


def broker():
    launch.INSTALLATION = order(os.getpid(), os.getppid())
    launch.host_main()


class TestLaunch(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.state = root
        self.enterContext(patch.multiple(launch, STATE=root, INSTALLATION=None, _ONCE=Lock()))
        self.enterContext(patch.object(handoff, "_ONCE", Lock()))
        self.enterContext(patch.object(writer_release, "DELEGATION_SHA256", "a"*64))
        self.enterContext(patch.object(ipc, "account", side_effect=lambda role:
                                       os.getuid() if role == "writer-dispatch" else os.getuid()+1))
        self.enterContext(patch.object(dispatch_socket, "_listener"))
        self.enterContext(patch.object(handoff, "_open", side_effect=lambda _: self.model()))
        self.service = Mock(journal=root)
        self.service.approved.return_value = True

    @staticmethod
    def model():
        left, right = socket.socketpair()
        right.close()
        return left

    def test_disabled(self):
        with self.assertRaises(PermissionError), launch.scoped(self.service, "create", "a"*64, "b"*64, None):
            self.fail()
        self.assertFalse(list(self.state.iterdir()))

    def test_cleanup_after_uncertain_dispatch(self):
        proc = multiprocessing.get_context("fork").Process(target=broker)
        proc.start()
        self.addCleanup(lambda: proc.kill() if proc.is_alive() else None)
        deadline = time.monotonic()+3
        while not (self.state / "peer-create.sock").exists():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.005)
        listener = self.enterContext(ipc.channel())
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        launch.INSTALLATION = launch.Runtime(order(proc.pid, os.getpid()), context, listener, Mock())
        with patch.object(transport.Control, "__init__", return_value=None), patch.object(
                transport.Control, "ready", return_value=True):
            with self.assertRaisesRegex(RuntimeError, "uncertain"), launch.scoped(
                    self.service, "create", "a"*64, "b"*64, None):
                provider = transport.PROOF_HOST.register
                self.assertEqual(provider.scope, "b"*64)
                proc.join(1)
                self.assertEqual(proc.exitcode, 0)
                raise RuntimeError("uncertain")
        self.assertEqual(listener.fileno(), -1)
        self.assertEqual(provider._listener.fileno(), -1)
        self.assertIsNone(transport.PROOF_HOST)
        self.assertIsNone(handoff.INSTALLATION)
        self.assertEqual([p.name for p in self.state.iterdir()], ["handoff-create"])
        # A new process has a fresh in-memory lock. The persistent hold wins.
        with patch.object(launch, "_ONCE", Lock()), self.assertRaises(PermissionError), launch.scoped(
                self.service, "create", "a"*64, "b"*64, None):
            self.fail()


if __name__ == "__main__":
    unittest.main()
