import tempfile
from pathlib import Path
from unittest.mock import patch
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

import dispatch_fence as lock


class Fence(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.key = Ed25519PrivateKey.generate()
        self.control, self.pin = "a"*64, "b"*64
        self.args = (Path(root.name), self.control, self.pin,
                     self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))
        lock.provision(*self.args, targets=("pilot", "separate"))
        self.authority = lock.Authority(*self.args)

    def sign(self, challenge):
        data = lock.canonical(dict(challenge, cumulative=True, complete=True, signed_out=True,
                                   credentials_retired=True, executor_stopped=True, pending=[], uncertain=[]))
        return data, self.key.sign(b"writer-2059/fence-release\0" + data)

    def blocked(self, *args):
        with self.assertRaises(Exception):
            with self.authority.exclusive(*args):
                pass

    def test_trusted_targets_and_expired_proof(self):
        with self.assertRaises(Exception):
            with self.authority.exclusive(self.pin, "1"*64, target="unlisted"):
                pass
        with self.authority.exclusive(self.control) as restore:
            self.assertFalse(hasattr(restore, "release"))
            self.assertFalse(hasattr(restore, "authority"))
            def slow(row):
                clock.return_value = row["expires"]
                return self.sign(row)
            with patch.object(lock.time, "time", return_value=400) as clock, self.assertRaises(Exception):
                self.authority.release(restore.attempt, "3"*64, slow)
            self.blocked(self.pin, "4"*64)
            def fake(row):
                data, _ = self.sign(row)
                return data, b"x"*64
            with self.assertRaises(Exception):
                self.authority.release(restore.attempt, "3"*64, fake)
            self.blocked(self.pin, "4"*64)

    def test_parallel_and_restore(self):
        with self.authority.exclusive(self.pin, "1"*64) as a:
            with self.authority.exclusive(self.pin, "2"*64, target="separate") as b:
                self.assertTrue(a.check() and b.check())
                self.blocked(self.pin, "2"*64)
                self.blocked(self.control)
        self.authority = lock.Authority(*self.args)
        self.assertFalse(a.check())
        self.blocked(self.control)
        for lease in (a, b):
            self.authority.release(lease.attempt, "3"*64, self.sign)
        with self.authority.exclusive(self.control) as restore:
            self.assertNotEqual(a.pause_id, restore.pause_id)
            self.blocked(self.pin, "4"*64)
        self.blocked(self.pin, "4"*64)

    def test_expiry_never_releases_and_replay_fails(self):
        with self.authority.exclusive(self.pin, "1"*64) as lease:
            with patch.object(lock.time, "time", return_value=lease.attempt.deadline):
                self.assertFalse(lease.check())
            self.assertFalse(lease.check())
        self.blocked(self.control)
        reply = []
        def observer(row):
            reply.append(self.sign(row))
            return reply[0]
        self.authority.release(lease.attempt, "3"*64, observer)
        with self.authority.exclusive(self.pin, "2"*64) as second:
            with self.assertRaises(Exception):
                self.authority.release(second.attempt, "3"*64, observer)
            self.assertTrue(second.check())


if __name__ == "__main__":
    unittest.main()
