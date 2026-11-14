#!/usr/bin/env python3
"""Offline tests for platform-clawrouter (per-box router budget, usage to Metronome). No credentials."""
import hashlib
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest

FILES = Path(__file__).resolve().parent.parent / "files"
REPO = Path(__file__).resolve().parents[4]


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


c = load("platform_clawrouter", FILES / "platform-clawrouter")
CREDS = {"admin_token": "t", "access_client_id": "i", "access_client_secret": "s"}
TEMPLATE = {"policyId": c.TEMPLATE, "providers": ["bedrock-au", "openai"], "models": None, "monthlyBudgetMicros": 9}
SECRET = "ab" * 32
CATALOGUE = {"team-server": {"router_budget_aud_month": 153}, "personal": {}, "_router": {"router_aud_per_usd": 1.53}}


class FakeRouter:
    def __init__(self, policies, usage=None, exists=False, grants=None, inactive=False):
        self.policies_, self.usage, self.exists, self.calls = policies, usage or {}, exists, []
        self.grants, self.inactive = grants or [], inactive

    def __call__(self, method, url, headers, body=None):
        path = url.removeprefix(c.ROUTER)
        self.calls.append((method, path, body))
        assert headers["Authorization"] == "Bearer t" and headers["CF-Access-Client-Id"] == "i"
        if path == "/v1/admin/policies":
            return {"policies": self.policies_}
        if path.startswith("/v1/admin/upstream-grants/usage"):
            return self.usage[path.split("scopeId=")[1].split("&")[0]]
        if path == "/v1/admin/tenants":
            return {"tenants": [{"tenantId": "default"}]}
        if path == "/v1/admin/upstream-grants":
            return {"grants": self.grants}
        if path.endswith("/rotate") and self.inactive:
            raise c.HTTPError(409)
        if path == "/v1/admin/credentials" and self.exists:
            raise c.HTTPError(409)
        return {}


class EnsureBox(unittest.TestCase):
    def run_ensure(self, fake, sku="team-server", keyfile=None):
        with tempfile.TemporaryDirectory() as d:
            env = os.path.join(d, "{box}-router.env")
            if keyfile is not None:
                Path(env.format(box="c235hc")).write_text(keyfile)
            note = c.ensure_box(c.Router(CREDS, fake), "c235hc", "c235hc", sku, CATALOGUE, env, lambda: SECRET)
            path = Path(env.format(box="c235hc"))
            return note, (path.read_text() if path.exists() else None), (path.stat().st_mode & 0o777 if path.exists() else None)

    def test_policy_budget_and_key(self):
        fake = FakeRouter([TEMPLATE])
        note, key, mode = self.run_ensure(fake)
        put = [x for x in fake.calls if x[0] == "PUT"][0]
        self.assertEqual(put[1], "/v1/admin/policies/box_c235hc")
        body = put[2]
        self.assertEqual((body["tenantId"], body["monthlyBudgetMicros"], body["budgetMode"]), ("c235hc", 100_000_000, "reserve"))
        self.assertEqual(body["providers"], TEMPLATE["providers"])
        self.assertFalse(body["retainRequestContent"])
        post = [x for x in fake.calls if x[0] == "POST"][0]
        # The router stores the hash of the secret part, and reads the key as
        # clawrouter-live-<credential id>-<secret>.
        self.assertEqual(post[2]["secretSha256"], hashlib.sha256(SECRET.encode()).hexdigest())
        self.assertNotIn(SECRET, json.dumps(fake.calls))
        self.assertEqual((key, mode), (f"CLAWROUTER_API_KEY=clawrouter-live-box_c235hc_key-{SECRET}\n", 0o600))
        self.assertIn("key made", note)

    def test_the_default_secret_is_64_hex(self):
        self.assertRegex(c.secrets.token_hex(32), c.SECRET)
        with self.assertRaises(c.Refused):
            c.wire_key("box_c235hc_key", "not-hex")

    def test_an_existing_policy_keeps_the_fields_platform_does_not_own(self):
        old = {"policyId": "box_c235hc", "tenantId": "c235hc", "enabled": False, "dailyBudgetMicros": 7,
               "weeklyBudgetMicros": 30, "requestCostMicros": 5000, "tokenRole": "service", "monthlyBudgetMicros": 1}
        fake = FakeRouter([TEMPLATE, old])
        self.run_ensure(fake, keyfile="CLAWROUTER_API_KEY=old\n")
        body = [x for x in fake.calls if x[0] == "PUT"][0][2]
        self.assertEqual((body["dailyBudgetMicros"], body["weeklyBudgetMicros"], body["requestCostMicros"], body["tokenRole"]),
                         (7, 30, 5000, "service"))
        self.assertEqual((body["monthlyBudgetMicros"], body["enabled"]), (100_000_000, True))
        self.assertNotIn("policyId", body)

    def test_an_inactive_key_stops_for_staff(self):
        with self.assertRaisesRegex(c.Refused, "not active"):
            self.run_ensure(FakeRouter([TEMPLATE], exists=True, inactive=True))

    def test_a_kept_key_is_not_replaced(self):
        fake = FakeRouter([TEMPLATE])
        note, key, _ = self.run_ensure(fake, keyfile="CLAWROUTER_API_KEY=old\n")
        self.assertEqual(key, "CLAWROUTER_API_KEY=old\n")
        self.assertFalse(any(x[0] == "POST" for x in fake.calls))

    def test_a_lost_key_file_rotates(self):
        fake = FakeRouter([TEMPLATE], exists=True)
        self.run_ensure(fake)
        self.assertEqual([x[1] for x in fake.calls if x[0] == "POST"][-1], "/v1/admin/credentials/box_c235hc_key/rotate")

    def test_no_allowance_no_policy(self):
        fake = FakeRouter([TEMPLATE])
        note, key, _ = self.run_ensure(fake, sku="personal")
        self.assertEqual(fake.calls, [])
        self.assertIsNone(key)

    def test_refusals(self):
        with self.assertRaises(c.Refused):
            self.run_ensure(FakeRouter([]))  # no template
        other = {"policyId": "box_c235hc", "tenantId": "c7k2mq"}
        with self.assertRaises(c.Refused):
            self.run_ensure(FakeRouter([TEMPLATE, other]))
        with self.assertRaises(c.Refused):
            c.budget_micros("team-server", {"team-server": {"router_budget_aud_month": 1}})


class Meter(unittest.TestCase):
    NOW = 1_794_600_000  # 2026-11-13 UTC

    def test_sends_only_the_part_not_sent(self):
        policy = {"policyId": "box_c235hc", "tenantId": "c235hc"}
        usage = {"box_c235hc": {"since": (self.NOW - 3 * 86400) * 1000, "daily": [
            {"day": "2026-11-12", "costMicros": 500, "model": "a"},
            {"day": "2026-11-12", "costMicros": 250, "model": "b"},
            {"day": "2026-11-13", "costMicros": 100, "model": "a"}]}}
        fake = FakeRouter([TEMPLATE, policy], usage)
        sent = []
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(c.meter(c.Router(CREDS, fake), sent.extend, d, self.NOW), 2)
            self.assertEqual([(e["properties"]["day"], e["properties"]["cost_micro_usd"]) for e in sent],
                             [("2026-11-12", "750"), ("2026-11-13", "100")])
            self.assertEqual(sent[0]["transaction_id"], "router:box_c235hc:2026-11-12:750")
            self.assertEqual((sent[0]["customer_id"], sent[0]["event_type"]), ("c235hc", "router_usage"))
            # A repeat sends nothing; new use sends only the difference.
            self.assertEqual(c.meter(c.Router(CREDS, fake), sent.extend, d, self.NOW), 0)
            usage["box_c235hc"]["daily"].append({"day": "2026-11-13", "costMicros": 40, "model": "b"})
            c.meter(c.Router(CREDS, fake), sent.extend, d, self.NOW)
            self.assertEqual(sent[-1]["properties"]["cost_micro_usd"], "40")
            self.assertEqual(sent[-1]["transaction_id"], "router:box_c235hc:2026-11-13:140")

    def test_the_cut_first_day_of_the_window_is_skipped(self):
        since = (self.NOW - 3 * 86400) * 1000  # 2026-11-10, part of the day
        reply = {"since": since, "daily": [{"day": "2026-11-10", "costMicros": 9},
                                           {"day": "2026-11-11", "costMicros": 4}]}
        self.assertEqual(c.daily_cost(reply), {"2026-11-11": 4})
        # A window that starts at 00:00 UTC covers its first day whole.
        self.assertEqual(c.daily_cost({"since": 1_794_441_600_000, "daily": [{"day": "2026-11-12", "costMicros": 3}]}),
                         {"2026-11-12": 3})
        with self.assertRaises(c.Refused):
            c.daily_cost({"daily": []})

    def test_a_total_that_goes_down_stops(self):
        policy = {"policyId": "box_c235hc", "tenantId": "c235hc"}
        with self.assertRaises(c.Refused):
            c.usage_events(policy, {"2026-11-13": 5}, {"2026-11-13": 9}, self.NOW)

    def test_only_box_policies_are_metered(self):
        fake = FakeRouter([TEMPLATE, {"policyId": "staff", "tenantId": "c235hc"}])
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(c.meter(c.Router(CREDS, fake), lambda e: None, d, self.NOW), 0)

    def test_metronome_batches_of_100(self):
        calls = []
        c.metronome_ingest("k", lambda m, u, h, b: calls.append((u, h, len(b))))(list(range(250)))
        self.assertEqual([n for *_, n in calls], [100, 100, 50])
        self.assertEqual(calls[0][0], "https://api.metronome.com/v1/ingest")


class Done:
    def __init__(self, code, out):
        self.returncode, self.stdout = code, out


def outputs(client_id="0123456789abcdef0123456789abcdef.access", secret="a" * 64):
    return json.dumps({"gateway_access_client_id": {"value": client_id},
                       "gateway_access_client_secret": {"value": secret, "sensitive": True},
                       "admin_aud": {"value": "x"}}).encode()


class AccessToken(unittest.TestCase):
    def test_reads_the_two_values_from_the_stack_outputs(self):
        calls = []

        def run(cmd, **kw):
            calls.append((cmd, kw))
            return Done(0, outputs())

        self.assertEqual(c.access_token("/tree", run=run, tofu="/t/platform-tofu"),
                         {"access_client_id": "0123456789abcdef0123456789abcdef.access", "access_client_secret": "a" * 64})
        cmd, kw = calls[0]
        self.assertEqual(cmd, ["/t/platform-tofu", "output", "tofu/clawrouter-access"])
        self.assertEqual(kw["cwd"], "/tree")
        # The JSON holds the secret: a pipe, never the job's own output.
        self.assertEqual(kw["stdout"], c.subprocess.PIPE)
        self.assertNotIn("PLATFORM_TOFU_JOB", kw["env"])

    def test_refusals_name_no_value(self):
        cases = [Done(1, b""), Done(0, b"not json"), Done(0, b"{}"),
                 Done(0, outputs(secret="short")), Done(0, outputs(secret="a" * 30 + " b" + "a" * 30)),
                 Done(0, outputs(secret="a" * 40 + "\r\nX-Other: 1")), Done(0, outputs(client_id="id with space")),
                 Done(0, outputs(client_id=7))]
        for done in cases:
            with self.assertRaises(c.Refused) as refused:
                c.access_token("/tree", run=lambda *a, **k: done)
            self.assertNotIn("aaaa", str(refused.exception))

    def test_the_admin_token_file_is_one_token(self):
        self.assertEqual(c.admin_token("t" * 32 + "\n"), "t" * 32)
        old_form = json.dumps({"admin_token": "t" * 32, "access_client_id": "i", "access_client_secret": "s"})
        for bad in ("", "short\n", "t" * 20 + " " + "t" * 20, "t" * 32 + "\nsecond line", old_form):
            with self.assertRaises(c.Refused):
                c.admin_token(bad)

    def run_main(self, argv, tree):
        seen = {}

        def access(root):
            seen["tree"] = root
            return {"access_client_id": "id.access", "access_client_secret": "s" * 32}

        def ensure(router, *args):
            seen["router"] = router
            return "done"

        with tempfile.TemporaryDirectory() as d:
            enabled, admin = os.path.join(d, "enabled"), os.path.join(d, "admin-token")
            Path(enabled).write_text("")
            Path(admin).write_text("t" * 32 + "\n")
            old = (c.ENABLED, c.ADMIN_TOKEN, c.access_token, c.ensure_box, c.os.geteuid)
            c.ENABLED, c.ADMIN_TOKEN, c.access_token, c.ensure_box, c.os.geteuid = enabled, admin, access, ensure, lambda: 0
            os.environ["PLATFORM_CHECKOUT"] = tree
            try:
                code = c.main(argv)
            finally:
                c.ENABLED, c.ADMIN_TOKEN, c.access_token, c.ensure_box, c.os.geteuid = old
                del os.environ["PLATFORM_CHECKOUT"]
        return code, seen

    def test_ensure_box_sends_the_token_of_the_stack_and_the_admin_token(self):
        code, seen = self.run_main(["platform-clawrouter", "ensure-box", "bx4k9t", "c7k2mq", "team-server"], str(REPO))
        self.assertEqual(code, 0)
        self.assertEqual(seen["tree"], str(REPO))
        self.assertEqual(seen["router"].headers, {"Authorization": "Bearer " + "t" * 32, "CF-Access-Client-Id": "id.access",
                                                  "CF-Access-Client-Secret": "s" * 32})

    def test_a_product_with_no_allowance_reads_no_token(self):
        with tempfile.TemporaryDirectory() as tree:
            (Path(tree) / "catalogue").mkdir()
            (Path(tree) / "catalogue" / "router.json").write_text((REPO / "catalogue" / "router.json").read_text())
            (Path(tree) / "catalogue" / "boxes.json").write_text(json.dumps(
                {"basic": {"label": "Basic", "build": "standard", "price_state": "draft", "draft_price_aud_month": 1}}))
            code, seen = self.run_main(["platform-clawrouter", "ensure-box", "bx4k9t", "c7k2mq", "basic"], tree)
        self.assertEqual((code, seen), (0, {"router": None}))


class Install(unittest.TestCase):
    def test_off_until_activation(self):
        defaults = (FILES.parent / "defaults" / "main.yml").read_text()
        self.assertIn("platform_clawrouter_meter_enabled: false", defaults)
        self.assertIn("platform_clawrouter_enabled: false", defaults)
        # The role writes the marker from the reviewed switch; no person does.
        tasks = (FILES.parent / "tasks" / "clawrouter.yml").read_text()
        write = tasks.split("- name: Write the ClawRouter enabled marker\n")[1].split("\n- name:")[0]
        self.assertIn("dest: " + c.ENABLED + "\n", write)
        self.assertTrue(write.rstrip().endswith("when: platform_clawrouter_enabled"))
        remove = tasks.split("- name: Remove the ClawRouter enabled marker\n")[1].split("\n- name:")[0]
        self.assertIn("path: " + c.ENABLED + "\n", remove)
        self.assertTrue(remove.rstrip().endswith("when: not platform_clawrouter_enabled"))
        self.assertIn("ConditionPathExists=" + c.ENABLED, (FILES / "platform-clawrouter-meter.service").read_text())
        self.assertNotIn("platform-clawrouter", defaults.split("platform_mint_scripts:")[1].split("\n\n")[0])

    def test_the_repository_catalogue_gives_every_box_product_a_budget(self):
        # Samuel, 14 Nov 2026: every plan has a router budget (draft: team server A$200, personal A$20).
        catalogue = c.load_catalogue(str(REPO))
        self.assertGreater(c.budget_micros("team-server", catalogue), 0)
        self.assertGreater(c.budget_micros("personal", catalogue), 0)
        self.assertLess(c.budget_micros("personal", catalogue), c.budget_micros("team-server", catalogue))


class SetBoxEnabled(unittest.TestCase):
    POLICY = {"policyId": "box_c235hc", "enabled": True, "tenantId": "c235hc", "monthlyBudgetMicros": 5, "providers": ["openai"]}

    def test_off_keeps_every_other_field_and_on_again(self):
        fake = FakeRouter([TEMPLATE, dict(self.POLICY)])
        self.assertIn("off", c.set_box_enabled(c.Router(CREDS, fake), "c235hc", False))
        self.assertNotIn("allProviders", [x for x in fake.calls if x[0] == "PUT"][0][2])
        put = [x for x in fake.calls if x[0] == "PUT"]
        self.assertEqual(put, [("PUT", "/v1/admin/policies/box_c235hc",
                                {"enabled": False, "tenantId": "c235hc", "monthlyBudgetMicros": 5, "providers": ["openai"]})])
        fake = FakeRouter([TEMPLATE, {**self.POLICY, "enabled": False}])
        self.assertIn("on", c.set_box_enabled(c.Router(CREDS, fake), "c235hc", True))

    def test_an_all_provider_policy_says_so_on_the_write(self):
        fake = FakeRouter([TEMPLATE, {**self.POLICY, "providers": []}])
        c.set_box_enabled(c.Router(CREDS, fake), "c235hc", False)
        body = [x for x in fake.calls if x[0] == "PUT"][0][2]
        self.assertEqual((body["providers"], body["allProviders"]), ([], True))

    def test_no_write_when_already_so_or_no_policy(self):
        for policies in ([TEMPLATE, dict(self.POLICY)], [TEMPLATE]):
            fake = FakeRouter(policies)
            c.set_box_enabled(c.Router(CREDS, fake), "c235hc", True)
            self.assertFalse([x for x in fake.calls if x[0] == "PUT"])
        with self.assertRaises(c.Refused):
            c.set_box_enabled(c.Router(CREDS, FakeRouter([])), "../x", False)


class Snapshot(unittest.TestCase):
    def test_writes_policies_tenants_and_grants_root_only(self):
        fake = FakeRouter([TEMPLATE], grants=[{"key": "oauth/clawsweeper/openai", "hasCredential": True}])
        with tempfile.TemporaryDirectory() as d:
            note = c.snapshot(c.Router(CREDS, fake), d, 1_794_600_000)
            files = os.listdir(d)
            self.assertEqual(len(files), 1)
            path = os.path.join(d, files[0])
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            data = json.loads(Path(path).read_text())
            self.assertEqual((len(data["policies"]), len(data["tenants"]), len(data["grants"])), (1, 1, 1))
            self.assertIn("1 grants", note)
        self.assertFalse([x for x in fake.calls if x[0] != "GET"])

    def test_a_grant_with_a_credential_field_is_not_written(self):
        fake = FakeRouter([TEMPLATE], grants=[{"key": "k", "credential": "x"}])
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(c.Refused):
                c.snapshot(c.Router(CREDS, fake), d)
            self.assertEqual(os.listdir(d), [])


if __name__ == "__main__":
    unittest.main()
