"""Real sequenced sockets, local kernel credentials and disposable audit keys."""
from concurrent.futures import ThreadPoolExecutor
import os
import socket
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import dispatch_control as control
import fence_socket as ipc
from supervised_install import canonical
import writer_release


class Phase(unittest.TestCase):
    def setUp(self):
        keys = {name: Ed25519PrivateKey.generate() for name in control.SOURCES}
        self.keys = keys
        pins = {name: key.public_key().public_bytes_raw() for name, key in keys.items()}
        audit = Ed25519PrivateKey.generate().public_key().public_bytes_raw()
        self.enterContext(patch.object(writer_release, "DELEGATION_SHA256", "d"*64))
        self.order = ["release", "42", "a"*40, "create", "b"*64, "c"*64]
        self.fault = ""
        left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.left, self.right = self.enterContext(left), self.enterContext(right)
        for conn in left, right:
            conn.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
        # Both ends run inside the same test process. Keep real ancillary
        # credential checks and replace just the named-account admission.
        with self.assertRaises(PermissionError), patch.object(ipc, "account", return_value=os.geteuid()):
            control.Control(left)
        self.enterContext(patch.object(control, "_peer", side_effect=lambda conn, *_: ipc.peer(conn)))
        self.client = control.Control(left)
        self.service = control.Observer(right, "a"*64, "d"*64, pins, audit, self.collect)
        self.pool = self.enterContext(ThreadPoolExecutor())

    def collect(self, common, deadline):
        self.assertEqual(set(common), {"installation", "delegation", "nonce", "as_of"})
        self.assertGreater(deadline, time.monotonic())
        for name in ("github", "issuer"):
            row = dict(common, channel=name, complete=True, paused=False, current=True, uncertain=[])
            if name == "github":
                row.update(order=self.order, original_dispatch=True, run_attempt=1, live_jobs=1,
                           workflow="runner-canary-write.yml", ref="refs/heads/main")
            elif self.order[0] == "release":
                row.update(custody="inactive", attempts=0)
            else:
                row.update(custody="staff-verified", order=self.order, reviewed=True, attempts=1)
            if self.fault == "stale":
                row["nonce"] = "d"*64
            if self.fault == "issuer" and name == "issuer":
                row["order"] = self.order[:-1] + ["f"*64]
            raw = canonical(row)
            signer = self.keys["github" if self.fault == "swap" else name]
            yield name, (raw, signer.sign(b"writer-2059/live-pilot-phase/v1\0" + raw))

    def exchange(self, ok=True):
        server = self.pool.submit(self.service.serve_one)
        nonce = os.urandom(32).hex()
        if ok:
            self.assertEqual(self.client(nonce, time.monotonic()+2), (nonce, (tuple(self.order),)))
            server.result(timeout=2)
        else:
            with self.assertRaises((PermissionError, ConnectionError)):
                self.client(nonce, time.monotonic()+2)
            self.assertIsNotNone(server.exception(timeout=2))
            self.assertEqual(self.left.fileno(), -1)
            self.assertEqual(self.right.fileno(), -1)

    def test_progress_and_refuse_regression(self):
        self.assertTrue(self.client.ready())
        self.exchange()
        self.order[0] = "writer"
        self.exchange()
        self.order[0] = "release"
        self.exchange(False)
        self.assertFalse(self.client.ready())

    def test_mismatched_fence(self):
        self.exchange()
        self.order[0] = "writer"
        self.fault = "issuer"
        self.exchange(False)

    def test_wrong_key(self):
        self.fault = "swap"
        self.exchange(False)

    def test_replayed_challenge(self):
        self.fault = "stale"
        self.exchange(False)

    def test_request_cannot_select_run(self):
        ipc.send(self.left, dict(nonce="a"*64, run="42"))
        with self.assertRaises(PermissionError):
            self.service.serve_one()


if __name__ == "__main__":
    unittest.main()
