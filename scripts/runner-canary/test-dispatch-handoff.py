"""Local Linux descriptor transfer with two real PIDs. No TCP or provider calls."""
from dataclasses import replace
import multiprocessing
import os
import socket
import tempfile
from threading import Lock
import unittest
from unittest.mock import Mock, patch

import dispatch_handoff as bridge
import dispatch_socket
import fence_socket as ipc
import writer_release


def _child(path, mode):
    bridge.INSTALLATION = bridge.Handoff("100.64.0.8", "a"*64, "b"*64, os.getppid(), os.getpid())
    conn = ipc.channel()
    conn.connect(path)
    try:
        with bridge.receive(conn) as provider:
            assert mode == "ok"
            assert provider.scope == "b"*64 and not provider._listener.get_inheritable()
            provider._listener.sendall(b"owned")
    except (PermissionError, OSError):
        if mode == "ok":
            raise
        return
    assert mode == "ok" and provider._listener.fileno() == -1


class Transfer(unittest.TestCase):
    def exchange(self, mode):
        path = self.enterContext(tempfile.TemporaryDirectory()) + "/sock"
        listener = self.enterContext(ipc.channel())
        listener.bind(path)
        listener.listen(1)
        listener.settimeout(3)
        self.enterContext(patch.object(writer_release, "DELEGATION_SHA256", "a"*64))
        self.enterContext(patch.object(bridge, "_ONCE", Lock()))
        self.enterContext(patch.object(ipc, "account", return_value=os.geteuid()))
        self.enterContext(patch.object(dispatch_socket, "_listener"))
        child = multiprocessing.get_context("fork").Process(target=_child, args=(path, mode))
        child.start()
        self.addCleanup(lambda: child.kill() if child.is_alive() else None)
        pin = bridge.Handoff("100.64.0.8", "a"*64, "b"*64, os.getpid(), child.pid)
        if mode == "wrong-order":
            pin = replace(pin, scope="c"*64)
        if mode == "wrong-process":
            pin = replace(pin, receiver=child.pid+1)
        self.enterContext(patch.object(bridge, "INSTALLATION", pin))
        conn, _ = listener.accept()
        sent, remote = socket.socketpair()
        self.enterContext(sent)
        self.enterContext(remote)
        remote.settimeout(2)
        with patch.object(bridge, "_open", return_value=sent) as opened:
            if mode == "ok":
                bridge.deliver(conn)
                self.assertEqual(sent.fileno(), -1)
                self.assertEqual(remote.recv(5), b"owned")
            elif mode == "lost-release":
                original = bridge._send
                def drop(sock, deadline, phase, *args):
                    if phase != "released":
                        original(sock, deadline, phase, *args)
                with patch.object(bridge, "_send", side_effect=drop):
                    bridge.deliver(conn)
                self.assertEqual(remote.recv(1), b"")
            else:
                with self.assertRaises(PermissionError):
                    bridge.deliver(conn)
                opened.assert_not_called()
        child.join(3)
        self.assertEqual(child.exitcode, 0)
        self.assertEqual(bridge._ONCE.locked(), mode != "wrong-process")

    def test_exclusive_transfer(self):
        self.exchange("ok")

    def test_mismatched_order(self):
        self.exchange("wrong-order")

    def test_wrong_process(self):
        self.exchange("wrong-process")

    def test_no_release(self):
        self.exchange("lost-release")

    def test_interface_before_listen(self):
        sock = Mock()
        pin = bridge.Handoff("100.64.0.8", "a"*64, "b"*64, os.getpid(), os.getpid()+1)
        with (patch.object(socket, "socket", return_value=sock),
              patch.object(ipc, "account", return_value=os.geteuid()),
              patch.object(bridge, "INSTALLATION", pin),
              patch.object(bridge.fcntl, "ioctl", return_value=bytes(256))):
            with self.assertRaises(PermissionError):
                bridge._open(pin)
            sock.setsockopt.assert_called_once_with(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, b"tailscale0\0")
            sock.bind.assert_not_called()
            sock.listen.assert_not_called()
            sock.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
