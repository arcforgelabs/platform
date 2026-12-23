"""Synthetic parties and packet boundaries. No service, keys or provider."""
from contextlib import ExitStack, nullcontext
from dataclasses import replace
import os
import socket
import time
from threading import Event
import unittest
from unittest.mock import Mock, patch

import stage_state_channel as channel


class StateChannel(unittest.TestCase):
    def setUp(self):
        self.stack = self.enterContext(ExitStack())
        self.planner = channel.Party(411, 0, 0, 3)
        self.broker = channel.Party(412, 808, 809, 4)
        self.window = Mock(end=int(time.time())+1000)
        self.window.check.return_value = "a"*64
        self.pins = channel.Pins(None, None, self.broker, None, self.window, object(),
                                 time.monotonic_ns() + 1000_000_000_000)
        self.pair = ("b"*32, "c"*64)
        self.sock = Mock(family=socket.AF_UNIX, type=socket.SOCK_SEQPACKET)
        self.sock.getsockopt.return_value = 1
        self.sock.get_inheritable.return_value = False
        self.peer = self.enterContext(patch.object(channel.wire, "peer", return_value=(411, 0, 0)))
        self.enterContext(patch.object(channel.Party, "alive"))
        self.enterContext(patch.object(os, "getpid", return_value=412))
        self.enterContext(patch.object(os, "getresuid", return_value=(808,)*3))
        self.enterContext(patch.object(os, "getresgid", return_value=(809,)*3))
        self.gate = Mock(planner=self.planner)
        for name in ("current", "ready", "claim_once", "finished"):
            getattr(self.gate, name).return_value = True
        self.enterContext(patch.object(channel, "INSTALLATION", self.gate))
        self.send = self.enterContext(patch.object(channel.wire, "send"))
        self.recv = self.enterContext(patch.object(channel.wire, "receive"))
        self.request = dict(pin="a"*64, end=self.pins.deadline_ns, phase="request", nonce="d"*64)
        self.owner = channel._Peer(self.sock, self.pins, self.planner, True)

    def run_sender(self):
        return channel._send_once(self.owner, self.pair, self.gate)

    def test_connected_silent_planner_is_shutdown_on_normal_exit(self):
        first, second = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        entered = Event()
        with first, second:
            first.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
            endpoint = Mock(wraps=first, family=first.family, type=first.type)
            endpoint.connect = Mock()  # Already connected to the silent fixture.

            def blocked(sock, who):
                entered.set()
                return sock.recv(1024)

            self.recv.side_effect = blocked
            started = time.monotonic()
            with patch.object(channel.wire, "channel", return_value=nullcontext(endpoint)), \
                    patch.object(channel, "_FINISH_SECONDS", 0.05), self.assertRaises(RuntimeError):
                with channel.serve_state(self.pins, self.pair):
                    self.assertTrue(entered.wait(1))
            endpoint.shutdown.assert_called_once_with(socket.SHUT_RDWR)
            second.settimeout(1)
            self.assertEqual(second.recv(1), b"")
            self.assertLess(time.monotonic() - started, 2)
            self.send.assert_not_called()

    def test_acknowledged_before_boot_wait(self):
        real = channel.Thread
        def joined(**kwargs):
            thread = real(**kwargs)
            start = thread.start
            def finish():
                start()
                thread.join(1)
                self.assertFalse(thread.is_alive())
            thread.start = finish
            return thread

        self.recv.side_effect = [self.request, dict(self.request, phase="finished")]
        with patch.object(channel.wire, "channel", return_value=nullcontext(self.sock)), \
                patch.object(channel, "Thread", side_effect=joined):
            with channel.serve_state(self.pins, self.pair):
                self.window.end = int(time.time()) + 250
        self.gate.finished.assert_called_once()

    def test_stalled_gate_never_sends_or_blocks_withdrawal(self):
        release = Event()
        self.recv.return_value = self.request
        self.gate.ready.side_effect = lambda p: release.wait(3)
        try:
            with patch.object(channel, "_GATE_SECONDS", 0.05):
                started = time.monotonic()
                self.assertFalse(self.run_sender())
                self.assertLess(time.monotonic() - started, 1)
        finally:
            release.set()
        self.gate.claim_once.assert_not_called()
        self.send.assert_not_called()

    def test_reserve_excludes_both_clocks(self):
        for pins in (replace(self.pins, deadline_ns=time.monotonic_ns() + 299_000_000_000),
                     replace(self.pins, window=Mock(end=int(time.time()) + 299))):
            with self.assertRaises(RuntimeError):
                channel._left(pins)

    def test_exact_pair_once_then_ack(self):
        self.recv.side_effect = [self.request, dict(self.request, phase="finished")]
        self.assertTrue(self.run_sender())
        self.assertEqual([call.args[1]["phase"] for call in self.send.call_args_list], ["state", "closed"])
        self.gate.claim_once.assert_called_once_with(self.pins)
        self.gate.finished.assert_called_once_with(self.pins)

    def test_wrong_peer_or_scope_no_key(self):
        self.peer.return_value = (413, 0, 0)
        self.assertFalse(self.run_sender())
        self.peer.return_value = (411, 0, 0)
        self.recv.return_value = dict(self.request, end=self.pins.deadline_ns+1)
        self.assertFalse(self.run_sender())
        self.send.assert_not_called()

    def test_lost_final_proof_never_acknowledged(self):
        self.recv.side_effect = [self.request, dict(self.request, phase="finished", nonce="e"*64)]
        self.assertFalse(self.run_sender())
        self.assertEqual(self.send.call_count, 1)
        self.gate.finished.assert_not_called()

    def test_consumed_claim_refuses(self):
        self.gate.claim_once.return_value = False
        self.recv.return_value = self.request
        self.assertFalse(self.run_sender())
        self.send.assert_not_called()

    def test_planner_holds_one_offer(self):
        self.peer.return_value = (412, 808, 809)
        listener = Mock()
        listener.accept.return_value = self.sock, None
        listener.__enter__ = Mock(return_value=listener)
        listener.__exit__ = Mock(return_value=False)
        self.sock.__enter__ = Mock(return_value=self.sock)
        self.sock.__exit__ = Mock(return_value=False)
        self.recv.side_effect = [dict(self.request, phase="state", key=self.pair[0], secret=self.pair[1]),
                                 dict(self.request, phase="closed")]
        with patch.object(os, "getpid", return_value=411), patch.object(os, "getresuid", return_value=(0,)*3), \
                patch.object(os, "getresgid", return_value=(0,)*3), patch.object(channel.Path, "read_text",
                return_value=channel._GROUP), patch.object(channel.secrets, "token_hex", return_value="d"*64), \
                patch.object(channel.wire, "channel", return_value=listener), \
                channel.listen(self.window, self.pins.attempt) as receive:
            with receive(self.pins, self.planner) as pair:
                self.assertEqual(pair, self.pair)
                self.assertEqual(self.send.call_count, 1)
                with self.assertRaises(RuntimeError), receive(self.pins, self.planner):
                    self.fail()
            listener.accept.assert_called_once()
            self.assertEqual([c.args[1]["phase"] for c in self.send.call_args_list], ["request", "finished"])


if __name__ == "__main__":
    unittest.main()
