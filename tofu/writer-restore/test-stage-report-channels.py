"""Exercise kernel peer credentials, one-time reports and bounded cleanup on Linux."""
from contextlib import contextmanager
from types import SimpleNamespace as NS
from unittest.mock import patch, Mock
import stage_joint as joint
from stage_linode_ipc import Pins
import os
import secrets
import tempfile
import threading
import time
import unittest

import stage_report_channels as channels
from stage_ipc import Party
from stage_witness import Witness


class Channels(unittest.TestCase):
    def setUp(self):
        self.pin = secrets.token_hex(32)
        me = Party(os.getpid(), os.geteuid(), os.getegid(), os.pidfd_open(os.getpid()))
        self.addCleanup(os.close, me.pidfd)
        self.pins = NS(watch=me, window=NS(check=lambda attempt:self.pin, end=time.time()+15),
                       attempt=NS(digest="a"*64), deadline_ns=time.monotonic_ns()+15*10**9)
        folder = self.enterContext(tempfile.TemporaryDirectory())
        directory = os.open(folder, os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close, directory)
        # Identity separation is exercised by the multi-user witness fixture.
        w = self.w = object.__new__(Witness)
        w.lock, w.pins, w.pin = threading.Lock(), self.pins, self.pin
        w.parties = dict.fromkeys(channels.ROLES, me)
        w.served, w.broken, w.directory = set(), set(), directory
        w.stored, w.steps = {}, {"staff": []}

    def test_four_streams_then_questions(self):
        order = []
        @contextmanager
        def connect(pins):
            order.append("connected")
            try:
                yield object(), object()
            finally:
                order.append("closed")
        def answer(*args):
            self.assertEqual(self.w.served, set(channels.ROLES))
            self.assertEqual(self.w.steps["staff"], [("signed-out", "b"*64)])
            self.assertTrue(all(s.fileno() == -1 for s in client_sockets))
            order.append("answers")
            return True
        client_sockets = []
        with patch.object(channels, "Witness", return_value=self.w), patch.object(
                channels.observer, "connect", connect), patch.object(channels.observer, "serve", answer):
            with channels.collect(self.pins, 0, None, None, None):
                order.append("workers")
                for role in channels.ROLES:
                    with channels.sender(role)(self.pins) as reporter:
                        client_sockets.append(reporter.sock)
                        if role == "staff":
                            self.assertTrue(reporter.tell("staff", "signed-out", "b"*64))
        self.assertEqual(order, ["connected", "workers", "answers", "closed"])

    def test_empty_packet_is_not_hangup(self):
        with self.assertRaises(RuntimeError), channels.streams(self.w):
            for role in channels.ROLES:
                with channels.sender(role)(self.pins) as reporter:
                    if role == "staff":
                        reporter.sock.send(b"")
        self.assertIn("staff", self.w.broken)

    def test_abort_releases_active_and_waiting_streams(self):
        start = time.monotonic()
        with self.assertRaises(InterruptedError), channels.streams(self.w):
            live = self.enterContext(channels.sender("staff")(self.pins))
            self.assertTrue(live.tell("staff", "signed-out", "b"*64))
            raise InterruptedError()
        self.assertLess(time.monotonic()-start, 3)
        self.assertEqual(live.sock.recv(1), b"")

    def test_wrong_peer_stops_before_report(self):
        self.pins.watch = Party(os.getpid()+1, os.getuid(), os.getgid(), self.pins.watch.pidfd)
        with self.assertRaises(RuntimeError), channels.sender("broker")(self.pins):
            self.fail("unverified peer")

    def test_staff_report_outlives_handoff_pidfd(self):
        root = Mock(reservation="a"*64)
        root.logins_retired.return_value = root.peers_once.return_value = root.accepted.return_value = True
        from dataclasses import replace
        original = replace(self.pins.watch, pidfd=os.dup(self.pins.watch.pidfd))
        pins = Pins(None, None, original, self.pins.window, self.pins.attempt,
                    self.pins.deadline_ns, "a"*64)
        def approve(local):
            self.assertIs(joint.INSTALLATION, local)
            self.assertTrue(local.logins_retired(root.reservation))
            self.assertTrue(local.peers_once(self.pin, pins))
            self.duplicate = local._reporter.watch.pidfd
            self.assertNotEqual(self.duplicate, original.pidfd)
            os.close(original.pidfd)
            self.assertTrue(local.accepted(self.pin))
            return True
        with patch.object(joint, "INSTALLATION", root), patch.object(joint, "_approve", approve):
            with channels.streams(self.w):
                for role in ("linode", "broker", "planner"):
                    with channels.sender(role)(self.pins):
                        pass
                self.assertTrue(joint.approve())
                self.assertIs(joint.INSTALLATION, root)
                with self.assertRaises(OSError):
                    os.fstat(self.duplicate)
            self.assertEqual([event for event, _ in self.w.steps["staff"]], ["signed-out","delivered"])

    def test_expired_window_stops_immediately(self):
        self.pins.deadline_ns = time.monotonic_ns()
        with self.assertRaises(RuntimeError), channels.sender("broker")(self.pins):
            self.fail("expired")


if __name__ == "__main__":
    unittest.main()
