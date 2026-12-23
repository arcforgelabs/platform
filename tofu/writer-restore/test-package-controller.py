"""Local socket, timers and simulated withdrawal only. Never run a service."""
from contextlib import ExitStack
from types import SimpleNamespace
import os
import socket
import time
import unittest
from unittest.mock import Mock, patch

import package_controller as c


class Watch(unittest.TestCase):
    def test_bound(self):
        with ExitStack() as stack:
            now = int(time.time())
            self.assertEqual(len(c._timers(stack, now + 1199)), 3)
            for end in (now + 1202, now + 1100):
                with self.assertRaises(RuntimeError):
                    c._timers(stack, end)

    def test_interrupted(self):
        with patch.object(c, "_channel"), patch.object(c, "_check_pin"), patch.object(
                c.os, "pidfd_open", side_effect=RuntimeError), patch.object(c.expiry, "admitted", return_value=True), patch.object(c.expiry, "emergency") as stop:
            custody = Mock()
            custody.obligation.return_value = custody.independent_expiry.return_value = True
            custody.locked.return_value = custody.staff_denied.return_value = True
            custody.fence_once.return_value = False
            custody.retire_providers_once.return_value = True
            stop.return_value = True
            local = object()
            with self.assertRaises(RuntimeError):
                c.supervise(Mock(), 17, local, custody)
            stop.assert_called_once()
            custody.retire_providers_once.assert_called_once_with(local)
            self.assertEqual(custody.staff_denied.call_count,2)

    @unittest.skipUnless(os.getuid()==0,"local root peer fixture")
    @patch.object(c.expiry, "running", return_value=True)
    def test_peer(self, _running):
        with ExitStack() as stack:
            path = b"\0fixture"+os.urandom(18)
            a = stack.enter_context(socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET))
            a.setsockopt(socket.SOL_SOCKET,socket.SO_PASSCRED,1)
            a.bind(path)
            a.listen(1)
            a.settimeout(2)
            local = SimpleNamespace(worker_uids=dict(zip(c.unit.ROLES,range(721,726))), package_sha256="a"*64)
            local.worker_gids=local.worker_uids.copy()
            now = int(time.time())
            local.window = SimpleNamespace(end=now+1200,start=now,uid=722,check=lambda _: "b"*64)
            local.attempt = object()
            loss,keep = os.pipe()
            stack.callback(os.close,loss)
            stack.callback(os.close,keep)
            stack.enter_context(patch.object(c.service,"INSTALLATION",local))
            parent = os.getpid()
            pid = os.fork()
            if not pid:
                try:
                    a.close()
                    with socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET) as b:
                        b.setsockopt(socket.SOL_SOCKET,socket.SO_PASSCRED,1)
                        b.connect(path)
                        probe = c.Probe(b,parent,local,loss)
                        self.assertTrue(probe.armed(local.package_sha256))
                        probe.finish()
                        with self.assertRaises(RuntimeError):
                            probe.armed(local.package_sha256)
                    os._exit(0)
                except BaseException:
                    os._exit(1)
            try:
                with a.accept()[0] as link:
                    link.setsockopt(socket.SOL_SOCKET,socket.SO_PASSCRED,1)
                    c._channel(link,pid)
                    timers = [c.deadline._timer(stack,time.CLOCK_MONOTONIC,time.monotonic_ns()+2_000_000_000)]
                    r,w = os.pipe()
                    stack.callback(os.close,r)
                    stack.callback(os.close,w)
                    c._watch(link,pid,c._check_pin(local),timers,w)
            finally:
                self.assertEqual(os.waitpid(pid,0),(pid,0))


    def test_bad_initial_pin(self):
        peer = Mock()
        with patch.object(c,"_channel"),patch.object(c,"_check_pin",side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                c.Probe(peer,17,None,None)
            peer.close.assert_called_once()

    def test_stale_or_lost(self):
        for fault in ("stale", "disconnect", "lock"):
            with self.subTest(fault=fault), ExitStack() as stack:
                peer = Mock()
                probe = object.__new__(c.Probe)
                probe.link = peer
                probe.stack = ExitStack()
                probe.failed = False
                probe.controller = 123
                probe.pin = b"x"
                probe.local = SimpleNamespace(package_sha256="a")
                probe.sequence = 0
                probe._active = Mock()
                if fault == "lock":
                    probe._active.side_effect = [None,RuntimeError()]
                packet = b"x:1:" + bytes(32)
                stack.enter_context(patch.object(c,"_send"))
                stack.enter_context(patch.object(os,"urandom",return_value=bytes(32)))
                stack.enter_context(patch.object(c.select,"select",return_value=([peer],[],[])))
                stack.enter_context(patch.object(c,"_read",return_value=(
                    b"" if fault=="disconnect" else c.sha256(packet).digest())))
                stack.enter_context(patch.object(time,"clock_gettime_ns",side_effect=[1,1000000001]))
                with self.assertRaises(RuntimeError):
                    probe.armed("a")
                peer.close.assert_called_once()
                self.assertTrue(probe.failed)


if __name__ == "__main__":
    unittest.main()
