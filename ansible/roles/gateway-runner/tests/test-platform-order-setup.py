#!/usr/bin/python3 -I
"""Offline tests for platform-order-setup (#1166). No credentials, sudo or provider.

Gate: the job takes one fixed mode and one full main SHA (and, for the
backup key, one box ID), runs only as root, takes its locks and resolves the
commit on main before its dispatch. vultr-keys places two identities only,
after a dry run of both. state-buckets applies only a saved plan that makes
the named state buckets, and always ends its 1 hour token. No job writes over
a key file. Only the process boundary (subprocess) is replaced.
"""
import contextlib
import copy
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import types
import unittest
from unittest.mock import patch

FILES = Path(__file__).resolve().parents[1] / "files"
loader = importlib.machinery.SourceFileLoader("order_setup", str(FILES / "platform-order-setup"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(m)
SHA = "b" * 40


class MetronomeCredit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        target = self.root / "scripts/billing"
        target.mkdir(parents=True)
        for name in ("approved_credit.py", "metronome_award.py", "customer_credit.py"):
            file = target / name
            file.write_bytes((FILES.parents[3] / "scripts/billing" / name).read_bytes())
            file.chmod(0o400)
        self.source = types.SimpleNamespace(snapshot=lambda sha: self.root if sha == SHA else None,
                                            trusted=os.lstat)
        folder = self.root / "billing"
        folder.mkdir(mode=0o700)
        key = folder / "metronome-reader"
        key.write_text("private-reader-fixture\n")
        key.chmod(0o600)
        ids = [str(m.uuid.UUID(int=i)) for i in range(1, 8)]
        self.pin = dict(zip(("customer", "contract", "grant_id", "credit_product", "usage_product",
                             "aud_unit", "rate_card"), ids))
        self.pin.update(account="c00001", usage_product=m.PREPAID_PRODUCT)
        unit = dict(id=ids[5], name="AUD", is_currency=True)
        self.unit = unit
        customer = dict(id=ids[0], ingest_aliases=["c00001"])
        self.aliases = dict(data=[customer], next_page=None)
        start = "1970-01-01T00:00:00Z"
        self.contract = dict(id=ids[1], customer_id=ids[0], rate_card_id=ids[6], starting_at=start,
                             commits=[], usage_filter=[], transitions=[], scheduled_charges=[],
                             usage_statement_schedule=dict(frequency="MONTHLY", billing_anchor_date=start))
        self.rate = dict(product_id=m.PREPAID_PRODUCT, rate_card_id=ids[6], starting_at=start, entitled=True,
                         ending_before="1970-01-01T01:00:30Z",
                         list_rate=dict(rate_type="FLAT", price=1, credit_type=unit))
        item = dict(id=str(m.uuid.UUID(int=8)), amount=50, starting_at=start, ending_before="1970-01-02T00:00:00Z")
        self.credit = dict(id=ids[2], type="CREDIT", product=dict(id=ids[3]), balance=37.72250091,
                           access_schedule=dict(credit_type=unit, access_type="SPEND", schedule_items=[item]))
        self.pages = [
            dict(data=[unit], next_page=None), self.aliases, dict(data=customer),
            dict(data=[self.contract]), dict(data=[self.rate]), dict(data=[self.credit], next_page=None)]

    def invoke(self, raw=None, *, now=3600000, inventory=False):
        stdin = types.SimpleNamespace(isatty=lambda: False, buffer=io.BytesIO(
            json.dumps(self.pin).encode() if raw is None else raw))
        with patch.object(m.sys, "stdin", stdin), patch.dict(os.environ, SUDO_USER="samuel"), \
                patch.object(m.os, "geteuid", return_value=0), patch.object(m, "REPORT_OWNER", os.getuid()), \
                patch.object(m, "SECRETS", self.root), patch.object(m, "prepaid_catalogue") as catalogue, \
                patch.object(m.time, "time_ns", side_effect=[3600000000000, now * 1000000, now * 1000000]), \
                patch.object(m.http.client, "HTTPSConnection") as conn, \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.out = out
            self.conn = conn
            response = conn.return_value.getresponse.return_value
            response.status = 200
            response.headers.get_content_type.return_value = "application/json"
            response.read.side_effect = [json.dumps(page).encode() for page in self.pages]
            m.metronome_credit(self.source, SHA, inventory=inventory)
            catalogue.assert_called_once()

    def test_funded_scope_only_and_no_identifiers(self):
        with patch.object(m, "prepaid_inventory", return_value="NO_POLICY") as check:
            with self.assertRaises(m.CreditHeld):
                self.invoke(now=3660000, inventory=True)
            check.assert_not_called()
            self.invoke(inventory=True)
            check.assert_called_once_with(self.pin["account"])
            self.assertEqual(self.out.getvalue(), "PREPAID_INVENTORY NO_POLICY\n")
        with patch.dict(os.environ, SUDO_USER="arc-operator"), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(m.guarded(["prepaid-inventory", SHA]), 1)
            self.assertEqual(out.getvalue(), "PREPAID_INVENTORY_HELD SOURCE\n")

    def test_inventory_stage_has_no_error_text_or_ids(self):
        for reason, expected in [("GRANTS", "GRANTS"), ("STATE_DIR", "STATE_DIR"), ("ALIAS", "ALIAS"),
                                 ("GRANTS\nprivate", "SOURCE"), (self.pin["account"], "SOURCE")]:
            with patch.object(m, "main", side_effect=m.CreditHeld(reason)), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(m.guarded(["prepaid-inventory", SHA]), 1)
                self.assertEqual(out.getvalue(), "PREPAID_INVENTORY_HELD " + expected + "\n")

    def test_snapshot_parent_created_implicitly(self):
        # Same directory creation as tree_of_main followed by snapshot.
        state = self.root / "state"
        old = os.umask(0o022)
        try:
            os.makedirs(state / "source-jobs", mode=0o700)
            os.makedirs(state / "snapshots", mode=0o700)
        finally:
            os.umask(old)
        with patch.object(m, "REPORT_OWNER", os.getuid()):
            for parent, child, expected in [(0o755, 0o700, "STATE_DIR"), (0o700, 0o755, "SNAPSHOT_DIR"),
                                            (0o700, 0o700, "SNAPSHOT_LIST")]:
                state.chmod(parent)
                (state / "snapshots").chmod(child)
                with self.assertRaises(m.CreditHeld) as error:
                    m.prepaid_inventory(self.pin["account"], state / "snapshots")
                self.assertEqual(error.exception.stage, expected)

    def test_snapshot_diagnostic_never_authorizes_key(self):
        d = self.root / "snapshots"
        d.mkdir(mode=0o700)
        f = d / "19700101T010000Z.json"
        f.touch(mode=0o600)
        a = self.pin["account"]
        policy = dict(policyId="box_b4x9tz", tenantId=a, enabled=True, providers=["openai"])
        grant = dict(key=f"oauth/tenants/{a}/openai", provider="openai", usable=True)
        record = dict(router="https://clawrouter.arcforge.au", taken="1970-01-01T01:00:00Z",
                      policies=[policy], grants=[grant])

        def read(now=3600):
            f.write_text(json.dumps(record))
            with patch.object(m, "REPORT_OWNER", os.getuid()), patch.object(m.time, "time", return_value=now):
                return m.prepaid_inventory(a, d)

        self.assertEqual(read(), "KEY_OWNER_UNVERIFIED")
        for fields, expected in [({"policies": []}, "NO_POLICY"), ({"grants": []}, "NO_TENANT_GRANT"),
                                 ({"policies": [policy, dict(policy, policyId="box_b4x9ty")]}, "MULTIPLE_POLICIES")]:
            with patch.dict(record, fields):
                self.assertEqual(read(), expected)
        for fields in ({"policies": [policy, policy]}, {"grants": [grant, grant]},
                       {"router": "wrong"}, {"taken": "1970-01-01T00:59:59Z"}):
            with patch.dict(record, fields), self.assertRaises(m.Refused):
                read()
        for now in (3599, 3900):
            with self.assertRaises(m.Refused):
                read(now)
        f.chmod(0o644)
        with self.assertRaises(m.Refused):
            read()

    def test_stage_only(self):
        args = ["metronome-credit", SHA]
        for failure, label in [(m.CreditHeld("private"), "SOURCE"), (ValueError("private"), "SOURCE"),
                               (SystemExit("private"), "SOURCE"), (m.CreditHeld("RATE"), "RATE")]:
            with patch.object(m, "main", side_effect=failure), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(m.guarded(args), 1)
                self.assertEqual(out.getvalue(), "METRONOME_CREDIT_HELD " + label + "\n")
        for record, field, value, label in (
                (self.unit, "is_currency", False, "AUD"), (self.aliases, "next_page", "private", "ALIAS"),
                (self.contract, "commits", ["private"], "CONTRACT_CHARGES"), (self.rate, "entitled", False, "RATE"),
                (self.credit, "type", "PREPAID", "BALANCE"), (self.credit, "balance", 0, "FRESHNESS")):
            with patch.dict(record, {field: value}), self.assertRaises(m.CreditHeld) as error:
                self.invoke()
            self.assertEqual(error.exception.stage, label)

    def test_contract_http(self):
        with patch.object(m, "metronome_reader", return_value=unittest.mock.Mock(
                side_effect=[*self.pages[:3], m.Refused("Metronome catalogue HTTP 403")])), self.assertRaises(m.CreditHeld) as error:
            self.invoke()
        self.assertEqual(error.exception.stage, "CONTRACT_HTTP")
        self.assertEqual(self.out.getvalue(), "")

    def test_contract_variants(self):
        empty = dict(effective_at=self.contract["starting_at"], billing_provider_configuration=None)
        self.contract["billing_provider_configuration_schedule"] = [empty]
        self.invoke()
        self.assertIn("verified AUD", self.out.getvalue())
        for value in ([empty, empty], [dict(empty, billing_provider_configuration={})],
                      [dict(empty, effective_until="future")], [dict(effective_at=empty["effective_at"])],
                      [dict(empty, effective_at="2099-01-01T00:00:00Z")]):
            with patch.dict(self.contract, billing_provider_configuration_schedule=value), self.assertRaises(m.CreditHeld) as error:
                self.invoke()
            self.assertEqual(error.exception.stage, "CONTRACT_COLLECTION")
        for row, change, label in (
                (self.pages[3], dict(cursor="private"), "CONTRACT_ENVELOPE"),
                (self.contract, dict(customer_id="other"), "CONTRACT_ID"),
                (self.contract, dict(ending_before=empty["effective_at"]), "CONTRACT_END"),
                (self.contract, dict(starting_at=None), "CONTRACT_MISSING"),
                (self.contract, dict(starting_at="private"), "CONTRACT_PARSE"),
                (self.contract, dict(starting_at="1970-01-01T01:00:00.001Z"), "CONTRACT_START"),
                (self.rate, dict(starting_at="private"), "RATE_PARSE"),
                (self.credit["access_schedule"]["schedule_items"][0], dict(ending_before=None), "BALANCE_MISSING"),
                (self.contract, dict(usage_statement_schedule={}), "CONTRACT_FREQUENCY"),
                (self.contract, dict(customer_billing_provider_configuration={}), "CONTRACT_COLLECTION"),
                (self.contract, dict(has_more={"credits": True}), "CONTRACT_MORE")):
            with patch.dict(row, change), self.assertRaises(m.CreditHeld) as error:
                self.invoke()
            self.assertEqual(error.exception.stage, label)

    def test_private_read(self):
        self.invoke()
        self.assertEqual(self.out.getvalue(), "Metronome read only: verified AUD original_e8=5000000000 "
                         "remaining_e8=3772250091 observed_ms=3600000 valid_until_ms=3630000\n")
        self.assertEqual([c.args[:2] for c in self.conn.return_value.request.call_args_list], [
            ("GET", "/v1/credit-types/list?limit=100"), ("GET", "/v1/customers?ingest_alias=c00001"),
            ("GET", "/v1/customers/" + self.pin["customer"]), ("POST", "/v2/contracts/list"),
            ("POST", "/v1/contracts/getContractRateSchedule"), ("POST", "/v1/contracts/customerBalances/list")])
        self.assertFalse(list(self.root.rglob("*.pyc")))

    def test_ambiguity_and_invalid_balance_never_print(self):
        for record, field, bad in ((self.unit, "is_currency", False), (self.aliases, "next_page", "private"),
                                   (self.pages[3], "cursor", "more"), (self.rate, "entitled", False),
                                   (self.credit, "balance", 0), (self.credit, "type", "PREPAID")):
            with patch.dict(record, {field: bad}), self.assertRaisesRegex(m.Refused, "^Metronome credit unverified$"):
                self.invoke()
            self.assertEqual(self.out.getvalue(), "")
        with self.assertRaises(m.Refused):
            self.invoke(now=3630000)

    def test_reject_before_read(self):
        with patch.dict(os.environ, SUDO_USER="arc-operator"), self.assertRaises(m.Refused):
            m.main(["metronome-credit", SHA])
        for raw in (b'{}', b'{"a":1,"a":2}', b"x"*1025, json.dumps(dict(self.pin, account="c8g5zq")).encode()):
            with self.assertRaises(m.Refused):
                self.invoke(raw)
            self.conn.assert_not_called()
        parser = self.root / "scripts/billing/customer_credit.py"
        parser.chmod(0o600)
        parser.write_text("raise RuntimeError('unexpected code')")
        parser.chmod(0o400)
        with self.assertRaises(m.Refused):
            self.invoke()
        self.conn.assert_not_called()


class MetronomeCatalogue(unittest.TestCase):
    def test_fixed_reads(self):
        with patch.dict(os.environ, SUDO_USER="arc-operator"), self.assertRaises(m.Refused):
            m.main(["metronome-catalogue", SHA])
        with tempfile.TemporaryDirectory() as d, patch.object(m, "SECRETS", Path(d)), \
                patch.dict(os.environ, SUDO_USER="samuel"), patch.object(m.os, "geteuid", return_value=0), \
                patch.object(m, "REPORT_OWNER", os.getuid()), patch.object(m.http.client, "HTTPSConnection") as conn, \
                contextlib.redirect_stdout(io.StringIO()) as out:
            folder = Path(d) / "billing"
            folder.mkdir(mode=0o700)
            key = folder / "metronome-reader"
            key.write_text("private-reader-fixture\n")
            key.chmod(0o600)
            metric = "bbbbbbbb-1111-2222-3333-444444444444"
            conversion = dict(operation="divide", conversion_factor=100_000_000)
            product = dict(id="b1eb470b-a544-4be5-a8d7-9fcf3939967c", type="USAGE",
                           current=dict(billable_metric_id=metric, presentation_group_key=["service"],
                                        quantity_conversion=conversion))
            row = dict(id=metric, aggregation_type="SUM", aggregation_key="amount_aud_1e8",
                       group_keys=[["service"]], event_type_filter=dict(in_values=["shared_aud_usage"]),
                       property_filters=[dict(name="amount_aud_1e8", exists=True),
                                         dict(name="service", exists=True, in_values=["ai","compute","storage","access"])])
            response = conn.return_value.getresponse.return_value
            response.status = 200
            response.headers.get_content_type.return_value = "application/json"

            def check():
                response.read.side_effect = [json.dumps({"data": item}).encode() for item in (product, row)]
                m.run("metronome-catalogue", None, None)

            check()
            self.assertEqual(out.getvalue(), "Metronome read only: prepaid product and metric verified\n")
            self.assertEqual([c.args[:2] for c in conn.return_value.request.call_args_list],
                             [("POST", "/v1/contract-pricing/products/get"), ("GET", "/v1/billable-metrics/"+metric)])
            self.assertTrue(all(c.args == ("api.metronome.com",) for c in conn.call_args_list))
            amount, service = row["property_filters"]
            amount.update(in_values=None, not_in_values=None)
            service.update(not_in_values=[])
            row["event_type_filter"].update(not_in_values=None)
            row["property_filters"].reverse()
            for spelling in ("sum", "Sum", "SUM"):
                with patch.dict(row, aggregation_type=spelling):
                    check()
            for invalid in ("count", "max", "latest", "unique", "sUm", "sum ", None, ["SUM"]):
                with patch.dict(row, aggregation_type=invalid), self.assertRaisesRegex(
                        m.Refused, "^unexpected prepaid metric: aggregation$"):
                    check()
            for target, field, value, reason in (
                    (row, "group_keys", [], "grouping"), (row, "sql", "private", "sql"),
                    (amount, "in_values", [], "amount filter"), (service, "exists", 1, "required property"),
                    (service, "not_in_values", ["private"], "excluded values"),
                    (service, "in_values", ["ai", "ai", "storage", "access"], "services"),
                    (service, "private", None, "filter fields"), (amount, "name", "service", "filter names"),
                    (row["event_type_filter"], "in_values", ["private"], "event"),
                    (row, "property_filters", [amount], "filter count")):
                with patch.dict(target, {field: value}), self.assertRaisesRegex(
                        m.Refused, "^unexpected prepaid metric: " + reason + "$"):
                    check()
            for obj, name, bad in ((conversion, "operation", "multiply"), (row, "aggregation_type", "COUNT"),
                                   (product, "type", "FIXED"), (product["current"], "billable_metric_id", "../customers")):
                with patch.dict(obj, {name: bad}), self.assertRaises(m.Refused):
                    check()
            response.status = 302
            with self.assertRaises(m.Refused):
                check()
            conn.reset_mock()
            key.chmod(0o640)
            with self.assertRaises(m.Refused):
                check()
            conn.assert_not_called()


class OpenAIReport(unittest.TestCase):
    def test_verified_main_floor_only(self):
        roles = unittest.mock.Mock()
        roles.resolve.return_value = SHA
        args = roles, None, "repo", "fixture", SHA
        roles.installed_status.return_value = dict(activation="verified", installed_floor=SHA)
        self.assertEqual(m.reporting_source(*args), SHA)
        roles.resolve.assert_called_once_with(None, "repo", "fixture", SHA, trains=False)
        for activation, floor in (("missing", SHA), ("verified", "a"*40)):
            roles.installed_status.return_value = dict(activation=activation, installed_floor=floor)
            with self.assertRaises(m.Refused):
                m.reporting_source(*args)

    def test_target2_observes_only_one_exact_key_day(self):
        p = dict(ai_project="proj_1b1wJsNyXWbtiw1oTSPvnDE8", ai_key_id="key_fixture", start=600, expires=4200)
        key = dict(project_id=p["ai_project"],api_key_id=p["ai_key_id"])
        usage = dict(key, object="organization.usage.completions.result", model="gpt-6-luna",
                     num_model_requests=1,batch=False,input_tokens=50,output_tokens=10,input_cached_tokens=4)
        costs = dict(key, object="organization.costs.result",amount=dict(currency="usd",value=m.Decimal("0.00001")))
        values = {"usage":[usage],"costs":[costs]}
        def read(kind, start, end, *, target):
            self.assertEqual((start,end,target),(0,86400,(p["ai_project"],p["ai_key_id"])))
            return dict(object="page",has_more=False,data=[dict(object="bucket",start_time=start,end_time=end,
                        results=values[kind])])
        def report(now=86400,dispatch=(50,10,4)):
            return m.trial_report_values(read,p,now,dispatch)
        self.assertEqual(report(),dict(start_utc=0,day_closed=True,requests=1,usd="0.00001"))
        self.assertFalse(report(now=7200)["day_closed"])
        self.assertRaises(m.Refused,report,dispatch=None)
        for name in values:
            with patch.dict(values,{name:[]}):
                self.assertRaises(m.Refused,report)
        for field in ("api_key_id","project_id","model"):
            with patch.dict(usage,{field:"other"}):
                self.assertRaises(m.Refused,report)
        for field,value in (("input_cached_text_tokens",3),("output_audio_tokens",False),
                            ("input_image_tokens",m.Decimal("0"))):
            with patch.dict(usage,{field:value}):
                self.assertRaises(m.Refused,report)
        with patch.dict(values,usage=[],costs=[]):
            self.assertRaises(m.TrialReportEmpty,report,dispatch=None)
        self.assertRaises(m.Refused,report,dispatch=(49,10,4))
        self.assertRaises(m.Refused,report,now=34*86400)

    def test_trial_filters_both_reports_and_forbids_arbitrary_arguments(self):
        for args in (["openai-report",SHA,"foreign"],["openai-report",SHA,"target2","day"]):
            self.assertRaises(SystemExit,m.main,args)
        with patch.dict(os.environ,SUDO_USER="other"):
            self.assertRaises(m.Refused,m.main,["openai-report",SHA,"target2"])
        with patch.object(m.http.client,"HTTPSConnection") as connect:
            result=connect.return_value.getresponse.return_value
            result.headers.get_content_type.return_value="application/json"
            result.status=200
            result.read.return_value=b"{}"
            target=("proj_1b1wJsNyXWbtiw1oTSPvnDE8","key_fixture")
            for kind in ("usage","costs"):
                m.openai_page("fixture",kind,0,86400,target=target)
                path=connect.return_value.request.call_args.args[1]
                self.assertIn("&project_ids="+target[0]+"&api_key_ids="+target[1]+"&",path)
                self.assertIn("start_time=0&end_time=86400",path)
                self.assertRaises(m.Refused,m.openai_page,"fixture",kind,0,86400,target=("foreign",target[1]))
            self.assertEqual(connect.call_count,2)

    def page(self, kind):
        item = dict(project_id="private-project", api_key_id="private-key")
        if kind == "costs":
            item.update(object="organization.costs.result", amount={"currency": "usd", "value": 1})
        else:
            item.update(object="organization.usage.completions.result", num_model_requests=2)
        return dict(object="page", has_more=False, next_page=None,
                    data=[dict(object="bucket", start_time=t, end_time=t+86400,
                               results=[item] if not t else []) for t in range(0, 7*86400, 86400)])

    def test_operator_reads_only_and_redacts(self):
        with patch.dict(os.environ, SUDO_USER="arc-operator"), self.assertRaises(m.Refused):
            m.main(["openai-report", SHA])
        with tempfile.TemporaryDirectory() as d, patch.object(m, "SECRETS", Path(d)), \
                patch.dict(os.environ, SUDO_USER="samuel"), patch.object(m.os, "geteuid", return_value=0), \
                patch.object(m.time, "time", return_value=7*86400+456), \
                patch.object(m.http.client, "HTTPSConnection") as connect, \
                contextlib.redirect_stdout(io.StringIO()) as out:
            folder = Path(d) / "billing"
            folder.mkdir(mode=0o700)
            key = folder / "openai-reporting"
            key.write_text("sk-admin-" + "x"*40 + "\n")
            key.chmod(0o600)
            response = connect.return_value.getresponse.return_value
            response.status = 200
            response.headers.get_content_type.return_value = "application/json"
            response.read.side_effect = [json.dumps(self.page(k)).encode().replace(
                b'"value": 1', b'"value": 0.000000001') for k in ("costs", "usage")]
            # Use fixture ownership on a non-root test machine.
            with patch.object(m, "REPORT_OWNER", os.getuid()):
                m.run("openai-report", None, None)
            self.assertEqual(connect.call_count, 2)
            for call in connect.call_args_list:
                self.assertEqual(call.args, ("api.openai.com",))
            calls = connect.return_value.request.call_args_list
            query = "?start_time=0&end_time=604800&bucket_width=1d&limit=8&group_by=project_id&group_by=api_key_id"
            self.assertEqual([c.args for c in calls], [
                ("GET", "/v1/organization/costs" + query),
                ("GET", "/v1/organization/usage/completions" + query)])
            self.assertNotIn("private", out.getvalue())
            self.assertNotIn("sk-admin-", out.getvalue())
            self.assertIn("0.000000001", out.getvalue())
            self.assertIn('"requests": 2', out.getvalue())
            key.chmod(0o644)
            with patch.object(m, "REPORT_OWNER", os.getuid()), self.assertRaises(m.Refused):
                m.openai_report()
            self.assertEqual(connect.call_count, 2)

    def test_optional_dimensions_and_signed_high_precision(self):
        page = self.page("costs")
        rows = page["data"][0]["results"]
        adjustment = dict(object="organization.costs.result",
                          amount=dict(currency="usd", value=m.Decimal("-1e-21")))
        rows.append(adjustment)
        result = m.openai_totals(page, "costs", 0)
        self.assertEqual(result, dict(days=7, groups=2, keyed_groups=1, usd="0." + "9"*21))
        rows.append(dict(adjustment, project_id=None, api_key_id=None))
        with self.assertRaisesRegex(m.Refused, "duplicate group"):
            m.openai_totals(page, "costs", 0)

    def test_rejection_reasons_do_not_include_provider_fields(self):
        page = self.page("costs")
        row = page["data"][0]["results"][0]
        for field, value, reason in (("value", m.Decimal("1e-65"), "amount range"),
                                     ("value", "private", "amount type"),
                                     ("currency", "private", "currency")):
            row["amount"][field] = value
            with self.assertRaises(m.Refused) as error:
                m.openai_totals(page, "costs", 0)
            self.assertEqual(str(error.exception), f"incomplete OpenAI costs report ({reason})")

    def test_missing_invalid_and_empty(self):
        page = self.page("costs")
        for bad in (dict(page, has_more=True), dict(page, next_page="more"),
                    dict(page, data=page["data"][1:]), dict(page, data=page["data"][:1]*7)):
            with self.assertRaises(m.Refused):
                m.openai_totals(bad, "costs", 0)
        rows = page["data"][0]["results"]
        rows[0]["amount"]["currency"] = "aud"
        with self.assertRaises(m.Refused):
            m.openai_totals(page, "costs", 0)
        rows.clear()
        self.assertIsNone(m.openai_totals(page, "costs", 0)["usd"])

    def test_redirect_and_error_bodies_never_followed(self):
        with patch.object(m.http.client, "HTTPSConnection") as connect:
            response = connect.return_value.getresponse.return_value
            response.status = 302
            with self.assertRaises(m.Refused):
                m.openai_page("dummy", "usage", 0, 604800)
            response.read.assert_not_called()
            connect.return_value.request.assert_called_once()


class CloudflareUsage(unittest.TestCase):
    def test_only_fixed_reads_and_redacted_totals(self):
        seat = {"id": "private", "access_seat": True, "gateway_seat": True}
        page = {"success": True, "result": [seat], "result_info": {"page": 1, "total_count": 1, "count": 1}}
        row = {"dimensions": {"bucketName": "private"}, "max": {"payloadSize": 42}}
        account = {"storage": [row], "operations": [{"sum": {"requests": 7}}]}
        graph = {"data": {"viewer": {"accounts": [account]}}}
        day = m.datetime.date(2026, 12, 21)
        with patch.object(m, "usage_request", side_effect=[page, graph]) as call:
            totals = m.usage_totals("dummy", day)
            self.assertEqual(call.call_args_list[0].args, ("dummy", f"/accounts/{m.ACCOUNT}/access/users?page=1&per_page=100"))
            _, path, body = call.call_args_list[1].args
            self.assertEqual(path, "/graphql")
            self.assertTrue(body["query"].startswith("query "))
            self.assertEqual(body["variables"]["end"], "2026-12-22T00:00:00Z")
            self.assertEqual(totals, {"day_utc": "2026-12-21", "occupied_now": 1, "users_now": 1,
                                      "storage_buckets": 1, "sum_bucket_peak_payload_bytes": 42, "observed_requests": 7})
        account["storage"].append(row)
        with patch.object(m, "usage_request", side_effect=[page, graph]), self.assertRaises(m.Refused):
            m.usage_totals("dummy", day)
        account["storage"] = []
        with patch.object(m, "usage_request", side_effect=[page, graph]):
            empty = m.usage_totals("dummy", day)
            self.assertIsNone(empty["sum_bucket_peak_payload_bytes"])
            self.assertEqual(empty["observed_requests"], 7)
        account["operations"] = []
        with patch.object(m, "usage_request", side_effect=[page, graph]):
            self.assertIsNone(m.usage_totals("dummy", day)["observed_requests"])
        account["operations"] = [{"sum": {"requests": 0}}]
        with patch.object(m, "usage_request", side_effect=[page, graph]):
            self.assertEqual(m.usage_totals("dummy", day)["observed_requests"], 0)
        with patch.dict(os.environ, SUDO_USER="arc-operator"), self.assertRaises(m.Refused):
            m.run("cloudflare-usage", None, None)


class Job(unittest.TestCase):
    def test_unsafe_inputs_and_nonroot_never_load_owner(self):
        with patch.object(m.importlib.machinery, "SourceFileLoader") as load:
            for argv in ([], ["vultr-keys"], ["vultr-keys", "main"], ["vultr-keys", SHA, "--only"], ["vultr-keys", SHA[:-1]],
                         ["vultr-keys", "B" * 40], ["vultr-keys", SHA + ";id"], ["place-key", SHA], ["apply", SHA],
                         ["--dry-run", SHA], ["vultr-keys", SHA + "\n"], ["state-buckets", SHA, "stripe"],
                         ["stripe-state-key", "tofu/other", SHA], ["backup-key", SHA], ["backup-key", "c0test", "main"],
                         ["backup-key", "../c0test", SHA], ["backup-key", "C0TEST", SHA], ["backup-key", "c0tes", SHA],
                         ["backup-key", "c0test", SHA, "--allow-ip"], ["vultr-keys", "c0test", SHA],
                         ["place-key", "plan/stripe.env"], ["place-key", "stripe-plan", SHA], ["place-key", "github-app"],
                         ["replace-key", "stripe-plan", "--replace"], ["place-key", "STRIPE-PLAN"], ["place-key"],
                         ["remove-key", "stripe-apply"], ["remove-key", "vultr-owner", SHA], ["remove-key", "../vultr-owner"],
                         ["console-key-scopes", "main"], ["console-key-scopes", SHA, "plan/stripe.env"],
                         ["console-key-scopes", "--only-file", SHA], ["rotate", SHA], ["console-key-scopes"]):
                with self.subTest(argv=argv), self.assertRaises(SystemExit):
                    m.main(argv)
            with patch.object(m.os, "geteuid", return_value=1000), self.assertRaises(SystemExit):
                m.main(["vultr-keys", SHA])
            load.assert_not_called()

    def test_ordinary_sudo_preserves_native_hardware_routes_without_new_parent_grant(self):
        import jinja2, yaml
        template = jinja2.Environment(loader=jinja2.FileSystemLoader(FILES.parent / "templates")).get_template("sudoers-operators.j2")
        defaults = yaml.safe_load((FILES.parent / "defaults/main.yml").read_text())
        for key in ("verify-required sk-ssh-ed25519@openssh.com fixture", "ssh-ed25519 fixture"):
            text = template.render(ansible_managed="fixture", platform_operators=[dict(name="fixture", ssh_public_key=key)], platform_mint_scripts=defaults["platform_mint_scripts"])
            self.assertEqual("/sbin/platform-tofu apply " in text, key.startswith("verify-required sk-"))
            self.assertEqual("/sbin/platform-tofu destroy-target " in text, key.startswith("verify-required sk-"))
            self.assertEqual("/sbin/vultr-place-keys " in text, key.startswith("verify-required sk-"))
            self.assertNotIn("/sbin/platform-ordinary-provider ", text)
            self.assertIn("/sbin/platform-tofu list-outputs ", text)
            self.assertIn("/sbin/platform-tofu plan ", text)

    def test_locks_and_main_ancestry_precede_the_fixed_dispatch(self):
        with tempfile.TemporaryDirectory() as work:
            config = Path(work) / "config.json"
            config.write_text(json.dumps({"repo": "arcforgelabs/platform"}))
            seen, ran = [], []
            rs = types.SimpleNamespace(CONFIG=str(config), LIBEXEC="/installed", PATH="/fixed/bin", ROLE_LOCK="gateway-role")
            rs.require_owner_go = lambda tool, args: None
            rs.host_lock = lambda name, shared=False: (seen.append((name, shared)) or 9)
            tt = types.SimpleNamespace(installation_token=lambda permissions: "private-token", github=object())
            ps = types.SimpleNamespace(tarball=lambda *args: contextlib.nullcontext(io.BytesIO()))
            def place(argv, **kw):
                self.assertEqual(seen, [("order-setup", False), ("gateway-role", True)])
                self.assertEqual(kw, {"outputs": {}})
                ran.append(argv)
            job = types.SimpleNamespace(run=lambda *a, **kw: types.SimpleNamespace(returncode=0, stdout=b"{}"))
            rs.load = lambda name, path: tt if name == "platform_github_token" else types.SimpleNamespace(start=lambda *a, **kw: contextlib.nullcontext(job)) if name == "platform_job_context" else types.SimpleNamespace(main=place) if name == "vultr_placement" else ps
            rs.resolve = lambda github, repo, token, ref: ref
            rs.unpack = lambda stream, dest, tops: Path(dest, "SOURCE").write_text(tops[0])
            rs.installed_source = lambda: types.SimpleNamespace(snapshot=lambda sha: "/fixture/source", checkout=lambda sha, dest: rs.unpack(None, dest, ("arcforgelabs-platform-" + sha,)))
            fake_loader = types.SimpleNamespace(name="test_owner", exec_module=lambda module: module.__dict__.update(rs.__dict__))
            fake_spec = importlib.util.spec_from_loader("test_owner", loader=None)
            temporary_directory = tempfile.TemporaryDirectory

            def run(cmd, **kwargs):
                self.assertEqual(seen, [("order-setup", False), ("gateway-role", True)])
                self.assertEqual(cmd[0], m.VULTR_PLACE_KEYS)
                self.assertIn("arcforgelabs-platform-" + SHA, Path(kwargs["cwd"], "SOURCE").read_text())
                self.assertEqual(kwargs["env"], {"PATH": "/fixed/bin", "HOME": "/root", "LANG": "C.UTF-8"})
                self.assertNotIn("private-token", str(kwargs))
                ran.append(cmd[1:])
                return types.SimpleNamespace(returncode=0)
            with patch.object(m.os, "geteuid", return_value=0), patch.object(m.importlib.machinery, "SourceFileLoader", return_value=fake_loader), \
                 patch.object(m.importlib.util, "spec_from_loader", return_value=fake_spec), \
                 patch.object(m.tempfile, "TemporaryDirectory", side_effect=lambda **kw: temporary_directory(dir=work)), patch.object(m, "SOURCE_WORK", work), \
                 patch.object(m.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()) as out, \
                 patch.object(m, "LOCKS", []), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(m.main(["vultr-keys", SHA]), 0)
                # Both dry runs come before the first write; no other identity and no --to.
                self.assertEqual(ran, [["--dry-run", "--only", "customers-read"], ["--dry-run", "--only", "customers"],
                                       ["--only", "customers-read"], ["--only", "customers"]])
                self.assertIn("plan and apply keys are placed", out.getvalue())
                rs.resolve = lambda *args: (_ for _ in ()).throw(ValueError("off-main"))
                ran.clear()
                with self.assertRaisesRegex(ValueError, "off-main"):
                    m.main(["vultr-keys", "c" * 40])
                self.assertEqual(ran, [])

    def test_an_unknown_error_prints_its_type_only_and_a_refusal_prints_our_text(self):
        for error, text in ((ValueError("synthetic-private"), "platform-order-setup stopped: ValueError"),
                            (json.JSONDecodeError("synthetic-private", "synthetic-private", 0), "platform-order-setup stopped: JSONDecodeError"),
                            (m.Refused("tofu plan stopped"), "platform-order-setup refused: tofu plan stopped"),
                            (m.Stopped(3), "platform-order-setup refused: an attended mint or revoke stopped with exit 3: "
                                            "the result of the token request is not known; a token can exist with no key file; reconcile before a new run"),
                            (m.Stopped(2), "platform-order-setup refused: an attended mint or revoke stopped with exit 2: "
                                            "its arguments were refused; no new token is left; reconcile before a new run"),
                            (m.Stopped(None), "platform-order-setup refused: an attended mint or revoke stopped with exit None: "
                                               "the cause is not known; a token can exist with no key file; reconcile before a new run"),
                            (m.Stopped(1, " at step 2 of 4 (revoke)", "revoke"),
                             "platform-order-setup refused: an attended mint or revoke stopped at step 2 of 4 (revoke) with exit 1: "
                             "a refusal, no approval in time, or an OpenBao, network or file error; the token can still exist; reconcile before a new run"),
                            (m.Stopped(-9, " (revoke)", "revoke"), "platform-order-setup refused: an attended mint or revoke stopped (revoke) with exit -9: "
                                                                  "the cause is not known; the token can still exist; reconcile before a new run"),
                            (m.Stopped(1, " at the approval, before step 1", "revoke", "mint-token: the approval was not given in time"),
                             "platform-order-setup refused: an attended mint or revoke stopped at the approval, before step 1 with exit 1: "
                             "a refusal, no approval in time, or an OpenBao, network or file error "
                             "(mint-token said: mint-token: the approval was not given in time); "
                             "no listed step ran, so no token was made or revoked; a new run can start")):
            with self.subTest(error=type(error).__name__), patch.object(m, "main", side_effect=error), \
                 self.assertRaises(SystemExit) as stop:
                m.guarded(["state-buckets", SHA])
            self.assertEqual(stop.exception.code, text)
            if not isinstance(error, m.Refused):
                self.assertTrue(stop.exception.__suppress_context__)  # no traceback chain with the first error's text
        source = (FILES / "platform-order-setup").read_text()
        self.assertTrue(source.endswith('\nif __name__ == "__main__":\n    sys.exit(guarded(sys.argv[1:]))\n'))
        self.assertEqual([(m.Stopped(code).maybe_made) for code in (1, 2, 3, -9)], [False, False, True, True])

    def test_a_refused_dry_run_stops_before_any_write(self):
        ran = []

        def place(argv, **kwargs):
            ran.append(argv)
            if argv == ["--dry-run", "--only", "customers"]:
                raise m.Refused("invalid placement")
        job = types.SimpleNamespace(run=lambda *a, **kw: types.SimpleNamespace(returncode=0, stdout=b"{}"))
        rs = types.SimpleNamespace(PATH="/fixed/bin", load=lambda *a: types.SimpleNamespace(main=place))
        with patch.object(m, "RS", rs), patch.object(m, "_JOB", job), self.assertRaises(m.Refused):
            m.vultr_keys("/trusted")
        self.assertEqual(ran, [["--dry-run", "--only", "customers-read"], ["--dry-run", "--only", "customers"]])

    def test_the_identities_are_the_customers_keys_of_the_stack(self):
        text = (FILES.parents[3] / "tofu/vultr-identities/variables.tf").read_text()
        for identity, env_file in (("customers-read", "plan/customers.env"), ("customers", "apply/customers.env"),
                                   ("chatwoot-host-read", "plan/chatwoot-host.env"),
                                   ("chatwoot-host", "apply/chatwoot-host.env"),
                                   ("sure-host-read", "plan/sure-host.env"),
                                   ("sure-host", "apply/sure-host.env")):
            block = re.search(r"\n    " + re.escape(identity) + r" = \{(.*?)\n    \}", text, re.DOTALL)
            self.assertIsNotNone(block, identity)
            self.assertIn('"' + env_file + '"', block[1])
        self.assertEqual(m.VULTR_IDENTITIES, {"vultr-keys": ("customers-read", "customers"),
                                              "vultr-keys-chatwoot-host": ("chatwoot-host-read", "chatwoot-host"),
                                              "vultr-keys-sure-host": ("sure-host-read", "sure-host")})

    def test_the_chatwoot_mode_places_only_the_chatwoot_keys_dry_run_first(self):
        ran = []

        job = types.SimpleNamespace(run=lambda *a, **kw: types.SimpleNamespace(returncode=0, stdout=b"{}"))
        rs = types.SimpleNamespace(PATH="/fixed/bin", load=lambda *a: types.SimpleNamespace(main=lambda argv, **kw: ran.append(argv)))
        with patch.object(m, "RS", rs), patch.object(m, "_JOB", job):
            m.vultr_keys("/trusted", "vultr-keys-chatwoot-host")
        self.assertEqual(ran, [["--dry-run", "--only", "chatwoot-host-read"], ["--dry-run", "--only", "chatwoot-host"],
                               ["--only", "chatwoot-host-read"], ["--only", "chatwoot-host"]])


class KeyInput(unittest.TestCase):
    """Console-made keys: one key on the job's input for one fixed slot."""
    KEY = b"rk_live_" + b"S" * 30  # synthetic

    def owner(self, seen):
        rs = types.SimpleNamespace(ROLE_LOCK="gateway-role", require_owner_go=lambda *a: None)
        rs.host_lock = lambda name, shared=False: (seen.append((name, shared)) or 9)
        rs.load = lambda *args: self.fail("a key job reads no token and no source")
        rs.installed_source = lambda: types.SimpleNamespace(snapshot=lambda sha: "/fixture/source", checkout=lambda sha, dest: rs.unpack(None, dest, ("arcforgelabs-platform-" + sha,)))
        fake_loader = types.SimpleNamespace(name="test_owner", exec_module=lambda module: module.__dict__.update(rs.__dict__))
        return (patch.object(m.os, "geteuid", return_value=0),
                patch.object(m.importlib.machinery, "SourceFileLoader", return_value=fake_loader),
                patch.object(m.importlib.util, "spec_from_loader", return_value=importlib.util.spec_from_loader("test_owner", loader=None)))

    def test_each_slot_gives_the_input_to_place_key_for_its_one_target(self):
        for verb in ("place-key", "replace-key"):
            for slot, target in m.KEY_SLOTS.items():
                seen, ran = [], []

                def run(argv, **kwargs):
                    self.assertEqual(seen, [("order-setup", False), ("gateway-role", True)])
                    ran.append((argv, kwargs))
                    return subprocess.CompletedProcess(argv, 0, b"place-key: NAME added in FILE\n", b"")
                a, b, c = self.owner(seen)
                with a, b, c, patch.object(m.subprocess, "run", side_effect=run), \
                     patch.object(m.sys, "stdin", types.SimpleNamespace(buffer=io.BytesIO(self.KEY + b"\n"))), \
                     contextlib.redirect_stdout(io.StringIO()) as out, self.subTest(verb=verb, slot=slot):
                    self.assertEqual(m.main([verb, slot]), 0)
                    (argv, kwargs), = ran
                    self.assertEqual(argv, [m.PLACE_KEY, *target] + (["--replace"] if verb == "replace-key" else []))
                    self.assertEqual(kwargs["input"], self.KEY + b"\n")
                    self.assertNotIn("stdin", kwargs)
                    # The key is on the input only: never in argv, the environment or the output.
                    self.assertNotIn(self.KEY.decode(), str(argv) + str(kwargs["env"]) + out.getvalue())
                    self.assertIn("place-key: NAME added in FILE (slot " + slot + ")", out.getvalue())

    def test_remove_takes_only_the_one_time_vultr_owner_key_and_reads_no_input(self):
        ran = []

        def run(argv, **kwargs):
            ran.append((argv, kwargs))
            return subprocess.CompletedProcess(argv, 0, b"place-key: VULTR_API_KEY removed from apply/vultr-identities.env\n", b"")
        a, b, c = self.owner([])
        with a, b, c, patch.object(m.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()), \
             patch.object(m.sys, "stdin", types.SimpleNamespace(buffer=types.SimpleNamespace(read=lambda n: self.fail("input was read")))):
            self.assertEqual(m.main(["remove-key", "vultr-owner"]), 0)
        (argv, kwargs), = ran
        self.assertEqual(argv, [m.PLACE_KEY, "--remove", "apply/vultr-identities.env", "VULTR_API_KEY"])
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
        self.assertNotIn("input", kwargs)
        self.assertEqual(m.REMOVE_SLOTS, ("vultr-owner",))

    def test_the_owner_key_leaves_only_once_vultr_refuses_it(self):
        with tempfile.TemporaryDirectory() as work:
            env = Path(work) / "vultr-identities.env"
            env.write_text("AWS_ACCESS_KEY_ID=r2\nVULTR_API_KEY=OWNERKEY\n")
            asked = []
            for status in (401, 403):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    m.owner_key_is_off(env, "VULTR_API_KEY", ask=lambda key: asked.append(key) or status)
                self.assertIn(f"refuses the owner key ({status})", out.getvalue())
                self.assertNotIn("OWNERKEY", out.getvalue())
            self.assertEqual(asked, ["OWNERKEY", "OWNERKEY"])
            for status, said in ((200, "still accepts"), (0, "no answer"), (500, "500")):
                with self.subTest(status=status), self.assertRaisesRegex(m.Refused, said) as caught:
                    m.owner_key_is_off(env, "VULTR_API_KEY", ask=lambda key: status)
                self.assertNotIn("OWNERKEY", str(caught.exception))
            env.write_text("AWS_ACCESS_KEY_ID=r2\n")
            with contextlib.redirect_stdout(io.StringIO()) as out:
                m.owner_key_is_off(env, "VULTR_API_KEY", ask=lambda key: self.fail("asked with no key"))
                m.owner_key_is_off(Path(work) / "missing.env", "VULTR_API_KEY", ask=lambda key: self.fail("asked"))
            self.assertIn("nothing to check", out.getvalue())

    def test_a_live_owner_key_is_never_removed(self):
        with patch.object(m, "owner_key_is_off", side_effect=m.Refused("Vultr still accepts the owner key")), \
                patch.object(m.subprocess, "run") as run, self.assertRaises(m.Refused):
            m.key_slot("remove-key", "vultr-owner")
        run.assert_not_called()

    def test_an_empty_or_long_input_runs_nothing_and_a_refusal_never_shows_other_output(self):
        # self.KEY with no new line: an input that was cut off still has the form of a key.
        for data in (b"", b"\n", b"k" * (m.MAX_KEY_INPUT + 1), self.KEY, self.KEY[:-2]):
            with patch.object(m.subprocess, "run") as run, self.assertRaises(m.Refused):
                m.key_slot("place-key", "stripe-plan", io.BytesIO(data))
            run.assert_not_called()
        # place-key's own line goes on; any other line (a trace could hold the key) is dropped.
        noise = b"Traceback: " + self.KEY + b"\nplace-key: plan/stripe.env already holds TF_VAR_stripe_api_key; pass --replace to change it\n"
        with patch.object(m.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, b"", noise)), \
             self.assertRaises(m.Refused) as refused:
            m.key_slot("place-key", "stripe-plan", io.BytesIO(self.KEY + b"\n"))
        self.assertIn("already holds TF_VAR_stripe_api_key", str(refused.exception))
        self.assertNotIn(self.KEY.decode(), str(refused.exception))

    def test_the_real_place_key_takes_each_slot_and_no_slot_can_name_another_file(self):
        root = FILES.parents[3]
        pk_loader = importlib.machinery.SourceFileLoader("place_key", str(root / "scripts/gateway/place-key"))
        pk = importlib.util.module_from_spec(importlib.util.spec_from_loader(pk_loader.name, pk_loader))
        pk_loader.exec_module(pk)
        self.assertEqual(m.MAX_KEY_INPUT, pk.MAX_INPUT)
        sendgrid = "SG." + "G" * 22 + "." + "g" * 43  # synthetic
        local_pilot = '{"account":"cabc12","id":"11111111-2222-4333-8444-555555555555","owner":"owner@example.test"}'
        values = {"local-pilot-apply": local_pilot, "local-pilot-plan": local_pilot,
                  "vultr-owner": "V" * 36, "openai-boxes": "sk-proj-" + "O" * 40, "baseten-boxes": "AbCd1234." + "b" * 32, "meta-boxes": "MeTa5678_" + "m" * 32,
                  "boat": "boat_" + "q" * 40,
                  "website-sendgrid-plan": sendgrid, "website-sendgrid-apply": sendgrid}
        with tempfile.TemporaryDirectory() as work, patch.object(pk, "OWNER", os.getuid()), patch.object(pk, "require_local_owner_slot") :
            os.chmod(work, 0o700)
            for folder in ("plan", "apply"):
                os.mkdir(Path(work, folder), 0o700)
            for slot, target in m.KEY_SLOTS.items():
                value = values.get(slot, self.KEY.decode())
                if len(target) == 2:
                    path = Path(work, target[0])
                    path.write_text("AWS_ACCESS_KEY_ID=synthetic\n")
                    path.chmod(0o600)
                with self.subTest(slot=slot), contextlib.redirect_stdout(io.StringIO()) as out:
                    pk.main(list(target), stdin=value + "\n", secrets=work)
                    self.assertNotIn(value, out.getvalue())
                    placed = Path(work, target[0]).read_text()
                    self.assertIn(value, placed)
                    self.assertEqual(stat_mode(Path(work, target[0])), 0o600)
            with contextlib.redirect_stdout(io.StringIO()):
                pk.main(["--remove", *m.KEY_SLOTS["vultr-owner"]], secrets=work)
            self.assertEqual(Path(work, "apply/vultr-identities.env").read_text(), "AWS_ACCESS_KEY_ID=synthetic\n")
        self.assertEqual(sorted(m.KEY_SLOTS), ["baseten-boxes", "boat", "console-checkout", "local-pilot-apply", "local-pilot-plan", "meta-boxes", "metronome-console", "metronome-gateway", "openai-boxes", "runner-stripe", "stripe-apply", "stripe-plan", "vultr-owner", "website-sendgrid-apply", "website-sendgrid-plan"])


def stat_mode(path):
    return os.stat(path).st_mode & 0o777


def bucket(stack, **after):
    return {"address": 'cloudflare_r2_bucket.state["' + stack + '"]', "mode": "managed", "type": "cloudflare_r2_bucket", "change": {
        "actions": ["create"], "after": {"account_id": "fdc03af65091401927c0557d895df743",
                                         "name": "arcforge-platform-tfstate-" + stack, "location": "oc",
                                         "storage_class": "Standard", **after}}}


def plan(*rows):
    return {"resource_changes": [copy.deepcopy(row) for row in rows]}


class PlanGate(unittest.TestCase):
    def test_only_creates_of_the_named_state_buckets_are_admitted(self):
        self.assertEqual(m.planned_buckets(plan(bucket("stripe"), bucket("clawrouter-access"))), ["clawrouter-access", "stripe"])
        self.assertEqual(m.planned_buckets(plan(bucket("stripe"))), ["stripe"])
        site = {"address": "cloudflare_r2_bucket.website", "mode": "managed", "change": {"actions": ["create"], "after": {
            "account_id": "fdc03af65091401927c0557d895df743", "name": "arcforge-website", "location": "oc", "storage_class": "Standard"}}}
        self.assertEqual(m.planned_buckets(plan(bucket("website"), site)), ["arcforge-website", "website"])
        for change in ({"name": "arcforge-docs"}, {"location": "enam"}):
            other = copy.deepcopy(site); other["change"]["after"].update(change)
            with self.subTest(site=change), self.assertRaises(m.Refused):
                m.planned_buckets(plan(other))
        for address in ("cloudflare_r2_bucket.docs_site", 'cloudflare_r2_bucket.state["arcforge-website"]'):
            other = copy.deepcopy(site); other["address"] = address
            with self.subTest(address=address), self.assertRaises(m.Refused):
                m.planned_buckets(plan(other))
        quiet = [{"address": "cloudflare_r2_bucket.deploy_log", "change": {"actions": ["no-op"]}},
                 {"address": "data.cloudflare_zone.this", "mode": "data", "change": {"actions": ["read"]}}]
        self.assertEqual(m.planned_buckets(plan(*quiet)), [])
        bad = []
        for actions in (["update"], ["delete"], ["create", "delete"], ["delete", "create"], ["forget"]):
            row = bucket("stripe"); row["change"]["actions"] = actions; bad.append(plan(row))
        for other in (bucket("gateway-widgets"), bucket("console"), bucket("../stripe"),
                      {"address": "cloudflare_dns_record.chat", "change": {"actions": ["create"], "after": {}}},
                      {"address": "cloudflare_r2_bucket_lock.deploy_log", "change": {"actions": ["update"], "after": {}}},
                      {"address": "data.cloudflare_zone.this", "mode": "managed", "change": {"actions": ["read"]}}):
            bad.append(plan(other))
            bad.append(plan(bucket("stripe"), other))
        row = bucket("stripe"); row["previous_address"] = "cloudflare_r2_bucket.old"; bad.append(plan(row))
        row = bucket("stripe"); row["change"]["importing"] = {"id": "other"}; bad.append(plan(row))
        for change in ({"name": "arcforge-platform-tfstate-console"}, {"account_id": "0" * 32}, {"location": "enam"},
                       {"storage_class": "InfrequentAccess"}):
            bad.append(plan(bucket("stripe", **change)))
        bad += [plan(bucket("stripe"), bucket("stripe")), {**plan(bucket("stripe")), "errored": True},
                {**plan(bucket("stripe")), "deferred_changes": [{"reason": "x"}]}]
        for one in bad:
            with self.subTest(plan=one), self.assertRaises(m.Refused):
                m.planned_buckets(one)

    def test_platform_tofu_admits_only_the_four_fixed_bootstrap_commands(self):
        text = (FILES / "platform-tofu").read_text()
        fn = text[text.index("# >>> order-setup-args"):text.index("# <<< order-setup-args")]
        exclude = "-exclude=" + m.EXCLUDE
        good = [("init", "-input=false", "-lockfile=readonly", "-no-color"),
                ("plan", "-input=false", "-no-color", exclude, "-out=" + m.PLAN),
                ("show", "-json", m.PLAN), ("apply", "-input=false", "-no-color", m.PLAN)]
        bad = [("plan", "-input=false", "-no-color", "-out=" + m.PLAN),
               ("plan", "-input=false", "-no-color", '-exclude=cloudflare_r2_bucket.state["stripe"]', "-out=" + m.PLAN),
               ("plan", "-input=false", "-no-color", exclude, "-out=" + m.PLAN, "-destroy"),
               ("plan", "-input=false", "-no-color", exclude + " -destroy", "-out=" + m.PLAN),
               ("apply", "-input=false", "-no-color", "-auto-approve"), ("apply", "-input=false", "-no-color", "/tmp/" + m.PLAN),
               ("apply", "-input=false", "-no-color", m.PLAN, "-target=x"), ("destroy", "-auto-approve"),
               ("state", "rm", "x"), ("import", "a", "b"), ("output", "-json")]
        for stack in ("tofu/bootstrap", "tofu/stripe", "tofu/gateway-widgets", "tofu/customers", "tofu/bootstrap/../stripe"):
            for workspace in ("", "box-c0test"):
                for args in good + bad:
                    done = subprocess.run(["bash", "-c", fn + 'workspace="$1"; shift; order_setup_args "$@"', "x", workspace, stack, *args])
                    with self.subTest(stack=stack, workspace=workspace, args=args):
                        self.assertEqual(done.returncode == 0, stack == "tofu/bootstrap" and not workspace and args in good)
        # The job's own key file, and only for this job's bootstrap run.
        self.assertIn('[ "${PLATFORM_TOFU_JOB:-}" = order-setup ] && [ "$2" = bootstrap ]; then\n    file="$SECRETS/order-setup-job/bootstrap.env"', text)
        self.assertIn('[ "$job_context_ok" = 1 ] || die', text)
        # The flag is set in one place only, and only after the fixed command check passed.
        self.assertEqual(re.findall(r"order_setup_ok=\S+", text), ["order_setup_ok=0", "order_setup_ok=1"])
        gate = text[text.index('  if [ "${PLATFORM_TOFU_JOB:-}" = order-setup ]; then\n'):text.index("order_setup_ok=1")]
        self.assertTrue(gate.startswith('  if [ "${PLATFORM_TOFU_JOB:-}" = order-setup ]; then\n'
                                        '    order_setup_args "$@" || die "fixed order set-up command refused"\n'))
        self.assertNotIn("\n  fi", gate)

    def test_sure_profile_accepts_only_the_sure_target(self):
        text = (FILES / "platform-tofu").read_text()
        fn = text[text.index("# >>> order-setup-args"):text.index("# <<< order-setup-args")]
        for profile, selection, allowed in (
            ("sure-state-bucket", '-target=cloudflare_r2_bucket.state["sure-host"]', True),
            ("sure-state-bucket", "-exclude=" + m.EXCLUDE, False),
            ("sure-state-bucket", "-target=" + m.EXCLUDE, False),
            ("", '-target=cloudflare_r2_bucket.state["sure-host"]', False),
            ("clawrouter-staging-state-bucket", '-target=cloudflare_r2_bucket.state["clawrouter-staging"]', True),
            ("runner-canary-state-bucket", '-target=cloudflare_r2_bucket.state["runner-canary"]', True),
            ("clawrouter-staging-state-bucket", '-target=cloudflare_r2_bucket.state["sure-host"]', False),
            ("runner-canary-state-bucket", '-target=cloudflare_r2_bucket.state["sure-host"]', False),
        ):
            with self.subTest(profile=profile, selection=selection):
                done = subprocess.run(["bash", "-c", fn +
                                       'PLATFORM_TOFU_PROFILE="$1"; shift; order_setup_args "$@"',
                                       "x", profile, "tofu/bootstrap", "plan", "-input=false", "-no-color",
                                       selection, "-out=" + m.PLAN])
                self.assertEqual(done.returncode == 0, allowed)


CIPHER = b"passphrase: ENC[AES256_GCM,data:synthetic,type:str]\nsops:\n    age:\n        - recipient: age1synthetic\n    mac: ENC[AES256_GCM,data:synthetic,type:str]\n"


# What tofu init prints when R2 refuses a key, with provider text that must not reach the log.
TOFU_ERROR = ("\u2577\n\u2502 Error: Failed to get existing workspaces: operation error S3: ListObjectsV2, "
              "https response error StatusCode: 403, RequestID: synthetic-request, api error AccessDenied: Access Denied\n"
              "\u2502 key synthetic-key-id\n\u2575\n").encode()


class StopCause(unittest.TestCase):
    """tofu's error output becomes one fixed text of ours; its provider detail never shows."""

    def test_each_known_error_gets_its_cause_and_only_the_letters_of_the_headline(self):
        cases = (
            (TOFU_ERROR, "network", "the state bucket refused the new key (403) (OpenTofu: Failed to get existing workspaces)"),
            (b"Error: Failed to get existing workspaces: InvalidAccessKeyId", "network",
             "the state bucket did not accept the new key (401) (OpenTofu: Failed to get existing workspaces)"),
            (b"\xe2\x94\x82 Error: Failed to query available provider packages\n\xe2\x94\x82 dial tcp: i/o timeout", "network",
             "the provider download failed (OpenTofu: Failed to query available provider packages)"),
            (b"Error: Unsupported OpenTofu Core version", "tofu",
             "the installed OpenTofu is not the version tofu/bootstrap needs (OpenTofu: Unsupported OpenTofu Core version)"),
            (b"Error: NoSuchBucket: The specified bucket does not exist", "tofu",
             "the state bucket of tofu/bootstrap was not found (OpenTofu: NoSuchBucket)"),
            (b"Failed to get the data key required to decrypt the SOPS file.", "tofu",
             "the gateway did not decrypt the state passphrase file"),
            (b"platform-tofu: /x/order-setup-job/bootstrap.env: SECRETLINE is not an allowed name\n", "platform-tofu",
             "platform-tofu refused a line of the key file"),
            (b"platform-tofu: another run on this stack still holds /run/platform-tofu/bootstrap.lock after 3600 s", "platform-tofu",
             "a lock wait ran out; nothing ran"),
            (b"refused AccessDenied", "network", "the state bucket refused the new key (403)"),  # not platform-tofu's own text
            (b"", "unknown", "no known cause in the output"),
        )
        for stderr, kind, says in cases:
            with self.subTest(stderr=stderr):
                got = m.stop_cause(stderr)
                self.assertEqual(got, (kind, says))
                for secret in ("synthetic", "SECRETLINE", "RequestID", "/x/"):
                    self.assertNotIn(secret, got[1])

    def test_init_waits_for_a_new_key_and_other_steps_never_try_twice(self):
        for verb, codes, runs, ok in (("init", [1, 1, 0], 3, True), ("init", [1] * 6, 6, False), ("plan", [1, 0], 1, False)):
            calls = []

            def run(argv, **kwargs):
                calls.append(argv)
                code = codes[len(calls) - 1]
                return subprocess.CompletedProcess(argv, code, stdout=b"", stderr=TOFU_ERROR if code else b"")
            with self.subTest(verb=verb, codes=codes), patch.object(m.subprocess, "run", side_effect=run), \
                 patch.object(m.time, "sleep") as sleep, patch.object(m, "RS", types.SimpleNamespace(PATH="/fixed/bin")), \
                 contextlib.redirect_stderr(io.StringIO()) as err:
                if ok:
                    self.assertIsNone(m.tofu("/dest", verb))
                else:
                    with self.assertRaises(m.Refused) as stop:
                        m.tofu("/dest", verb)
                    self.assertEqual(str(stop.exception), f"tofu {verb} stopped: the state bucket refused the new key (403) "
                                                          "(OpenTofu: Failed to get existing workspaces)")
                self.assertEqual((len(calls), sleep.call_count), (runs, runs - 1))
                self.assertNotIn("synthetic", err.getvalue())

    def test_a_cause_that_is_not_a_key_or_network_error_stops_init_at_once(self):
        calls = []

        def run(argv, **kwargs):
            calls.append(argv)
            return subprocess.CompletedProcess(argv, 1, stdout=b"", stderr=b"Error: Unsupported OpenTofu Core version")
        with patch.object(m.subprocess, "run", side_effect=run), patch.object(m.time, "sleep") as sleep, \
             patch.object(m, "RS", types.SimpleNamespace(PATH="/fixed/bin")), self.assertRaises(m.Refused):
            m.tofu("/dest", "init")
        self.assertEqual((len(calls), sleep.call_count), (1, 0))


class Custody(unittest.TestCase):
    """Real files in a private folder; mint-token and platform-tofu are the replaced boundary."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name in ("plan", "apply", "keys", "customers", "tree"):
            (self.root / name).mkdir(mode=0o700)
        for name, value in (("SECRETS", self.root), ("JOB", self.root / "order-setup-job"),
                            ("STATE_KEY", self.root / "keys/stripe.sops.yaml"),
                            ("BACKUP_ENV", str(self.root / "customers/{box}-backup.env")),
                            ("RS", types.SimpleNamespace(PATH="/fixed/bin"))):
            p = patch.object(m, name, value); p.start(); self.addCleanup(p.stop)
        self.minted, self.runs, self.stop, self.plans, self.pid = [], [], set(), [], 4000
        self.tokens, self.codes = set(), {}  # the names that exist at the provider; a set exit code per action
        self.standing = []  # mint-token calls with the standing backup minter (no approval)
        enabled = self.root / "backup-minter.enabled"
        p = patch.object(m, "BACKUP_MINTER_ENABLED", str(enabled)); p.start(); self.addCleanup(p.stop)
        # No test waits for real: an init that stops with a 403 waits 15 s before each new try.
        p = patch.object(m.time, "sleep"); p.start(); self.addCleanup(p.stop)

    def popen(self, argv, **kwargs):
        """mint-token --job-approval: writes its env file or fails, as the real one does."""
        self.assertEqual(argv[:2], [m.MINT, "--job-approval"])
        self.assertEqual((kwargs["stdin"], kwargs["stdout"], kwargs["stderr"]), (subprocess.DEVNULL,) * 3)
        self.assertEqual(kwargs["env"], {"PATH": "/fixed/bin", "LANG": "C.UTF-8"})
        action, name = argv[2], argv[3]
        self.minted.append(argv[2:])
        # The real exit rules: 1 = stopped before the token request (or the
        # token was deleted again), 3 = the token can exist with no file.
        code = self.codes.get(action, 1 if action in self.stop else 0)
        if action == "mint" and code in (0, 3, -9):
            self.tokens.add(name)
        if action == "mint" and not code:
            target = Path(argv[argv.index("--env-file") + 1])
            self.assertFalse(target.exists())
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            os.write(fd, b"AWS_ACCESS_KEY_ID=synthetic-id\nAWS_SECRET_ACCESS_KEY=synthetic-private\n"); os.close(fd)
        if action == "revoke" and not code:
            if name in self.tokens:
                self.tokens.discard(name)
            elif "--missing-ok" not in argv:
                code = 1  # "no token named ...; nothing deleted"
        self.pid += 1
        return types.SimpleNamespace(pid=self.pid, wait=lambda: code)

    def run_tofu(self, argv, **kwargs):
        if argv[0] == m.MINT:  # mint-token with the standing minter: no approval, no Popen
            self.assertEqual((kwargs["stdin"], kwargs["stderr"]), (subprocess.DEVNULL, subprocess.PIPE))
            self.assertEqual(kwargs["env"], {"PATH": "/fixed/bin", "LANG": "C.UTF-8"})
            self.standing.append(argv[1:])
            code = self.codes.get(argv[1], 0)
            if argv[1] == "backup-key" and not code:
                fd = os.open(m.BACKUP_ENV.format(box=argv[2]), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                os.write(fd, b"r2_access_key_id=synthetic-id\nr2_secret_access_key=synthetic-private\n"); os.close(fd)
            return subprocess.CompletedProcess(argv, code, stdout=None, stderr=b"mint-token: synthetic stop")
        self.runs.append(argv[1:])
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
        # tofu prints provider text; the job reads it, and only our cause text reaches the job log.
        stderr = subprocess.PIPE if argv[1] == "tofu" else subprocess.DEVNULL
        self.assertEqual((kwargs["stdout"], kwargs["stderr"]), (subprocess.PIPE, stderr))
        self.assertNotIn("TF_CLI_ARGS", kwargs["env"])
        if argv[1] == "new-state-key":
            return subprocess.CompletedProcess(argv, 0, stdout=CIPHER)
        if argv[1] == "output":
            return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(self.outputs).encode())
        self.assertEqual(kwargs["env"]["PLATFORM_TOFU_JOB"], "order-setup")
        self.assertEqual(argv[1:3], ["tofu", "tofu/bootstrap"])
        if argv[3] == "apply":
            self.assertTrue((m.JOB / "bootstrap.env").exists())  # the key is there only while the job runs
        out = json.dumps(self.plans.pop(0)).encode() if argv[3] == "show" else b""
        stopped = argv[3] in self.stop
        return subprocess.CompletedProcess(argv, 1 if stopped else 0, stdout=out, stderr=TOFU_ERROR if stopped else b"")

    def job(self, fn, *args):
        with patch.object(m.subprocess, "Popen", side_effect=self.popen), patch.object(m.subprocess, "run", side_effect=self.run_tofu), \
             contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            try:
                return fn(*args)
            finally:
                self.out, self.err = out.getvalue(), err.getvalue()
                self.assertNotIn("synthetic-private", self.out + self.err)

    def test_the_state_key_is_made_once_and_a_second_run_gives_the_same_ciphertext(self):
        first = self.job(m.stripe_state_key, self.root / "tree")
        self.assertEqual(first, CIPHER)
        self.assertEqual(self.job(m.stripe_state_key, self.root / "tree"), first)
        self.assertEqual(self.runs, [["new-state-key", "tofu/stripe"]])
        m.exclusive(m.STATE_KEY, first)  # the role installed the reviewed file
        self.assertEqual(self.job(m.stripe_state_key, self.root / "tree"), first)
        self.assertEqual(len(self.runs), 1)
        m.STATE_KEY.write_bytes(CIPHER.replace(b"synthetic", b"another"))
        with self.assertRaisesRegex(m.Refused, "differ"):
            self.job(m.stripe_state_key, self.root / "tree")

    def test_the_state_key_job_never_makes_a_second_key_or_prints_plain_text(self):
        (self.root / "tree/secrets/tofu-state").mkdir(parents=True)
        (self.root / "tree/secrets/tofu-state/stripe.sops.yaml").write_bytes(CIPHER)
        with self.assertRaisesRegex(m.Refused, "role run"):
            self.job(m.stripe_state_key, self.root / "tree")
        self.assertEqual(self.runs, [])
        for bad in (b"", b"passphrase: plain-text-key\nsops:\n    mac: ENC[AES256_GCM,x]\n", b"passphrase: ENC[AES256_GCM,x]\n",
                    CIPHER + b"other: plain\n"):
            with self.subTest(bad=bad), self.assertRaises(m.Refused):
                m.ciphertext(bad)
        # A run that stopped after the reserve: the empty kept file stops the next run.
        m.custody(); m.exclusive(m.JOB / "stripe-state-key.sops.yaml", b"")
        (self.root / "tree/secrets/tofu-state/stripe.sops.yaml").unlink()
        with self.assertRaisesRegex(m.Refused, "never make a second key"):
            self.job(m.stripe_state_key, self.root / "tree")
        self.assertEqual(self.runs, [])

    def test_state_buckets_checks_the_plan_applies_it_and_always_ends_its_token(self):
        self.plans = [plan(bucket("stripe"), bucket("clawrouter-access")), plan()]
        self.job(m.state_buckets, self.root / "tree")
        exclude = "-exclude=" + m.EXCLUDE
        self.assertEqual([r[2:] for r in self.runs], [
            ["init", "-input=false", "-lockfile=readonly", "-no-color"],
            ["plan", "-input=false", "-no-color", exclude, "-out=order-setup.tfplan"], ["show", "-json", "order-setup.tfplan"],
            ["apply", "-input=false", "-no-color", "order-setup.tfplan"],
            ["plan", "-input=false", "-no-color", exclude, "-out=order-setup.tfplan"], ["show", "-json", "order-setup.tfplan"]])
        mint, revoke = self.minted
        name = mint[1]
        self.assertRegex(name, r"^platform-1166-bootstrap-[0-9a-f]{32}$")
        self.assertEqual(mint, ["mint", name, "--perm", "Workers R2 Storage Write", "--ttl", "1h", "--allow-ip", "194.195.127.214/32",
                                "--env-file", str(m.JOB / "bootstrap.env"), "--fields", "cf,s3"])
        self.assertEqual(revoke, ["revoke", name, "--only-ip", "194.195.127.214/32", "--missing-ok"])
        self.assertEqual(json.loads(self.out), {"stack": "tofu/bootstrap", "made": ["clawrouter-access", "stripe"], "applied": True})
        self.assertEqual(sorted(p.name for p in m.JOB.iterdir()), [])
        self.assertEqual(self.tokens, set())
        self.assertRegex(self.err, r"approval process 4001\n.*approval process 4002\n")

    def test_state_buckets_with_nothing_to_make_applies_nothing(self):
        self.plans = [plan()]
        self.job(m.state_buckets, self.root / "tree")
        self.assertNotIn("apply", [r[2] for r in self.runs])
        self.assertEqual(json.loads(self.out), {"stack": "tofu/bootstrap", "made": [], "applied": False})
        self.assertEqual([c[0] for c in self.minted], ["mint", "revoke"])
        self.assertEqual(list(m.JOB.iterdir()), [])

    def test_sure_bucket_job_reuses_custody_and_applies_only_the_selected_create(self):
        before = {"stripe": "arcforge-platform-tfstate-stripe"}
        output = {"actions": ["update"], "before": before, "after_unknown": False,
                  "after": {**before, "sure-host": "arcforge-platform-tfstate-sure-host"}}
        self.plans = [{**plan(bucket("sure-host")), "output_changes": {"state_buckets": output}}, plan()]
        approvals = []
        def delivery(child, action):
            approvals.append((child.pid, action))
        self.job(lambda: m.run("sure-state-bucket", None, self.root / "tree", delivery=delivery))
        selections = [args[5] for args in self.runs if args[2] == "plan"]
        self.assertEqual(selections, ['-target=cloudflare_r2_bucket.state["sure-host"]'] * 2)
        self.assertEqual([args[2] for args in self.runs], ["init", "plan", "show", "apply", "plan", "show"])
        self.assertEqual(json.loads(self.out), {"stack": "tofu/bootstrap", "made": ["sure-host"], "applied": True})
        self.assertEqual([args[0] for args in self.minted], ["mint", "revoke"])
        self.assertEqual(approvals, [(4001, "mint"), (4002, "revoke")])
        self.assertEqual((list(m.JOB.iterdir()), self.tokens), ([], set()))

    def test_sure_bucket_job_refuses_other_effects_and_revokes(self):
        dropped_entry = {"actions": ["update"], "before": {"stripe": "arcforge-platform-tfstate-stripe"},
                         "after": {"sure-host": "arcforge-platform-tfstate-sure-host"}}
        for result in (plan(bucket("stripe")), plan(bucket("sure-host"), bucket("stripe")),
                       {**plan(bucket("sure-host")), "resource_drift": [bucket("stripe")]},
                       {**plan(bucket("sure-host")), "output_changes": {"website_bucket": {"actions": ["update"]}}},
                       {**plan(bucket("sure-host")), "output_changes": {"state_buckets": dropped_entry}},
                       {**plan(), "output_changes": {"state_buckets": {"actions": ["delete"]}}}):
            self.plans, self.runs, self.minted = [result], [], []
            with self.subTest(plan=result), self.assertRaises(m.Refused):
                self.job(m.run, "sure-state-bucket", None, self.root / "tree")
            self.assertEqual([args[2] for args in self.runs], ["init", "plan", "show"])
            self.assertEqual([args[0] for args in self.minted], ["mint", "revoke"])
            self.assertEqual((list(m.JOB.iterdir()), self.tokens), ([], set()))

    def test_canary_bucket_owns_only_its_exact_plan_and_revokes(self):
        row = bucket("runner-canary")
        row["values"] = row.pop("change")["after"]
        present = {**plan(), "planned_values": {"root_module": {"resources": [row]}}}
        wrong = copy.deepcopy(present)
        wrong["planned_values"]["root_module"]["resources"][0]["values"]["name"] = "another-bucket"
        for result, allowed in ((plan(bucket("runner-canary")), True),
                                (plan(bucket("runner-canary"), bucket("sure-host")), False),
                                (plan(bucket("runner-canary", location="weur")), False),
                                (plan(), False), (wrong, False)):
            with self.subTest(plan=result):
                self.plans, self.runs, self.minted = [result, present], [], []
                args = ("runner-canary-state-bucket", None, self.root / "tree")
                if allowed:
                    self.job(m.run, *args)
                else:
                    with self.assertRaises(m.Refused):
                        self.job(m.run, *args)
                self.assertEqual("apply" in [r[2] for r in self.runs], allowed)
                self.assertEqual([args[0] for args in self.minted], ["mint", "revoke"])
                self.assertEqual((list(m.JOB.iterdir()), self.tokens), ([], set()))
        with self.assertRaises(m.Refused):
            m.planned_buckets(plan(bucket("runner-canary")))
        self.plans, self.runs, self.minted = [present], [], []
        self.job(m.run, "runner-canary-state-bucket", None, self.root / "tree")
        self.assertNotIn("apply", [r[2] for r in self.runs])

    def test_existing_staging_case_refresh_is_read_only_and_revokes(self):
        old = bucket("clawrouter-staging", id="arcforge-platform-tfstate-clawrouter-staging", jurisdiction="default")
        before = old.pop("change")["after"]
        after = dict(before, location="OC")
        drift = dict(old, change=dict(actions=["update"], before=before, after=after))
        noop = dict(old, change=dict(actions=["no-op"], before=after, after=after))
        present = dict(old, values=after)
        result = dict(plan(noop), resource_drift=[drift], planned_values={"root_module": {"resources": [present]}})
        for invalid in (None, "extra", "creation_date", "location", "other", "create", "planned", "output", "missing"):
            data = copy.deepcopy(result)
            row = data["resource_drift"][0]
            if invalid == "extra":
                data["resource_drift"].append(bucket("stripe"))
            elif invalid in ("location", "creation_date"):
                row["change"]["after"][invalid] = "unexpected"
            elif invalid == "other":
                row["address"] = bucket("clawrouter-router")["address"]
            elif invalid == "create":
                data["resource_changes"] = [bucket("clawrouter-staging")]
            elif invalid == "planned":
                data["planned_values"]["root_module"]["resources"][0]["values"] = before
            elif invalid == "output":
                data["output_changes"] = {"state_buckets": {"actions": ["update"]}}
            elif invalid == "missing":
                data["resource_changes"] = []
            self.plans, self.runs, self.minted = [data], [], []
            with self.subTest(invalid=invalid):
                args = ("clawrouter-staging-state-bucket", None, self.root / "tree")
                if invalid:
                    with self.assertRaises(m.Refused):
                        self.job(m.run, *args)
                else:
                    self.job(m.run, *args)
                self.assertNotIn("apply", [r[2] for r in self.runs])
                self.assertEqual([a[0] for a in self.minted], ["mint", "revoke"])
                self.assertEqual((list(m.JOB.iterdir()), self.tokens), ([], set()))

    def test_staging_bucket_owns_only_its_exact_plan_and_revokes(self):
        row = bucket("clawrouter-staging")
        row["values"] = row.pop("change")["after"]
        present = {**plan(), "planned_values": {"root_module": {"resources": [row]}}}
        wrong = copy.deepcopy(present)
        wrong["planned_values"]["root_module"]["resources"][0]["values"]["name"] = "another-bucket"
        for result, allowed in ((plan(bucket("clawrouter-staging")), True),
                                (plan(bucket("clawrouter-staging"), bucket("clawrouter-router")), False),
                                (plan(bucket("clawrouter-staging", location="weur")), False),
                                (plan(), False), (wrong, False)):
            with self.subTest(plan=result):
                self.plans, self.runs, self.minted = [result, present], [], []
                args = ("clawrouter-staging-state-bucket", None, self.root / "tree")
                if allowed:
                    self.job(m.run, *args)
                else:
                    with self.assertRaises(m.Refused):
                        self.job(m.run, *args)
                self.assertEqual("apply" in [r[2] for r in self.runs], allowed)
                self.assertEqual([args[0] for args in self.minted], ["mint", "revoke"])
                self.assertEqual((list(m.JOB.iterdir()), self.tokens), ([], set()))
        with self.assertRaises(m.Refused):
            m.planned_buckets(plan(bucket("clawrouter-staging")))
        self.plans, self.runs, self.minted = [present], [], []
        self.job(m.run, "clawrouter-staging-state-bucket", None, self.root / "tree")
        self.assertNotIn("apply", [r[2] for r in self.runs])

    def test_a_refused_plan_or_a_stopped_tofu_applies_nothing_and_still_ends_the_token(self):
        for plans, fail in (([plan(bucket("stripe"), bucket("gateway-widgets"))], set()), ([plan(bucket("console"))], set()),
                            ([], {"plan"}), ([], {"init"}), ([plan(bucket("stripe")), plan(bucket("stripe"))], set())):
            applies = len(plans) == 2  # only the case whose second plan is not empty reaches the apply
            self.plans, self.stop, self.runs, self.minted = plans, fail, [], []
            with self.subTest(plans=plans, fail=fail), self.assertRaises(m.Refused):
                self.job(m.state_buckets, self.root / "tree")
            self.assertEqual("apply" in [r[2] for r in self.runs], applies)
            self.assertEqual([c[0] for c in self.minted], ["mint", "revoke"])
            self.assertEqual((list(m.JOB.iterdir()), self.tokens), ([], set()))  # the token is ended: the job can run again
            # A stop after the apply still says what was made; a stop before it prints no receipt.
            self.assertEqual(self.out, json.dumps({"stack": "tofu/bootstrap", "made": ["stripe"], "applied": True}) + "\n" if applies else "")

    def test_a_mint_that_was_not_approved_leaves_nothing_and_asks_no_revoke(self):
        self.stop = {"mint"}
        with self.assertRaisesRegex(m.Refused, r"stopped \(mint\) with exit 1: a refusal, no approval in time, or an OpenBao, network or file error; no new token is left"):
            self.job(m.state_buckets, self.root / "tree")
        self.assertEqual([c[0] for c in self.minted], ["mint"])
        self.assertEqual((self.runs, list(m.JOB.iterdir())), ([], []))
        # Exit 2 (bad arguments) is also before the token request; the next run starts clean.
        self.stop, self.codes, self.minted, self.plans = set(), {"mint": 2}, [], []
        with self.assertRaises(m.Refused):
            self.job(m.state_buckets, self.root / "tree")
        self.assertEqual((self.runs, list(m.JOB.iterdir()), self.tokens), ([], [], set()))
        self.codes, self.minted, self.plans = {}, [], [plan()]
        self.job(m.state_buckets, self.root / "tree")
        self.assertEqual([c[0] for c in self.minted], ["mint", "revoke"])

    def test_a_mint_that_may_have_made_the_token_keeps_the_marker_and_the_next_run_ends_it(self):
        for code in (3, -9, 70):  # mint-token's MAYBE_MADE, a kill, an unknown code
            self.codes, self.minted, self.runs, self.tokens = {"mint": code}, [], [], set()
            with self.subTest(code=code):
                with self.assertRaises(m.Refused):
                    self.job(m.state_buckets, self.root / "tree")
                name = self.minted[0][1]
                self.assertEqual([p.name for p in m.JOB.iterdir()], ["state-buckets.pending"])  # no key file was written
                self.assertIn("may exist with no key file; the next run ends it", self.err)
                self.assertEqual(self.runs, [])
                self.codes, self.minted = {}, []
                with self.assertRaisesRegex(m.Refused, "nothing else ran"):
                    self.job(m.state_buckets, self.root / "tree")
                self.assertEqual((self.minted, self.runs, list(m.JOB.iterdir()), self.tokens), ([["revoke", name, "--only-ip", "194.195.127.214/32", "--missing-ok"]], [], [], set()))

    def test_a_marker_with_no_token_is_cleared_by_one_approved_revoke(self):
        # A run that was killed between its marker and its mint, or after its revoke.
        name = "platform-1166-bootstrap-" + "a" * 32
        m.custody(); m.exclusive(m.JOB / "state-buckets.pending", json.dumps({"token": name, "ttl": "1h"}).encode())
        with self.assertRaisesRegex(m.Refused, "nothing else ran"):
            self.job(m.state_buckets, self.root / "tree")
        self.assertEqual((self.minted, self.runs, list(m.JOB.iterdir())), ([["revoke", name, "--only-ip", "194.195.127.214/32", "--missing-ok"]], [], []))
        self.minted, self.plans = [], [plan(bucket("stripe")), plan()]
        self.job(m.state_buckets, self.root / "tree")  # the job is not blocked
        self.assertEqual([c[0] for c in self.minted], ["mint", "revoke"])
        self.assertEqual(json.loads(self.out)["made"], ["stripe"])

    def test_a_damaged_marker_holds_no_token_and_the_run_goes_on(self):
        for damaged in (b"", b'{"token": "platform-1166-boot', b"[]", b"null"):
            m.custody(); m.exclusive(m.JOB / "state-buckets.pending", damaged)
            self.minted, self.runs, self.plans = [], [], [plan()]
            with self.subTest(damaged=damaged):
                self.job(m.state_buckets, self.root / "tree")
                self.assertEqual([c[0] for c in self.minted], ["mint", "revoke"])
                self.assertEqual(list(m.JOB.iterdir()), [])
        # A marker that is not root-only is never trusted and never removed.
        m.exclusive(m.JOB / "state-buckets.pending", b"")
        os.chmod(m.JOB / "state-buckets.pending", 0o640)
        self.minted = []
        with self.assertRaisesRegex(m.Refused, "not a root-only file"):
            self.job(m.state_buckets, self.root / "tree")
        self.assertEqual((self.minted, [p.name for p in m.JOB.iterdir()]), ([], ["state-buckets.pending"]))

    def test_a_custody_file_must_be_a_plain_file_of_this_user_closed_to_all_others(self):
        path = self.root / "keys/held"
        m.exclusive(path, b"held")
        self.assertEqual((m.private(path), path.stat().st_mode & 0o777), (b"held", 0o600))
        for mode in (0o640, 0o604, 0o660, 0o644, 0o610, 0o601):
            os.chmod(path, mode)
            with self.subTest(mode=oct(mode)), self.assertRaises(m.Refused):
                m.private(path)
        os.chmod(path, 0o600)
        with patch.object(m.os, "geteuid", return_value=os.geteuid() + 1), self.assertRaises(m.Refused):
            m.private(path)  # another owner
        link = self.root / "keys/link"
        link.symlink_to(path)
        with self.assertRaises(OSError):
            m.private(link)
        with self.assertRaises(FileExistsError):
            m.exclusive(path, b"again")  # never writes over a file

    def test_a_revoke_that_fails_keeps_the_marker_and_the_next_run_does_only_the_revoke(self):
        self.plans, self.stop = [plan(bucket("stripe")), plan()], {"revoke"}
        with self.assertRaisesRegex(m.Refused, r"stopped \(revoke\) with exit 1: .* error; the token can still exist; "):
            self.job(m.state_buckets, self.root / "tree")
        name = self.minted[0][1]
        self.assertEqual([p.name for p in m.JOB.iterdir()], ["state-buckets.pending"])  # the key file is gone
        self.assertEqual(json.loads((m.JOB / "state-buckets.pending").read_text()), {"token": name, "ttl": "1h"})
        self.assertEqual(json.loads(self.out), {"stack": "tofu/bootstrap", "made": ["stripe"], "applied": True})  # not hidden by the stop
        self.runs, self.minted = [], []
        with self.assertRaises(m.Refused):  # still not approved: nothing else runs
            self.job(m.state_buckets, self.root / "tree")
        self.assertEqual((self.minted, self.runs), ([["revoke", name, "--only-ip", "194.195.127.214/32", "--missing-ok"]], []))
        self.stop, self.minted = set(), []
        with self.assertRaisesRegex(m.Refused, "now revoked; nothing else ran"):
            self.job(m.state_buckets, self.root / "tree")
        self.assertEqual((self.minted, self.runs, list(m.JOB.iterdir())), ([["revoke", name, "--only-ip", "194.195.127.214/32", "--missing-ok"]], [], []))
        (m.JOB / "state-buckets.pending").write_text(json.dumps({"token": "platform-bootstrap-apply"}))
        os.chmod(m.JOB / "state-buckets.pending", 0o600)
        self.minted = []
        with self.assertRaisesRegex(m.Refused, "names no token of this job"):
            self.job(m.state_buckets, self.root / "tree")
        self.assertEqual(self.minted, [])

    def test_stripe_state_keys_mints_only_a_missing_file_and_never_adds_to_one(self):
        self.job(m.stripe_state_keys)
        self.assertEqual(self.minted, [
            ["mint", "platform-stripe-" + kind + "-state", "--perm", "Workers R2 Storage Bucket Item " + right,
             "--bucket", "arcforge-platform-tfstate-stripe", "--ttl", "90d", "--allow-ip", "194.195.127.214/32",
             "--env-file", str(self.root / kind / "stripe.env"), "--fields", "s3"]
            for kind, right in (("plan", "Read"), ("apply", "Write"))])
        self.minted = []
        self.job(m.stripe_state_keys)  # both are there: no mint
        self.assertEqual(self.minted, [])
        (self.root / "apply/stripe.env").unlink()
        self.job(m.stripe_state_keys)  # a run that stopped after the first key goes on
        self.assertEqual([c[1] for c in self.minted], ["platform-stripe-apply-state"])
        (self.root / "plan/stripe.env").write_text("TF_VAR_stripe_api_key=rk_live_synthetic-private\n")
        os.chmod(self.root / "plan/stripe.env", 0o600)
        self.minted = []
        with self.assertRaisesRegex(m.Refused, "never adds to a file"):
            self.job(m.stripe_state_keys)
        self.assertEqual(self.minted, [])

    def test_state_setup_ends_an_earlier_token_alone_and_checks_the_key_files_before_any_approval(self):
        # An earlier run left its token: this run only ends it, with the single approval.
        self.plans, self.stop = [plan(bucket("stripe")), plan()], {"revoke"}
        with self.assertRaises(m.Refused):
            self.job(m.state_buckets, self.root / "tree")
        name = self.minted[0][1]
        self.stop, self.minted, self.runs = set(), [], []
        with self.assertRaisesRegex(m.Refused, "now revoked; nothing else ran"):
            self.job(m.state_setup, self.root / "tree")
        self.assertEqual((self.minted, self.runs, list(m.JOB.iterdir())),
                         ([["revoke", name, "--only-ip", "194.195.127.214/32", "--missing-ok"]], [], []))
        self.assertIsNone(m.BATCH)
        # A key file with no state keys stops the job before the sign-in.
        (self.root / "plan/stripe.env").write_text("TF_VAR_stripe_api_key=rk_live_synthetic-private\n")
        os.chmod(self.root / "plan/stripe.env", 0o600)
        self.minted = []
        with self.assertRaisesRegex(m.Refused, "never adds to a file"):
            self.job(m.state_setup, self.root / "tree")
        self.assertEqual((self.minted, self.runs, list(m.JOB.iterdir())), ([], [], []))

    def test_the_backup_key_takes_its_bucket_and_address_from_the_box_state_only(self):
        self.outputs = {"gateways": {"value": {"c0test": {"backup_bucket": "c0test-gw-backups", "public_ips": ["45.76.1.2"]}}}}
        self.job(m.backup_key, self.root / "tree", "c0test")
        self.assertEqual(self.runs, [["output", "tofu/customers@box-c0test"]])
        self.assertEqual(self.minted, [["mint", "c0test-gw-backups", "--perm", "Workers R2 Storage Bucket Item Write",
                                        "--bucket", "c0test-gw-backups", "--allow-ip", "45.76.1.2/32", "--fields", "s3",
                                        "--s3-names", "r2_access_key_id,r2_secret_access_key",
                                        "--env-file", str(self.root / "customers/c0test-backup.env")]])
        self.minted = []
        with self.assertRaisesRegex(m.Refused, "never writes over it"):
            self.job(m.backup_key, self.root / "tree", "c0test")
        (self.root / "customers/c0test-backup.env").unlink()
        self.outputs["gateways"]["value"]["c0test"]["public_ips"] = ["45.76.1.2", "2001:19f0:5:1::1"]
        self.job(m.backup_key, self.root / "tree", "c0test")
        self.assertEqual(self.minted[0][6:10], ["--allow-ip", "45.76.1.2/32", "--allow-ip", "2001:19f0:5:1::1/128"])
        (self.root / "customers/c0test-backup.env").unlink()
        row = {"backup_bucket": "c0test-gw-backups", "public_ips": ["45.76.1.2"]}
        for value in (None, {}, {"c9zzzz": row}, {"c0test": row, "c9zzzz": row}, {"c0test": {**row, "backup_bucket": "other"}},
                      {"c0test": {**row, "public_ips": []}}, {"c0test": {**row, "public_ips": ["10.0.0.4"]}},
                      {"c0test": {**row, "public_ips": ["0.0.0.0/0"]}}, {"c0test": {**row, "public_ips": ["45.76.1.2 --any-ip"]}},
                      {"c0test": {**row, "public_ips": [7]}}, {"c0test": {**row, "public_ips": ["45.76.1.2"] * 3}}):
            self.outputs, self.minted = {"gateways": {"value": value}}, []
            with self.subTest(value=value), self.assertRaises(m.Refused):
                self.job(m.backup_key, self.root / "tree", "c0test")
            self.assertEqual(self.minted, [])


    def test_with_the_standing_minter_the_backup_key_needs_no_approval(self):
        (self.root / "backup-minter.enabled").write_text("platform_backup_minter_enabled\n")
        self.outputs = {"gateways": {"value": {"c0test": {"backup_bucket": "c0test-gw-backups",
                                                          "public_ips": ["45.76.1.2", "2001:19f0:5:1::1"]}}}}
        self.job(m.backup_key, self.root / "tree", "c0test")
        self.assertEqual(self.minted, [])  # no attended mint, no approval
        self.assertEqual(self.standing, [["backup-key", "c0test", "--allow-ip", "45.76.1.2/32",
                                          "--allow-ip", "2001:19f0:5:1::1/128"]])
        self.assertTrue((self.root / "customers/c0test-backup.env").exists())
        # A failed mint says where it stopped; a token can exist with no file (exit 3).
        (self.root / "customers/c0test-backup.env").unlink()
        self.codes["backup-key"] = 3
        with self.assertRaisesRegex(m.Refused, "standing minter.*exit 3.*a token can exist with no key file"):
            self.job(m.backup_key, self.root / "tree", "c0test")

    def test_minter_check_runs_from_the_gateway_egress_and_a_failed_check_names_route_b(self):
        self.job(m.run, "minter-check", None, self.root / "tree")
        self.assertEqual(self.standing, [["minter-check", "--allow-ip", m.GATEWAY_IP]])
        self.assertEqual((self.minted, self.runs), ([], []))
        self.codes["minter-check"] = 4
        with self.assertRaisesRegex(m.Refused, "Route B"):
            self.job(m.run, "minter-check", None, self.root / "tree")


class RealMint(unittest.TestCase):
    """The real mint-token over real pipes, with a counted parent read and the
    fake Cloudflare of test-mint-token. It holds no test of its own."""

    def setUp(self):
        root = FILES.parents[3]
        loader = importlib.machinery.SourceFileLoader("mint_tests", str(root / "scripts/cloudflare/test-mint-token"))
        fake = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(fake)
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        os.chmod(self.root, 0o700)
        for name in ("plan", "apply", "state", "tree"):
            (self.root / name).mkdir(mode=0o700)
        self.state = self.root / "state"
        (self.state / "groups.json").write_text(json.dumps(fake.GROUPS + [
            {"id": "g-item-write", "name": "Workers R2 Storage Bucket Item Write", "scopes": ["com.cloudflare.edge.r2.bucket"]}]))
        (self.state / "existing.json").write_text("[]")
        curl = self.root / "curl"
        curl.write_text(fake.FAKE_CURL); curl.chmod(0o755)
        mint = self.root / "mint-token"
        mint.write_text("#!" + os.sys.executable + """ -I
import importlib.machinery, importlib.util, json, os, sys
loader = importlib.machinery.SourceFileLoader("mint_token", %r)
mt = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(mt)
os.environ.update(FAKE_STATE=%r, FAKE_VALUE="V" * 40)
mode = os.path.join(os.environ["FAKE_STATE"], "post-mode")
os.environ["FAKE_POST"] = open(mode).read() if os.path.exists(mode) else ""
mode = os.path.join(os.environ["FAKE_STATE"], "verify-mode")
if os.path.exists(mode):
    os.environ["FAKE_VERIFY"] = open(mode).read()
def read(**kwargs):
    with open(os.path.join(%r, "reads.log"), "a") as log:
        log.write(json.dumps(kwargs) + "\\n")
    if os.path.exists(os.path.join(os.environ["FAKE_STATE"], "no-approval")):
        mt.die("the approval was not given in time")
    return "M" * 40
mt.master_from_openbao = read
mt.main(sys.argv[1:], curl=%r)
""" % (str(root / "scripts/cloudflare/mint-token"), str(self.state), str(self.state), str(curl)))
        mint.chmod(0o755)
        for name, value in (("SECRETS", self.root), ("JOB", self.root / "order-setup-job"), ("MINT", str(mint)),
                            ("RS", types.SimpleNamespace(PATH=os.environ.get("PATH", "/usr/bin:/bin")))):
            p = patch.object(m, name, value); p.start(); self.addCleanup(p.stop)


class OneApproval(RealMint):
    """state-setup with the real mint-token batch mode over real pipes.

    Replaced: the parent read (one counted call), curl (the fake Cloudflare of
    test-mint-token) and platform-tofu. The step list, the wait between two
    steps and every file are real."""

    def setUp(self):
        super().setUp()
        self.plans, self.stop, self.runs, self.token_ip = [], set(), [], "194.195.127.214/32"

    def run_tofu(self, argv, **kwargs):
        self.runs.append(argv[3])
        if argv[3] == "init":
            # The 1 hour token is live at Cloudflare while tofu works with its key file.
            self.assertTrue((m.JOB / "bootstrap.env").exists())
            name = json.loads((m.JOB / "state-buckets.pending").read_text())["token"]
            (self.state / "existing.json").write_text(json.dumps([
                {"id": "tok-temp", "name": name, "condition": {"request_ip": {"in": [self.token_ip]}}}]))
        out = json.dumps(self.plans.pop(0)).encode() if argv[3] == "show" else b""
        return subprocess.CompletedProcess(argv, 1 if argv[3] in self.stop else 0, stdout=out, stderr=b"")

    def job(self):
        with patch.object(m.subprocess, "run", side_effect=self.run_tofu), \
             contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            try:
                return m.state_setup(self.root / "tree")
            finally:
                self.out, self.err = out.getvalue(), err.getvalue()
                self.assertNotIn("V" * 40, self.out + self.err)
                self.assertNotIn("M" * 40, self.out + self.err)
                self.assertIsNone(m.BATCH)

    def log(self, name):
        return (self.state / name).read_text() if (self.state / name).exists() else ""

    def test_buckets_and_both_state_keys_need_one_parent_read(self):
        self.plans = [plan(bucket("stripe"), bucket("clawrouter-access")), plan()]
        self.job()
        self.assertEqual(self.log("reads.log"), json.dumps({"job_approval": True}) + "\n")  # one read, one approval
        self.assertEqual(self.runs, ["init", "plan", "show", "apply", "plan", "show"])
        self.assertEqual(self.log("deleted.log"), "tok-temp\n")                             # the 1 hour token is ended
        self.assertEqual(sorted(p.name for p in m.JOB.iterdir()), [])                        # no key file, no marker
        for kind in ("plan", "apply"):
            text = (self.root / kind / "stripe.env").read_text()
            self.assertEqual([line.split("=")[0] for line in text.splitlines()], ["AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"])
            self.assertEqual(os.stat(self.root / kind / "stripe.env").st_mode & 0o777, 0o600)
        self.assertEqual(self.log("argv.log").count('"POST"'), 3)
        self.assertEqual(len(re.findall(r"approval process [0-9]+\n", self.err)), 1)
        covers = re.findall(r"this one approval covers (step [1-4] of 4: (?:mint|revoke) [a-z0-9-]+)\n", self.err)
        self.assertEqual([line.split(": ")[1].split(" ")[0] for line in covers], ["mint", "revoke", "mint", "mint"])
        self.assertIn('"made": ["clawrouter-access", "stripe"], "applied": true', self.out)
        self.assertIn("state keys minted for plan, apply", self.out)
        # A second run: both key files are there, so the list is the token and its revoke only.
        (self.state / "existing.json").write_text("[]")
        self.plans, self.runs = [plan()], []
        self.job()
        self.assertEqual(len(self.log("reads.log").splitlines()), 2)
        self.assertEqual(self.log("argv.log").count('"POST"'), 4)
        self.assertIn("no file (both are there)", self.out)

    def test_a_refused_plan_still_ends_the_token_and_mints_no_state_key(self):
        for plans, fail in (([plan(bucket("stripe"), bucket("gateway-widgets"))], set()), ([], {"init"})):
            self.setUp()
            self.plans, self.stop = plans, fail
            with self.subTest(fail=fail), self.assertRaises(m.Refused):
                self.job()
            self.assertEqual(len(self.log("reads.log").splitlines()), 1)
            self.assertEqual(self.log("deleted.log"), "tok-temp\n")
            self.assertEqual(self.log("argv.log").count('"POST"'), 1)
            self.assertEqual(sorted(p.name for p in m.JOB.iterdir()), [])
            self.assertFalse((self.root / "plan/stripe.env").exists() or (self.root / "apply/stripe.env").exists())

    def test_a_batch_mint_that_may_have_made_its_token_keeps_the_marker_and_the_next_run_ends_it(self):
        # Cloudflare's plain refusal: no token, so no marker stays and no revoke is asked.
        (self.state / "post-mode").write_text("refuse")
        with self.assertRaises(m.Stopped) as stop:
            self.job()
        self.assertEqual((stop.exception.maybe_made, list(m.JOB.iterdir()), self.runs), (False, [], []))
        self.assertIn("stopped at step 1 of 4 (mint) with exit 1: a refusal, no approval in time, or an OpenBao, network or file error "
                      "(mint-token said: mint-token: POST accounts/(removed)/tokens: code: 9109, message: refused); no new token is left", str(stop.exception))
        self.assertEqual(len(self.log("reads.log").splitlines()), 1)
        # The reply was lost: the token can exist with no file. The marker stays; no listed later step runs.
        (self.state / "post-mode").write_text("drop")
        with self.assertRaises(m.Stopped) as stop:
            self.job()
        self.assertTrue(stop.exception.maybe_made)
        self.assertIn("stopped at step 1 of 4 (mint) with exit 3: the result of the token request is not known "
                      "(mint-token said: mint-token: POST accounts/(removed)/tokens: curl exit 28); a token can exist with no key file", str(stop.exception))
        self.assertEqual(([p.name for p in m.JOB.iterdir()], self.runs), (["state-buckets.pending"], []))
        self.assertIn("may exist with no key file; the next run ends it", self.err)
        name = json.loads((m.JOB / "state-buckets.pending").read_text())["token"]
        self.assertEqual((self.log("deleted.log"), self.log("argv.log").count('"POST"')), ("", 2))
        self.assertFalse((self.root / "plan/stripe.env").exists() or (self.root / "apply/stripe.env").exists())
        # The next run ends that token alone, then the job is free.
        (self.state / "post-mode").unlink()
        (self.state / "existing.json").write_text(json.dumps([
            {"id": "tok-lost", "name": name, "condition": {"request_ip": {"in": ["194.195.127.214/32"]}}}]))
        with self.assertRaisesRegex(m.Refused, "nothing else ran"):
            self.job()
        self.assertEqual((self.log("deleted.log"), list(m.JOB.iterdir()), self.runs), ("tok-lost\n", [], []))
        (self.state / "existing.json").write_text("[]")
        self.plans = [plan()]
        self.job()
        self.assertEqual(self.runs, ["init", "plan", "show"])
        self.assertEqual(sorted(p.name for p in m.JOB.iterdir()), [])

    def test_a_marker_that_is_not_whole_is_removed_and_the_one_approval_run_goes_on(self):
        # A run that was killed while it wrote the marker: no token was asked for.
        m.JOB.mkdir(mode=0o700)
        (m.JOB / "state-buckets.pending").touch(mode=0o600)
        self.plans = [plan(bucket("stripe"), bucket("clawrouter-access")), plan()]
        self.job()
        self.assertEqual(len(self.log("reads.log").splitlines()), 1)  # one approval, with its list
        self.assertEqual(len(re.findall(r"this one approval covers step [1-4] of 4: ", self.err)), 4)
        self.assertIn("state keys minted for plan, apply", self.out)
        self.assertEqual(sorted(p.name for p in m.JOB.iterdir()), [])

    def test_an_approval_that_never_comes_says_so_and_leaves_nothing(self):
        # Run 1 of Deploy #1219: the stop gave no place and no exit code.
        (self.state / "no-approval").write_text("")
        with self.assertRaises(m.Stopped) as stop:
            self.job()
        # Deploy #1237 B (twice): the stop now names mint-token's own last line.
        self.assertEqual(str(stop.exception), "an attended mint or revoke stopped at the approval, before step 1 with exit 1: "
                         "a refusal, no approval in time, or an OpenBao, network or file error "
                         "(mint-token said: mint-token: the approval was not given in time); "
                         "no listed step ran, so no token was made or revoked; a new run can start")
        self.assertEqual((stop.exception.maybe_made, list(m.JOB.iterdir()), self.runs, self.log("argv.log").count('"POST"')), (False, [], [], 0))

    def test_a_revoke_step_that_fails_keeps_the_marker_and_mints_no_state_key(self):
        # The token at Cloudflare does not hold this job's one address: the revoke refuses it.
        self.token_ip = "203.0.113.9/32"
        self.plans = [plan(bucket("stripe")), plan()]
        with self.assertRaises(m.Stopped) as stop:
            self.job()
        self.assertIn("stopped at step 2 of 4 (revoke) with exit 1: a refusal, no approval in time, or an OpenBao, network or file error "
                      "(mint-token said: mint-token: '(removed)' (tok-temp) allows '203.0.113.9/32', not only '194.195.127.214/32' nothing deleted); "
                      "the token can still exist", str(stop.exception))
        self.assertEqual(self.log("deleted.log"), "")
        self.assertEqual([p.name for p in m.JOB.iterdir()], ["state-buckets.pending"])  # the key file is gone, the marker stays
        self.assertIn('"applied": true', self.out)                                      # the receipt still shows what was made
        self.assertEqual(self.log("argv.log").count('"POST"'), 1)
        self.assertFalse((self.root / "plan/stripe.env").exists() or (self.root / "apply/stripe.env").exists())

    def test_the_batch_child_gets_a_fixed_environment_and_runs_a_step_only_when_asked(self):
        # A person's sudo of the job leaves SUDO_USER in the job's own environment;
        # mint-token refuses batch with it, so the child must never get it.
        ready = json.dumps({"batch_ready": 1}).encode() + b"\n"
        done = json.dumps({"batch_step": 1, "of": 1, "done": "mint"}).encode() + b"\n"
        with patch.object(m.subprocess, "Popen") as popen, contextlib.redirect_stderr(io.StringIO()), \
             patch.dict(os.environ, {"SUDO_USER": "samuel", "SUDO_UID": "1000"}):
            child = popen.return_value
            child.pid, child.returncode = 4001, 1
            wrote = []
            child.stdin.write.side_effect = wrote.append
            # mint-token has not said that the person approved: the job asks for no step.
            for line in (b"", done):
                child.stdout.readline.side_effect = [line]
                with self.subTest(line=line), self.assertRaises(m.Stopped):
                    m.Batch([["mint", "a", "--env-file", "/x"]]).step(["mint", "a", "--env-file", "/x"])
                self.assertNotIn(b"next\n", wrote)
            child.stdout.readline.side_effect = [ready, done]
            batch = m.Batch([["mint", "a", "--env-file", "/x"]])
            batch.step(["mint", "a", "--env-file", "/x"])
            self.assertEqual((batch.done, wrote[-1]), (1, b"next\n"))
            for call in popen.call_args_list:
                self.assertEqual(call.kwargs["env"], {"PATH": m.RS.PATH, "LANG": "C.UTF-8"})
                self.assertEqual(call.args[0], [m.MINT, "--job-approval", "batch"])

    def test_a_step_that_is_not_the_next_listed_one_never_runs(self):
        with patch.object(m.subprocess, "Popen") as popen, contextlib.redirect_stderr(io.StringIO()):
            popen.return_value.pid = 4001
            batch = m.Batch([["mint", "a", "--env-file", "/x"], ["revoke", "a"]])
            for args in (["revoke", "a"], ["mint", "b", "--env-file", "/x"], ["mint", "a", "--env-file", "/y"], []):
                with self.subTest(args=args), self.assertRaisesRegex(m.Refused, "not the next step"):
                    batch.step(args)
            popen.assert_not_called()  # no sign-in is asked for a step that is not listed
            batch.close()
            # A wrong or missing line from mint-token stops the job: at the approval, or at the step.
            popen.return_value.returncode = 1  # where a child ended, it ended before its token request
            ready = json.dumps({"batch_ready": 2}).encode() + b"\n"
            for line in (b"", b"not json\n", json.dumps({"batch_step": 2, "of": 2, "done": "mint"}).encode() + b"\n"):
                code = "None: the cause is not known; a token can exist with no key file" if line else "1: a refusal"
                for lines, place in (([line], "the approval, before step 1"), ([ready, line], r"step 1 of 2 \(mint\)")):
                    batch = m.Batch([["mint", "a", "--env-file", "/x"], ["revoke", "a"]])  # a new child for each case
                    popen.return_value.stdout.readline.side_effect = lines
                    with self.subTest(lines=lines), self.assertRaisesRegex(m.Stopped, f"stopped at {place} with exit {code}") as stop:
                        batch.step(["mint", "a", "--env-file", "/x"])
                    # A line we do not know is no proof that no token was made.
                    self.assertEqual((stop.exception.maybe_made, batch.done), (bool(line), 0))


class ConsoleFirstKeys(RealMint):
    """console-key-scopes when tofu/console has no key file yet: the first set-up.

    The real mint-token batch mode over real pipes and the fake Cloudflare.
    Replaced: the parent read (one counted call), curl and the systemctl check."""

    # Cloudflare lists the Access app groups with an account and a zone scope.
    BOTH = ["Access: Apps and Policies Read", "Access: Apps and Policies Write"]
    BASE = ["Access: Organizations, Identity Providers, and Groups Read", "Workers KV Storage Read", "Workers KV Storage Write",
            "Workers Scripts Read", "Workers Scripts Write", "Access: Service Tokens Read", "D1 Read", "D1 Write",
            "Turnstile Read", "Turnstile Write", "Hyperdrive Read", "Hyperdrive Write"]  # Cloudflare's list today: "Turnstile Read", not "Turnstile Sites Read"
    ZONE = ["Zone Read", "Workers Routes Write"]

    def setUp(self):
        super().setUp()
        import tomllib
        repo = FILES.parents[3]
        self.rows = tomllib.loads((repo / m.ROTATION_PLAN).read_text())["add_perms_file"]
        (self.root / "tree" / "docs/secrets").mkdir(parents=True)
        self.plan = self.root / "tree" / m.ROTATION_PLAN
        self.write_plan(self.rows)
        groups = json.loads((self.state / "groups.json").read_text())

        def gid(name):
            return "g-" + re.sub(r"[^a-z0-9]+", "-", name.lower())
        self.gid = gid
        (self.state / "groups.json").write_text(json.dumps(
            groups + [{"id": gid(name), "name": name, "scopes": ["com.cloudflare.api.account"]} for name in self.BASE]
            + [{"id": gid(name), "name": name, "scopes": ["com.cloudflare.api.account", "com.cloudflare.api.account.zone"]}
               for name in self.BOTH]
            + [{"id": gid(name), "name": name, "scopes": ["com.cloudflare.api.account.zone"]} for name in self.ZONE]))
        # The master cannot read zones: mint-token takes the id from its fixed table, never a lookup.
        (self.state / "zones.json").write_text("[]")
        self.units = subprocess.CompletedProcess([], 0, stdout=b"", stderr=b"")
        self.preflights = []
        locks = patch.object(m, "LOCKS", []); locks.start(); self.addCleanup(locks.stop)

    def write_plan(self, rows):
        text = f'env_dir = "{self.root}"\nskip = ["platform-master"]\n[add_perms_file]\n'
        self.plan.write_text(text + "".join(f"{json.dumps(file)} = {json.dumps(perms)}\n" for file, perms in rows.items()))

    def job(self):
        real = subprocess.run

        def run(argv, **kwargs):
            if argv[0] == m.MINT:  # the checks before the approval: the real tool, no master
                self.assertEqual((argv[1], argv[-1]), ("mint", "--preflight"))
                self.assertEqual(self.reads(), 0)
                self.preflights.append(argv[2])
                return real(argv, **kwargs)
            self.assertEqual(argv[:2], ["/usr/bin/systemctl", "list-units"])
            return self.units
        with patch.object(m.subprocess, "run", side_effect=run), \
             contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            try:
                return m.console_key_scopes(str(self.root / "tree"))
            finally:
                self.out, self.err = out.getvalue(), err.getvalue()
                for secret in ("V" * 40, "M" * 40):
                    self.assertNotIn(secret, self.out + self.err)

    def reads(self):
        log = self.state / "reads.log"
        return len(log.read_text().splitlines()) if log.exists() else 0

    def posts(self):
        log = self.state / "argv.log"
        return log.read_text().count('"POST"') if log.exists() else 0

    def body(self):
        return json.loads((self.state / "post.json").read_text())

    def test_the_first_groups_of_each_key_are_the_ones_of_the_stack_readme(self):
        self.assertEqual(set(m.CONSOLE_FIRST_PERMS), {"plan", "apply"})
        self.assertTrue(all(name.endswith(" Read") for name in m.CONSOLE_FIRST_PERMS["plan"]))  # the plan key only reads
        self.assertEqual(m.CONSOLE_ZONE, "arcforge.au")
        readme = (FILES.parents[3] / "tofu/console/README.md").read_text()
        for kind in ("plan", "apply"):
            row = next(line for line in readme.splitlines() if line.startswith(f"| `{kind}/console.env` |"))
            for name in m.CONSOLE_FIRST_PERMS[kind]:
                self.assertIn(name, row)

    def test_one_approval_makes_both_keys_with_all_their_groups(self):
        self.job()
        self.assertEqual((self.preflights, self.reads(), self.posts()), (["platform-console-plan", "platform-console-apply"], 1, 2))
        self.assertEqual(json.loads((self.state / "reads.log").read_text()), {"job_approval": True})
        self.assertEqual(len(re.findall(r"approval process [0-9]+\n", self.err)), 1)
        self.assertEqual(re.findall(r"this one approval covers (step [1-4] of 4: [a-z]+ platform-console-[a-z]+)\n", self.err),
                         ["step 1 of 4: revoke platform-console-plan", "step 2 of 4: mint platform-console-plan",
                          "step 3 of 4: revoke platform-console-apply", "step 4 of 4: mint platform-console-apply"])
        self.assertFalse((self.state / "deleted.log").exists())  # no token of these names was there
        self.assertEqual(self.out, "platform-order-setup: plan/console.env now holds the new token platform-console-plan and its "
                                   "state key; it ends after 90 days\n"
                                   "platform-order-setup: apply/console.env now holds the new token platform-console-apply and its "
                                   "state key; it ends after 90 days\n"
                                   "platform-order-setup: first set-up of the console keys: plan/console.env, apply/console.env made\n")
        for kind in ("plan", "apply"):
            path = self.root / kind / "console.env"
            self.assertEqual([line.split("=")[0] for line in path.read_text().splitlines()],
                             ["CLOUDFLARE_API_TOKEN", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"])
            self.assertEqual(stat_mode(path), 0o600)
        # The last request is the apply key: its groups, each on its own resource.
        # The Access app group can take a zone too: it goes on the account only.
        body = self.body()
        self.assertEqual(body["name"], "platform-console-apply")
        self.assertEqual(body["condition"], {"request_ip": {"in": ["194.195.127.214/32"]}})
        account, bucket_policy, zone = body["policies"]
        self.assertEqual(account["resources"], {"com.cloudflare.api.account." + m.ACCOUNT: "*"})
        self.assertEqual([g["id"] for g in account["permission_groups"]], [self.gid(name) for name in (
            "Access: Apps and Policies Write", "Access: Organizations, Identity Providers, and Groups Read",
            "Workers KV Storage Write", "Workers Scripts Write")] + ["g-svc-write", self.gid("D1 Write"), self.gid("Turnstile Write"), self.gid("Hyperdrive Write")])
        self.assertEqual(bucket_policy["resources"], {"com.cloudflare.edge.r2.bucket." + m.ACCOUNT + "_default_arcforge-platform-tfstate-console": "*"})
        self.assertEqual(bucket_policy["permission_groups"], [{"id": "g-item-write"}])
        self.assertEqual(zone["resources"], {"com.cloudflare.api.account.zone.1af9a25123ee826ec7cada8aa2016376": "*"})  # arcforge.au only
        self.assertEqual([g["id"] for g in zone["permission_groups"]], [self.gid("Zone Read"), self.gid("Workers Routes Write"), "g-dns-write"])
        self.assertTrue(body["expires_on"])

    def test_a_run_that_stopped_after_the_first_key_goes_on_at_the_second(self):
        (self.root / "apply" / "console.env").write_text("CLOUDFLARE_API_TOKEN=" + "K" * 40 + "\nAWS_ACCESS_KEY_ID=i\nAWS_SECRET_ACCESS_KEY=h\n")
        (self.root / "apply" / "console.env").chmod(0o600)
        before = (self.root / "apply" / "console.env").read_text()
        self.job()
        self.assertEqual((self.preflights, self.reads(), self.posts()), (["platform-console-plan"], 1, 1))
        self.assertNotIn("K" * 40, self.out + self.err)
        self.assertTrue(self.out.endswith("first set-up of the console keys: plan/console.env made; apply/console.env was there and is left as it is\n"))
        self.assertEqual((self.root / "apply" / "console.env").read_text(), before)
        body = self.body()
        self.assertEqual(body["name"], "platform-console-plan")
        account, bucket_policy, zone = body["policies"]
        self.assertEqual([g["id"] for g in account["permission_groups"]], [self.gid(name) for name in (
            "Access: Apps and Policies Read", "Access: Organizations, Identity Providers, and Groups Read",
            "Workers KV Storage Read", "Workers Scripts Read", "Access: Service Tokens Read", "D1 Read", "Turnstile Read", "Hyperdrive Read")])
        self.assertEqual(bucket_policy["permission_groups"], [{"id": "g-item-read"}])
        self.assertEqual(zone["permission_groups"], [{"id": self.gid("Zone Read")}])

    def test_a_file_with_only_its_state_key_gets_a_token_line_and_keeps_the_key(self):
        # The gateway swap (27 Oct 2026) made apply/console.env with the state key only (Deploy #1237, run 2).
        path = self.root / "apply" / "console.env"
        path.write_text("AWS_ACCESS_KEY_ID=i\nAWS_SECRET_ACCESS_KEY=" + "M" * 40 + "\n")
        path.chmod(0o600)
        self.job()
        self.assertEqual((self.preflights, self.reads(), self.posts()), (["platform-console-plan", "platform-console-apply-cf"], 1, 2))
        self.assertEqual(re.findall(r"this one approval covers (step [1-4] of 4: [a-z]+ platform-console-[a-z-]+)\n", self.err),
                         ["step 1 of 4: revoke platform-console-plan", "step 2 of 4: mint platform-console-plan",
                          "step 3 of 4: revoke platform-console-apply-cf", "step 4 of 4: mint platform-console-apply-cf"])
        self.assertEqual(self.out, "platform-order-setup: plan/console.env now holds the new token platform-console-plan and its "
                                   "state key; it ends after 90 days\n"
                                   "platform-order-setup: apply/console.env now holds the new token platform-console-apply-cf; its "
                                   "state key was there and is kept; it ends after 90 days\n"
                                   "platform-order-setup: first set-up of the console keys: plan/console.env made; "
                                   "apply/console.env given its token line\n")
        lines = path.read_text().splitlines()
        self.assertEqual(lines[:2], ["AWS_ACCESS_KEY_ID=i", "AWS_SECRET_ACCESS_KEY=" + "M" * 40])  # the state key is kept
        self.assertEqual([line.split("=")[0] for line in lines], ["AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "CLOUDFLARE_API_TOKEN"])
        self.assertEqual(stat_mode(path), 0o600)
        # Its groups, as for a new apply key, and no bucket group: the state key is another token's.
        body = self.body()
        self.assertEqual(body["name"], "platform-console-apply-cf")
        self.assertEqual(body["condition"], {"request_ip": {"in": ["194.195.127.214/32"]}})
        account, zone = body["policies"]
        self.assertEqual([g["id"] for g in account["permission_groups"]], [self.gid(name) for name in (
            "Access: Apps and Policies Write", "Access: Organizations, Identity Providers, and Groups Read",
            "Workers KV Storage Write", "Workers Scripts Write")] + ["g-svc-write", self.gid("D1 Write"), self.gid("Turnstile Write"), self.gid("Hyperdrive Write")])
        self.assertEqual(zone["resources"], {"com.cloudflare.api.account.zone.1af9a25123ee826ec7cada8aa2016376": "*"})
        self.assertEqual([g["id"] for g in zone["permission_groups"]], [self.gid("Zone Read"), self.gid("Workers Routes Write"), "g-dns-write"])

    def test_a_token_that_an_earlier_run_left_with_no_file_is_revoked_first(self):
        # An earlier run made platform-console-plan and lost the reply: the token is there, no file.
        (self.state / "existing.json").write_text(json.dumps([
            {"id": "tok-left", "name": "platform-console-plan", "condition": {"request_ip": {"in": ["194.195.127.214/32"]}}}]))
        self.job()
        self.assertEqual((self.state / "deleted.log").read_text(), "tok-left\n")
        self.assertEqual((self.reads(), self.posts()), (1, 2))
        self.assertTrue((self.root / "plan" / "console.env").exists() and (self.root / "apply" / "console.env").exists())

    def test_a_token_of_that_name_open_to_other_addresses_is_left_and_stops_the_run(self):
        (self.state / "existing.json").write_text(json.dumps([
            {"id": "tok-other", "name": "platform-console-plan", "condition": {"request_ip": {"in": ["10.0.0.1/32"]}}}]))
        with self.assertRaisesRegex(m.Refused, r"stopped at step 1 of 4 \(revoke\)"):
            self.job()
        self.assertFalse((self.state / "deleted.log").exists())
        self.assertEqual(self.posts(), 0)

    def test_a_row_that_is_not_a_list_of_names_stops_before_the_approval(self):
        self.write_plan({**self.rows, "plan/console.env": "Zone"})
        with self.assertRaisesRegex(m.Refused, "names a permission group in a form this job does not take"):
            self.job()
        self.assertEqual((self.reads(), self.posts()), (0, 0))

    def test_a_stop_before_the_approval_costs_no_approval_and_makes_no_file(self):
        def open_folder():
            (self.root / "plan").chmod(0o755)

        def bad_group_form():
            self.write_plan({**self.rows, "plan/console.env": ["D1 Read; --any-ip"]})

        def other_file_open():
            (self.root / "apply" / "console.env").write_text("x=1\n")
            (self.root / "apply" / "console.env").chmod(0o644)

        def no_state_key():
            (self.root / "apply" / "console.env").write_text("TF_VAR_x=1\n")
            (self.root / "apply" / "console.env").chmod(0o600)

        for change, said in ((open_folder, r"the checks before the approval stopped for platform-console-plan with exit [1-9]"),
                             (no_state_key, r"apply/console\.env is there with no Cloudflare token and no state key; nothing changed"),
                             (bad_group_form, "names a permission group in a form this job does not take"),
                             (other_file_open, r"apply/console\.env is there, but not as a root-only file")):
            with self.subTest(change=change.__name__):
                self.doCleanups()
                self.setUp()
                change()
                with self.assertRaisesRegex(m.Refused, said):
                    self.job()
                self.assertEqual((self.reads(), self.posts()), (0, 0))
                self.assertNotIn("approval process", self.err)
                self.assertFalse((self.root / "plan" / "console.env").exists())

    def test_an_approval_that_never_comes_makes_nothing(self):
        (self.state / "no-approval").write_text("")
        with self.assertRaisesRegex(m.Refused, "an attended mint or revoke stopped at the approval, before step 1"):
            self.job()
        self.assertEqual((self.reads(), self.posts()), (1, 0))
        self.assertFalse((self.root / "plan" / "console.env").exists() or (self.root / "apply" / "console.env").exists())

    def test_a_group_that_cloudflare_does_not_list_stops_the_mint_before_any_token(self):
        groups = [g for g in json.loads((self.state / "groups.json").read_text()) if not g["name"].startswith("Turnstile")]
        (self.state / "groups.json").write_text(json.dumps(groups))
        with self.assertRaisesRegex(m.Refused, r"stopped at step 2 of 4 \(mint\)") as stop:
            self.job()
        self.assertFalse(stop.exception.maybe_made)
        self.assertEqual((self.reads(), self.posts()), (1, 0))
        self.assertFalse((self.root / "plan" / "console.env").exists() or (self.root / "apply" / "console.env").exists())


class KeyScopes(RealMint):
    """The fixture of the key-scopes jobs: console-key-scopes with the real mint-token rotate and the fake Cloudflare.

    Replaced: the parent read (one counted call), curl and the systemctl check.
    The reviewed plan's own [add_perms_file] rows, the env files and every
    line of the job are real."""

    OLD = {"plan": "P" * 40, "apply": "A" * 40}

    def setUp(self):
        super().setUp()
        import tomllib
        repo = FILES.parents[3]
        self.rows = tomllib.loads((repo / m.ROTATION_PLAN).read_text())["add_perms_file"]
        (self.root / "tree" / "docs/secrets").mkdir(parents=True)
        self.plan = self.root / "tree" / m.ROTATION_PLAN
        self.write_plan(self.rows)
        groups = json.loads((self.state / "groups.json").read_text())
        # Cloudflare's list as it is read today: "Turnstile Read", not the README's "Turnstile Sites Read".
        names = ["Access: Service Tokens Read", "D1 Read", "D1 Write", "Turnstile Read", "Turnstile Write", "Hyperdrive Read", "Hyperdrive Write",
                 "Access: Apps and Policies Read", "Access: Apps and Policies Write"]  # the keycloak-host rows of the same plan
        (self.state / "groups.json").write_text(json.dumps(groups + [
            {"id": "g-" + name.lower().replace(": ", "-").replace(" ", "-"), "name": name, "scopes": ["com.cloudflare.api.account"]}
            for name in names]))
        self.tokens = [{"id": "tok-" + kind, "name": "platform-console-" + kind + "-20261104", "expires_on": "2099-01-01T00:00:00Z",
                        "condition": {"request_ip": {"in": ["194.195.127.214/32"]}},
                        "policies": [{"id": "p", "effect": "allow", "resources": {"com.cloudflare.api.account.x": "*"},
                                      "permission_groups": [{"id": "g-r2-read", "name": "Workers R2 Storage Read"}]}]}
                       for kind in ("plan", "apply")]
        self.tokens.append({"id": "tok-other", "name": "platform-stripe-plan-state", "policies": self.tokens[0]["policies"]})
        (self.state / "existing.json").write_text(json.dumps(self.tokens))
        (self.state / "verify.json").write_text(json.dumps(
            {value: {"id": "tok-" + kind, "status": "active"} for kind, value in self.OLD.items()}))
        self.files = {}
        for kind, value in self.OLD.items():
            self.files[kind] = self.root / kind / "console.env"
            self.files[kind].write_text(f"CLOUDFLARE_API_TOKEN={value}\nAWS_ACCESS_KEY_ID=tok-{kind}\nAWS_SECRET_ACCESS_KEY=h\nTF_VAR_x=keep\n")
            self.files[kind].chmod(0o600)
        (self.root / "plan" / "stripe.env").write_text("AWS_ACCESS_KEY_ID=tok-other\nAWS_SECRET_ACCESS_KEY=h\n")
        (self.root / "plan" / "stripe.env").chmod(0o600)
        self.units = subprocess.CompletedProcess([], 0, stdout=b"", stderr=b"")
        self.preflights = 0
        locks = patch.object(m, "LOCKS", []); locks.start(); self.addCleanup(locks.stop)  # no lock of another test's main()

    def write_plan(self, rows, skip=("platform-master",), env_dir=None):
        text = f'env_dir = "{env_dir or self.root}"\nskip = {json.dumps(list(skip))}\n[add_perms_file]\n'
        self.plan.write_text(text + "".join(f"{json.dumps(file)} = {json.dumps(perms)}\n" for file, perms in rows.items()))

    def reads(self):
        log = self.state / "reads.log"
        return len(log.read_text().splitlines()) if log.exists() else 0

    def deleted(self):
        log = self.state / "deleted.log"
        return log.read_text().split() if log.exists() else []


class ConsoleKeyScopes(KeyScopes):
    """console-key-scopes on the KeyScopes fixture."""

    def job(self):
        real = subprocess.run

        def systemctl(argv, **kwargs):
            if argv[0] == m.MINT:  # the checks before the approval: the real tool, no master
                self.assertEqual(argv[1:], ["rotate", "--plan", str(self.plan), "--only-file", "plan/console.env",
                                            "--only-file", "apply/console.env", "--preflight"])
                self.assertEqual(self.reads(), 0)
                self.preflights += 1
                return real(argv, **kwargs)
            self.assertEqual(argv[:2], ["/usr/bin/systemctl", "list-units"])
            self.assertEqual(argv[-1], "platform-apply-console-*")
            return self.units
        with patch.object(m.subprocess, "run", side_effect=systemctl), \
             contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            try:
                return m.console_key_scopes(str(self.root / "tree"))
            finally:
                self.out, self.err = out.getvalue(), err.getvalue()
                for secret in ("V" * 40, "M" * 40, *self.OLD.values()):
                    self.assertNotIn(secret, self.out + self.err)

    def test_the_plan_of_the_repo_names_groups_for_the_two_files_of_the_job(self):
        self.assertLessEqual(set(m.CONSOLE_KEY_FILES), set(self.rows))
        self.assertEqual(m.CONSOLE_KEY_FILES, ("plan/console.env", "apply/console.env"))
        # The plan's folder is the job's own (SECRETS is replaced in these tests, so read the source).
        import tomllib
        env_dir = tomllib.loads((FILES.parents[3] / m.ROTATION_PLAN).read_text())["env_dir"]
        self.assertIn('\nSECRETS = Path("' + env_dir + '")\n', (FILES / "platform-order-setup").read_text())
        # The plan key only reads; the apply key writes.
        self.assertTrue(all(name.endswith(" Read") for perm in self.rows["plan/console.env"] for name in perm.split("|")))
        self.assertTrue(all(name.endswith(" Write") for perm in self.rows["apply/console.env"] for name in perm.split("|")))

    def test_one_approval_replaces_both_tokens_and_adds_the_groups(self):
        self.job()
        self.assertEqual((self.preflights, self.reads()), (1, 1))
        self.assertEqual(json.loads((self.state / "reads.log").read_text()), {"job_approval": True})
        self.assertRegex(self.err, r"\Aplatform-order-setup: approval process [1-9][0-9]*\n\Z")
        day = r"20[0-9]{6}"
        self.assertRegex(self.out, r"(?m)^platform-order-setup: apply/console\.env now holds the token platform-console-apply-" + day
                         + r" in place of platform-console-apply-20261104, which is deleted; added: Access: Service Tokens Write; "
                         r"D1 Write; Turnstile Write; Hyperdrive Write; it expires 20[0-9]{2}-[0-9]{2}-[0-9]{2}$")
        self.assertRegex(self.out, r"(?m)^platform-order-setup: plan/console\.env now holds the token platform-console-plan-" + day
                         + r" in place of platform-console-plan-20261104, which is deleted; added: Access: Service Tokens Read; "
                         r"D1 Read; Turnstile Read; Hyperdrive Read; it expires ")
        self.assertTrue(self.out.endswith("platform-order-setup: the console keys hold their permission groups (2 replaced, 0 left as they are)\n"))
        self.assertEqual(sorted(self.deleted()), ["tok-apply", "tok-plan"])
        for kind in ("plan", "apply"):
            lines = self.files[kind].read_text().splitlines()
            self.assertEqual(lines[0], "CLOUDFLARE_API_TOKEN=" + "V" * 40)
            self.assertEqual(lines[1], "AWS_ACCESS_KEY_ID=tok-new")
            self.assertEqual(lines[3], "TF_VAR_x=keep")
            self.assertEqual(stat_mode(self.files[kind]), 0o600)
        # No other token and no other file is touched.
        self.assertEqual((self.root / "plan" / "stripe.env").read_text(), "AWS_ACCESS_KEY_ID=tok-other\nAWS_SECRET_ACCESS_KEY=h\n")
        body = json.loads((self.state / "post.json").read_text())
        self.assertEqual(body["condition"], {"request_ip": {"in": ["194.195.127.214/32"]}})
        self.assertEqual(body["policies"][0]["permission_groups"], [{"id": "g-r2-read"}])

    def test_a_second_run_changes_nothing(self):
        held = {"plan": ["Access: Service Tokens Read", "D1 Read", "Turnstile Read", "Hyperdrive Read"],
                "apply": ["Access: Service Tokens Write", "D1 Write", "Turnstile Write", "Hyperdrive Write"]}
        for token in self.tokens[:2]:
            kind = token["id"][4:]
            token["policies"] = token["policies"] + [{"id": "p2", "effect": "allow", "resources": {},
                                                      "permission_groups": [{"id": "x", "name": name} for name in held[kind]]}]
        (self.state / "existing.json").write_text(json.dumps(self.tokens))
        before = {kind: path.read_text() for kind, path in self.files.items()}
        self.job()
        self.assertEqual(self.out, "platform-order-setup: the token platform-console-apply-20261104 holds its permission groups; no change\n"
                                   "platform-order-setup: the token platform-console-plan-20261104 holds its permission groups; no change\n"
                                   "platform-order-setup: the console keys hold their permission groups (0 replaced, 2 left as they are)\n")
        self.assertEqual({kind: path.read_text() for kind, path in self.files.items()}, before)
        self.assertEqual(self.deleted(), [])
        self.assertFalse((self.state / "post.json").exists())

    def test_a_stop_before_the_approval_costs_no_approval(self):
        def no_plan_row():
            self.write_plan({"plan/console.env": self.rows["plan/console.env"]})

        def no_plan_file():
            self.plan.unlink()

        def no_table():
            self.plan.write_text(f'env_dir = "{self.root}"\n')

        def bad_toml():
            self.plan.write_text("not toml [")

        def other_folder():
            self.write_plan(self.rows, env_dir="/etc/arcforge/secrets/other")

        def open_env_file():
            self.files["plan"].chmod(0o640)

        def linked_env_file():
            self.files["plan"].unlink()
            self.files["plan"].symlink_to(self.root / "plan" / "stripe.env")

        def folder_env_file():
            self.files["plan"].unlink()
            self.files["plan"].mkdir(mode=0o700)

        def apply_running():
            self.units = subprocess.CompletedProcess([], 0, stdout=b"platform-apply-console-17-4.service loaded active running x\n")

        def check_failed():
            self.units = subprocess.CompletedProcess([], 1, stdout=b"")
        for change, said in ((no_plan_row, "names no permission groups for the two console env files"),
                             (no_plan_file, "names no permission groups"), (no_table, "names no permission groups"),
                             (bad_toml, "names no permission groups"),
                             (other_folder, "names another secrets folder; nothing changed"),
                             (open_env_file, r"plan/console\.env is there, but not as a root-only file; nothing changed"),
                             (linked_env_file, r"plan/console\.env is there, but not as a root-only file"),
                             (folder_env_file, r"plan/console\.env is there, but not as a root-only file"),
                             (apply_running, "a console apply is running, or the check for one failed; nothing changed"),
                             (check_failed, "a console apply is running, or the check for one failed")):
            with self.subTest(change=change.__name__):
                self.doCleanups()
                self.setUp()
                change()
                with self.assertRaisesRegex(m.Refused, said):
                    self.job()
                self.assertEqual((self.preflights, self.reads()), (0, 0))
                self.assertEqual(self.err, "")
                self.assertEqual(self.deleted(), [])

    def test_a_stale_env_file_stops_the_job_before_the_approval(self):
        # A job folder with a dead token (a bootstrap.env that a stopped run left), or a dead console token.
        def stale_job_file():
            (self.root / "order-setup-job").mkdir(mode=0o700)
            (self.root / "order-setup-job" / "bootstrap.env").write_text("CLOUDFLARE_API_TOKEN=" + "D" * 40 + "\n")
            (self.root / "order-setup-job" / "bootstrap.env").chmod(0o600)
            verify = json.loads((self.state / "verify.json").read_text())
            (self.state / "verify.json").write_text(json.dumps({**verify, "D" * 40: {"id": "tok-dead", "status": "disabled"}}))
            return r"\S+/order-setup-job/bootstrap\.env: CLOUDFLARE_API_TOKEN did not verify as a live token; nothing changed"

        def dead_console_token():
            (self.state / "verify.json").write_text(json.dumps({self.OLD["plan"]: {"id": "tok-plan", "status": "active"},
                                                               self.OLD["apply"]: {"id": "tok-apply", "status": "expired"}}))
            return (r"\S+/apply/console\.env: CLOUDFLARE_API_TOKEN did not verify as a live token; "
                    r"\S+/apply/console\.env: --only-file names a file with no live CLOUDFLARE_API_TOKEN line; nothing changed")
        def two_token_lines():
            with open(self.files["plan"], "a") as stream:
                stream.write("CLOUDFLARE_API_TOKEN=" + "E" * 40 + "\n")
            return (r"\S+/plan/console\.env: holds more than one CLOUDFLARE_API_TOKEN line; "
                    r"\S+/plan/console\.env: --only-file names a file with no live CLOUDFLARE_API_TOKEN line; nothing changed")
        for change in (stale_job_file, dead_console_token, two_token_lines):
            with self.subTest(change=change.__name__):
                self.doCleanups()
                self.setUp()
                said = change()
                before = {kind: path.read_text() for kind, path in self.files.items()}
                with self.assertRaisesRegex(m.Refused, r"\Athe checks before the approval stopped: " + said
                                            + r"; no approval was asked for; fix the cause, then run again\Z"):
                    self.job()
                self.assertEqual((self.preflights, self.reads()), (1, 0))
                self.assertEqual(self.out + self.err, "")
                self.assertEqual({kind: path.read_text() for kind, path in self.files.items()}, before)
                self.assertEqual(self.deleted(), [])

    def test_an_approval_that_never_comes_changes_nothing_and_says_so(self):
        (self.state / "no-approval").write_text("")
        before = {kind: path.read_text() for kind, path in self.files.items()}
        with self.assertRaisesRegex(m.Refused, r"\Athe token change stopped before any change, with exit 1: a refusal, no approval "
                                               r"in time, or an OpenBao, Cloudflare, network or file error; nothing changed; run again\Z"):
            self.job()
        self.assertEqual({kind: path.read_text() for kind, path in self.files.items()}, before)
        self.assertEqual(self.out, "")
        self.assertEqual(self.deleted(), [])

    def test_a_stop_at_the_checks_names_its_cause_and_changes_nothing(self):
        def no_group():
            groups = [g for g in json.loads((self.state / "groups.json").read_text()) if not g["name"].startswith("Turnstile")]
            (self.state / "groups.json").write_text(json.dumps(groups))
            return (r"\Athe token change stopped at its checks: add_perms plan/console\.env: 'Turnstile Sites Read\|Turnstile Read' "
                    r"is not an account permission group; nothing changed; fix the cause, then run again\Z")

        def foreign_token():
            # Live, so the checks before the approval pass; not a platform- token of the account's list.
            (self.state / "verify.json").write_text(json.dumps({self.OLD["plan"]: {"id": "tok-plan", "status": "active"},
                                                               self.OLD["apply"]: {"id": "tok-foreign", "status": "active"}}))
            return (r"\Athe token change stopped at its checks: \S+/apply/console\.env: CLOUDFLARE_API_TOKEN did not verify as a live token; "
                    r"\S+/apply/console\.env: --only-file names a file with no live CLOUDFLARE_API_TOKEN line; nothing changed; fix")

        def made_today():
            self.tokens[0]["name"] = "platform-console-plan-" + today()
            (self.state / "existing.json").write_text(json.dumps(self.tokens))
            return r"\Athe token change stopped at its checks: platform-console-plan-20[0-9]{6}: was made today; nothing changed; fix"

        def skipped():
            self.write_plan(self.rows, skip=("platform-master", "platform-console-apply"))
            return (r"\Athe token change stopped at its checks: platform-console-apply-20261104: --only-file names a token that "
                    r"the plan skips; nothing changed; fix")

        def today():
            import datetime
            return datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d")
        for change in (no_group, foreign_token, made_today, skipped):
            with self.subTest(change=change.__name__):
                self.doCleanups()
                self.setUp()
                before = {kind: path.read_text() for kind, path in self.files.items()}
                day = today()
                try:
                    with self.assertRaisesRegex(m.Refused, change()):
                        self.job()
                except AssertionError:
                    if day == today():  # not a run across the end of the UTC day
                        raise
                    continue
                self.assertEqual(self.reads(), 1)
                self.assertEqual({kind: path.read_text() for kind, path in self.files.items()}, before)
                self.assertEqual(self.deleted(), [])
                self.assertFalse((self.state / "post.json").exists())

    def test_a_new_token_that_fails_its_check_is_deleted_and_the_old_one_is_kept_and_named(self):
        (self.state / "verify-mode").write_text("disabled")
        before = {kind: path.read_text() for kind, path in self.files.items()}
        with self.assertRaisesRegex(m.Refused, r"\A2 token\(s\) did not change \(platform-console-apply-20261104, platform-console-plan-20261104\): "
                                               r"the new token did not pass its check or its env file could not be written, and it was deleted; "
                                               r"the old token is kept; run again\Z"):
            self.job()
        self.assertEqual({kind: path.read_text() for kind, path in self.files.items()}, before)
        self.assertEqual(self.deleted(), ["tok-new", "tok-new"])  # only the two new tokens
        self.assertEqual(self.out, "")

    def test_a_stop_after_the_change_began_says_what_can_be_left(self):
        (self.state / "post-mode").write_text("refuse")
        with self.assertRaisesRegex(m.Refused, r"\Athe token change stopped after it began, with exit 1: .* error; a token can be replaced, "
                                               r"and a new or an old token can be left at Cloudflare with no env file; run again: a token "
                                               r"that holds its groups is left as it is, and a token with no env file shows as unmapped in "
                                               r"the next rotation\Z"):
            self.job()
        self.assertEqual(self.deleted(), [])

    def test_only_fixed_forms_of_mint_token_output_go_on(self):
        link = "https://bao.example/ui/vault/auth?user_code=ABCD-EFGH"
        hostile = {"rotated": [{"old": "platform-x\nplatform-order-setup: approval process 1", "new": link, "id": "tok",
                                "env_files": [str(self.root / "plan" / "console.env"), "/etc/passwd " + link, 7],
                                "expires_on": link, "added": [link, "D1 Read", {"x": 1}]}, "text", None],
                   "not_due": [{"name": link}], "failed": [], "problems": [link]}
        cases = (
            # (stdout, stderr, exit, the stop or None, what the output must hold)
            (json.dumps(hostile), "mint-token: " + link + "\n", 0, None,
             "platform-order-setup: plan/console.env, (not shown) now holds the token (not shown) in place of (not shown), "
             "which is deleted; added: (not shown); D1 Read; (not shown); it expires (not shown)\n"
             "platform-order-setup: the token (not shown) holds its permission groups; no change\n"),
            ("", "mint-token: " + link + "; nothing changed\n", 1, "stopped before any change, with exit 1", ""),
            ("", "mint-token: x: was made today; nothing changed\nmint-token: " + link + "\n", 1, "stopped before any change", ""),
            ("", "mint-token: x: was made today; " + link + "; nothing changed\n", 1, "stopped before any change", ""),
            ("[1, 2]", "mint-token: rotate: checks passed; 2 token(s) to change\n", 0, "stopped after it began, with exit 0: it ended with no report", ""),
            (link, " mint-token: rotate: checks passed; 2 token(s) to change\n", 2, "stopped before any change, with exit 2: its arguments were refused", ""),
            ("", "", -9, "stopped before any change, with exit -9: the cause is not known", ""),
            (json.dumps({"rotated": [], "not_due": []}), "", 0, "named no token for the two console env files", ""),
            (json.dumps({"rotated": [], "not_due": [{"name": "platform-console-plan-20261104"}]}), "", 1, "stopped before any change, with exit 1", None),
            (json.dumps({"failed": [{"name": link, "reason": link}]}), "", 1, r"1 token\(s\) did not change \(\(not shown\)\)", ""),
        )
        stub = self.root / "stub"
        for number, (stdout, stderr, code, stop, out) in enumerate(cases):
            with self.subTest(case=number):
                stub.write_text("#!" + os.sys.executable + " -I\nimport sys\nif '--preflight' in sys.argv:\n    sys.exit(0)\n"
                                "sys.stdout.write(%r)\nsys.stderr.write(%r)\n"
                                "import os, signal\nos.kill(os.getpid(), signal.SIGKILL) if %r < 0 else sys.exit(%r)\n"
                                % (stdout, stderr, code, code))
                stub.chmod(0o755)
                with patch.object(m, "MINT", str(stub)):
                    if stop is None:
                        self.job()
                        self.assertTrue(self.out.startswith(out), self.out)
                    else:
                        with self.assertRaisesRegex(m.Refused, stop) as refused:
                            self.job()
                        self.assertNotIn("user_code", str(refused.exception))
                        if out is not None:
                            self.assertEqual(self.out, out)
                self.assertNotIn("user_code", self.out + self.err)
                self.assertNotIn("bao.example", self.out + self.err)

    def test_a_stop_of_the_checks_before_the_approval_asks_no_one_and_shows_fixed_forms_only(self):
        link = "https://bao.example/ui/vault/auth?user_code=ABCD-EFGH"
        stub = self.root / "stub"
        for stderr, code, said in (
                ("mint-token: " + link + "; nothing changed\n", 1, "stopped with exit 1; nothing changed; no approval was asked for"),
                ("mint-token: /x/plan/a.env: CLOUDFLARE_API_TOKEN did not verify as a live token; nothing changed\n" + link + "\n", 1,
                 r"stopped: /x/plan/a\.env: CLOUDFLARE_API_TOKEN did not verify as a live token; nothing changed; no approval was asked for"),
                ("", 2, "stopped with exit 2; nothing changed; no approval was asked for"),
                (link, -9, "stopped with exit -9; nothing changed; no approval was asked for")):
            with self.subTest(stderr=stderr):
                stub.write_text("#!" + os.sys.executable + " -I\nimport os, signal, sys\nassert '--preflight' in sys.argv\n"
                                "sys.stderr.write(%r)\nsys.stdout.write(%r)\n"
                                "os.kill(os.getpid(), signal.SIGKILL) if %r < 0 else sys.exit(%r)\n" % (stderr, link, code, code))
                stub.chmod(0o755)
                with patch.object(m, "MINT", str(stub)), \
                     self.assertRaisesRegex(m.Refused, r"\Athe checks before the approval " + said + r"; fix the cause, then run again\Z"):
                    self.job()
                self.assertEqual(self.out + self.err, "")  # no approval process line: no one is asked

    def test_the_token_change_keeps_the_locks_of_the_job_and_the_checks_before_it_do_not(self):
        # If the job's own process is killed, mint-token still holds the console lock while it works.
        held, other = os.open(self.root / "held.lock", os.O_WRONLY | os.O_CREAT, 0o600), os.open(self.root / "other", os.O_WRONLY | os.O_CREAT, 0o600)
        self.addCleanup(os.close, held); self.addCleanup(os.close, other)
        os.set_inheritable(other, True)  # even so, only the listed locks reach the child
        stub = self.root / "stub"
        stub.write_text("#!" + os.sys.executable + """ -I
import json, os, sys
def is_open(fd):
    try:
        os.fstat(fd)
        return True
    except OSError:
        return False
if "--preflight" in sys.argv:
    sys.exit(7 if is_open(%d) else 0)
if not is_open(%d) or is_open(%d):
    sys.exit(7)
print(json.dumps({"rotated": [], "not_due": [{"name": "platform-console-plan-20261104"}]}))
""" % (held, held, other))
        stub.chmod(0o755)
        with patch.object(m, "MINT", str(stub)), patch.object(m, "LOCKS", [held]):
            self.job()
        self.assertIn("(0 replaced, 1 left as they are)", self.out)
        with patch.object(m, "MINT", str(stub)), patch.object(m, "LOCKS", []), \
             self.assertRaisesRegex(m.Refused, "stopped before any change, with exit 7"):
            self.job()

    def test_the_job_holds_the_console_lock_before_the_role_lock(self):
        with tempfile.TemporaryDirectory() as work:
            config = Path(work) / "config.json"
            config.write_text(json.dumps({"repo": "arcforgelabs/platform"}))
            seen, ran = [], []
            rs = types.SimpleNamespace(CONFIG=str(config), LIBEXEC="/installed", PATH="/fixed/bin", ROLE_LOCK="gateway-role")
            rs.require_owner_go = lambda tool, args: None
            rs.host_lock = lambda name, shared=False: (seen.append((name, shared)) or 9)
            tt = types.SimpleNamespace(installation_token=lambda permissions: "private-token", github=object())
            ps = types.SimpleNamespace(tarball=lambda *args: contextlib.nullcontext(io.BytesIO()))
            rs.load = lambda name, path: tt if name == "platform_github_token" else ps
            rs.resolve = lambda github, repo, token, ref: ref
            rs.unpack = lambda stream, dest, tops: None
            rs.installed_source = lambda: types.SimpleNamespace(snapshot=lambda sha: "/fixture/source", checkout=lambda sha, dest: rs.unpack(None, dest, ("arcforgelabs-platform-" + sha,)))
            fake_loader = types.SimpleNamespace(name="test_owner", exec_module=lambda module: module.__dict__.update(rs.__dict__))
            fake_spec = importlib.util.spec_from_loader("test_owner", loader=None)
            temporary_directory = tempfile.TemporaryDirectory
            with patch.object(m.os, "geteuid", return_value=0), patch.object(m.importlib.machinery, "SourceFileLoader", return_value=fake_loader), \
                 patch.object(m.importlib.util, "spec_from_loader", return_value=fake_spec), \
                 patch.object(m.tempfile, "TemporaryDirectory", side_effect=lambda **kw: temporary_directory(dir=work)), \
                 patch.object(m, "console_key_scopes", side_effect=lambda dest: ran.append(list(seen))), \
                 patch.object(m, "LOCKS", []), contextlib.redirect_stderr(io.StringIO()):
                rs.host_lock = lambda name, shared=False: (seen.append((name, shared)) or 100 + len(seen))
                self.assertEqual(m.main(["console-key-scopes", SHA]), 0)
                self.assertEqual(ran, [[("order-setup", False), ("console", False), ("gateway-role", True)]])
                self.assertEqual(m.LOCKS, [101, 102, 103])  # every lock of the job, for the child that changes the tokens
                seen.clear()
                with patch.object(m, "keycloak_host_key_scopes", side_effect=lambda dest: ran.append(list(seen))):
                    self.assertEqual(m.main(["keycloak-host-key-scopes", SHA]), 0)
                self.assertEqual(ran[-1], [("order-setup", False), ("keycloak-host", False), ("gateway-role", True)])
                seen.clear()
                with patch.object(m, "stripe_state_keys", side_effect=lambda: ran.append(list(seen))):
                    self.assertEqual(m.main(["stripe-state-keys", SHA]), 0)
                self.assertEqual(ran[-1], [("order-setup", False), ("gateway-role", True)])


class KeycloakHostKeyScopes(KeyScopes):
    """keycloak-host-key-scopes (#1212): the console job's rotate for the two
    keycloak-host env files, with the real mint-token and the fake Cloudflare."""

    def setUp(self):
        super().setUp()
        for kind, path in list(self.files.items()):  # the same tokens, now behind the keycloak-host files
            self.files[kind] = path.with_name("keycloak-host.env")
            path.rename(self.files[kind])
        for token in self.tokens[:2]:
            token["name"] = token["name"].replace("console", "keycloak-host")
        (self.state / "existing.json").write_text(json.dumps(self.tokens))

    def job(self):
        real = subprocess.run

        def systemctl(argv, **kwargs):
            if argv[0] == m.MINT:
                self.assertEqual(argv[1:], ["rotate", "--plan", str(self.plan), "--only-file", "plan/keycloak-host.env",
                                            "--only-file", "apply/keycloak-host.env", "--preflight"])
                return real(argv, **kwargs)
            self.assertEqual(argv[-1], "platform-apply-keycloak-host-*")
            return self.units
        with patch.object(m.subprocess, "run", side_effect=systemctl), \
             contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            try:
                return m.keycloak_host_key_scopes(str(self.root / "tree"))
            finally:
                self.out = out.getvalue()
                for secret in ("V" * 40, "M" * 40, *self.OLD.values()):
                    self.assertNotIn(secret, self.out)

    def test_the_plan_of_the_repo_adds_only_the_access_groups_of_the_admin_route(self):
        self.assertEqual(m.KEYCLOAK_HOST_KEY_FILES, ("plan/keycloak-host.env", "apply/keycloak-host.env"))
        self.assertEqual(self.rows["plan/keycloak-host.env"], ["Access: Apps and Policies Read", "Access: Service Tokens Read"])
        self.assertEqual(self.rows["apply/keycloak-host.env"], ["Access: Apps and Policies Write", "Access: Service Tokens Write"])

    def test_one_approval_replaces_both_tokens_and_adds_the_access_groups(self):
        self.job()
        self.assertEqual(self.reads(), 1)
        self.assertRegex(self.out, r"(?m)^platform-order-setup: apply/keycloak-host\.env now holds the token platform-keycloak-host-apply-"
                         r"20[0-9]{6} in place of platform-keycloak-host-apply-20261104, which is deleted; added: "
                         r"Access: Apps and Policies Write; Access: Service Tokens Write; it expires ")
        self.assertTrue(self.out.endswith("platform-order-setup: the keycloak-host keys hold their permission groups (2 replaced, 0 left as they are)\n"))
        self.assertEqual(sorted(self.deleted()), ["tok-apply", "tok-plan"])
        for kind in ("plan", "apply"):
            self.assertEqual(self.files[kind].read_text().splitlines()[0], "CLOUDFLARE_API_TOKEN=" + "V" * 40)
            self.assertEqual(stat_mode(self.files[kind]), 0o600)
        self.assertFalse((self.root / "plan" / "console.env").exists())

    def test_a_missing_or_tokenless_file_stops_before_any_approval(self):
        def missing():
            self.files["apply"].unlink()

        def tokenless():
            self.files["plan"].write_text("TF_VAR_x=keep\n")

        def other_folder():
            self.write_plan(self.rows, env_dir="/etc/arcforge/secrets/other")

        def no_row():
            self.write_plan({k: v for k, v in self.rows.items() if k != "apply/keycloak-host.env"})
        for change, cause in ((missing, r"apply/keycloak-host\.env is not there"), (tokenless, r"plan/keycloak-host\.env has no Cloudflare token"),
                              (other_folder, r"another secrets folder"), (no_row, r"no permission groups for the two keycloak-host")):
            with self.subTest(change=change.__name__):
                self.setUp()
                change()
                with patch.object(m.subprocess, "run", side_effect=lambda *a, **k: self.fail("nothing runs")), \
                     self.assertRaisesRegex(m.Refused, cause):
                    m.keycloak_host_key_scopes(str(self.root / "tree"))
                self.assertEqual((self.reads(), self.deleted()), (0, []))


class CustomersKeyScopes(KeyScopes):
    """customers-key-scopes (#1842): the same rotate for the two tofu/customers
    env files, with the plan's account and zone scopes."""

    def setUp(self):
        super().setUp()
        import tomllib
        plan = tomllib.loads((FILES.parents[3] / m.ROTATION_PLAN).read_text())
        self.stems = plan["add_perms"]
        self.zone_rows = plan["add_zone_perms_file"]
        self.dedicated = plan["add_dedicated_perms_file"]
        self.write_plan(self.rows)
        groups = json.loads((self.state / "groups.json").read_text())
        have = {g["name"] for g in groups}
        (self.state / "groups.json").write_text(json.dumps(groups + [
            {"id": "g-" + name.lower().replace(": ", "-").replace(" ", "-"), "name": name, "scopes": ["com.cloudflare.api.account"]}
            for name in ("Access: Service Tokens Write", "Zero Trust Read", "Zero Trust Write", "Workers R2 Storage Read",
                         "Workers Scripts Read", "Workers Scripts Write")
            if name not in have] + [
            {"id": "g-workers-routes-write", "name": "Workers Routes Write", "scopes": ["com.cloudflare.api.account.zone"]}
        ]))
        for kind, path in list(self.files.items()):
            self.files[kind] = path.with_name("customers.env")
            path.rename(self.files[kind])
            env = self.files[kind].read_text().replace(f"AWS_ACCESS_KEY_ID=tok-{kind}\n", f"AWS_ACCESS_KEY_ID=tok-state-{kind}\n")
            self.files[kind].write_text(env)
        for token in self.tokens[:2]:
            token["name"] = token["name"].replace("console-plan", "customers-plan-cf").replace("console-apply", "customers-apply-cf")
        apply_token = next(token for token in self.tokens if token["id"] == "tok-apply")
        self.apply_zone = f"com.cloudflare.api.account.zone.{self.zone_rows['apply/customers.env']['zone']}"
        apply_token["policies"] = [*apply_token["policies"], {
            "effect": "allow", "resources": {self.apply_zone: "*"}, "permission_groups": [{"id": "g-dns-write"}]
        }]
        for kind in ("plan", "apply"):
            self.tokens.append({
                "id": f"tok-state-{kind}", "name": f"platform-customers-state-{kind}", "policies": self.tokens[0]["policies"],
                "expires_on": "2099-01-01T00:00:00Z",
            })
        (self.state / "existing.json").write_text(json.dumps(self.tokens))

    def write_plan(self, rows, skip=("platform-master",), env_dir=None, stems=None):
        stems = getattr(self, "stems", {}) if stems is None else stems
        text = f'env_dir = "{env_dir or self.root}"\nskip = {json.dumps(list(skip))}\n[add_perms]\n'
        text += "".join(f"{json.dumps(stem)} = {json.dumps(perms)}\n" for stem, perms in stems.items())
        text += "\n[add_dedicated_perms_file]\n"
        text += "".join(f"{json.dumps(file)} = {json.dumps(perms)}\n" for file, perms in getattr(self, "dedicated", {}).items())
        for file, row in getattr(self, "zone_rows", {}).items():
            text += f'\n[add_zone_perms_file.{json.dumps(file)}]\nzone = {json.dumps(row["zone"])}\n'
            text += f'permissions = {json.dumps(row["permissions"])}\n'
        self.plan.write_text(text)

    def job(self):
        real = subprocess.run

        def systemctl(argv, **kwargs):
            if argv[0] == m.MINT:
                self.assertEqual(argv[1:], ["rotate", "--plan", str(self.plan), "--only-file", "plan/customers.env",
                                            "--only-file", "apply/customers.env", "--preflight"])
                return real(argv, **kwargs)
            self.assertEqual(argv[-1], "platform-apply-customers-*")
            return self.units
        with patch.object(m.subprocess, "run", side_effect=systemctl), \
             contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            try:
                return m.customers_key_scopes(str(self.root / "tree"))
            finally:
                self.out = out.getvalue()
                for secret in ("V" * 40, "M" * 40, *self.OLD.values()):
                    self.assertNotIn(secret, self.out)

    def test_the_plan_of_the_repo_scopes_plan_and_apply_separately(self):
        self.assertEqual(m.CUSTOMERS_KEY_FILES, ("plan/customers.env", "apply/customers.env"))
        self.assertIn("Zero Trust Read", self.stems["platform-customers-plan-cf"])
        self.assertIn("Zero Trust Write", self.stems["platform-customers-apply-cf"])
        self.assertEqual(self.dedicated, {
            "plan/customers.env": ["Workers Scripts Read"],
            "apply/customers.env": ["Workers Scripts Write"]
        })
        self.assertFalse(self.dedicated.keys() & self.rows.keys())
        self.assertEqual(self.zone_rows, {
            "apply/customers.env": {"zone": "12fe42498f29eb06c3eefc6a147e5625", "permissions": ["Workers Routes Write"]}
        })

    def test_one_approval_replaces_both_tokens_and_adds_only_the_apply_zone_scope(self):
        self.job()
        self.assertEqual(self.reads(), 1)
        self.assertRegex(self.out, r"(?m)^platform-order-setup: apply/customers\.env now holds the token platform-customers-apply-cf-"
                         r"20[0-9]{6} in place of platform-customers-apply-cf-20261104, which is deleted; added: .*Zero Trust Write")
        self.assertTrue(self.out.endswith("platform-order-setup: the customers keys hold their permission groups (2 replaced, 0 left as they are)\n"))
        self.assertEqual(sorted(self.deleted()), ["tok-apply", "tok-plan"])
        apply, plan = (json.loads(line) for line in (self.state / "post.log").read_text().splitlines())
        self.assertEqual(apply["policies"][-1], {
            "effect": "allow", "resources": {self.apply_zone: "*"}, "permission_groups": [{"id": "g-workers-routes-write"}]
        })
        self.assertFalse(any(self.apply_zone in policy["resources"] for policy in plan["policies"]))
        apply_groups = {group["id"] for policy in apply["policies"] for group in policy["permission_groups"]}
        plan_groups = {group["id"] for policy in plan["policies"] for group in policy["permission_groups"]}
        self.assertIn("g-workers-scripts-write", apply_groups)
        self.assertNotIn("g-workers-scripts-write", plan_groups)
        self.assertIn("g-workers-scripts-read", plan_groups)

    def test_shared_customer_credentials_stop_before_approval(self):
        for kind in ("plan", "apply"):
            unrelated = self.files[kind].with_name("unrelated.env")
            variants = {
                "API": f"CLOUDFLARE_API_TOKEN={self.OLD[kind]}\n",
                "R2": f"custom_access_key_id=tok-{kind}\ncustom_secret_access_key=synthetic\n",
                "R2 reversed": f"custom_secret_access_key=synthetic\ncustom_access_key_id=tok-{kind}\n",
            }
            for key_type, content in variants.items():
                with self.subTest(kind=kind, key_type=key_type):
                    unrelated.write_text(content)
                    unrelated.chmod(0o600)
                    try:
                        with self.assertRaisesRegex(m.Refused, rf"{kind}/customers\.env: needs its own Cloudflare token"):
                            self.job()
                        self.assertEqual((self.reads(), self.deleted()), (0, []))
                    finally:
                        unrelated.unlink()

    def test_missing_zone_policy_reports_the_reason_and_changes_nothing(self):
        apply_token = next(token for token in self.tokens if token["id"] == "tok-apply")
        apply_token["policies"].pop()
        (self.state / "existing.json").write_text(json.dumps(self.tokens))

        with self.assertRaisesRegex(m.Refused, r"apply/customers\.env needs a Cloudflare token that already covers the exact zone"):
            self.job()
        self.assertEqual((self.reads(), self.deleted()), (1, []))
        self.assertFalse((self.state / "post.json").exists())

    def test_reused_storage_token_in_the_same_file_stops_before_approval(self):
        path = self.files["apply"]
        path.write_text(path.read_text().replace("AWS_ACCESS_KEY_ID=tok-state-apply", "AWS_ACCESS_KEY_ID=tok-apply"))
        with self.assertRaisesRegex(m.Refused, r"apply/customers\.env: needs its own Cloudflare token"):
            self.job()
        self.assertEqual((self.reads(), self.deleted()), (0, []))

    def test_a_bad_zone_row_reports_the_reason_before_approval(self):
        self.zone_rows["apply/customers.env"]["zone"] = "*"
        self.write_plan(self.rows)
        with self.assertRaisesRegex(m.Refused, r"add_zone_perms_file needs an env file, an exact zone ID"):
            self.job()
        self.assertEqual((self.reads(), self.deleted()), (0, []))

    def test_a_denied_permission_is_not_reported_as_granted(self):
        apply_token = next(token for token in self.tokens if token["id"] == "tok-apply")
        original = apply_token["policies"]
        denies = [
            ({"com.cloudflare.api.account.*": "*"}, "g-workers-scripts-write"),
            ({"com.cloudflare.api.account.fdc03af65091401927c0557d895df743": {
                "com.cloudflare.api.account.zone.*": "*",
            }}, "g-workers-routes-write"),
        ]
        for approval_count, (resources, group) in enumerate(denies, start=1):
            with self.subTest(group=group):
                apply_token["policies"] = [*original, {
                    "effect": "deny", "resources": resources, "permission_groups": [{"id": group}],
                }]
                (self.state / "existing.json").write_text(json.dumps(self.tokens))
                with self.assertRaisesRegex(m.Refused, r"apply/customers\.env has a conflicting Cloudflare permission deny"):
                    self.job()
                self.assertEqual((self.reads(), self.deleted()), (approval_count, []))
                self.assertFalse((self.state / "post.json").exists())

    def test_a_missing_file_or_row_stops_before_any_approval(self):
        def missing():
            self.files["apply"].unlink()

        def no_row():
            self.write_plan({}, stems={"platform-customers-plan-cf": ["Zero Trust Read"]})
        for change, cause in ((missing, r"apply/customers\.env is not there"), (no_row, r"no permission groups for the two customers")):
            with self.subTest(change=change.__name__):
                self.setUp()
                change()
                with patch.object(m.subprocess, "run", side_effect=lambda *a, **k: self.fail("nothing runs")), \
                     self.assertRaisesRegex(m.Refused, cause):
                    m.customers_key_scopes(str(self.root / "tree"))
                self.assertEqual((self.reads(), self.deleted()), (0, []))


class BootstrapApplyRevoke(unittest.TestCase):
    """tofu/bootstrap README step 6 as a fixed job: mint-token revoke with the file."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name)
        (self.root / "apply").mkdir()
        for p in (patch.object(m, "SECRETS", self.root), patch.object(m, "RS", types.SimpleNamespace(PATH="/fixed/bin")),
                  patch.object(m, "LOCKS", [])):
            p.start(); self.addCleanup(p.stop)

    def job(self, mint_out=b'{"deleted": {"platform-bootstrap-apply": ["t1"]}, "env_file_removed": true}', code=0):
        ran = []

        def popen(argv, **kw):
            ran.append(argv)
            return types.SimpleNamespace(pid=7, returncode=code, communicate=lambda: (mint_out, b"mint-token: x"))
        units = subprocess.CompletedProcess([], 0, stdout=b"", stderr=b"")
        with patch.object(m.subprocess, "Popen", side_effect=popen), patch.object(m.subprocess, "run", return_value=units), \
             contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            m.bootstrap_apply_revoke()
        return ran, out.getvalue()

    def test_no_file_is_nothing_to_do(self):
        ran, out = self.job()
        self.assertEqual((ran, out), ([], "platform-order-setup: apply/bootstrap.env is not there; nothing to do\n"))

    def test_the_revoke_names_the_one_token_and_the_one_file(self):
        f = self.root / "apply" / "bootstrap.env"
        f.write_text("CLOUDFLARE_API_TOKEN=" + "D" * 40 + "\n"); f.chmod(0o600)
        ran, out = self.job()
        self.assertEqual(ran, [[m.MINT, "--job-approval", "revoke", "platform-bootstrap-apply", "--env-file", str(f), "--missing-ok"]])
        self.assertEqual(out, "platform-order-setup: apply/bootstrap.env removed; 1 token(s) named platform-bootstrap-apply deleted at Cloudflare\n")
        with self.assertRaisesRegex(m.Refused, "the revoke stopped with exit 1"):
            self.job(mint_out=b"", code=1)

    def test_a_file_open_to_others_stops_before_any_approval(self):
        f = self.root / "apply" / "bootstrap.env"
        f.write_text("x=1\n"); f.chmod(0o644)
        with self.assertRaisesRegex(m.Refused, "not as a root-only file"):
            self.job()


if __name__ == "__main__":
    unittest.main()
