"""Offline descriptor policy and one-order lifecycle. Never open a TCP port."""
import os
import socket
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import dispatch_socket as proof


HOST = "100.64.0.1"
RELEASE = ("tag:writer-proof",)
WRITER = ("tag:runner-canary-plan", "tag:writer-proof")


class Descriptor:
    family = socket.AF_INET

    def __init__(self):
        self.address = (HOST, 9444)
        self.options = {socket.SO_TYPE: socket.SOCK_STREAM, socket.SO_PROTOCOL: socket.IPPROTO_TCP,
                        socket.SO_ACCEPTCONN: 1, socket.SO_REUSEPORT: 0, socket.SO_BINDTODEVICE: b"tailscale0\0"}

    def getsockname(self):
        return self.address

    def get_inheritable(self):
        return False

    def getsockopt(self, level, option, *args):
        return self.options[option]


class Provider(unittest.TestCase):
    def test_exact_interface_and_uid(self):
        fd = Descriptor()
        with patch.object(proof, "account", return_value=os.geteuid()) as account, patch.object(socket, "socket", Descriptor):
            proof._listener(fd, HOST)
            account.assert_called_once_with("writer-dispatch")
            for address in [("0.0.0.0", 9444), ("203.0.113.1", 9444), (HOST, 9443), ("100.64.0.2", 9444)]:
                fd.address = address
                with self.assertRaises(PermissionError):
                    proof._listener(fd, HOST)
            fd.address = (HOST, 9444)
            for key, value in [(socket.SO_BINDTODEVICE, b"eth0\0"), (socket.SO_REUSEPORT, 1),
                               (socket.SO_ACCEPTCONN, 0)]:
                with patch.dict(fd.options, {key: value}), self.assertRaises(PermissionError):
                    proof._listener(fd, HOST)
            account.return_value += 1
            with self.assertRaises(PermissionError):
                proof._listener(fd, HOST)

    def setUp(self):
        self.queue, self.trigger = socket.socketpair()
        self.enterContext(self.queue)
        self.enterContext(self.trigger)
        self.listener = Mock(fileno=self.queue.fileno)
        self.listener.accept.side_effect = lambda: (self.connections.pop(0), self.queue.recv(1))
        self.connections = []

    def submit(self):
        left, right = socket.socketpair()
        self.connections.append(self.enterContext(left))
        self.enterContext(right)
        right.settimeout(2)
        self.trigger.sendall(b"!")
        return right

    def test_approved_pair_and_device_replacement(self):
        phases = iter([("a", RELEASE), ("b", WRITER), ("other", WRITER)])
        def handle(conn):
            device, tags = next(phases)
            provider.check_peer(conn.getpeername(), device, tags)
            provider.admit(SimpleNamespace(job=proof.TAGS[tags], device=device))
            conn.sendall(b"y")

        with patch.object(proof, "_listener"), patch.object(proof.channel, "_addresses"):
            provider = proof.Provider(self.listener, HOST, "a"*64)
            with self.assertRaises(PermissionError), provider(handle):
                self.assertEqual(self.submit().recv(1), b"y")
                self.assertEqual(self.submit().recv(1), b"y")
                self.assertEqual(self.submit().recv(1), b"")
                self.assertTrue(provider._stopped.wait(1))
            self.assertFalse(provider.current())
            with self.assertRaises(PermissionError), provider(handle):
                self.fail("reopened")

    def test_close_interrupts_handler(self):
        reading = Event()
        def handle(conn):
            reading.set()
            conn.recv(1)

        with patch.object(proof, "_listener"), patch.object(proof.channel, "_addresses"):
            provider = proof.Provider(self.listener, HOST, "a"*64)
            with provider(handle):
                remote = self.submit()
                self.assertTrue(reading.wait(1))
            self.assertEqual(remote.recv(1), b"")
            self.assertFalse(provider._worker.is_alive())

    def test_join_before_finish_and_expire_session(self):
        phases = iter([("a", RELEASE), ("b", WRITER)])
        seen = []

        def handle(conn):
            device, tags = next(phases)
            if seen:
                if provider.owns(seen[-1]):
                    raise AssertionError("old socket still current")
            seen.append(provider.session())
            provider.check_peer(conn.getpeername(), device, tags)
            provider.admit(SimpleNamespace(job=proof.TAGS[tags], device=device))

        with patch.object(proof, "_listener"), patch.object(proof.channel, "_addresses"):
            provider = proof.Provider(self.listener, HOST, "a"*64)
            with provider(handle):
                for _ in range(2):
                    self.assertEqual(self.submit().recv(1), b"")
                self.assertEqual(len(seen), 2)
                self.assertTrue(provider.seal())
                self.assertFalse(provider._worker.is_alive())
                self.assertFalse(provider.owns(seen[-1]))
                self.assertFalse(provider.current())

    def test_unapproved_peer_cannot_reach_signing(self):
        accepted = Mock()
        def handle(conn):
            endpoint = conn.getpeername()
            for tags in (("tag:writer-signers",), RELEASE + ("tag:other",), WRITER):
                try:
                    provider.check_peer(endpoint, "a", tags)
                except PermissionError:
                    continue
                accepted()
            conn.sendall(b"x")

        with patch.object(proof, "_listener"), patch.object(proof.channel, "_addresses"):
            provider = proof.Provider(self.listener, HOST, "a"*64)
            with provider(handle):
                self.assertEqual(self.submit().recv(1), b"x")
            accepted.assert_not_called()


if __name__ == "__main__":
    unittest.main()
