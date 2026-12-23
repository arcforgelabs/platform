"""Local credential-free protocol fixtures."""
import socket
import time
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import stage_linode_staff as handoff


class Handoff(unittest.TestCase):
    def setUp(self):
        self.pins = NS(linode=handoff.Party(13, 519, 519, 17),
                       planner=handoff.Party(12, 0, 0, 16),
                       watch=handoff.Party(14, 518, 518, 18),
                       window=NS(end=int(time.time())+1200), account="a"*64,
                       deadline_ns=time.monotonic_ns()+1199_000_000_000)
        self.staff = handoff.Party(11, 0, 0, 15)
        self.sock = Mock(family=socket.AF_UNIX, type=socket.SOCK_SEQPACKET)
        self.sock.get_inheritable.return_value = False
        self.sock.getsockopt.return_value = 1
        self.pin = "b"*64
        self.enterContext(patch.object(handoff, "validate", return_value=self.pin))
        self.enterContext(patch.object(handoff.Party, "alive"))
        self.enterContext(patch.object(handoff.Path, "read_text", return_value=handoff.GROUP))
        self.enterContext(patch.multiple(handoff.os, getpid=lambda: 11,
                          getresuid=lambda: (0,)*3, getresgid=lambda: (0,)*3))
        self.peer = self.enterContext(patch.object(handoff.wire, "peer", return_value=(13,519,519)))
        self.send = self.enterContext(patch.object(handoff.wire, "send"))
        self.read = self.enterContext(patch.object(handoff.wire, "receive"))
        self.sender = handoff.Sender(self.pins, self.staff, self.sock, True)

    def test_one_attempt(self):
        c = self.sender.challenge
        self.read.side_effect = [{"ready": c}, {"consumed": c}]
        self.assertTrue(self.sender.ready())
        self.assertTrue(self.sender.consume_once("x"*24))
        self.assertTrue(self.sender.accept_once())
        with self.assertRaises(RuntimeError):
            self.sender.consume_once("x"*24)
        self.assertEqual(self.send.call_count, 2)

    def test_cloudflare_ready_or_wrong_recipient_refused(self):
        self.read.return_value = {"ready": self.pin}
        with self.assertRaises(RuntimeError):
            self.sender.ready()
        self.peer.return_value = (12, 0, 0)
        with self.assertRaises(RuntimeError):
            handoff.Sender(self.pins, self.staff, self.sock, True)
        self.send.assert_not_called()

    def test_lost_reply_sticky(self):
        self.read.side_effect = [{"ready": self.sender.challenge}, TimeoutError()]
        self.sender.ready()
        with self.assertRaises(TimeoutError):
            self.sender.consume_once("x"*24)
        with self.assertRaises(RuntimeError):
            self.sender.consume_once("x"*24)
        self.send.assert_called_once()


if __name__ == "__main__":
    unittest.main()
