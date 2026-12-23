"""No host user changes, live listener or service. Exercise Linux packet boundaries."""
from array import array
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
import os
import socket
from threading import Lock
import time
import unittest
from unittest.mock import MagicMock, Mock, patch

import requester_peer as peer


class Peer(unittest.TestCase):
    def setUp(self):
        self.pin = peer.Pair("a"*64, "b"*64, 1234, 1235, time.monotonic_ns()+5_000_000_000)
        self.enterContext(patch.multiple(peer, INSTALLATION=self.pin, _ONCE=Lock()))
        first, second = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.left, self.right = self.enterContext(first), self.enterContext(second)
        for sock in (first, second):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
        self.expected = peer.ipc.peer(first)

    def test_kernel_exchange_and_wrong_pid_uid(self):
        for i in (0, 1, 2):
            wrong = list(self.expected)
            wrong[i] += 1
            with self.assertRaises(RuntimeError):
                peer._exchange(self.left, self.pin, tuple(wrong), True)
        with ThreadPoolExecutor(1) as pool:
            server = pool.submit(peer._exchange, self.left, self.pin, self.expected, True)
            peer._exchange(self.right, self.pin, self.expected, False)
            server.result(timeout=5)
        self.assertEqual(peer.select.select([self.left, self.right], [], [], 0)[0], [])

    def test_descriptors_closed(self):
        before = len(os.listdir("/proc/self/fd"))
        self.left.sendmsg([b"{}"], [(socket.SOL_SOCKET, socket.SCM_RIGHTS,
                                    array("i", [self.left.fileno()]*4))])
        with self.assertRaises(RuntimeError):
            peer._receive(self.right, self.expected)
        self.assertEqual(len(os.listdir("/proc/self/fd")), before)

    def test_cleanup_on_failed_handshake_and_no_retry(self):
        listener = Mock()
        listen = self.enterContext(patch.object(peer.ipc, "channel",
            return_value=MagicMock()))
        listen.return_value.__enter__ = Mock(return_value=listener)
        listener.accept.return_value = self.left, None
        entry = os.fstat(self.right.fileno())
        path = self.enterContext(patch.object(peer, "_PATH"))
        path.lstat.return_value = entry
        self.enterContext(patch.object(peer, "_DIR")).lstat.return_value = entry
        self.enterContext(patch.object(peer, "_node", return_value=entry))
        self.enterContext(patch.object(peer, "_check", return_value=(self.expected, (entry.st_uid, 1), entry)))
        def fail(*args):
            listener.close.assert_called_once()
            path.unlink.assert_called_once()
            raise RuntimeError("failed peer")
        with patch.object(peer, "_exchange", side_effect=fail):
            for _ in range(2):
                with self.assertRaises(RuntimeError), peer._connected(self.pin.scope, True):
                    self.fail("unexpected dispatch")
        self.assertEqual(self.left.fileno(), -1)
        listen.assert_called_once()
        listener.close.assert_called_once()
        path.unlink.assert_called_once()

    def test_wrong_scope_denied_before_issuer_read(self):
        case = import_module("test-issuer-projection").Projection()
        self.addCleanup(case.doCleanups)
        case.setUp()
        import issuer_projection as issuer
        with patch.object(issuer.issuer, "_repository") as repository:
            with self.assertRaises(RuntimeError):
                issuer.read("e"*64, expected_scope="0"*64)
            repository.assert_not_called()


if __name__ == "__main__":
    unittest.main()
