import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from reset_types import HOST, REPO, canonical, digest, Refused
from reset_record import Record, bind, elapsed_ms


class Reset(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "private.db"
        self.record = Record(self.path, initialize=True)
        self.addCleanup(self.record.db.close)
        self.main = "refs/heads/main"
        self.refs = {self.main: ["a"*40, "b"*40], "refs/tags/v1": ["c"*40, "d"*40]}
        self.raw = canonical(dict(repo=REPO, host=HOST, action="reset-once",
            refs=dict(before={k:v[0] for k,v in self.refs.items()},after={k:v[1] for k,v in self.refs.items()},
                      retain=[],renames={}), inventory="7"*64, backup="2"*64, extra="3"*64,
            managed="4"*64, releases="5"*64,
            original=digest(b"original"), installed="a"*64, policy="b"*64, successor="c"*64,
            rollback="d"*64, nonce="e"*64, expires=150, journal="gateway-history-"+"e"*32))
        self.binding = bind(self.raw)
        self.owner = Mock()
        for name in ("fenced", "stopped", "verify_histories", "verify_rollback",
                     "verify_successors", "verify_terminal", "verify_cut", "verify_protected_merge", "verify_inventory_and_dispositions"):
            getattr(self.owner, name).return_value = True
        self.owner.approved_manifest.return_value = self.binding
        self.owner.read_original.return_value = b"original"
        self.owner.read_installed_digest.return_value = "a"*64
        self.owner.read_policy_digest.return_value = "b"*64
        self.owner.verified_staff_proof.return_value = "f"*64
        self.owner.terminal_digest.return_value = "1"*64
        self.owner.clock.return_value = 125
        self.owner.pause_events.return_value = [dict(sequence=0, kind="pause", at=0)]
        self.owner.monotonic_ms.return_value = 276000
        self.at(0)

    def at(self, index):
        self.owner.read_refs.return_value = {k:v[index] for k,v in self.refs.items()}

    def test_reopen_no_replay(self):
        self.record.reserve(self.raw,self.owner,expected_proof="f"*64,staff_deadline=150)
        self.record.db.close()
        reopened = Record(self.path)
        self.addCleanup(reopened.db.close)
        self.assertEqual(reopened.reconcile(self.binding, self.owner), "spent-original")
        with self.assertRaises(Refused):
            reopened.reserve(self.raw,self.owner,expected_proof="f"*64,staff_deadline=150)

    def test_partial(self):
        self.record.reserve(self.raw,self.owner,expected_proof="f"*64,staff_deadline=150)
        self.owner.read_refs.return_value[self.main] = "b"*40
        self.assertEqual(self.record.reconcile(self.binding, self.owner), "reconcile-ref-set")
        with self.assertRaises(Refused):
            self.record.seal(self.binding, self.owner)

    def test_seal(self):
        self.record.reserve(self.raw,self.owner,expected_proof="f"*64,staff_deadline=150)
        self.at(1)
        self.assertEqual(self.record.seal(self.binding, self.owner), "1"*64)
        self.assertEqual(self.record.seal(self.binding, self.owner), "1"*64)
        self.owner.terminal_digest.return_value = "2"*64
        with self.assertRaises(Refused):
            self.record.seal(self.binding, self.owner)

    def test_changed_before_consumption(self):
        self.owner.read_original.side_effect = [b"original", b"changed"]
        with self.assertRaises(Refused):
            self.record.reserve(self.raw,self.owner,expected_proof="f"*64,staff_deadline=150)

    def test_prerequisites(self):
        for key, value in (("fenced",False), ("approved_manifest","0"*64), ("read_policy_digest","a"*64),
                           ("verify_histories",False), ("verify_rollback",False), ("clock",150),
                           ("verified_staff_proof","")):
            method = getattr(self.owner,key)
            before = method.return_value
            with self.subTest(key=key), self.assertRaises(Refused):
                method.return_value = value
                self.record.reserve(self.raw,self.owner,expected_proof="f"*64,staff_deadline=150)
            method.return_value = before

    def test_missing_store(self):
        with self.assertRaises(sqlite3.OperationalError):
            Record(self.path.with_suffix(".missing"))

    def test_cumulative_limit(self):
        events = [dict(sequence=0, kind="pause", at=100),
                  dict(sequence=1, kind="protected-merge", at=100100),
                  dict(sequence=2, kind="pause", at=200000)]
        self.assertEqual(elapsed_ms(events, 399999), 299999)
        self.assertEqual(elapsed_ms(events, 400000), 300000)
        for invalid in (events[2:], events[:2], events[::-1], []):
            with self.assertRaises(Refused):
                elapsed_ms(invalid, 400000)

    def test_failed_successor(self):
        self.record.reserve(self.raw,self.owner,expected_proof="f"*64,staff_deadline=150)
        self.at(1)
        self.owner.verify_successors.return_value = False
        with self.assertRaises(Refused):
            self.record.seal(self.binding, self.owner)

    def test_late_lost_ownership(self):
        self.record.reserve(self.raw,self.owner,expected_proof="f"*64,staff_deadline=150)
        self.at(1)
        def drift(_):
            self.owner.fenced.return_value = False
            return "1"*64
        self.owner.terminal_digest.side_effect = drift
        with self.assertRaises(Refused):
            self.record.seal(self.binding,self.owner)
        self.assertFalse(self.record.db.execute("SELECT 1 FROM seal").fetchone())

    def test_late_reference_drift(self):
        self.record.reserve(self.raw,self.owner,expected_proof="f"*64,staff_deadline=150)
        self.at(1)
        self.owner.terminal_digest.side_effect = lambda b: (self.at(0),"1"*64)[1]
        with self.assertRaises(Refused):
            self.record.seal(self.binding,self.owner)

    def test_missing_or_replaced_proof(self):
        self.record.reserve(self.raw,self.owner,expected_proof="f"*64,staff_deadline=150)
        self.at(1)
        for value in (None,"3"*64):
            with self.record.db:
                self.record.db.execute("UPDATE claim SET proof=?", (value,))
            with self.assertRaises(Refused):
                self.record.seal(self.binding,self.owner)

    def test_successor(self):
        self.record.reserve(self.raw,self.owner,expected_proof="f"*64,staff_deadline=150)
        self.at(1)
        self.owner.read_refs.return_value[self.main] = "9"*40
        self.record.seal(self.binding,self.owner)
        self.owner.verify_successors.assert_called_with(self.raw,"b"*40,"9"*40)

    def test_overdue_completion(self):
        self.record.reserve(self.raw,self.owner,expected_proof="f"*64,staff_deadline=150)
        self.at(1)
        self.owner.monotonic_ms.return_value = 305000
        self.record.seal(self.binding,self.owner)
        self.assertEqual(self.record.db.execute("SELECT timing,observed_ms FROM seal").fetchone(),
                         ("pending",305000))

    def test_first_merge(self):
        self.record.reserve(self.raw,self.owner,expected_proof="f"*64,staff_deadline=150)
        self.at(1)
        self.record.seal(self.binding,self.owner)
        self.owner.pause_events.return_value.append(dict(sequence=1,kind="protected-merge",at=285000))
        self.owner.monotonic_ms.return_value = 315000
        self.record.seal(self.binding,self.owner)
        self.assertEqual(self.record.db.execute("SELECT timing,observed_ms FROM seal").fetchone(),
                         ("closed",285000))

    def test_rename(self):
        from reset_types import decode
        m = decode(self.raw)
        r = m["refs"]
        a,b = "refs/heads/first","refs/heads/second"
        r["before"][a]="3"*40
        r["after"][b]="4"*40
        with self.assertRaises(Refused):
            bind(canonical(m))
        r["renames"][a]=b
        bind(canonical(m))
        r["after"]["refs/pull/1/head"]="c"*40
        with self.assertRaises(Refused):
            bind(canonical(m))

    def test_long_setup_does_not_block_fresh_authorization(self):
        self.owner.monotonic_ms.return_value = 900000
        self.record.reserve(self.raw,self.owner,expected_proof="f"*64,staff_deadline=150)
        self.at(1)
        self.record.seal(self.binding,self.owner)
        self.assertEqual(self.record.db.execute("SELECT observed_ms FROM seal").fetchone(),(900000,))
