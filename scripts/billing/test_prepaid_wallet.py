"""Disposable integration tests. No remote reader, secret or provider."""
from concurrent.futures import ThreadPoolExecutor
import unittest

import credit_coverage
import credit_signals
import payer_mapping as m
import test_router_runtime as router
import test_openai_reconciliation as billing
from openai_provisioning import Held
from prepaid_wallet import Wallet, Insufficient

AT = 86400000


class Admission(unittest.TestCase):
    def setUp(self):
        self.f = router.Integration("test_enroll_usage_rotation_and_history")
        self.b = billing.Evidence("test_grant_and_replay")
        for case in (self.f, self.b):
            self.addCleanup(case.doCleanups)
            case.setUp()
        self.job = self.f.enroll()
        self.b.payment.update(expires=AT+1000)
        self.g = self.b.grant
        self.g.update(remaining=100, reflectedIds=[], expires=AT+1000)
        self.r = self.b.s
        span = m.Period(0, 86401)
        resource = m.Resource("openai", self.job["project"], "api_key", "key1")
        ownership = m.Ownership(self.f.a, resource, span, "installed", True)
        self.infra = {k: self.job[k] for k in ("account", "customer", "contract", "grantId", "purchase")}
        self.infra["tenant"] = "tenant"
        resources = tuple(m.Ownership(self.f.a, m.Resource(provider, "tenant", kind, "box1"),
                                      span, kind, True) for provider, kind in (
            ("vultr", "instance"), ("cloudflare", "r2_bucket"), ("cloudflare", "access_seat")))
        self.r.inventory.return_value = m.Inventory(span, (ownership,) + resources, self.b.inventory(86401).payers, True)
        self.r.resource_active.return_value = True
        self.r.metronome.side_effect = lambda *args, service: dict(self.g, service=service)
        self.r.now_ms.return_value = AT
        self.r.claim_verified.return_value = self.r.quote_verified.return_value = self.r.final_verified.return_value = True
        self.r.authenticate.side_effect = lambda e: e
        self.w = Wallet(self.f.runtime, self.r)
        self.cost = dict(reservationId="hold1", sourceId="generation1", evidence="final",
                         amountE8=60, micros=200)

    def quote(self, i=1, service="ai", maximum=100):
        return dict(service=service, requestId=f"request{i}", reservationId=f"hold{i}",
                    resource="box1", policy="box_one", priceId="price", maximumE8=maximum,
                    reservedAt=AT, expires=AT+500, ceilingMicros=247 if service == "ai" else 0,
                    model="model.1")

    def reserve(self, *args, **changes):
        q = dict(self.quote(*args), **changes)
        return self.w.reserve(self.job if q["service"] == "ai" else self.infra, 1, q)

    def test_infrastructure_without_an_ai_identity(self):
        inv = self.r.inventory.return_value
        self.r.inventory.return_value = m.Inventory(inv.coverage, inv.ownership[1:], inv.payers, True)
        self.r.active_version.return_value = False
        self.reserve(1, "compute", 25)
        self.assertEqual(self.w.available_e8(self.infra, 1, "storage", "box1"), 75)
        self.assertRaises(Held, self.reserve, 2, "ai", 1)
        self.assertRaises(Held, self.reserve, 2, "access", 1, resource="other")
        self.assertRaises(Held, self.w.available_e8, dict(self.infra, tenant="other"), 1, "compute", "box1")
        self.r.resource_active.return_value = False
        self.assertRaises(Held, self.reserve, 2, "compute", 1)
        self.r.resource_active.return_value = True
        self.r.metronome.side_effect = None  # AI-only eligibility
        self.assertRaises(Held, self.reserve, 2, "storage", 1)
        self.assertRaises(Held, self.w.available_e8, self.infra, 1, "access", "box1")

    def test_exact_replay_after_restart_and_shared_pool(self):
        for i, service in enumerate(("ai", "access", "storage", "compute"), 1):
            self.assertEqual(self.reserve(i, service, 25), f"hold{i}")
        self.f.restart()
        self.w = Wallet(self.f.runtime, self.r)
        self.assertRaises(Held, self.reserve, 1, "ai", 25)
        self.assertRaises(Held, self.reserve, 1, "storage", 1)
        self.assertRaises(Insufficient, self.reserve, 5, "compute", 1)
        self.assertEqual(self.w.db.execute("SELECT count(*) FROM calls").fetchone()[0], 1)

    def test_no_spend_on_uncertainty_or_rollback(self):
        self.f.allowed = False
        self.assertRaises(Held, self.reserve)
        self.f.allowed = True
        self.r.now_ms.return_value = AT+500
        self.assertRaises(Held, self.reserve)
        self.r.now_ms.return_value = AT
        self.g["grantId"] = "other"
        self.assertRaises(Held, self.reserve)
        self.g["grantId"] = "grant"
        self.f.edge.fallback = True
        self.assertRaises(Held, self.reserve)
        self.f.edge.fallback = False
        self.assertEqual(self.w.db.execute("SELECT count(*) FROM holds").fetchone()[0], 0)
        self.assertEqual(self.w.db.execute("SELECT count(*) FROM calls").fetchone()[0], 0)
        self.reserve()

    def test_cap_includes_open_holds(self):
        self.reserve(1, "ai", 50, ceilingMicros=100000)
        self.assertRaises(Insufficient, self.reserve, 2, "ai", 1, policy="different")
        self.reserve(3, "access", 50)

    def test_evidence_and_exact_ack(self):
        self.reserve()
        self.assertEqual(self.w.available_e8(self.infra, 1, "storage", "box1"), 0)
        self.assertRaises(Held, self.w.settle, self.cost)
        self.assertRaises(Held, self.f.runtime.record_usage, router.sign(self.f.event(self.job)))
        self.assertRaises(Held, self.f.runtime.usage_day, self.job["project"], "key1", AT)
        self.w.claim_ai(self.job, 1, self.quote())
        self.f.runtime.record_usage(router.sign(self.f.event(self.job)))
        self.assertRaises(Held, self.w.settle, dict(self.cost, sourceId="another"))
        self.assertRaises(Held, self.w.settle, dict(self.cost, amountE8=101))
        self.assertTrue(self.w.settle(self.cost))
        self.assertEqual(self.w.available_e8(self.job, 1, "ai"), 40)
        self.assertFalse(self.w.settle(self.cost))
        self.assertRaises(Held, self.w.settle, dict(self.cost, amountE8=20))
        self.assertRaises(Insufficient, self.reserve, 2, "compute", 41)
        self.g.update(remaining=40, observedAt=1001, evidence="next")
        self.assertRaises(Held, self.reserve, 2, "compute", 40)
        self.g["reflectedIds"] = ["unknown"]
        self.assertRaises(Held, self.reserve, 2, "compute", 40)
        self.g["reflectedIds"] = ["hold1"]
        self.assertEqual(self.w.available_e8(self.infra, 1, "compute", "box1"), 40)
        self.reserve(2, "compute", 40)
        self.g["reflectedIds"] = []
        self.assertRaises(Held, self.reserve, 3)
        self.g["reflectedIds"] = ["hold1"]
        self.assertRaises(Insufficient, self.reserve, 3, "storage", 1)

        self.assertEqual(self.events(), ["depleted", "restored", "depleted"])

    def events(self):
        return [r[0] for r in self.w.db.execute(
            "SELECT kind FROM credit_events WHERE account=? ORDER BY seq", (self.job["account"],))]

    def test_exhaustion(self):
        self.g.update(remaining=0, expires=AT+500)
        account = self.job["account"]
        self.assertEqual(credit_signals.statuses(self.w), {account: "unknown"})
        self.assertRaises(Insufficient, self.reserve)
        self.f.restart()
        self.w = Wallet(self.f.runtime, self.r)
        self.assertRaises(Insufficient, self.reserve)
        self.assertEqual(self.events(), ["depleted"])
        self.assertEqual(credit_signals.statuses(self.w), {account: "depleted"})
        self.r.eligible_accounts.return_value = dict(accounts=(account,), observed=AT, expires=AT+900, complete=True)
        report = credit_coverage.coverage(self.w.db, self.r, self.r)
        self.assertEqual((report["eligible"], report["low"], report["depleted"], report["unknown"]), (1, 1, 1, 0))
        self.r.now_ms.return_value = AT + 500
        self.assertEqual(credit_signals.statuses(self.w), {account: "unknown"})
        report = credit_coverage.coverage(self.w.db, self.r, self.r)
        self.assertEqual((report["low"], report["depleted"], report["unknown"]), (0, 0, 1))
        self.assertRaises(Held, self.reserve)
        self.assertEqual(self.events(), ["depleted"])
        self.assertEqual(self.low_history(), [(0, 1)])
        for table in ("holds", "claims", "calls", "prepaid_outbox"):
            self.assertEqual(self.w.db.execute("SELECT count(*) FROM " + table).fetchone()[0], 0)

    def test_credit_history_and_payer_isolation(self):
        account = self.job["account"]
        self.assertEqual(self.w.available_e8(self.job, 1, "ai"), 100)
        self.assertRaises(Insufficient, self.reserve, 1, "storage", 101)
        self.assertEqual(self.events(), ["available"])
        self.reserve()
        self.assertTrue(self.w.cancel_ai(self.job, 1, self.quote()))
        self.assertFalse(self.w.cancel_ai(self.job, 1, self.quote()))
        self.reserve(2, "compute")
        self.assertEqual(self.events(), ["available", "depleted", "restored", "depleted"])
        inv = self.r.inventory.return_value
        for grant, expected in (("othergrant", "depleted"), ("grant", "unknown")):
            other = m.Payer("c00002", "customer2", "contract2", grant, inv.coverage, "proof", True)
            self.r.inventory.return_value = m.Inventory(inv.coverage, inv.ownership, inv.payers + (other,), True)
            self.assertEqual(credit_signals.statuses(self.w), {account: expected, "c00002": "unknown"})

        retired = m.Payer("c00002", "customer2", "contract2", "grant", m.Period(0, 1), "proof", True)
        self.r.inventory.return_value = m.Inventory(inv.coverage, inv.ownership, inv.payers + (retired,), True)
        self.assertEqual(credit_signals.statuses(self.w), {account: "unknown"})

    def low_history(self):
        return [tuple(r) for r in self.w.db.execute(
            "SELECT usable,low FROM low_credit_events WHERE account=? ORDER BY seq", (self.job["account"],))]

    def test_exact_five_dollars_and_reentry(self):
        account = self.job["account"]
        self.assertIsNone(credit_signals.signals(self.w)[account])
        self.g.update(remaining=500_000_001)
        self.w.available_e8(self.job, 1, "ai")
        self.assertEqual(credit_signals.signals(self.w)[account], dict(low=False, depleted=False))
        self.assertEqual(self.low_history(), [])
        self.reserve(1, "ai", 1)
        self.assertEqual(credit_signals.signals(self.w)[account], dict(low=True, depleted=False))
        self.f.restart()
        self.w = Wallet(self.f.runtime, self.r)
        self.w.available_e8(self.job, 1, "ai")
        self.assertTrue(self.w.cancel_ai(self.job, 1, self.quote(maximum=1)))
        self.assertEqual(credit_signals.signals(self.w)[account], dict(low=False, depleted=False))
        self.reserve(2, "compute", 2)
        self.reserve(3, "storage", 499_999_999)
        self.assertEqual(credit_signals.signals(self.w)[account], dict(low=True, depleted=True))
        self.assertEqual(self.low_history(), [(500_000_000, 1), (500_000_001, 0), (499_999_999, 1)])
        self.assertEqual(self.events(), ["available", "depleted"])

    def test_upgrade_seeds_low_once_from_existing_zero(self):
        self.g.update(remaining=0)
        self.w.available_e8(self.job, 1, "ai")
        self.w.db.execute("DROP TABLE low_credit_events")
        self.f.restart()
        self.w = Wallet(self.f.runtime, self.r)
        self.assertEqual(self.low_history(), [])
        for _ in range(2):
            self.w.available_e8(self.job, 1, "ai")
        self.assertEqual(self.low_history(), [(0, 1)])
        self.assertEqual(self.events(), ["depleted"])

    def test_direct_to_zero_and_expiry(self):
        self.g.update(remaining=600_000_000, expires=AT+500)
        self.w.available_e8(self.job, 1, "ai")
        self.reserve(1, "compute", 600_000_000)
        self.assertEqual(self.events(), ["available", "depleted"])
        self.assertEqual(self.low_history(), [(0, 1)])
        self.r.now_ms.return_value = AT+500
        self.assertIsNone(credit_signals.signals(self.w)[self.job["account"]])
        self.assertEqual(self.low_history(), [(0, 1)])

    def test_two_active_payers(self):
        self.reserve()
        inv = self.r.inventory.return_value
        resource = m.Resource("vultr", "tenant2", "instance", "box2")
        owner = m.Ownership("c00002", resource, inv.coverage, "ownership", True)
        payer = m.Payer("c00002", "customer2", "contract2", "grant2", inv.coverage, "payer", True)
        self.r.inventory.return_value = m.Inventory(inv.coverage, inv.ownership + (owner,), inv.payers + (payer,), True)
        binding = dict(account="c00002", customer="customer2", contract="contract2",
                       grantId="grant2", purchase="purchase2")
        self.b.payment.update(binding)
        self.g.update(binding, alias="c00002", remaining=500_000_001)
        self.assertEqual(self.w.available_e8(dict(binding, tenant="tenant2"), 1, "compute", "box2"), 500_000_001)
        self.assertEqual(credit_signals.signals(self.w), {
            self.job["account"]: dict(low=True, depleted=True), "c00002": dict(low=False, depleted=False)})
        self.assertEqual(credit_signals.statuses(self.w), {self.job["account"]: "depleted", "c00002": "available"})
        self.assertEqual(self.events(), ["depleted"])

    def test_expired_dirty_grant_waits_for_fresh_checkpoint(self):
        self.g.update(expires=AT+500)
        self.reserve()
        self.r.now_ms.return_value = AT+500
        self.assertTrue(self.w.cancel_ai(self.job, 1, self.quote()))
        self.assertIsNone(self.w.db.execute("SELECT 1 FROM credit_dirty").fetchone())
        self.assertEqual(credit_signals.statuses(self.w), {self.job["account"]: "unknown"})
        self.assertEqual(self.events(), ["depleted"])
        self.g.update(expires=AT+999, observedAt=AT+500, evidence="fresh")
        self.assertEqual(self.w.available_e8(self.job, 1, "ai"), 100)
        self.assertEqual(self.events(), ["depleted", "restored"])

    def test_no_signal_on_rollback_or_uncertain_time(self):
        self.f.allowed = False
        self.assertRaises(Held, self.reserve)
        self.assertEqual(self.events(), [])
        self.f.allowed = True
        self.reserve()
        self.r.authoritative_time.return_value = False
        self.assertTrue(self.w.cancel_ai(self.job, 1, self.quote()))
        self.assertEqual(self.events(), ["depleted"])
        self.r.authoritative_time.return_value = True
        self.assertEqual(credit_signals.statuses(self.w), {self.job["account"]: "unknown"})
        self.assertEqual(self.w.available_e8(self.job, 1, "ai"), 100)
        self.assertEqual(self.events(), ["depleted", "restored"])

    def test_cancel_before_claim_restores_funds_and_cap_once(self):
        q = dict(self.quote(), ceilingMicros=100000)
        self.w.reserve(self.job, 1, q)
        self.assertRaises(Held, self.w.cancel_ai, self.job, 1, dict(q, maximumE8=99))
        self.assertRaises(Held, self.w.cancel_ai, dict(self.job, keyRef="wrong"), 1, q)
        self.assertTrue(self.w.cancel_ai(self.job, 1, q))
        self.f.restart()
        self.w = Wallet(self.f.runtime, self.r)
        self.assertFalse(self.w.cancel_ai(self.job, 1, q))
        self.assertRaises(Held, self.w.claim_ai, self.job, 1, q)
        self.assertRaises(Held, self.w.reserve, self.job, 1, q)
        self.assertEqual(self.f.runtime.usage_day(self.job["project"], "key1", AT), [])
        self.reserve(2, ceilingMicros=100000)
        self.assertRaises(Insufficient, self.reserve, 3, "compute", 1)

    def test_claimed_requires_terminal_proof_and_never_exports(self):
        self.reserve()
        q = self.quote()
        fence = self.w.claim_ai(self.job, 1, q)
        proof = dict(requestId="request1", reservationId="hold1", evidence="no_send")
        def release(e):
            return self.w.release_ai(self.job, 1, q, e)

        self.assertRaises(Held, self.w.cancel_ai, self.job, 1, q)
        self.r.no_charge_verified.return_value = False
        self.assertRaises(Held, release, proof)
        self.r.no_charge_verified.side_effect = TimeoutError
        self.assertRaises(Held, release, proof)
        self.assertRaises(Insufficient, self.reserve, 2, "storage", 1)
        self.r.no_charge_verified.side_effect = None
        self.r.no_charge_verified.return_value = True
        self.assertRaises(Held, release, dict(proof, requestId="other"))
        self.assertTrue(release(proof))
        self.r.no_charge_verified.assert_called_with({k: v for k, v in fence.items() if k != "expires"}, proof)
        self.assertFalse(release(proof))
        self.assertRaises(Held, release, dict(proof, evidence="different"))
        self.assertRaises(Held, self.f.runtime.record_usage, router.sign(self.f.event(self.job)))
        self.assertRaises(Held, self.w.settle, self.cost)
        self.assertEqual(self.f.runtime.usage_day(self.job["project"], "key1", AT), [])
        self.reserve(2, "compute", 100)
        self.f.runtime.freeze_and_drain(self.job["account"])

    def test_claim_and_cancel_cannot_both_win(self):
        self.reserve()

        def attempt(method):
            rt = router.Runtime(self.f.path, self.f.edge, router.verify, self.f.runtime.ready,
                                self.f.runtime.payer, self.f.runtime.verify_usage)
            try:
                return bool(method(Wallet(rt, self.r), self.job, 1, self.quote()))
            except Held:
                return False
            finally:
                rt.close()

        with ThreadPoolExecutor(2) as pool:
            claimed, cancelled = pool.map(attempt, (Wallet.claim_ai, Wallet.cancel_ai))
        self.assertNotEqual(claimed, cancelled)
        if claimed:
            self.assertRaises(Insufficient, self.reserve, 2, "storage", 1)
        else:
            self.reserve(2, "storage", 100)

    def test_observed_usage_requires_final_receipt_even_if_free(self):
        self.reserve()
        q = self.quote()
        self.w.claim_ai(self.job, 1, q)
        self.f.runtime.record_usage(router.sign(self.f.event(self.job)))
        self.r.no_charge_verified.return_value = True
        self.assertRaises(Held, self.w.release_ai, self.job, 1, q,
                          dict(requestId="request1", reservationId="hold1", evidence="none"))
        self.assertTrue(self.w.settle(dict(self.cost, amountE8=0, micros=0)))
        self.assertEqual(len(self.f.runtime.usage_day(self.job["project"], "key1", AT)), 1)
        self.reserve(2, "storage", 100)

    def test_racing_writers(self):
        def run(i):
            rt = router.Runtime(self.f.path, self.f.edge, router.verify, None, None, None)
            try:
                return Wallet(rt, self.r).reserve(self.infra, 1, self.quote(i, "compute", 60))
            except Insufficient:
                return None
            finally:
                rt.close()
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(bool(v) for v in pool.map(run, (1, 2))), 1)

    def test_one_claim_only_for_the_original_job(self):
        self.reserve()
        self.assertRaises(Held, self.w.claim_ai, self.job, 1, self.quote(1, "ai", 99))
        self.assertRaises(Held, self.w.claim_ai, self.job, 2, self.quote())
        self.f.edge.fallback = True
        self.assertRaises(Held, self.w.claim_ai, self.job, 1, self.quote())
        self.f.edge.fallback = False
        fence = self.w.claim_ai(self.job, 1, self.quote())
        self.assertEqual(fence["freezeId"], self.f.edge.epoch)
        self.assertNotIn("secretRef", fence)
        self.f.restart()
        wallet = Wallet(self.f.runtime, self.r)
        self.assertRaises(Held, wallet.claim_ai, self.job, 1, self.quote())

    def test_shared_console_publication(self):
        from dataclasses import replace
        from unittest.mock import Mock
        import shared_wallet as shared

        account = self.job["account"]
        pin = shared.Assignment(account, "11111111-1111-4111-8111-111111111111", self.job["customer"],
                                self.job["contract"], self.job["grantId"], self.job["purchase"])
        self.r.eligible_accounts.return_value = dict(accounts=("c99999", account), observed=AT,
                                                    expires=AT+900, complete=True)
        self.r.wallet_assignment.return_value = pin
        api = Mock(base="https://platform.arcforge.au")
        self.g.update(observedAt=AT)
        reply = dict(asOf=AT, revision=4)
        api.call.side_effect = lambda method, url, headers, data: (
            dict(revision=4) if url.endswith("/revision") else reply)
        self.assertEqual(shared.publish(self.w, self.r, api)["unknown"], 2)
        self.reserve(1, "storage", 25)
        before = self.w.db.total_changes
        self.assertEqual(shared.publish(self.w, self.r, api),
                         dict(eligible=2, unknown=1, failed=0, published=1))
        self.assertEqual(self.w.db.total_changes, before)
        api.call.assert_called_with("POST", api.base + "/api/runner/wallet/snapshot", api.headers,
            dict(accountId=account, walletId=pin.wallet_id, revision=4, currency="AUD", asOf=AT,
                 expiresAt=AT+900, prepaidE8=100, heldE8=25, postedE8=0, settledNotPostedE8=0, usage=[]))
        reply.update(revision=3)
        self.assertEqual(shared.publish(self.w, self.r, api)["failed"], 1)
        self.r.wallet_assignment.return_value = replace(pin, grant_id="wrong")
        self.assertEqual(shared.publish(self.w, self.r, api)["unknown"], 2)
        self.r.wallet_assignment.return_value = pin
        self.r.now_ms.return_value = AT+1000
        self.assertRaises(Held, shared.publish, self.w, self.r, api)
        self.assertEqual(api.call.call_count, 6)

    def test_projection_loop_requires_query_only_and_reports_missing_roster(self):
        from unittest.mock import Mock
        import shared_wallet as shared

        stop, report = Mock(), Mock()
        api = Mock(base="https://platform.arcforge.au")
        self.assertRaises(Held, shared.serve, self.w, self.r, api, stop, report)
        self.w.db.execute("PRAGMA query_only=ON")
        stop.is_set.side_effect = [False, False, True]
        self.r.eligible_accounts.side_effect = [Held(), dict(accounts=(self.job["account"],),
            observed=AT, expires=AT+100, complete=True)]
        shared.serve(self.w, self.r, api, stop, report)
        self.assertEqual([c.args[0] for c in report.call_args_list],
                         [None, dict(eligible=1, published=0, failed=0, unknown=1)])
        api.call.assert_not_called()
        self.assertEqual(stop.wait.call_count, 2)
