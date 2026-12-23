"""Offline only. No account, installed keys, or transport."""
from pathlib import Path
import json
import time
import types
import unittest
from unittest.mock import Mock, patch

import stage_linode as leases
import stage_linode_port as issuer
import stage_link as link
import stage_native as native

NS = types.SimpleNamespace


class Case(unittest.TestCase):
    def setUp(self):
        here = Path(__file__).resolve()
        source = here.parents[2] / "scripts/linode/mint-token"
        if not source.is_file():
            source = here.with_name("mint-token")
        src = source.read_bytes()
        self.assertEqual(native.digest(src), leases.MINT_SHA256)
        self.mint = types.ModuleType("offline")
        self.mint.__file__ = str(source)
        exec(compile(src, "mint-token", "exec"), self.mint.__dict__)
        self.rows, self.ops = [], []
        self.after, self.extra, self.lost = 401, False, False
        self.guard = Mock(end=int(time.time())+1100)
        for op in ("reserve", "claim_issue", "current", "record", "claim_delete", "verify_absence"):
            getattr(self.guard, op).return_value = True
        site = NS(account="b"*64, reserve=self.reserve)
        o = self.o = object.__new__(link.Link)
        o.pins = NS(source="c"*40, bundle="d"*64, device="e"*64)
        o.attempt = link.owner.Attempt(o.source, o.bundle, "fixture", "fixture", "b"*64)
        o.authority = NS(window=NS(end=self.guard.end), limit=time.monotonic()+1100,
                         issuer=object(), fence=object())
        o.journal, o.retirement, o.custody = NS(records={}), object(), object()
        o.binding, o.claimed, o.consumed, o.completed, o.plan = "a"*64, True, False, False, None
        o.end, o.limit, o.issued = int(time.time())+120, time.monotonic()+120, int(time.time())
        o.journal.reader_end = o.reader_end = o.issued+1050
        o._check, o._live = Mock(), Mock()
        self.quote = dict(account=site.account, currency="USD", hourly=1, monthly_cap=2,
                          hourly_tax=0, monthly_tax=0, one_time=0, one_time_tax=0, valid_until=o.end)
        o.policy = link.Spend(site.account, link.purchase_key.KEY, NS(quote=lambda receipt: self.quote),
                              object(), NS(local=object(), reader=NS(fd=11, owner=o, saved=b"sealed")))
        for p in (patch.object(leases,"INSTALLATION",site), patch.object(link,"SPEND",o.policy),
                  patch.object(native,"INSTALLATION",o), patch.object(native,"sealed",return_value=b"sealed"),
                  patch.object(link.purchase_key,"verify",return_value=True), patch.object(issuer,"HTTPSConnection"),
                  patch.object(issuer.os.path,"samestat",return_value=True)):
            p.start()
            self.addCleanup(p.stop)
        issuer.HTTPSConnection.return_value.getresponse.side_effect = lambda: NS(status=200 if self.rows else self.after)
        self.client = o.policy.executor.linode = leases.Leases()

    def reserve(self, pin, account, binding, phase, request, approval):
        self.assertEqual(pin, leases.MINT_SHA256)
        api = object.__new__(self.mint.Api)
        api.curl = "/usr/bin/curl"
        api.request = self.request
        self.port = issuer.Port(self.mint, api, self.guard, binding, phase, request, approval)
        return self.port

    def request(self, method, path, body=None):
        if method == "GET":
            return dict(results=len(self.rows), page=1, pages=1, data=self.rows)
        self.ops.append(method)
        if method == "POST":
            self.assertFalse(self.rows)
            if self.lost:
                raise TimeoutError
            self.rows.append(dict(body, id=len(self.ops)))
            if self.extra:
                self.rows[0]["scopes"] += " images:read_only"
            return dict(self.rows[0], token=str(len(self.ops))*48)
        self.assertEqual((method, path), ("DELETE", "profile/tokens/"+str(self.rows[0]["id"])))
        self.rows.clear()
        return {}

    def planned(self):
        o = self.o
        with self.client.plan_once():
            self.assertEqual(self.rows[0]["scopes"], "firewall:read_only linodes:read_only")
            o.plan = native.digest(b"sealed")
        self.assertFalse(self.rows)
        o.consumed = True
        o.quote = dict(self.quote)
        receipt = link._public(o.source,o.bundle,o.binding,o.plan)
        o.proof = o._message(receipt, o.quote, "a"*64), b"fixture"
        o.approved = native.digest(b"".join(o.proof))
        claim = dict(vars(o.attempt), binding=o.binding, approval=o.approved, saved_plan_sha256=o.plan)
        o.journal.records["spend-claimed"] = (19, json.dumps(claim, sort_keys=True).encode("ascii"))
        return 11, receipt, o.proof, o.end

    def test_misbound_claim(self):
        order = self.planned()
        self.o.journal.records["spend-claimed"] = (19, b"{}")
        with self.assertRaises(RuntimeError), self.client.apply_once(*order):
            self.fail()
        self.assertEqual(self.ops, ["POST", "DELETE"])

    def test_float_deadline(self):
        self.o.authority.window.end = float(self.guard.end)
        with self.assertRaises(RuntimeError), self.client.plan_once():
            self.fail()
        self.assertFalse(self.ops)

    def test_lost_delete(self):
        original = self.request
        def lost(method, *args):
            result = original(method, *args)
            if method == "DELETE":
                raise TimeoutError
            return result
        self.request = lost
        with self.assertRaises(TimeoutError), self.client.plan_once():
            pass
        self.assertEqual(self.ops, ["POST", "DELETE"])
        self.guard.verify_absence.assert_called_once_with(1)
        self.guard.hold.assert_called_once()
        self.assertFalse(self.client.ready)

    def test_lost_record_reply(self):
        self.guard.record.side_effect = TimeoutError
        with self.assertRaises(TimeoutError), self.client.plan_once():
            self.fail()
        self.assertEqual(self.ops, ["POST", "DELETE"])
        self.guard.verify_absence.assert_called_once_with(1)
        self.guard.hold.assert_called_once()

    def test_two(self):
        order = self.planned()
        with self.client.apply_once(*order):
            self.assertEqual(self.rows[0]["scopes"], "firewall:read_write linodes:read_write")
        self.assertEqual(self.ops, ["POST","DELETE"]*2)
        with self.assertRaises(RuntimeError), self.client.apply_once(*order):
            self.fail()

    def test_quote_drift(self):
        order = self.planned()
        self.quote["hourly"] += 1
        with self.assertRaises(RuntimeError), self.client.apply_once(*order):
            self.fail()
        self.assertEqual(self.ops, ["POST", "DELETE"])

    def test_signature(self):
        order = self.planned()
        link.purchase_key.verify.return_value = False
        with self.assertRaises(RuntimeError), self.client.apply_once(*order):
            self.fail()
        self.assertEqual(self.ops, ["POST", "DELETE"])

    def test_uncertain_post(self):
        self.lost = True
        with self.assertRaises(TimeoutError), self.client.plan_once():
            self.fail()
        self.guard.hold.assert_called_once()
        with self.assertRaises(RuntimeError), self.client.plan_once():
            self.fail()
        self.assertEqual(self.ops, ["POST"])

    def test_bad_scope(self):
        self.extra = True
        with self.assertRaises(RuntimeError), self.client.plan_once():
            self.fail()
        self.assertEqual(self.ops, ["POST","DELETE"])

    def test_disconnect(self):
        with self.assertRaises(KeyboardInterrupt), self.client.plan_once():
            raise KeyboardInterrupt
        self.assertEqual(self.ops, ["POST","DELETE"])
        self.assertFalse(self.client.ready)

    def test_denial(self):
        self.after = 503
        with self.assertRaises(RuntimeError), self.client.plan_once():
            pass
        self.guard.hold.assert_called_once()
        self.assertFalse(self.client.ready)


if __name__ == "__main__":
    unittest.main()
