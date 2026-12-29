"""Single synthetic A$50 manual credit through edge, supplier and Metronome."""
from dataclasses import asdict, replace
from uuid import uuid4
from dev_credit import Pin
from dev_lifetime import Lifetime
from router_runtime import canonical, Held
import dev_compute_delivery
from decimal import Decimal
import json
import unittest
from unittest.mock import Mock, patch

from daily_fx import DAY
from openai_cycle import OpenAICycle
import payer_mapping as m
from test_router_runtime import sign


class Cycle(unittest.TestCase):
    def setUp(self):
        import test_manual_funding
        f = self.f = test_manual_funding.Manual("test_existing_credit_with_prior_usage_and_live_hold")
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.a = a = f.a
        self.pin = replace(f.pin, end=4*DAY)
        self.s = s = self.pin.scope
        f.p.item.update(ending_before="1970-01-05T00:00:00Z")
        f.p.credit["balance"] = 50
        self.invoices, self.sent, self.rpc = [], [], []
        a.read = self.read
        a.now_ms.return_value = DAY
        a.production_token.side_effect = lambda role, metric: role * 4
        a.sign_ed25519_once.return_value = bytes(64)
        a.authenticated_observation.side_effect = lambda p: sign(dict(p["event"], nonce="usage"))
        for name in ("exclusive_sender", "install_verified", "allowance_verified", "verified_reservation",
                     "exclusive_text_key", "final_day_verified", "delivery_verified"):
            getattr(a, name).return_value = True
        a.fetch_rate.side_effect = lambda: json.dumps(dict(base="USD", quote="AUD", rate=1.5,
            date="1970-01-0" + str(a.now_ms() // DAY + 1))).encode()
        a.inventory.side_effect = lambda at: self.inventory(at // 1000 + 1)
        a.closed_inventory.side_effect = lambda project, key, start: self.inventory((start + DAY) // 1000)
        self.c = OpenAICycle(f.f.runtime, a, self.pin, "metric")
        self.c.funding.refresh()
        f.f.s.first_paid = self.c.funding.first_paid
        f.f.s.awards = self.c.funding
        self.job = f.f.enroll()
        self.terms = dict(policy="box_b00001", resource="b00001", generation="gen1", credentialId="box_b00001_key",
                          model="model.1", priceId="price", expires=DAY+500, maxInputBytes=100,
                          maxOutputTokens=16, ceilingMicros=247, maximumE8=37050, calls=2)
        a.current_plan.return_value = (self.job, 1, self.terms)
        self.calls = 0
        self.held = False
        for name, response in (("allowance_sync._post", self.router), ("supplier_reader._get", self.report),
                               ("metronome_delivery._post", self.meter)):
            stub = patch(name, side_effect=response)
            stub.start()
            self.addCleanup(stub.stop)

    def inventory(self, end):
        s = self.s
        span = m.Period(0, end)
        key = m.Resource("openai", self.pin.project, "api_key", "key1")
        return m.Inventory(span, (m.Ownership(s.account, key, span, "installed", True),),
            (m.Payer(s.account, s.customer, s.contract, s.grant_id, span, "payer", True),), True)

    def read(self, path, payload):
        if "/invoices?" in path:
            return dict(data=self.invoices, next_page=None)
        return self.f.p.read(path, payload)

    def router(self, creds, op, raw):
        self.rpc.append(op)
        request = json.loads(raw)
        if op == "install":
            self.pool = request["payload"]["allowance"]["allowanceId"]
        result = dict(allowanceId=self.pool, closed=op == "close", consumed=self.calls)
        if op == "slot":
            event = self.f.f.event(self.job)
            del event["nonce"]
            event.update(policy="box_b00001", resource="b00001", reservationId=f"allow_{self.pool}_1")
            receipt = dict(status="observed", event=event, sha256="f"*64, providerRequest="req_1")
            result = dict(allowanceId=self.pool, slot=1, reservationId=event["reservationId"],
                          requestId=event["requestId"], at=DAY, sha256="f"*64,
                          receipt=dict(status="held") if self.held else receipt)
        return dict(nonce=request["nonce"], account=self.s.account, result=result)

    def report(self, token, path):
        row = dict(api_key_id="key1", project_id=self.pin.project)
        if "/usage/completions?" in path:
            row.update(object="organization.usage.completions.result", model="model.1", batch=False,
                       num_model_requests=1, input_tokens=8, output_tokens=4, input_cached_tokens=3)
        else:
            row.update(object="organization.costs.result", line_item="input",
                       amount=dict(currency="usd", value=0.0001))
        bucket = dict(object="bucket", start_time=86400, end_time=172800, results=[row])
        return json.dumps(dict(object="page", has_more=False, data=[bucket]))

    def meter(self, token, path, payload):
        if path == "/v1/ingest":
            self.sent.extend(payload)
            return True
        return [dict(event, id="record", is_duplicate=False, matched_customer=dict(id=self.s.customer),
                     billable_metrics=[dict(id="metric")], processed_at="1970-01-03T00:00:00Z")
                for event in self.sent if event["transaction_id"] in payload["transactionIds"]]

    def test_manual_funds_to_daily_actual(self):
        self.check_actual()

    @patch("dev_credit.ACCOUNT", "c00001")
    @patch("dev_credit_host.ACCOUNT", "c00001")
    @patch("dev_lifetime.ACCOUNT", "c00001")
    def test_shared_compute_and_daily_actual(self):
        s = self.s
        p = Pin(s.account, str(uuid4()), "b12345", str(uuid4()), 1000, 30, "Small",
                s.customer, s.contract, s.grant_id, self.job["purchase"], 1, build="a"*40)
        self.c = OpenAICycle(self.f.f.runtime, self.a, self.pin, "metric", dev_order=p)
        self.check_actual(p)
        self.a.now_ms.return_value += 1
        self.a.writer_verified.return_value = self.a.compute_product_verified.return_value = True
        api = Mock(base="https://platform.arcforge.au")
        api.call.return_value = dict(asOf=self.a.now_ms())
        self.assertRaises(Held, self.c.sync_dev_wallet, Mock(base="https://invalid.example"))
        self.assertEqual(self.c.sync_dev_wallet(api)["compute"], "disabled")
        api.call.assert_called_once()
        method, url, _, body = api.call.call_args.args
        self.assertEqual((method, url), ("POST", "https://platform.arcforge.au/api/runner/dev-credit/wallet"))
        self.assertEqual(body["prepaidE8"], 4999984500)
        self.assertEqual(body["heldE8"] + body["settledNotPostedE8"], 0)
        self.assertEqual(body["usage"], [[1, "ai", 0, 15000], [1, "compute", 0, 500]])
        self.a.now_ms.return_value += 1
        api.call.return_value = dict(asOf=self.a.now_ms())
        self.c.publish_dev_wallet(api)
        repeated = api.call.call_args.args[-1]
        self.assertEqual(repeated["usage"], body["usage"])
        self.assertEqual(repeated["prepaidE8"], body["prepaidE8"])

    @patch("dev_credit.ACCOUNT", "c00001")
    @patch("dev_credit_host.ACCOUNT", "c00001")
    @patch("dev_lifetime.ACCOUNT", "c00001")
    def test_sender_and_console_before_posting(self):
        s = self.s
        order = Pin(s.account, str(uuid4()), "b12345", str(uuid4()), 1000, 30, "Small",
                    s.customer, s.contract, s.grant_id, self.job["purchase"], 1, build="a"*40)
        self.c = OpenAICycle(self.f.f.runtime, self.a, self.pin, "metric", dev_order=order)
        self.check_actual(order, send=True)

    @patch("dev_credit.ACCOUNT", "c00001")
    @patch("dev_credit_host.ACCOUNT", "c00001")
    @patch("dev_lifetime.ACCOUNT", "c00001")
    def test_revoked_after_compute_claim(self):
        s = self.s
        order = Pin(s.account, str(uuid4()), "b12345", str(uuid4()), 1000, 30, "Small",
                    s.customer, s.contract, s.grant_id, self.job["purchase"], 1, build="a"*40)
        self.c = OpenAICycle(self.f.f.runtime, self.a, self.pin, "metric", dev_order=order)
        self.check_actual(order, revoke=True)

    def check_actual(self, order=None, *, send=False, revoke=False):
        self.assertEqual(self.c.tick()["admission"], "installed")
        self.assertEqual(self.c.tick()["admission"], "reserved")
        self.assertEqual(self.rpc, ["install"])
        self.assertEqual(self.c.wallet.available_e8(self.job, 1, "ai"), 5000000000-74100)
        self.calls = 1
        self.a.now_ms.return_value = 2*DAY
        self.a.current_plan.return_value = None
        self.assertEqual(self.c.tick()["settlement"]["awaiting_balance"], 1)
        self.assertEqual(self.sent[0]["properties"]["amount_aud_1e8"], "15000")
        if order:
            # Model an already settled, isolated server in the same protected DB.
            life = Lifetime(self.c.wallet, order, self.a)
            db = self.c.wallet.db
            proof = {k: getattr(order, k) for k in ("customer", "contract", "grant_id", "purchase")}
            proof.update(account=order.account_id)
            receipt = dict(reservationId=life.key, sourceId="compute1", amountE8=500, micros=0, evidence="verified")
            db.execute("""INSERT INTO dev_lifetime VALUES(?,?,?,?,?,?,?,?)""",
                       (life.key, order.box_id, canonical(asdict(order)), DAY+9000, DAY, "vm", DAY+1000, DAY+2000))
            db.execute("""INSERT INTO holds(request,reservation,grant_id,service,policy,month,proof,quote,
                          outstanding,micros,receipt,source) VALUES(?,?,?,'compute','dev_credit','1970-01',?,
                          '{}',500,0,?,'compute1')""",
                       (order.order_id, life.key, order.grant_id, canonical(proof), canonical(receipt)))
            db.execute("INSERT INTO dev_resources VALUES(?,?,?,?)", (life.key, "vm", "disk", "firewall"))
            db.execute("INSERT INTO dev_compute_outbox(reservation) VALUES(?)", (life.key,))
            self.a.writer_verified.return_value = self.a.compute_product_verified.return_value = True
            self.a.compute_delivery_verified.return_value = False
            self.assertRaises(Held, dev_compute_delivery.report, self.c)
            self.assertEqual(len(self.sent), 1)
            self.a.compute_delivery_verified.return_value = True
            if revoke:
                self.a.compute_delivery_verified.side_effect = [True, False]
                self.assertRaises(Held, dev_compute_delivery.report, self.c)
                self.a.compute_delivery_verified.side_effect = None
                restarted = OpenAICycle(self.f.f.runtime, self.a, self.pin, "metric", dev_order=order)
                self.assertEqual(dev_compute_delivery.report(restarted), "awaiting_event")
                self.assertEqual(len(self.sent), 1)
                self.assertEqual(db.execute("SELECT SUM(outstanding) FROM holds WHERE reflected=0")
                                 .fetchone()[0], 15500)
                return
            if send:
                api = Mock(base="https://platform.arcforge.au")
                api.call.return_value = dict(asOf=self.a.now_ms())
                self.assertEqual(self.c.sync_dev_wallet(api, report_compute=True)["compute"], "submitted")
                self.assertEqual(api.call.call_args.args[-1]["settledNotPostedE8"], 15500)
                self.assertEqual(self.c.sync_dev_wallet(api, report_compute=True)["compute"], "observed")
                self.assertEqual(len(self.sent), 2)
                return
            def timeout(token, path, payload):
                if path == "/v1/ingest":
                    self.lost = payload[0]
                    raise TimeoutError()
                return self.meter(token, path, payload)
            with patch("metronome_delivery._post", timeout):
                self.assertRaises(TimeoutError, dev_compute_delivery.report, self.c)
            self.c = OpenAICycle(self.f.f.runtime, self.a, self.pin, "metric", dev_order=order)
            self.assertEqual(dev_compute_delivery.report(self.c), "awaiting_event")
            self.assertEqual(len(self.sent), 1)
        self.f.p.credit["balance"] = Decimal("49.999845") if order else Decimal("49.99985")
        line = dict(product_id=self.s.usage_product, credit_type=self.f.p.rate["list_rate"]["credit_type"])
        cost = Decimal("0.000155") if order else Decimal("0.00015")
        self.invoices.append(dict(id="invoice", type="USAGE", status="DRAFT", total=0,
            credit_type=line["credit_type"], customer_id=self.s.customer, contract_id=self.s.contract,
            line_items=[dict(line, type="usage", total=cost, quantity=cost),
                        dict(line, type="applied_commit_or_credit", commit_id=self.s.grant_id, total=-cost)]))
        self.a.now_ms.return_value += 1
        if order:
            self.assertEqual(self.c.tick()["admission"], "held")
            self.assertEqual(db.execute("SELECT SUM(reflected) FROM holds").fetchone()[0], 0)
            self.sent.append(dict(transaction_id=life.key, customer_id=self.s.customer,
                                  event_type="shared_aud_usage", timestamp="1970-01-02T00:00:02Z",
                                  properties=dict(service="compute", amount_aud_1e8="501")))
            self.assertEqual(self.c.tick()["admission"], "held")
            self.assertEqual(db.execute("SELECT SUM(reflected) FROM holds").fetchone()[0], 0)
            self.sent[-1]["properties"]["amount_aud_1e8"] = "500"
            self.assertEqual(self.sent[-1], self.lost)
            self.assertEqual(dev_compute_delivery.report(self.c), "observed")
            # Both events may be searchable before both invoice lines are rated.
            # Neither posting order is enough to identify a complete debit.
            for partial in (Decimal("0.00015"), Decimal("0.000005")):
                self.f.p.credit["balance"] = 50 - partial
                usage, applied = self.invoices[0]["line_items"]
                usage.update(total=partial, quantity=partial)
                applied.update(total=-partial)
                self.assertEqual(self.c.tick()["admission"], "held")
                self.assertEqual(db.execute("SELECT SUM(reflected) FROM holds").fetchone()[0], 0)
            usage.update(total=cost, quantity=cost)
            applied.update(total=-cost)
            self.f.p.credit["balance"] = 50 - cost
        self.assertEqual(self.c.tick()["settlement"]["reconciled"], 1)
        self.assertEqual(self.c.tick()["admission"], "stopped")
        self.assertEqual(self.c.wallet.available_e8(self.job, 1, "ai"), 4999984500 if order else 4999985000)
        self.assertEqual(len(self.sent), 2 if order else 1)

    def test_ambiguous_owner_never_installs(self):
        self.a.exclusive_sender.return_value = False
        self.assertNotEqual(self.c.tick()["admission"], "installed")
        self.assertFalse(self.rpc or self.sent)

    def test_late_observation_after_midnight(self):
        self.assertEqual(self.c.tick()["admission"], "installed")
        self.calls, self.held = 1, True
        self.a.now_ms.return_value = 2*DAY
        self.a.current_plan.return_value = None
        self.assertEqual(self.c.tick()["admission"], "held")
        self.assertFalse(self.sent)
        self.held = False
        self.assertEqual(self.c.tick()["settlement"]["awaiting_balance"], 1)
        self.assertEqual(len(self.sent), 1)

    def test_failed_refresh_closes_allowance(self):
        self.assertEqual(self.c.tick()["admission"], "installed")
        self.f.p.credit["balance"] = 51
        self.assertEqual(self.c.tick()["admission"], "held")
        self.assertEqual(self.rpc, ["install", "close"])
        self.assertIsNone(self.c.funding.current)

    def test_no_ingest_after_unexplained_debit(self):
        self.assertEqual(self.c.tick()["admission"], "installed")
        self.calls = 1
        self.a.now_ms.return_value = 2*DAY
        self.f.p.credit["balance"] = 49
        self.assertEqual(self.c.tick()["settlement"]["held"], 1)
        self.assertFalse(self.sent)
        self.assertEqual(self.c.wallet.db.execute("SELECT state FROM prepaid_outbox").fetchone()[0], "queued")

    def test_missing_ingest_reply_survives_restart(self):
        self.assertEqual(self.c.tick()["admission"], "installed")
        self.calls = 1
        self.a.now_ms.return_value = 2*DAY
        def lost(*args):
            reply = self.meter(*args)
            if args[1] == "/v1/ingest":
                raise TimeoutError
            return reply
        with patch("metronome_delivery._post", side_effect=lost):
            self.assertEqual(self.c.tick()["settlement"]["held"], 1)
        self.f.f.restart()
        second = OpenAICycle(self.f.f.runtime, self.a, self.pin, "metric")
        self.assertEqual(second.tick()["settlement"]["awaiting_balance"], 1)
        self.assertEqual(len(self.sent), 1)

    def test_wrong_customer(self):
        self.a.current_plan.return_value = (dict(self.job, customer="other"), 1, self.terms)
        self.assertEqual(self.c.tick()["admission"], "held")
        self.assertFalse(self.rpc or self.sent)

    def test_empty_credit(self):
        self.f.p.credit["balance"] = 0
        self.assertNotEqual(self.c.tick()["admission"], "installed")
        self.assertFalse(self.rpc or self.sent)
