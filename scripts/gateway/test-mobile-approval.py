"""Offline mobile review boundary tests. Run with python3 -I."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mobile_approval import Inbox, Job, VerifiedLogin, Refused


JOB = Job("approval-test", "fixture", "a"*40, "b"*64, "trial", "owner", "session")


class Tests(unittest.TestCase):
    def connect(self):
        return Inbox(self.path, "issuer", "client", "user", lambda: self.now)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "state"
        self.now = 100
        self.box = self.connect()
        self.addCleanup(self.box.db.close)
        self.key = self.box.issue(JOB, 999)
        self.page = self.box.view(self.key, "user")
        self.csrf = re.search('name="csrf" value="([^"]+)"', self.page)[1]

    def challenge(self):
        request = self.box.choose(self.key, "user", "approve", self.csrf)
        self.assertEqual(request["prompt"], "login")
        self.assertEqual(request["max_age"], 0)
        self.assertEqual(request["client_id"], "client")
        nonce = request["nonce"]
        self.now += 1
        return VerifiedLogin("issuer", "client", "user", nonce, self.now, True)

    def approve(self):
        self.assertTrue(self.box.finish(self.key, self.challenge()))

    def test_pending(self):
        with self.assertRaises(Refused):
            self.box.pending("other")
        self.assertEqual(self.box.pending("user"), [(self.key, "trial", 400)])
        self.now = 400
        self.assertEqual(self.box.pending("user"), [])

    def test_view(self):
        for value in vars(JOB).values():
            self.assertIn(f"<dd>{value}</dd>", self.page)
        self.assertIn("Deny", self.page)
        self.assertIn("Approve once", self.page)
        self.assertFalse(self.box.claim(self.key, JOB))
        with self.assertRaises(Refused):
            self.box.view(self.key, "other")
        for args in [("user", "approve", ""), ("other", "approve", self.csrf),
                     ("user", "unknown", self.csrf)]:
            with self.assertRaises(Refused):
                self.box.choose(self.key, *args)
        self.challenge()
        self.assertFalse(self.box.claim(self.key, JOB))

    def test_fresh(self):
        for i, changes in enumerate([dict(issuer="other"), dict(audience="other"),
                                     dict(subject="other"), dict(nonce="other"),
                                     dict(auth_time=99), dict(auth_time=100), dict(auth_time=102),
                                     dict(hardware_verified=False)]):
            self.now = 100
            key = self.box.issue(replace(JOB, journal=f"trial{i}"), 200)
            page = self.box.view(key, "user")
            csrf = re.search('name="csrf" value="([^"]+)"', page)[1]
            nonce = self.box.choose(key, "user", "approve", csrf)["nonce"]
            self.now = 101
            proof = VerifiedLogin("issuer", "client", "user", nonce, 101, True)
            self.assertFalse(self.box.finish(key, replace(proof, **changes)))
            self.assertFalse(self.box.finish(key, proof))

    def test_denial(self):
        proof = self.challenge()
        self.box.choose(self.key, "user", "deny", self.csrf)
        self.assertFalse(self.box.finish(self.key, proof))
        self.assertFalse(self.box.claim(self.key, JOB))

    def test_revoke(self):
        self.approve()
        self.assertTrue(self.box.revoke(self.key))
        self.assertFalse(self.box.claim(self.key, JOB))

    def test_deadline(self):
        self.approve()
        self.now = 400
        self.assertFalse(self.box.claim(self.key, JOB))
        self.now = 101
        self.assertFalse(self.box.claim(self.key, JOB))

    def test_owner_deadline(self):
        key = self.box.issue(replace(JOB, journal="short"), 101)
        self.now = 101
        with self.assertRaises(Refused):
            self.box.view(key, "user")

    def test_binding(self):
        for field in vars(JOB):
            job = replace(JOB, journal=field)
            key = self.box.issue(job, 200)
            page = self.box.view(key, "user")
            csrf = re.search('name="csrf" value="([^"]+)"', page)[1]
            nonce = self.box.choose(key, "user", "approve", csrf)["nonce"]
            self.now += 1
            proof = VerifiedLogin("issuer", "client", "user", nonce, self.now, True)
            self.assertTrue(self.box.finish(key, proof))
            other = replace(job, **{field: "c"*len(getattr(job, field))})
            self.assertFalse(self.box.claim(key, other))
            self.assertFalse(self.box.claim(key, job))

    def test_concurrent_restart(self):
        self.approve()

        def claim(_):
            box = self.connect()
            try:
                return box.claim(self.key, JOB)
            finally:
                box.db.close()

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(claim, range(2))), 1)
        self.assertFalse(claim(None))
        with self.assertRaises(sqlite3.IntegrityError):
            self.box.issue(JOB, 200)
        events = [r[0] for r in self.box.db.execute("SELECT event FROM audit ORDER BY rowid")]
        self.assertEqual(events, ["pending", "viewed", "challenge", "approved", "spent"])

    def test_audit_failure(self):
        self.approve()
        self.box.db.execute("DROP TABLE audit")
        with self.assertRaises(sqlite3.OperationalError):
            self.box.claim(self.key, JOB)
        self.assertEqual(self.box.db.execute("SELECT state FROM jobs").fetchone()[0], "approved")
        with self.assertRaises(Refused):
            self.connect()

    def test_missing_event(self):
        self.approve()
        self.box.db.execute("DELETE FROM audit WHERE event='challenge'")
        self.assertFalse(self.box.claim(self.key, JOB))

    def test_same_browser(self):
        proof = self.challenge()
        self.assertTrue(self.box.finish(self.key, proof))
        self.assertFalse(self.box.finish(self.key, proof))
        self.assertTrue(self.box.claim(self.key, JOB))
        second = replace(JOB, journal="second")
        self.key = self.box.issue(second, 300)
        page = self.box.view(self.key, "user")
        self.csrf = re.search('name="csrf" value="([^"]+)"', page)[1]
        self.assertFalse(self.box.finish(self.key, proof))
        self.assertFalse(self.box.claim(self.key, second))
        self.approve()
        self.assertTrue(self.box.claim(self.key, second))


if __name__ == "__main__":
    unittest.main()
