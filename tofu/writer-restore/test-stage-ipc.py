"""Local private socket checks only, no HTTP, provider credentials or permission changes."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
import os
import socket
import time
import unittest
from unittest.mock import Mock, patch

import stage_custody as custody
import stage_ipc as ipc


class Ports(unittest.TestCase):
    def setUp(self):
        self.parent_probe = self.enterContext(patch("stage_vault.ParentProbe")).return_value
        self.parent_probe.before.return_value = self.parent_probe.denied.return_value = True
        now = int(time.time())
        w = ipc.Window("a"*40, "b"*64, 1002, now-1, now+1199)
        d = custody.owner.delivery
        attempt = custody.owner.Attempt(w.source, w.digest, d.HOST, d.PREFIX+w.digest+".json", "c"*64)
        self.pin = w.check(attempt)
        identities = [ipc.Party(101+i, 1001+i, 1001+i, 10+i) for i in range(4)]
        self.pins = ipc.Pins(*identities, w, attempt, time.monotonic_ns()+30_000_000_000)
        self.authority = Mock()
        self.authority.claim_seal.return_value = self.authority.current.return_value = True
        self.vault = ipc.OwnerPort(w, attempt, self.authority)
        self.left, self.right = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        for sock in (self.left, self.right):
            self.addCleanup(sock.close)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
            sock.settimeout(2)

    def test_broker_work_budget(self):
        from stage_provider import _request
        api = Mock()
        token = ipc._BROKER_END.set(time.monotonic_ns() + 64_000_000_000)
        try:
            with patch("stage_provider._quiet"), self.assertRaises(RuntimeError):
                _request(api, "GET", "fixture")
            api.request.assert_not_called()
        finally:
            ipc._BROKER_END.reset(token)

    def test_supervisor(self):
        fd = os.pidfd_open(os.getpid())
        self.addCleanup(os.close, fd)
        pid = ipc.Party(os.getpid(), os.getuid(), os.getgid(), fd)
        pid.alive()
        with self.assertRaises(RuntimeError):
            replace(pid, pid=pid.pid+1).alive()
        with self.assertRaises(RuntimeError):
            ipc.broker_issuer(self.left, replace(self.pins, deadline_ns=time.monotonic_ns()-1))
        with self.assertRaises(RuntimeError):
            ipc.broker_issuer(self.left, replace(self.pins, issuer=self.pins.owner))
        with patch.object(ipc.Party, "alive"), self.assertRaises(RuntimeError):
            ipc.broker_issuer(self.left, self.pins)

    @contextmanager
    def pair(self):
        # Stand in only for supervisor process isolation. Exercise actual
        # seqpacket, SCM_CREDENTIALS, route tags, sequencing and OwnerPort.
        with patch.object(ipc._Wire, "_ready"), ThreadPoolExecutor(1) as pool:
            service = pool.submit(ipc.serve_broker_issuer, self.right, self.pins, self.vault)
            try:
                yield
            finally:
                self.left.close()
                self.assertFalse(service.result(timeout=3))

    def test_seal(self):
        with self.pair():
            client = ipc.broker_issuer(self.left, self.pins)
            self.assertEqual(set(vars(client)), {"seal_once","current","drain"})
            args = "c"*64, self.pin, "d"*32, self.pins.window.end, "e"*40
            self.assertTrue(client.seal_once(*args))
            self.assertTrue(client.current(args[0]))
            with self.assertRaisesRegex(RuntimeError, "^Private custody request refused$"):
                client.seal_once(*args)
            self.assertTrue(client.drain(args[0]))
            self.authority.claim_seal.assert_called_once()
            self.assertIsNone(self.vault._vault._value)

    def test_wrong_port(self):
        with self.pair():
            client = ipc.owner_broker(self.left, self.pins)
            self.assertFalse({"seal_once","open_once","claim_post","arm","current"} & vars(client).keys())
            with self.assertRaises(RuntimeError):
                client.proposal()
            self.assertIsNone(self.vault._vault)


if __name__ == "__main__":
    unittest.main()
