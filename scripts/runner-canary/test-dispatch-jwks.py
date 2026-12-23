"""Local sequenced packets with kernel credentials. No network or credentials."""
from concurrent.futures import ThreadPoolExecutor
import os
import socket
import tempfile
import time
import unittest
from unittest.mock import patch

import dispatch_jwks as keys
from supervised_install import canonical


KEY = dict(kid="fixture", kty="RSA", use="sig", n="a"*342, e="AQAB")


class Route(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(keys, "PATH", root + "/keys.sock"))
        self.enterContext(patch.object(keys, "_directory", return_value=(os.geteuid(), os.getegid())))
        self.listener = self.enterContext(keys.listener())
        self.listener.settimeout(2)
        self.fetch = self.enterContext(patch.object(keys.channel, "_metadata", return_value={
            "keys": [dict(KEY, alg="RS256", x5c=["omitted"])]}))
        self.pool = self.enterContext(ThreadPoolExecutor(max_workers=1))

    def handle(self, serve=keys.serve_one):
        def run():
            conn, _ = self.listener.accept()
            with conn:
                serve(conn)
        return self.pool.submit(run)

    def test_fresh_fixed_origin(self):
        # Same-user fixture replaces only the UID/PID policy. Real SO_PEERCRED
        # and SCM_CREDENTIALS must agree on each request and response.
        with patch.object(keys, "_identity") as identity:
            for _ in range(2):
                result = self.handle()
                self.assertEqual(keys.read(time.monotonic() + 2), [KEY])
                result.result(timeout=2)
            self.assertEqual(identity.call_count, 8)
        self.assertEqual(self.fetch.call_count, 2)
        for args, kwargs in self.fetch.call_args_list:
            self.assertEqual(args, ("https://token.actions.githubusercontent.com/.well-known/jwks",))
            self.assertEqual(kwargs, {})

    def test_no_arbitrary_requests(self):
        for body in (dict(nonce="a"*64, url="not-allowed"), dict(nonce="a"*255)):
            with patch.object(keys, "_identity"), keys.ipc.channel() as conn:
                result = self.handle()
                conn.connect(keys.PATH)
                conn.sendall(canonical(body))
                with self.assertRaises(RuntimeError):
                    result.result(timeout=2)
        self.fetch.assert_not_called()

    def test_wrong_peer(self):
        with patch.object(keys.ipc, "account", return_value=os.geteuid()), keys.ipc.channel() as conn:
            result = self.handle()
            conn.connect(keys.PATH)
            with self.assertRaises(RuntimeError):
                keys._peer(conn, False)
            with self.assertRaises(RuntimeError):
                result.result(timeout=2)
        self.fetch.assert_not_called()

    def test_wrong_nonce_or_missing_peer_credentials(self):
        def stale(conn):
            conn.recv(256)
            conn.sendall(canonical(dict(nonce="b"*64, keys=[KEY])))
        with patch.object(keys, "_identity"), patch.object(keys.secrets, "token_hex", return_value="c"*64):
            result = self.handle(stale)
            with self.assertRaises(RuntimeError):
                keys.read(time.monotonic() + 2)
            result.result(timeout=2)
            with keys.ipc.channel() as conn:
                conn.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 0)
                with self.assertRaises(RuntimeError):
                    keys._peer(conn, False)
        self.fetch.assert_not_called()

    def test_timeout_and_malformed_keys(self):
        with self.assertRaises(RuntimeError):
            keys.read(time.monotonic() - 1)
        for invalid in ([], [KEY, KEY], [dict(KEY, alg="none")], [dict(KEY, n="x")]):
            with self.assertRaises(RuntimeError):
                keys._public(invalid)
        self.fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
