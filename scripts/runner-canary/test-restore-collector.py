"""Disposable signatures through the real collector, observer, barrier and restore flow."""
from pathlib import Path
import runpy
import unittest
from uuid import uuid4

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

import restore_collector as collector
import restore_service as service
from writer_control import TARGET

fixture = runpy.run_path(str(Path(__file__).with_name("test-restore-service.py")))
NAMES = ("github", "issuer", "requester", "verifier", "publisher", "cleanup", "inspector", "openbao")


def public(key):
    return key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)


class Evidence(unittest.TestCase):
    def setUp(self):
        self.host = fixture["Restore"]()
        self.host.setUp()
        self.addCleanup(self.host.doCleanups)
        self.host.identity = "d"*64
        self.host.pause_id = str(uuid4())
        self.keys = {name: Ed25519PrivateKey.generate() for name in NAMES}
        self.signatures = []
        self.inputs = dict(installation=self.host.pin, fence=self.host.identity,
                           pause_id=self.host.pause_id, since=999,
                           pins={name: public(key) for name, key in self.keys.items()},
                           audit_key=public(self.host.audit_key), collect=self.collect, sign=self.sign)
        self.change = lambda rows: None
        self.collector = collector.Collector(**self.inputs)
        self.host.audit = self.collector.audit

    def sign(self, data):
        self.signatures.append(data)
        return self.host.audit_key.sign(data)

    def collect(self, challenge):
        rows = {}
        for name in NAMES:
            ends = dict(assertions=1020 if name == "issuer" else 0,
                        sessions=1050 if name == "openbao" else 0,
                        providers=1500 if name == "cleanup" else 0)
            row = dict(challenge, source=name, cumulative=True, complete=True, interruptions=[],
                       pending=[], uncertain=[], last_expiry=ends)
            if name == "openbao":
                row.update(policy=TARGET, policy_absent=True)
            else:
                row.update(paused=True)
            rows[name] = row
        self.change(rows)
        return [(name, fixture["sign"](self.keys.get(name, self.keys["issuer"]), b"isolation-source", row))
                for name, row in rows.items()]

    def sample(self, instance):
        return instance.audit(self.host.pin, str(uuid4()), self.host.identity)

    def test_exact_signed_output(self):
        nonce = str(uuid4())
        reply = self.host.audit(self.host.pin, nonce, self.host.identity)
        row = service.authenticated(self.inputs["audit_key"], b"isolation", reply)
        self.assertEqual(row, dict(installation=self.host.pin, nonce=nonce, fence=self.host.identity,
                         pause_id=self.host.pause_id, since=999, as_of=1000,
                         coverage={name: dict(since=999, through=1000, paused=True, complete=True)
                                   for name in NAMES[:-1]}, policy_absent=True, pending=[], uncertain=[],
                         last_expiry=dict(assertions=1020, sessions=1050, providers=1500)))
        self.assertEqual(self.signatures, [b"writer-2059/isolation\0" + service.canonical(row)])

    def test_attended_restore(self):
        self.assertEqual(len(self.host.execute()), 64)
        self.assertEqual(self.host.calls, ["auth_url", "poll", TARGET.split("/")[-1], "revoke-self"])
        self.assertGreater(self.host.clock, 1500)

    def test_every_missing_source_blocks_real_service_before_login(self):
        for name in NAMES:
            with self.subTest(name=name):
                self.change = lambda rows: rows.pop(name)
                self.host.audit = collector.Collector(**self.inputs).audit
                with self.assertRaises(RuntimeError):
                    self.host.execute()
                self.assertFalse(self.signatures or self.host.calls or list(self.host.root.iterdir()))

    def test_signed_incomplete_or_mismatched_evidence(self):
        for name, fields in (
            ("github", dict(paused=1)), ("issuer", dict(complete=False)),
            ("inspector", dict(cumulative=False)), ("requester", dict(interruptions=[999])),
            ("publisher", dict(pending=["job"])), ("cleanup", dict(uncertain=["job"])),
            ("verifier", dict(last_expiry=dict(sessions=False, assertions=0, providers=0))),
            ("openbao", dict(policy_absent=False)), ("openbao", dict(policy="other")),
            ("issuer", dict(source="github")), ("issuer", dict(since=998)),
            ("github", dict(as_of=999)), ("github", dict(collection=str(uuid4()))),
            ("github", dict(fence="e"*64)), ("github", dict(installation="e"*64)),
            ("github", dict(pause_id=str(uuid4()))), ("github", dict(nonce=str(uuid4()))),
            ("issuer", dict(extra=True)), ("issuer", dict(last_expiry={})),
        ):
            with self.subTest(source=name, fields=fields), self.assertRaises(RuntimeError):
                self.change = lambda rows: rows[name].update(fields)
                self.sample(collector.Collector(**self.inputs))
        self.assertFalse(self.signatures)

    def test_no_extra_source_or_shared_key(self):
        self.change = lambda rows: rows.update(other=rows["issuer"])
        with self.assertRaises(RuntimeError):
            self.sample(self.collector)
        pins = self.inputs["pins"]
        for key in (pins["issuer"], self.inputs["audit_key"]):
            with self.assertRaises(RuntimeError):
                collector.Collector(**(self.inputs | dict(pins=pins | dict(github=key))))

    def test_duplicate_and_replayed_collection(self):
        def duplicate(challenge):
            rows = self.collect(challenge)
            return rows + rows[:1]

        with self.assertRaises(RuntimeError):
            self.sample(collector.Collector(**(self.inputs | dict(collect=duplicate))))
        cache = []
        def replay(challenge):
            if not cache:
                cache.extend(self.collect(challenge))
            return cache

        instance = collector.Collector(**(self.inputs | dict(collect=replay)))
        nonce = str(uuid4())
        instance.audit(self.host.pin, nonce, self.host.identity)
        with self.assertRaises(RuntimeError):
            instance.audit(self.host.pin, nonce, self.host.identity)
        self.assertEqual(len(self.signatures), 1)

    def test_mistargeted_request_never_collects(self):
        def forbidden(_):
            self.fail("unexpected collection")

        for pin, fence in (("e"*64, self.host.identity), (self.host.pin, "e"*64)):
            instance = collector.Collector(**(self.inputs | dict(collect=forbidden)))
            with self.assertRaises(RuntimeError):
                instance.audit(pin, str(uuid4()), fence)

    def test_late_signature_not_returned(self):
        def delayed(data):
            self.host.sleep(6)
            return self.sign(data)

        instance = collector.Collector(**(self.inputs | dict(sign=delayed)))
        with self.assertRaises(RuntimeError):
            self.sample(instance)
        self.assertTrue(instance.failed)

    def test_source_and_aggregate_signature(self):
        original = self.keys["issuer"]
        self.keys["issuer"] = self.keys["github"]
        with self.assertRaises(InvalidSignature):
            self.sample(self.collector)
        self.assertFalse(self.signatures)
        self.keys["issuer"] = original
        with self.assertRaises(InvalidSignature):
            self.sample(collector.Collector(**(self.inputs | dict(sign=original.sign))))

    def test_hidden_expiry_change_stops_pause(self):
        self.sample(self.collector)
        self.change = lambda rows: rows["requester"]["last_expiry"].update(providers=1200)
        with self.assertRaises(RuntimeError):
            self.sample(self.collector)
        self.change = lambda rows: None
        with self.assertRaises(RuntimeError):
            self.sample(self.collector)
        self.assertEqual(len(self.signatures), 1)

    def test_lost_channel_during_login(self):
        def change(rows):
            if "poll" in self.host.calls:
                rows.pop("inspector")
        self.change = change
        with self.assertRaises(RuntimeError):
            self.host.execute()
        self.assertIsNone(self.host.policy)
        self.assertEqual(self.host.calls, ["auth_url", "poll", "revoke-self"])

    def test_late_evidence_never_signed(self):
        self.change = lambda rows: self.host.sleep(6)
        with self.assertRaises(RuntimeError):
            self.sample(self.collector)
        self.assertFalse(self.signatures)


if __name__ == "__main__":
    unittest.main()
