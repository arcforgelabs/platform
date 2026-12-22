"""Offline integration with the first-credit coordinator. No network or provider keys."""
import hashlib
import hmac
import json
import unittest
from unittest.mock import Mock, patch

import test_openai_provisioning as fixture
import openai_provisioning as p
from router_runtime import Runtime, canonical


def sign(data):
    return canonical(data), hmac.digest(b"synthetic-only", canonical(data).encode(), hashlib.sha256)


def verify(envelope, expected="usage"):
    raw, proof = envelope
    doc = json.loads(raw)
    p.require(hmac.compare_digest(proof, sign(doc)[1]) and doc["nonce"] == expected)
    return doc


class Edge:
    revision = 0
    frozen = False
    fallback = False
    job = None
    lost = False
    replaces = 0

    def freeze_and_drain(self, account, epoch):
        self.frozen = True
        self.epoch = epoch

    def read(self, account, nonce):
        return sign(dict(account=account, provider="openai", revision=self.revision, nonce=nonce,
                         frozen=self.frozen, drained=True, fallback=self.fallback, freezeId=self.epoch,
                         legacyVerified=self.job is None, binding=self.job,
                         exclusive=True, identityVerified=True))

    def replace(self, job, value, *, expected_revision, freeze_id):
        p.require(freeze_id == self.epoch)
        p.require(self.revision == expected_revision and self.frozen and p.valid_key(value))
        self.revision += 1
        self.replaces += 1
        self.job = job
        if self.lost:
            raise TimeoutError()


class Integration(unittest.TestCase):
    def setUp(self):
        self.f = fixture.Provisioning("test_rotate_and_replay")
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.s, self.a, self.edge = self.f.s, self.f.account, Edge()
        self.path = p.STATE / "runtime.sqlite"
        self.allowed = True
        self.restart()
        self.addCleanup(lambda: self.runtime.close())

    def restart(self):
        if hasattr(self, "runtime"):
            self.runtime.close()
        self.runtime = Runtime(self.path, self.edge, verify, lambda j, r: self.allowed,
                               lambda j, r, w: self.allowed and w["policy"] == "box_one", verify)
        for name in ("freeze_and_drain", "frozen_and_drained", "attested_revision",
                     "installed_exclusively", "replace_exclusively"):
            setattr(self.s, name, getattr(self.runtime, name))

    def enroll(self):
        job = p.first_credit(self.s, self.a)
        self.edge.frozen = False
        self.runtime.confirm_resume(job, 1)
        return job

    def journal(self, *args):
        with self.runtime._write():
            self.runtime._journal_locked(*args)
            # Simulate the successful wallet claim in isolated runtime tests.
            self.runtime.db.execute("INSERT INTO claims VALUES(?,?)",
                                    (args[2]["reservationId"], self.runtime._row(args[0]["account"])["epoch"]))

    def hold(self, job):
        return {**{k: job[k] for k in ("account", "customer", "contract", "grantId")},
                "policy": "box_one", "resource": "box1", "reservationId": "hold1",
                "requestId": "request1", "verified": True, "held": True, "model": "model.1",
                "reservedAt": 86400000, "ceilingMicros": 247}

    def event(self, job):
        return dict({k: v for k, v in job.items() if k not in ("provider", "secretRef")},
                    nonce="usage", supplier="openai", revision=1, requestId="request1",
                    reservationId="hold1", policy="box_one", resource="box1", at=86400000,
                    ceilingMicros=247, model="model.1", generationId="generation1",
                    input=8, output=4, cached=3)

    def test_enroll_usage_rotation_and_history(self):
        first = self.enroll()
        hold = self.hold(first)
        self.journal(first, 1, hold)
        with self.assertRaises(p.Held):
            self.runtime.usage_day(first["project"], "key1", 86400000)
        event = self.event(first)
        self.assertTrue(self.runtime.record_usage(sign(event)))
        self.restart()
        self.assertFalse(self.runtime.record_usage(sign(event)))
        with self.assertRaises(p.Held):
            self.journal(first, 1, hold)
        second = p.first_credit(self.s, self.a, rotate_from="key1")
        self.restart()
        self.assertEqual(p.first_credit(self.s, self.a), second)
        self.assertEqual(self.edge.replaces, 2)
        self.assertTrue(self.runtime.frozen_and_drained(self.a))
        self.assertEqual(self.runtime.usage_day(first["project"], "key1", 0), [])
        event.pop("nonce")
        self.assertEqual(self.runtime.usage_day(first["project"], "key1", 86400000), [event])
        self.assertEqual(self.runtime.usage_day(first["project"], "key2", 86400000), [])
        self.edge.frozen = False
        self.runtime.confirm_resume(second, 2)
        with self.assertRaises(p.Held):
            self.journal(first, 1, hold)

    def test_lost_replacement_ack_survives_restart_without_reissue(self):
        self.edge.lost = True
        with self.assertRaises(p.Held):
            p.first_credit(self.s, self.a)
        self.restart()
        with self.assertRaises(p.Held):
            p.first_credit(self.s, self.a)
        self.assertEqual(self.edge.replaces, 1)
        with self.assertRaises(p.Held):
            self.runtime.confirm_resume(self.edge.job, 1)

    def test_freeze_commits_before_remote_failure(self):
        first = self.enroll()
        with patch.object(self.edge, "freeze_and_drain", side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                self.runtime.freeze_and_drain(self.a)
        self.restart()
        with self.assertRaises(p.Held):
            self.journal(first, 1, self.hold(first))
        with self.assertRaises(p.Held):
            self.runtime.confirm_resume(first, 1)

    def test_unresolved_call_blocks_rotation_until_matched(self):
        first = self.enroll()
        self.journal(first, 1, self.hold(first))
        with self.assertRaises(p.Held):
            p.first_credit(self.s, self.a, rotate_from="key1")
        self.restart()
        self.assertEqual(self.edge.replaces, 1)
        self.assertTrue(self.runtime.record_usage(sign(self.event(first))))
        self.assertTrue(self.runtime.frozen_and_drained(self.a))

    def test_payer_eligibility_receipt_replay_and_fallback(self):
        job = self.enroll()
        hold = self.hold(job)
        for change in (dict(customer="other"), dict(policy="other"), dict(held=False),
                       dict(ceilingMicros=100001)):
            with self.assertRaises(p.Held):
                self.journal(job, 1, {**hold, **change})
        old = self.edge.read(self.a, "stale")
        with patch.object(self.edge, "read", return_value=old), self.assertRaises(p.Held):
            self.journal(job, 1, hold)
        self.edge.fallback = True
        with self.assertRaises(p.Held):
            self.journal(job, 1, hold)
        self.edge.fallback = False
        self.allowed = False
        with self.assertRaises(p.Held):
            self.journal(job, 1, hold)

    def test_closed_day_requires_unique_owner_and_exact_period(self):
        job = self.enroll()
        self.journal(job, 1, self.hold(job))
        self.runtime.record_usage(sign(self.event(job)))
        mapping, inventory = Mock(), object()
        match = mapping.resolve.return_value
        match.customer, match.contract = job["customer"], job["contract"]
        match.grant_id = job["grantId"]
        match.ownership_evidence, match.payer_evidence = "owner", "payer"

        def export(now):
            return self.runtime.attributed_day(job["project"], "key1", 86400000, now, mapping, inventory)

        with self.assertRaises(p.Held):
            export(172799999)
        self.assertEqual(export(172800000)["payerEvidence"], "payer")
        mapping.Resource.assert_called_once_with("openai", job["project"], "api_key", "key1")
        mapping.Period.assert_called_once_with(86400, 172800)
        mapping.resolve.assert_called_once_with(self.a, mapping.Resource.return_value,
                                                mapping.Period.return_value, inventory)
        match.grant_id = "wrong-grant"
        with self.assertRaises(p.Held):
            export(172800000)
        match.grant_id = job["grantId"]
        match.customer = "foreign"
        with self.assertRaises(p.Held):
            export(172800000)
        mapping.resolve.return_value = None
        with self.assertRaises(p.Held):
            export(172800000)

    def test_key_drift_and_bad_signature_hold(self):
        job = self.enroll()
        self.edge.job = dict(job, keyRef="other")
        with self.assertRaises(p.Held):
            self.journal(job, 1, self.hold(job))
        self.edge.job = job
        self.journal(job, 1, self.hold(job))
        raw, _ = sign(self.event(job))
        with self.assertRaises(p.Held):
            self.runtime.record_usage((raw, b"invalid"))

    def test_second_freeze_invalidates_pending_replace_even_at_same_revision(self):
        first = self.enroll()
        original = self.edge.replace

        def race(*args, **kwargs):
            self.runtime.freeze_and_drain(self.a)
            return original(*args, **kwargs)

        with patch.object(self.edge, "replace", side_effect=race):
            with self.assertRaises(p.Held):
                p.first_credit(self.s, self.a, rotate_from=first["keyRef"])
        self.restart()
        self.assertEqual(self.edge.replaces, 1)
        self.assertEqual(self.edge.revision, 1)
        self.s.retire_prior.assert_not_called()
        with self.assertRaises(p.Held):
            self.runtime.confirm_resume(first, 1)

    def test_request_id_never_moves_between_payers(self):
        first = self.enroll()
        self.journal(first, 1, self.hold(first))
        other = dict(first, account="c00002", customer="other", contract="contract2", grantId="grant2",
                     purchase="purchase2", serviceAccountId="otherService", keyRef="key2",
                     secretRef="prod/openai/c00002/v1")
        self.edge = Edge()
        self.restart()
        self.runtime.freeze_and_drain(other["account"])
        self.runtime.replace_exclusively(other, "sk-" + "proj-" + "x"*24, expected_revision=0)
        self.edge.frozen = False
        self.runtime.confirm_resume(other, 1)
        second = dict(self.hold(other), reservationId="second")
        with self.assertRaises(p.Held):
            self.journal(other, 1, second)
        self.journal(other, 1, dict(second, requestId="request2"))

    def test_mismatched_usage_rejected(self):
        first = self.enroll()
        self.journal(first, 1, self.hold(first))
        event = self.event(first)
        for change in (dict(account="c00002"), dict(customer="other"), dict(keyRef="other"),
                       dict(cached=10), dict(revision=True), dict(at=86400001)):
            with self.assertRaises(p.Held):
                self.runtime.record_usage(sign({**event, **change}))
        self.assertTrue(self.runtime.record_usage(sign(event)))
        with self.assertRaises(p.Held):
            self.runtime.record_usage(sign(dict(event, output=7)))


if __name__ == "__main__":
    unittest.main()
