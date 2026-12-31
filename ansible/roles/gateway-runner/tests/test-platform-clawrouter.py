#!/usr/bin/env python3
"""Offline tests for platform-clawrouter (per-box router budget, usage to Metronome). No credentials."""
import contextlib
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import types
import unittest
from unittest import mock

FILES = Path(__file__).resolve().parent.parent / "files"
REPO = Path(__file__).resolve().parents[4]


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


c = load("platform_clawrouter", FILES / "platform-clawrouter")
_state = tempfile.TemporaryDirectory()
unittest.addModuleCleanup(_state.cleanup)
_original_state = c.STATE
c.STATE = _state.name
CREDS = {"admin_token": "t", "access_client_id": "i", "access_client_secret": "s"}
# A staff policy that is not a box policy (the meter and the switch leave it alone).
TEMPLATE = {"policyId": "staff", "providers": ["bedrock-au", "openai"], "models": None, "monthlyBudgetMicros": 9}
SECRET = "ab" * 32
OPENAI = "sk-proj-" + "Q" * 40  # synthetic
BASETEN = "AbCd1234." + "b" * 32  # synthetic
META = "MeTa5678_" + "m" * 32  # synthetic
BOX_TEMPLATE = {"providers": ["bedrock-au", "openai"], "models": ["openai/gpt-4o-transcribe"]}
CATALOGUE = {"team-server": {"router_budget_aud_month": 153}, "personal": {},
             "_router": {"router_aud_per_usd": 1.53, "box_template": BOX_TEMPLATE}}


class Retirement(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patch = mock.patch.object(c, "STATE", tmp.name)
        patch.start()
        self.addCleanup(patch.stop)
        self.policy = dict(policyId="box_b4x9tz", tenantId="c7k2mq", enabled=True)
        self.key = dict(credentialId="box_b4x9tz_key", policyId="box_b4x9tz", enabled=True)
        self.sibling = dict(self.policy, policyId="box_c7k2mq")
        self.db = {"policies": [self.policy, self.sibling], "credentials": [self.key]}
        self.router = mock.Mock()
        self.router.get.side_effect = lambda path: self.db
        self.router.post.side_effect = self.revoke

    def revoke(self, path, body):
        row = {"/v1/admin/policies/box_b4x9tz/revoke": self.policy,
               "/v1/admin/credentials/box_b4x9tz_key/revoke": self.key}[path]
        row["enabled"] = False

    def retire(self):
        c.retire_box(self.router, "b4x9tz", "c7k2mq")

    def test_retire_and_replay(self):
        self.retire()
        self.retire()
        self.assertFalse(self.policy["enabled"] or self.key["enabled"])
        self.assertTrue(self.sibling["enabled"])
        self.assertEqual(self.router.post.call_count, 2)
        self.router.policies.return_value = [self.policy]
        with self.assertRaises(c.Refused):
            c.ensure_box(self.router, "b4x9tz", "c7k2mq", "team-server", CATALOGUE)

    def test_absent_and_conflicting(self):
        self.db = {"policies": [], "credentials": []}
        self.retire()
        for policies, keys in [([], [self.key]), ([self.policy] * 2, []),
                               ([dict(self.policy, tenantId="c11111")], []),
                               ([self.policy], [dict(self.key, policyId="box_c7k2mq")]),
                               ([self.policy], [dict(self.key, credentialId="custom")])]:
            self.db = dict(policies=policies, credentials=keys)
            with self.assertRaises(c.Refused):
                self.retire()
        self.router.post.assert_not_called()

    def test_stale_writers_and_renewal(self):
        with c.box_writer():
            for operation in (self.retire, lambda: c.refresh_boxes(self.router, CATALOGUE),
                              lambda: c.set_box_enabled(self.router, "b4x9tz", True)):
                with self.assertRaises(BlockingIOError):
                    operation()
        self.router.post.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.retire()
        with self.assertRaises(c.Refused):
            c.set_box_enabled(self.router, "b4x9tz", True)
        fake = FakeRouter([dict(self.policy, monthlyBudgetMicros=100)])
        c.refresh_boxes(c.Router(CREDS, fake), CATALOGUE)
        self.assertFalse(any(m != "GET" for m, _, _ in fake.calls))

    def test_unconfirmed_write_and_recovery(self):
        self.router.post.side_effect = None
        with self.assertRaises(c.Refused):
            self.retire()
        self.policy["enabled"] = False
        self.router.post.reset_mock()
        self.router.post.side_effect = self.revoke
        self.retire()
        self.router.post.assert_called_once_with("/v1/admin/credentials/box_b4x9tz_key/revoke", {})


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


def place_keys(d, openai, baseten=None, meta=None):
    keys = {}
    for provider, value in (("openai", openai), ("baseten", baseten), ("meta", meta)):
        keys[provider] = os.path.join(d, f"{provider}-boxes-key")
        if value is not None:
            os.close(os.open(keys[provider], os.O_WRONLY | os.O_CREAT, 0o600))
            Path(keys[provider]).write_text(value + "\n")
    return keys


class InventoryCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContextCompat(mock.patch.object(c, "DEDICATED_OPENAI", True))
        self.enterContextCompat(mock.patch.object(c, "STATE", tmp.name))
        self.lock = Path(tmp.name) / "openai-grants.lock"
        self.lock.touch(mode=0o600)
        self.enterContextCompat(mock.patch.object(c, "GRANT_OWNER", os.getuid()))
        self.inventory = Path(tmp.name) / "openai-grants.json"
        self.accounts = {a: {"mode": "legacy"} for a in ("c2t2pv", "c7k2mq", "c9q4wd")}
        self.save_inventory()

    def enterContextCompat(self, patch):
        patch.start()
        self.addCleanup(patch.stop)

    def save_inventory(self):
        self.inventory.write_text(json.dumps({"schema": 1, "accounts": self.accounts}))
        self.inventory.chmod(0o600)


class GrantBoundary(InventoryCase):
    def test_dedicated_policies_and_grant_only_accounts_never_receive_shared_writes(self):
        for state in ("pending", "active", "blocked", "revoked"):
            with self.subTest(state=state):
                for account in ("c2t2pv", "c9q4wd"):
                    self.accounts[account] = {"mode": "dedicated", "version": 2, "state": state}
                self.save_inventory()
                keys = place_keys(c.STATE, OPENAI)
                policies = [{"policyId": "box_" + a, "tenantId": a, "enabled": a == "c7k2mq",
                             "monthlyBudgetMicros": 123} for a in ("c2t2pv", "c7k2mq")]
                grants = [{"key": "oauth/tenants/c9q4wd/openai", "label": c.GRANT_LABEL},
                          {"key": "oauth/tenants/c2t2pv/openai", "provider": "openai", "usable": True}]
                fake = FakeRouter(policies, grants=grants)
                router = c.Router(CREDS, fake)
                with self.assertRaises(c.Refused):
                    c.ensure_box(router, "c2t2pv", "c2t2pv", "team-server", CATALOGUE, keys=keys)
                with self.assertRaises(c.Refused):
                    c.set_box_enabled(router, "c2t2pv", True)
                c.reset_grants(router, "openai", keys["openai"])
                c.refresh_boxes(router, CATALOGUE, keys)
                writes = [p for m, p, _ in fake.calls if m != "GET"]
                self.assertEqual(len(writes), 3)
                self.assertTrue(all("c7k2mq" in p for p in writes))

    def test_invalid_or_missing_inventory_blocks_writes_but_allows_shutdown(self):
        fake = FakeRouter([{"policyId": "box_c2t2pv", "tenantId": "c2t2pv", "enabled": True}])
        router = c.Router(CREDS, fake)
        for raw in ('{}', '{"schema":true,"accounts":{}}', '{"schema":1,"accounts":{}}',
                    '{"schema":1,"accounts":{"c2t2pv":{"mode":"legacy","mode":"legacy"}}}',
                    '{"schema":1,"accounts":{"c2t2pv":{"mode":"dedicated","state":"active","version":true}}}'):
            self.inventory.write_text(raw)
            with self.assertRaises(c.Refused):
                c.set_box_enabled(router, "c2t2pv", True)
        self.save_inventory()
        self.inventory.chmod(0o644)
        with self.assertRaises(c.Refused):
            c.refresh_boxes(router, CATALOGUE)
        self.inventory.unlink()
        with self.assertRaises(c.Refused):
            c.set_box_enabled(router, "c2t2pv", True)
        self.assertFalse([x for x in fake.calls if x[0] != "GET"])
        c.set_box_enabled(router, "c2t2pv", False)
        self.assertEqual(len([x for x in fake.calls if x[0] == "PUT"]), 1)

    def test_mixed_release_and_missing_lock_are_refused(self):
        with mock.patch.object(c, "DEDICATED_OPENAI", False):
            with self.assertRaises(c.Refused), c.grant_inventory():
                self.fail("mixed release")
            self.inventory.unlink()
            self.lock.unlink()
            with c.grant_inventory() as inventory:
                self.assertIsNone(inventory)
        self.save_inventory()
        with self.assertRaises(c.Refused), c.grant_inventory():
            self.fail("lock recreated")
        self.assertFalse(self.lock.exists())

    def test_refuse_changed_lock_inode_or_unowned_policy(self):
        original = c.fcntl.flock

        def swap(fd, flags):
            original(fd, flags)
            self.lock.unlink()
            self.lock.touch(mode=0o600)

        with mock.patch.object(c.fcntl, "flock", swap):
            with self.assertRaisesRegex(c.Refused, "lock changed"), c.grant_inventory():
                self.fail("changed lock")
        fake = FakeRouter([{"policyId": "box_c2t2pv"}])
        with self.assertRaisesRegex(c.Refused, "no verified owner"):
            c.ensure_box(c.Router(CREDS, fake), "c2t2pv", "c2t2pv", "team-server", CATALOGUE)
        self.assertFalse([x for x in fake.calls if x[0] != "GET"])

    def test_exclusive_lock_held_through_entire_write(self):
        def call(*args):
            with self.assertRaisesRegex(c.Refused, "busy"):
                with c.grant_inventory():
                    self.fail("concurrent installer admitted")
            return fake(*args)
        fake = FakeRouter([{"policyId": "box_c2t2pv", "tenantId": "c2t2pv", "enabled": False}])
        router = c.Router(CREDS, call)
        c.set_box_enabled(router, "c2t2pv", True)
        with c.grant_inventory():
            with self.assertRaisesRegex(c.Refused, "busy"):
                c.refresh_boxes(router, CATALOGUE)
        self.assertEqual(len(fake.calls), 2)


class EnsureBox(InventoryCase):
    def run_ensure(self, fake, sku="team-server", keyfile=None, openai=OPENAI, catalogue=CATALOGUE, baseten=None, meta=None):
        with tempfile.TemporaryDirectory() as d:
            env = os.path.join(d, "{box}-router.env")
            if keyfile is not None:
                Path(env.format(box="c2t2pv")).write_text(keyfile)
            keys = place_keys(d, openai, baseten, meta)
            note = c.ensure_box(c.Router(CREDS, fake), "c2t2pv", "c2t2pv", sku, catalogue, env, lambda: SECRET, keys)
            path = Path(env.format(box="c2t2pv"))
            return note, (path.read_text() if path.exists() else None), (path.stat().st_mode & 0o777 if path.exists() else None)

    def test_policy_budget_and_key(self):
        fake = FakeRouter([TEMPLATE])
        note, key, mode = self.run_ensure(fake)
        grant, put = [x for x in fake.calls if x[0] == "PUT"]
        # The account's own OpenAI grant comes first: the policy never runs without it.
        self.assertEqual(grant[1], "/v1/admin/upstream-grants/tenants/c2t2pv/openai?mode=replace")
        self.assertEqual((grant[2]["provider"], grant[2]["kind"], grant[2]["credential"]), ("openai", "api_key", OPENAI))
        self.assertEqual(put[1], "/v1/admin/policies/box_c2t2pv")
        body = put[2]
        self.assertEqual((body["tenantId"], body["monthlyBudgetMicros"], body["budgetMode"]), ("c2t2pv", 100_000_000, "soft"))
        self.assertEqual((body["providers"], body["models"]), (BOX_TEMPLATE["providers"], BOX_TEMPLATE["models"]))
        self.assertFalse(body["retainRequestContent"])
        post = [x for x in fake.calls if x[0] == "POST"][0]
        # The router stores the hash of the secret part, and reads the key as
        # clawrouter-live-<credential id>-<secret>.
        self.assertEqual(post[2]["secretSha256"], hashlib.sha256(SECRET.encode()).hexdigest())
        self.assertNotIn(SECRET, json.dumps(fake.calls))
        self.assertEqual((key, mode), (f"CLAWROUTER_API_KEY=clawrouter-live-box_c2t2pv_key-{SECRET}\n", 0o600))
        self.assertIn("key made", note)
        self.assertIn("OpenAI grant set", note)

    def test_the_default_secret_is_64_hex(self):
        self.assertRegex(c.secrets.token_hex(32), c.SECRET)
        with self.assertRaises(c.Refused):
            c.wire_key("box_c2t2pv_key", "not-hex")

    def test_an_existing_policy_keeps_the_fields_platform_does_not_own(self):
        old = {"policyId": "box_c2t2pv", "tenantId": "c2t2pv", "enabled": True, "dailyBudgetMicros": 7,
               "weeklyBudgetMicros": 30, "requestCostMicros": 5000, "tokenRole": "service", "monthlyBudgetMicros": 1}
        fake = FakeRouter([TEMPLATE, old])
        self.run_ensure(fake, keyfile="CLAWROUTER_API_KEY=old\n")
        body = [x for x in fake.calls if x[0] == "PUT"][-1][2]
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
        self.assertEqual([x[1] for x in fake.calls if x[0] == "POST"][-1], "/v1/admin/credentials/box_c2t2pv_key/rotate")

    def test_no_allowance_no_policy(self):
        fake = FakeRouter([TEMPLATE])
        note, key, _ = self.run_ensure(fake, sku="personal")
        self.assertEqual(fake.calls, [])
        self.assertIsNone(key)

    def test_a_usable_grant_of_the_account_is_kept(self):
        row = {"key": "oauth/tenants/c2t2pv/openai", "provider": "openai", "usable": True}
        fake = FakeRouter([TEMPLATE], grants=[row])
        note, _, _ = self.run_ensure(fake, openai=None)  # the key file is not even read
        self.assertEqual([x[1] for x in fake.calls if x[0] == "PUT"], ["/v1/admin/policies/box_c2t2pv"])
        self.assertIn("OpenAI grant kept", note)
        for broken in ({**row, "usable": False}, {**row, "key": "oauth/tenants/c7k2mq/openai"}):
            fake = FakeRouter([TEMPLATE], grants=[broken])
            self.run_ensure(fake)
            self.assertEqual([x[1] for x in fake.calls if x[0] == "PUT"][0], "/v1/admin/upstream-grants/tenants/c2t2pv/openai?mode=replace")

    def test_no_openai_in_the_template_no_grant(self):
        catalogue = {**CATALOGUE, "_router": {**CATALOGUE["_router"], "box_template": {"providers": ["bedrock-au"], "models": None}}}
        fake = FakeRouter([TEMPLATE])
        note, _, _ = self.run_ensure(fake, openai=None, catalogue=catalogue)
        self.assertFalse(any("upstream-grants" in x[1] for x in fake.calls))
        self.assertIn("no provider grant", note)

    def test_each_provider_of_ours_gets_its_own_grant_before_the_policy(self):
        # Baseten for DeepSeek V4.1 Flash (Samuel 24 Nov 2026): its own key and label; the policy comes last.
        # Meta for Muse Ember the same way (Samuel 24 Nov 2026).
        template = {"providers": ["openai", "baseten", "meta", "bedrock-au"],
                    "models": ["baseten/deepseek-ai/DeepSeek-V4.1-Flash", "meta/muse-ember-1.0"]}
        catalogue = {**CATALOGUE, "_router": {**CATALOGUE["_router"], "box_template": template}}
        fake = FakeRouter([TEMPLATE])
        note, _, _ = self.run_ensure(fake, catalogue=catalogue, baseten=BASETEN, meta=META)
        puts = [x for x in fake.calls if x[0] == "PUT"]
        self.assertEqual([x[1] for x in puts], ["/v1/admin/upstream-grants/tenants/c2t2pv/openai?mode=replace",
                                                "/v1/admin/upstream-grants/tenants/c2t2pv/baseten?mode=replace",
                                                "/v1/admin/upstream-grants/tenants/c2t2pv/meta?mode=replace",
                                                "/v1/admin/policies/box_c2t2pv"])
        self.assertEqual((puts[1][2]["provider"], puts[1][2]["credential"], puts[1][2]["label"]),
                         ("baseten", BASETEN, "Arc Forge boxes (Baseten)"))
        self.assertEqual((puts[2][2]["provider"], puts[2][2]["credential"], puts[2][2]["label"]),
                         ("meta", META, "Arc Forge boxes (Meta)"))
        self.assertIn("OpenAI grant set; Baseten grant set; Meta grant set", note)
        # No Baseten key placed yet: nothing is written, not even the OpenAI grant's policy.
        fake = FakeRouter([TEMPLATE])
        with self.assertRaisesRegex(c.Refused, "no Baseten boxes key"):
            self.run_ensure(fake, catalogue=catalogue, meta=META)
        self.assertNotIn("/v1/admin/policies/box_c2t2pv", [x[1] for x in fake.calls])

    def test_a_missing_or_bad_openai_key_stops_before_the_policy(self):
        for openai in (None, "sk-short", "sk-admin-" + "x" * 48, OPENAI + "\n" + OPENAI):
            fake = FakeRouter([TEMPLATE])
            with self.subTest(openai=openai), self.assertRaises(c.Refused) as refused:
                self.run_ensure(fake, openai=openai)
            self.assertNotIn("QQQQ", str(refused.exception))
            self.assertFalse(any(x[0] == "PUT" for x in fake.calls))

    def test_refusals(self):
        with self.assertRaises(c.Refused):  # no reviewed template
            self.run_ensure(FakeRouter([TEMPLATE]), catalogue={**CATALOGUE, "_router": {"router_aud_per_usd": 1.53}})
        other = {"policyId": "box_c2t2pv", "tenantId": "c7k2mq"}
        with self.assertRaises(c.Refused):
            self.run_ensure(FakeRouter([TEMPLATE, other]))
        with self.assertRaises(c.Refused):
            c.budget_micros("team-server", {"team-server": {"router_budget_aud_month": 1}})


class BasetenMigration(unittest.TestCase):
    # Projection captured from the reviewed project Worker using only synthetic input.
    def setUp(self):
        self.template = c.box_template(c.load_catalogue(str(REPO)))
        policy = {'budgetMode': 'soft',
         'budgetScope': 'policy',
         'dailyBudgetMicros': None,
         'enabled': True,
         'grantRouting': {'eligibleGrants': {},
                          'environmentFallback': False,
                          'failover': True,
                          'hysteresisPercent': 10,
                          'includedQuotaReservePercent': 0,
                          'staleAfterSeconds': 300,
                          'staleState': 'allow',
                          'stickiness': 'none',
                          'strategy': 'most_remaining',
                          'switchAtUsedPercent': 90},
         'limitHint': "Box c2t2pv: the plan's monthly model allowance is used. It resets on the 1st "
                      '(UTC).',
         'models': ['baseten/deepseek-ai/DeepSeek-V4.1-Flash-1017',
                    'baseten/moonshotai/Kimi-K3.1-Pro',
                    'openai/gpt-4o-transcribe',
                    'openai/gpt-6-luna',
                    'openai/gpt-6.2-sol',
                    'openai/text-embedding-3-large'],
         'monthlyBudgetMicros': 1000000,
         'policyId': 'box_c2t2pv',
         'poolStatus': 'hidden',
         'providers': ['baseten', 'openai'],
         'requestCostMicros': None,
         'requestCostsMicros': None,
         'retainRequestContent': False,
         'serviceTiers': None,
         'tenantId': 'c2t2pv',
         'tokenRole': 'service',
         'weeklyBudgetMicros': None}
        grant = {'account': None,
         'accountId': None,
         'clientIdConfig': None,
         'clientSecretConfig': None,
         'cooldownUntil': None,
         'createdAt': '2026-12-20T00:00:00.000Z',
         'credentialFields': [],
         'credentialProvenance': 'imported',
         'credentialStatus': 'active',
         'enabled': True,
         'expiresAt': None,
         'extraUsage': None,
         'hasAccessToken': False,
         'hasCredential': True,
         'hasRefreshToken': False,
         'key': 'oauth/tenants/c2t2pv/baseten',
         'kind': 'api_key',
         'label': 'Arc Forge boxes (Baseten)',
         'lastManualAuthorizationAt': None,
         'lastProviderSignal': None,
         'lastSelectedAt': None,
         'maintenance': {'keepWarm': False},
         'minimaxAnthropicBinding': None,
         'minimaxImageBinding': None,
         'nativeMediaBinding': None,
         'priority': 100,
         'provider': 'baseten',
         'quotaObservedAt': None,
         'quotaSource': None,
         'quotaStatus': 'unknown',
         'quotaWindows': [],
         'refreshConfigured': False,
         'refreshDiagnosis': None,
         'refreshExpiryWarning': 'unknown',
         'refreshTokenExpiresAt': None,
         'refreshTokenUrl': None,
         'revokedAt': None,
         'scope': 'tenants',
         'scopeId': 'c2t2pv',
         'scopes': [],
         'selectedCount': 0,
         'subscription': None,
         'tokenRef': 'baseten',
         'tokenType': 'Bearer',
         'updatedAt': '2026-12-20T00:00:00.000Z',
         'usable': True,
         'version': 1,
         'vertexAnthropicBinding': None,
         'weight': 1}
        self.policies = [policy, dict(policy, policyId="box_c7k2mq", tenantId="c7k2mq",
                                     limitHint=policy["limitHint"].replace("c2t2pv", "c7k2mq"))]
        self.grants = [grant, dict(grant, key="oauth/tenants/c7k2mq/baseten", scopeId="c7k2mq")]
        self.fake = FakeRouter(self.policies, grants=self.grants)
        self.router = c.Router(CREDS, self.fake)
        self.approved = c.baseten_inventory(self.router, self.template)
        patch = mock.patch.object(c, "key_text", return_value=BASETEN)
        self.read = patch.start()
        self.addCleanup(patch.stop)
        self.put = mock.Mock(side_effect=self.replace)
        self.router.put = self.put

    def replace(self, path, body):
        account = path.split("/")[5]
        self.assertEqual(path, f"/v1/admin/upstream-grants/tenants/{account}/baseten?mode=replace")
        self.assertEqual(body, {"provider": "baseten", "kind": "api_key", "credential": BASETEN,
                                "label": "Arc Forge boxes (Baseten)", "enabled": True})
        row = next(g for g in self.grants if g["scopeId"] == account)
        row["createdAt"] = row["updatedAt"] = "2026-12-22T00:00:00.000Z"
        return dict(row)

    def run_job(self):
        return c.migrate_baseten(self.router, self.template, self.approved)

    def test_shared_account_once(self):
        self.policies.append(dict(self.policies[0], policyId="box_bx4k9t",
                                  limitHint=self.policies[0]["limitHint"].replace("c2t2pv", "bx4k9t")))
        self.approved = c.baseten_inventory(self.router, self.template)
        self.grants[0]["selectedCount"] += 1
        self.assertIn("2 Baseten receipts matched", self.run_job())
        self.assertEqual(self.put.call_count, 2)
        self.read.assert_called_once_with("baseten", c.UPSTREAMS["baseten"][1])

    def test_inventory_denied(self):
        p, g = self.policies, self.grants
        for policies, grants in [
                ([], []), (p[:1], g), (p, g[:1]), (p * 2, g), (p, g * 2), ([None], g), (p, [None]),
                ([dict(p[0], enabled=False)], g[:1]), ([dict(p[0], tenantId="../")], g[:1]),
                ([dict(p[0], models=None)], g[:1]), ([dict(p[0], grantRouting={})], g[:1]),
                (p + [dict(p[0], policyId="staff")], g)]:
            with self.assertRaises(c.Refused):
                c.baseten_inventory(c.Router(CREDS, FakeRouter(policies, grants=grants)), self.template)
        for field in g[0]:
            self.fake.grants = [g[1], {k: v for k, v in g[0].items() if k != field}]
            with self.assertRaises(c.Refused, msg=field):
                c.baseten_inventory(self.router, self.template)
        for change in (dict(label="custom"), dict(enabled=False), dict(usable=False),
                       dict(kind="oauth"), dict(provider="openai"), dict(key="oauth/custom/baseten"),
                       dict(priority=90), dict(weight=True), dict(scopes=["custom"]), dict(expiresAt="later"),
                       dict(maintenance={"keepWarm": True}), dict(refreshConfigured=True),
                       dict(tokenType="custom"), dict(credentialStatus="revoked"), dict(hasAccessToken=True),
                       dict(hasRefreshToken=True), dict(scope="policies"), dict(newField="unknown")):
            self.fake.grants = [g[1], dict(g[0], **change)]
            with self.assertRaises(c.Refused):
                c.baseten_inventory(self.router, self.template)
        with mock.patch.object(self.router, "get", return_value={"policies": p, "next": "more"}):
            with self.assertRaises(c.Refused):
                self.run_job()
        self.read.assert_not_called()
        self.put.assert_not_called()

    def test_classify_every_grant_before_approval(self):
        other = dict(key="oauth/tenants/c44444/custom", scope="tenants", scopeId="c44444",
                     tokenRef="custom", provider="openai", label="Other")
        self.fake.grants = self.grants + [other]
        c.baseten_inventory(self.router, self.template)
        for bad in ({"key": other["key"]}, dict(other, scopeId="c2t2pv"), dict(other, scope="policies"),
                    dict(other, tokenRef="other"), dict(other, provider=None), dict(other, provider="Baseten"),
                    dict(other, provider="baseten"), dict(other, provider=" ")):
            with self.subTest(row=bad), self.assertRaises(c.Refused):
                self.fake.grants = self.grants + [bad]
                self.approved = c.baseten_inventory(self.router, self.template)
                self.run_job()
        self.read.assert_not_called()
        self.put.assert_not_called()

    def test_impossible_matching_receipt_and_readback(self):
        def invalid(path, body):
            self.replace(path, body)
            row = next(g for g in self.grants if g["scopeId"] == path.split("/")[5])
            row["createdAt"] = row["updatedAt"] = "9999-99-99T99:99:99.999Z"
            return dict(row)
        self.put.side_effect = invalid
        with self.assertRaisesRegex(c.Refused, "0 of 2"):
            self.run_job()
        self.put.assert_called_once()

    def test_calendar_validation(self):
        for field in ("createdAt", "updatedAt", "lastSelectedAt"):
            for bad in ("2026-02-29T00:00:00.000Z", "2026-12-20T00:00:60.000Z"):
                with self.subTest(field=field, bad=bad), self.assertRaises(c.Refused):
                    c._baseten_receipt(dict(self.grants[0], **{field: bad}), "c2t2pv")
        c._baseten_receipt(dict(self.grants[0], createdAt="2024-02-29T00:00:00.000Z"), "c2t2pv")

    def test_same_accounts_different_snapshot(self):
        self.policies[0]["monthlyBudgetMicros"] += 1
        with self.assertRaises(c.Refused):
            self.run_job()
        self.read.assert_not_called()
        self.put.assert_not_called()

    def test_missing_stale_or_wrong_receipt(self):
        for reply in ({}, self.grants[0], self.grants[1], None):
            self.put.side_effect = [reply]
            with self.assertRaisesRegex(c.Refused, "0 of 2"):
                self.run_job()

    def test_partial_failure_redacted(self):
        def partial(path, body):
            if self.put.call_count == 2:
                raise TimeoutError(BASETEN)
            return self.replace(path, body)
        self.put.side_effect = partial
        with self.assertRaisesRegex(c.Refused, "1 of 2 acknowledged") as err:
            self.run_job()
        self.assertNotIn(BASETEN, str(err.exception))
        self.assertEqual(self.put.call_count, 2)

    def test_stale_readback(self):
        with mock.patch.object(c, "baseten_inventory", return_value=self.approved):
            with self.assertRaisesRegex(c.Refused, "after writes"):
                self.run_job()


class ResetGrants(InventoryCase):
    def run_reset(self, fake, openai=OPENAI, provider="openai", baseten=None):
        with tempfile.TemporaryDirectory() as d:
            keys = place_keys(d, openai, baseten)
            return c.reset_grants(c.Router(CREDS, fake), provider, keys[provider])

    def test_baseten_grants_are_set_again_from_the_baseten_key(self):
        grants = [{"key": "oauth/tenants/c9q4wd/baseten", "label": "Arc Forge boxes (Baseten)"},
                  {"key": "oauth/tenants/c5x8pz/openai", "label": c.GRANT_LABEL}]
        fake = FakeRouter([{"policyId": "box_c2t2pv", "tenantId": "c2t2pv"}], grants=grants)
        note = self.run_reset(fake, provider="baseten", baseten=BASETEN)
        puts = [x for x in fake.calls if x[0] == "PUT"]
        self.assertEqual([x[1] for x in puts], [f"/v1/admin/upstream-grants/tenants/{a}/baseten?mode=replace"
                                                for a in ("c2t2pv", "c9q4wd")])
        self.assertTrue(all(x[2]["credential"] == BASETEN for x in puts))
        self.assertEqual(note, "Baseten grant set again for 2 accounts")


    def test_every_box_account_and_every_grant_of_ours_is_set_again(self):
        policies = [TEMPLATE, {"policyId": "box_bx4k9t", "tenantId": "c7k2mq"},
                    {"policyId": "box_c2t2pv", "tenantId": "c2t2pv"}, {"policyId": "box_bx9k2m", "tenantId": "c7k2mq"}]
        grants = [{"key": "oauth/tenants/c9q4wd/openai", "label": c.GRANT_LABEL},  # a box since removed
                  {"key": "oauth/clawsweeper/openai", "label": "arcforge OpenAI API (clawsweeper project)"},
                  {"key": "oauth/tenants/c5x8pz/openai", "label": "someone else's"}]
        fake = FakeRouter(policies, grants=grants)
        note = self.run_reset(fake)
        puts = [x for x in fake.calls if x[0] == "PUT"]
        self.assertEqual([x[1] for x in puts], [f"/v1/admin/upstream-grants/tenants/{a}/openai?mode=replace"
                                                for a in ("c2t2pv", "c7k2mq", "c9q4wd")])
        self.assertTrue(all(x[2]["credential"] == OPENAI for x in puts))
        self.assertEqual(note, "OpenAI grant set again for 3 accounts")

    def test_a_bad_key_stops_before_any_write_and_a_stop_says_how_far(self):
        for openai in (None, "sk-short", "sk-admin-" + "x" * 48):
            fake = FakeRouter([{"policyId": "box_c2t2pv", "tenantId": "c2t2pv"}])
            with self.assertRaises(c.Refused) as refused:
                self.run_reset(fake, openai)
            self.assertEqual(fake.calls, [])

        class Failing(FakeRouter):
            def __call__(self, method, url, headers, body=None):
                if method == "PUT" and "c7k2mq" in url:
                    raise c.HTTPError(503)
                return super().__call__(method, url, headers, body)
        fake = Failing([{"policyId": "box_c2t2pv", "tenantId": "c2t2pv"}, {"policyId": "box_bx4k9t", "tenantId": "c7k2mq"}])
        with self.assertRaisesRegex(c.Refused, "HTTP 503 at account c7k2mq; 1 of 2 set") as refused:
            self.run_reset(fake)
        self.assertNotIn("QQQQ", str(refused.exception))


class RefreshBoxes(InventoryCase):
    def test_every_box_policy_gets_the_template_and_keeps_the_rest(self):
        template = {"providers": ["openai", "baseten"], "models": ["baseten/deepseek-ai/DeepSeek-V4.1-Flash", "openai/gpt-6-luna"]}
        catalogue = {**CATALOGUE, "_router": {**CATALOGUE["_router"], "box_template": template}}
        old = {"policyId": "box_bx4k9t", "tenantId": "c7k2mq", "enabled": True, "monthlyBudgetMicros": 13_000_000,
               "dailyBudgetMicros": 7, "providers": ["openai"], "models": ["openai/gpt-6-luna"]}
        second = {**old, "policyId": "box_bx9k2m", "enabled": True}
        usable = {"key": "oauth/tenants/c7k2mq/openai", "provider": "openai", "usable": True}
        fake = FakeRouter([TEMPLATE, second, old, dict(old, policyId="box_b4x9tz", enabled=False)], grants=[usable])
        with tempfile.TemporaryDirectory() as d:
            note = c.refresh_boxes(c.Router(CREDS, fake), catalogue, place_keys(d, None, BASETEN))
        puts = [x for x in fake.calls if x[0] == "PUT"]
        # One Baseten grant for the account, then each box policy; the staff policy is left alone.
        self.assertEqual([x[1] for x in puts], ["/v1/admin/upstream-grants/tenants/c7k2mq/baseten?mode=replace",
                                                "/v1/admin/policies/box_bx4k9t", "/v1/admin/policies/box_bx9k2m"])
        body = puts[1][2]
        self.assertEqual((body["providers"], body["models"]), (template["providers"], template["models"]))
        self.assertEqual((body["monthlyBudgetMicros"], body["dailyBudgetMicros"], body["tenantId"]), (13_000_000, 7, "c7k2mq"))
        self.assertEqual(note, "template set again on 2 box policies")
        self.assertFalse(any(x[0] == "POST" for x in fake.calls))  # keys stay

    def test_a_stop_says_how_far(self):
        boxes = [{"policyId": "box_bx4k9t", "tenantId": "c7k2mq", "monthlyBudgetMicros": 1},
                 {"policyId": "box_c2t2pv", "tenantId": "c2t2pv"}]  # no budget: not ours
        fake = FakeRouter(boxes, grants=[{"key": "oauth/tenants/c7k2mq/openai", "provider": "openai", "usable": True}])
        with self.assertRaisesRegex(c.Refused, "box_c2t2pv is not a box policy of this job; 1 of 2 set"):
            c.refresh_boxes(c.Router(CREDS, fake), {**CATALOGUE, "_router": {**CATALOGUE["_router"],
                            "box_template": {"providers": ["openai"], "models": None}}})


def start(d, mode):
    Path(d, "start").write_text(mode + "\n")


class Probe(unittest.TestCase):
    MODELS = ["baseten/moonshotai/Kimi-K3.1-Pro", "openai/gpt-4o-transcribe", "openai/text-embedding-3-large"]
    KEY = "clawrouter-live-box_c0test_key-" + "cd" * 32  # synthetic

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.env = self.dir.name + "/{box}-router.env"
        path = self.env.format(box="c0test")
        with open(os.open(path, os.O_WRONLY | os.O_CREAT, 0o600), "w") as f:
            f.write("CLAWROUTER_API_KEY=" + self.KEY + "\n")
        self.catalogue = {"_router": {"box_template": {"providers": ["openai", "baseten"], "models": self.MODELS}}}
        self.sent = []

    def tearDown(self):
        self.dir.cleanup()

    def post(self, replies):
        def call(url, headers, data):
            self.sent.append((url, headers, data))
            return replies[len(self.sent) - 1]
        return call

    def test_one_call_per_model_with_the_box_key_and_no_reply_text(self):
        replies = [(200, {"choices": [{"finish_reason": "stop", "message": {"content": "OK hidden words"}}],
                          "usage": {"prompt_tokens": 9, "completion_tokens": 2}}),
                   (200, {"text": ""}),
                   (200, {"data": [{"embedding": [0.1, 0.2, 0.3]}]})]
        answered, lines = c.probe("c0test", self.catalogue, key_env=self.env, post=self.post(replies), base="https://r")
        self.assertEqual(answered, 3)
        self.assertEqual([u for u, _, _ in self.sent],
                         ["https://r/v1/chat/completions", "https://r/v1/audio/transcriptions", "https://r/v1/embeddings"])
        for _, headers, _ in self.sent:
            self.assertEqual(headers["Authorization"], "Bearer " + self.KEY)
        self.assertEqual(json.loads(self.sent[0][2])["model"], self.MODELS[0])
        self.assertIn(b'name="model"\r\n\r\nopenai/gpt-4o-transcribe', self.sent[1][2])
        self.assertIn(b"RIFF", self.sent[1][2])
        out = "\n".join(lines)
        self.assertNotIn("hidden words", out)
        self.assertNotIn(self.KEY, out)
        self.assertIn("Kimi-K3.1-Pro: ok (finish stop, tokens in 9 out 2)", out)
        self.assertIn("text-embedding-3-large: ok (3 dimensions)", out)

    def test_a_refused_model_names_its_status_and_error_code_only(self):
        replies = [(403, {"error": {"type": "model_not_allowed", "code": 403, "message": "key " + self.KEY}}),
                   (200, {"text": "hi"}), (200, {"data": []})]
        answered, lines = c.probe("c0test", self.catalogue, key_env=self.env, post=self.post(replies), base="https://r")
        self.assertEqual(answered, 1)
        self.assertEqual(lines[0], "baseten/moonshotai/Kimi-K3.1-Pro: HTTP 403 (model_not_allowed 403)")
        self.assertEqual(lines[2], "openai/text-embedding-3-large: HTTP 200 but no embedding")
        self.assertNotIn(self.KEY, "\n".join(lines))

    def test_only_the_test_box_and_only_a_key_of_the_form(self):
        with self.assertRaises(c.Refused):
            c.probe("c2t2pv", self.catalogue, key_env=self.env, post=self.post([]))
        with open(self.env.format(box="c0test"), "w") as f:
            f.write("CLAWROUTER_API_KEY=sk-other\n")
        with self.assertRaises(c.Refused):
            c.probe("c0test", self.catalogue, key_env=self.env, post=self.post([]))
        self.assertEqual(self.sent, [])

    def test_a_transport_failure_is_one_line_and_the_other_models_still_run(self):
        replies = [(0, {"error": {"type": "transport", "code": "TimeoutError"}}),
                   (200, {"text": ""}), (200, {"data": [{"embedding": [0.5]}]})]
        answered, lines = c.probe("c0test", self.catalogue, key_env=self.env, post=self.post(replies), base="https://r")
        self.assertEqual((answered, len(self.sent)), (2, 3))
        self.assertEqual(lines[0], "baseten/moonshotai/Kimi-K3.1-Pro: no answer (transport TimeoutError)")

    def test_post_raw_turns_a_network_error_into_status_0(self):
        old = c.urllib.request.urlopen
        def fail(*a, **k):
            raise c.urllib.error.URLError("refused")
        c.urllib.request.urlopen = fail
        try:
            self.assertEqual(c.post_raw("https://r/v1/x", {}, b"{}"), (0, {"error": {"type": "transport", "code": "URLError"}}))
        finally:
            c.urllib.request.urlopen = old

    def test_a_key_of_another_box_and_odd_reply_fields_are_not_printed(self):
        with open(self.env.format(box="c0test"), "w") as f:
            f.write("CLAWROUTER_API_KEY=clawrouter-live-box_c2t2pv_key-" + "cd" * 32 + "\n")
        with self.assertRaises(c.Refused):
            c.probe("c0test", self.catalogue, key_env=self.env, post=self.post([]))
        ok, line = c.probe_line("m", "chat", 200, {"choices": [{"finish_reason": "stop<x>" + "y" * 90}],
                                                    "usage": {"prompt_tokens": "lots", "completion_tokens": 3}})
        self.assertTrue(ok)
        self.assertEqual(line, "m: ok (finish stop x " + "y" * 33 + ", tokens in ? out 3)")

    def test_the_silent_wav_is_one_second_of_16_bit_mono(self):
        wav = c.silent_wav()
        self.assertEqual(wav[:4] + wav[8:12], b"RIFFWAVE")
        self.assertEqual(len(wav), 44 + 32000)

    def test_main_takes_probe_c0test_only(self):
        for argv in (["x", "probe"], ["x", "probe", "c2t2pv"], ["x", "probe", "c0test", "more"]):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(c.main(argv), 2)

class MeterBoundary(InventoryCase):
    def test_only_legacy_usage_sent_under_lock(self):
        policies = [dict(policyId="box_b4x9tz", tenantId="c7k2mq"),
                    dict(policyId="box_c2t2pv", tenantId="c2t2pv")]
        fake = FakeRouter(policies, Meter().usage())
        sent = []

        def ingest(events):
            with self.assertRaises(c.Refused), c.grant_inventory():
                self.fail("inventory lock released during dispatch")
            sent.extend(events)

        for state in ("pending", "active", "blocked", "revoked"):
            with self.subTest(state=state), tempfile.TemporaryDirectory() as d:
                self.accounts["c7k2mq"] = dict(mode="dedicated", state=state, version=1)
                self.save_inventory()
                previous = {"2026-11-13": 81}
                c.save_sent(d, {"box_b4x9tz": previous})
                sent.clear()
                router = c.Router(CREDS, fake)
                self.assertEqual(c.meter(router, ingest, d, Meter.NOW), 2)
                self.assertEqual(c.meter(router, ingest, d, Meter.NOW), 0)
                self.assertEqual([e["customer_id"] for e in sent], ["c2t2pv"] * 2)
                self.assertEqual(c.load_sent(d)["box_b4x9tz"], previous)

    def test_unclassified_or_duplicate_stops_before_any_usage(self):
        policy = dict(policyId="box_c2t2pv", tenantId="c2t2pv")
        for other in [dict(policyId="box_b4x9tz", tenantId="c00001"),
                      dict(policy, tenantId="c7k2mq"), dict(policyId="box_b4x9tz")]:
            with self.subTest(other=other), tempfile.TemporaryDirectory() as d:
                start(d, "fresh")
                fake = FakeRouter([policy, other], Meter().usage())
                with self.assertRaises(c.Refused):
                    c.meter(c.Router(CREDS, fake), self.fail, d, Meter.NOW)
                self.assertEqual(len(fake.calls), 1)
                self.assertIsNone(c.load_sent(d))

    def test_baseline_does_not_claim_dedicated_usage(self):
        self.accounts["c2t2pv"] = dict(mode="dedicated", state="active", version=1)
        self.save_inventory()
        fake = FakeRouter([dict(policyId="box_c2t2pv", tenantId="c2t2pv")])
        with tempfile.TemporaryDirectory() as d:
            start(d, "baseline")
            self.assertEqual(c.meter(c.Router(CREDS, fake), self.fail, d, Meter.NOW), 0)
            self.assertEqual(c.load_sent(d), {})
            self.assertEqual(len(fake.calls), 1)


class Meter(unittest.TestCase):
    NOW = 1_794_600_000  # 2026-11-13 UTC

    def test_sends_only_the_part_not_sent(self):
        policy = {"policyId": "box_c2t2pv", "tenantId": "c2t2pv"}
        usage = {"box_c2t2pv": {"since": (self.NOW - 3 * 86400) * 1000, "daily": [
            {"day": "2026-11-12", "costMicros": 500, "model": "a"},
            {"day": "2026-11-12", "costMicros": 250, "model": "b"},
            {"day": "2026-11-13", "costMicros": 100, "model": "a"}]}}
        fake = FakeRouter([TEMPLATE, policy], usage)
        sent = []
        with tempfile.TemporaryDirectory() as d:
            start(d, "fresh")
            self.assertEqual(c.meter(c.Router(CREDS, fake), sent.extend, d, self.NOW), 2)
            self.assertFalse(Path(d, "start").exists())
            self.assertEqual([(e["properties"]["day"], e["properties"]["cost_micro_usd"]) for e in sent],
                             [("2026-11-12", "750"), ("2026-11-13", "100")])
            self.assertEqual(sent[0]["transaction_id"], "router:box_c2t2pv:2026-11-12:750")
            self.assertEqual((sent[0]["customer_id"], sent[0]["event_type"]), ("c2t2pv", "router_usage"))
            # A repeat sends nothing; new use sends only the difference.
            self.assertEqual(c.meter(c.Router(CREDS, fake), sent.extend, d, self.NOW), 0)
            usage["box_c2t2pv"]["daily"].append({"day": "2026-11-13", "costMicros": 40, "model": "b"})
            c.meter(c.Router(CREDS, fake), sent.extend, d, self.NOW)
            self.assertEqual(sent[-1]["properties"]["cost_micro_usd"], "40")
            self.assertEqual(sent[-1]["transaction_id"], "router:box_c2t2pv:2026-11-13:140")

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
        policy = {"policyId": "box_c2t2pv", "tenantId": "c2t2pv"}
        with self.assertRaises(c.Refused):
            c.usage_events(policy, {"2026-11-13": 5}, {"2026-11-13": 9}, self.NOW)

    def test_target2_skips_only_reserved_policy_even_on_a_new_gateway(self):
        policies = [{"policyId": "box_cmanat", "tenantId": "cmanat"},
                    {"policyId": "box_c2t2pv", "tenantId": "cmanat"}]
        for mode in ("fresh", "baseline"):
            with tempfile.TemporaryDirectory() as d:
                sent = []
                start(d, mode)
                for _ in range(2):
                    fake = FakeRouter(policies, self.usage())
                    c.meter(c.Router(CREDS, fake), sent.extend, d, self.NOW)
                    self.assertNotIn("box_cmanat", json.loads(Path(d, "sent.json").read_text()))
                self.assertEqual({event["properties"]["box"] for event in sent},
                                 {"c2t2pv"} if mode == "fresh" else set())
                wrong = [{"policyId": "box_cmanat", "tenantId": "c2t2pv"}]
                with self.assertRaisesRegex(c.Refused, "owner changed"):
                    c.meter(c.Router(CREDS, FakeRouter(wrong)), sent.extend, d, self.NOW)

    def test_only_box_policies_are_metered(self):
        fake = FakeRouter([TEMPLATE, {"policyId": "staff", "tenantId": "c2t2pv"}])
        with tempfile.TemporaryDirectory() as d:
            start(d, "fresh")
            self.assertEqual(c.meter(c.Router(CREDS, fake), lambda e: None, d, self.NOW), 0)
            # The first run writes its record even with nothing to send, so the next run goes on.
            self.assertEqual(json.loads(Path(d, "sent.json").read_text()), {})
            self.assertEqual(c.meter(c.Router(CREDS, fake), lambda e: None, d, self.NOW), 0)

    def usage(self):
        return {"box_c2t2pv": {"since": (self.NOW - 3 * 86400) * 1000, "daily": [
            {"day": "2026-11-12", "costMicros": 750, "model": "a"},
            {"day": "2026-11-13", "costMicros": 100, "model": "a"}]}}

    def test_no_record_and_no_start_sends_nothing(self):
        # A rebuilt gateway has no sent.json: sending from zero would bill usage twice.
        policy = {"policyId": "box_c2t2pv", "tenantId": "c2t2pv"}
        sent = []
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(c.Refused, "platform_clawrouter_meter_start"):
                c.meter(c.Router(CREDS, FakeRouter([policy], self.usage())), sent.extend, d, self.NOW)
            for mode in ("", "both"):
                start(d, mode)
                with self.assertRaises(c.Refused):
                    c.meter(c.Router(CREDS, FakeRouter([policy], self.usage())), sent.extend, d, self.NOW)
            self.assertFalse(Path(d, "sent.json").exists())
        self.assertEqual(sent, [])

    def test_baseline_after_a_rebuild_sends_only_new_use(self):
        policy = {"policyId": "box_c2t2pv", "tenantId": "c2t2pv"}
        usage, sent = self.usage(), []
        with tempfile.TemporaryDirectory() as d:
            start(d, "baseline")
            self.assertEqual(c.meter(c.Router(CREDS, FakeRouter([policy], usage)), sent.extend, d, self.NOW), 0)
            self.assertEqual(sent, [])
            self.assertFalse(Path(d, "start").exists())
            usage["box_c2t2pv"]["daily"].append({"day": "2026-11-13", "costMicros": 40, "model": "b"})
            self.assertEqual(c.meter(c.Router(CREDS, FakeRouter([policy], usage)), sent.extend, d, self.NOW), 1)
            self.assertEqual([(e["properties"]["day"], e["properties"]["cost_micro_usd"]) for e in sent], [("2026-11-13", "40")])

    def test_a_start_beside_a_record_is_removed_unused(self):
        policy = {"policyId": "box_c2t2pv", "tenantId": "c2t2pv"}
        sent = []
        with tempfile.TemporaryDirectory() as d:
            Path(d, "sent.json").write_text(json.dumps({"box_c2t2pv": {"2026-11-12": 750}}))
            start(d, "baseline")
            self.assertEqual(c.meter(c.Router(CREDS, FakeRouter([policy], self.usage())), sent.extend, d, self.NOW), 1)
            self.assertFalse(Path(d, "start").exists())
        self.assertEqual([e["properties"]["day"] for e in sent], ["2026-11-13"])

    def test_uncertain_send_stops_before_any_later_usage(self):
        # Each failure happens after an external effect may have succeeded.
        for fault in ("lost-reply", "partial-batch", "save-failure"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as d:
                policy = {"policyId": "box_c2t2pv", "tenantId": "c2t2pv"}
                usage, accepted = self.usage(), []
                router = c.Router(CREDS, FakeRouter([policy], usage))
                c.save_sent(d, {"box_c2t2pv": {"2026-11-12": 700}})

                def ingest(events):
                    accepted.extend(events[:1] if fault == "partial-batch" else events)
                    if fault != "save-failure":
                        raise OSError("synthetic lost reply")

                context = (mock.patch.object(c, "save_sent", side_effect=OSError("synthetic save failure"))
                           if fault == "save-failure" else contextlib.nullcontext())
                with context, self.assertRaises(OSError):
                    c.meter(router, ingest, d, self.NOW)
                before = list(accepted)
                usage["box_c2t2pv"]["daily"].append({"day": "2026-11-13", "costMicros": 40})
                with self.assertRaisesRegex(c.Refused, "pending usage"):
                    c.meter(router, accepted.extend, d, self.NOW)
                self.assertEqual(accepted, before)
                pending = Path(d, "meter-pending.json").read_bytes()
                record = json.loads(pending)
                self.assertEqual([e["properties"]["cost_micro_usd"] for e in record["events"]], ["50", "100"])
                self.assertEqual(Path(d, "meter-pending.json").stat().st_mode & 0o777, 0o600)
                with self.assertRaisesRegex(c.Refused, "pending usage"):
                    c.meter(router, accepted.extend, d, self.NOW)
                self.assertEqual(Path(d, "meter-pending.json").read_bytes(), pending)

    def test_pending_record_blocks_even_baseline_or_invalid_content(self):
        for value in (b"", b"{}", b"broken"):
            with self.subTest(value=value), tempfile.TemporaryDirectory() as d:
                Path(d, "meter-pending.json").write_bytes(value)
                start(d, "baseline")
                fake, sent = FakeRouter([]), []
                with self.assertRaisesRegex(c.Refused, "pending usage"):
                    c.meter(c.Router(CREDS, fake), sent.extend, d, self.NOW)
                self.assertEqual(fake.calls, [])
                self.assertEqual(sent, [])
                self.assertEqual(Path(d, "start").read_text().strip(), "baseline")

    def test_concurrent_meter_cannot_submit(self):
        with tempfile.TemporaryDirectory() as d:
            policy = {"policyId": "box_c2t2pv", "tenantId": "c2t2pv"}
            router = c.Router(CREDS, FakeRouter([policy], self.usage()))
            c.save_sent(d, {})
            sent = []

            def ingest(events):
                with self.assertRaisesRegex(c.Refused, "meter is busy"):
                    c.meter(router, sent.extend, d, self.NOW)
                sent.extend(events)

            self.assertEqual(c.meter(router, ingest, d, self.NOW), 2)
            self.assertEqual(len(sent), 2)
            self.assertFalse(Path(d, "meter-pending.json").exists())
            self.assertEqual(c.meter(router, sent.extend, d, self.NOW), 0)

    def test_pending_durability_failure_submits_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            policy = {"policyId": "box_c2t2pv", "tenantId": "c2t2pv"}
            router = c.Router(CREDS, FakeRouter([policy], self.usage()))
            c.save_sent(d, {})
            sent = []
            with mock.patch.object(c.os, "fsync", side_effect=OSError("synthetic sync failure")):
                with self.assertRaises(OSError):
                    c.meter(router, sent.extend, d, self.NOW)
            self.assertEqual(sent, [])
            self.assertTrue(Path(d, "meter-pending.json").exists())
            with self.assertRaisesRegex(c.Refused, "pending usage"):
                c.meter(router, sent.extend, d, self.NOW)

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

    def run_main(self, argv, tree, main_tree=None):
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
            locks = seen.setdefault("locks", [])
            fake_rs = types.SimpleNamespace(ROLE_LOCK="role", host_lock=lambda name, shared=False: locks.append((name, shared)))

            @contextlib.contextmanager
            def fresh_main():
                seen["fresh"] = True
                yield main_tree

            old = (c.ENABLED, c.ADMIN_TOKEN, c.access_token, c.ensure_box, c.os.geteuid, c.load_module, c.tree_of_main)
            c.ENABLED, c.ADMIN_TOKEN, c.access_token, c.ensure_box, c.os.geteuid = enabled, admin, access, ensure, lambda: 0
            c.load_module, c.tree_of_main = (lambda *a: fake_rs), fresh_main
            if tree is not None:
                os.environ["PLATFORM_CHECKOUT"] = tree
            try:
                code = c.main(argv)
            finally:
                c.ENABLED, c.ADMIN_TOKEN, c.access_token, c.ensure_box, c.os.geteuid, c.load_module, c.tree_of_main = old
                os.environ.pop("PLATFORM_CHECKOUT", None)
        if not locks:
            del seen["locks"]
        return code, seen

    def test_ensure_box_sends_the_token_of_the_stack_and_the_admin_token(self):
        code, seen = self.run_main(["platform-clawrouter", "ensure-box", "bx4k9t", "c7k2mq", "team-server"], str(REPO))
        self.assertEqual(code, 0)
        self.assertEqual(seen["tree"], str(REPO))
        self.assertEqual(seen["router"].headers, {"Authorization": "Bearer " + "t" * 32, "CF-Access-Client-Id": "id.access",
                                                  "CF-Access-Client-Secret": "s" * 32})

    def test_with_no_checkout_ensure_box_takes_a_fresh_tree_of_main_under_the_admin_lock(self):
        # Arc's route (#1515): sudo passes no PLATFORM_CHECKOUT.
        code, seen = self.run_main(["platform-clawrouter", "ensure-box", "c0test", "c0test", "personal"], None, str(REPO))
        self.assertEqual(code, 0)
        self.assertTrue(seen["fresh"])
        self.assertEqual(seen["tree"], str(REPO))
        self.assertEqual(seen["locks"], [("clawrouter-admin", False), ("role", True)])
        # The order runner's checkout still wins: no fresh tree, no lock.
        code, seen = self.run_main(["platform-clawrouter", "ensure-box", "bx4k9t", "c7k2mq", "team-server"], str(REPO))
        self.assertEqual(code, 0)
        self.assertNotIn("fresh", seen)
        self.assertNotIn("locks", seen)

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
        self.assertTrue(write.rstrip().endswith("when: platform_clawrouter_ready | bool"))
        remove = tasks.split("- name: Remove the ClawRouter enabled marker\n")[1].split("\n- name:")[0]
        self.assertIn("path: " + c.ENABLED + "\n", remove)
        self.assertTrue(remove.rstrip().endswith("when: not (platform_clawrouter_ready | bool)"))
        # Ready = the switch AND both key files placed root-only; never a failed role run.
        ready = tasks.split("- name: Decide whether the ClawRouter router step can be on\n")[1].split("\n- name:")[0]
        self.assertIn("platform_clawrouter_enabled and", ready)
        check = tasks.split("- name: Check the ClawRouter key files before the marker\n")[1].split("\n- name:")[0]
        self.assertIn("loop: [admin-token, openai-boxes-key]", check)
        self.assertEqual(os.path.dirname(c.ADMIN_TOKEN), os.path.dirname(c.OPENAI_KEY))
        self.assertIn("path: \"" + os.path.dirname(c.OPENAI_KEY) + "/{{ item }}\"", check)
        self.assertNotIn("ansible.builtin.assert", tasks)
        # The meter start marker: empty by default, written only for fresh or baseline, where the meter reads it.
        self.assertIn('platform_clawrouter_meter_start: ""', defaults)
        marker = tasks.split("- name: Write the meter start marker\n")[1].split("\n- name:")[0]
        self.assertIn("dest: " + os.path.join(_original_state, "start") + "\n", marker)
        self.assertTrue(marker.rstrip().endswith('when: platform_clawrouter_meter_start in ["fresh", "baseline"]'))
        self.assertNotIn("ansible.builtin.fail", tasks)
        self.assertIn("ConditionPathExists=" + c.ENABLED, (FILES / "platform-clawrouter-meter.service").read_text())
        self.assertNotIn("platform-clawrouter", defaults.split("platform_mint_scripts:")[1].split("\n\n")[0])

    def test_the_repository_catalogue_gives_every_box_product_a_budget(self):
        # Samuel, 14 Nov 2026: every plan has a router budget (draft: team server A$200, personal A$20).
        catalogue = c.load_catalogue(str(REPO))
        self.assertGreater(c.budget_micros("team-server", catalogue), 0)
        self.assertGreater(c.budget_micros("personal", catalogue), 0)
        self.assertLess(c.budget_micros("personal", catalogue), c.budget_micros("team-server", catalogue))

    def test_the_reviewed_box_template_names_only_models_of_the_router(self):
        # The router refuses a policy with an unknown provider or model; check against the pinned bundle.
        template = c.box_template(c.load_catalogue(str(REPO)))
        bundle = (REPO / "tofu" / "clawrouter-router" / "bundle" / "index.js").read_text()
        self.assertTrue(template["providers"])
        for model in template["models"]:
            provider = model.split("/")[0]
            self.assertIn(provider, template["providers"])
            self.assertIn(f'"{model}": {{ provider: "{provider}"', bundle)

    def test_the_plan_routing_default_is_a_template_model_and_the_box_role_default(self):
        # Samuel, 17 Nov 2026: OpenAI is the V0 provider; the plan's routing default is Luna until V1.
        template = c.box_template(c.load_catalogue(str(REPO)))
        self.assertEqual(template["default_model"], "openai/gpt-6-luna")
        role = (REPO / "ansible/roles/openclaw-gateway/defaults/main.yml").read_text()
        self.assertIn(f"openclaw_gateway_clawrouter_model: {template['default_model']}\n", role)

    def test_a_default_model_outside_the_template_models_is_refused(self):
        catalogue = {"_router": {"box_template": {"providers": ["openai"], "models": ["openai/gpt-4o-transcribe"],
                                                  "default_model": "openai/gpt-6-luna"}}}
        with self.assertRaises(c.Refused):
            c.box_template(catalogue)


class SetBoxEnabled(InventoryCase):
    POLICY = {"policyId": "box_c2t2pv", "enabled": True, "tenantId": "c2t2pv", "monthlyBudgetMicros": 5, "providers": ["openai"]}

    def test_off_keeps_every_other_field_and_on_again(self):
        fake = FakeRouter([TEMPLATE, dict(self.POLICY)])
        self.assertIn("off", c.set_box_enabled(c.Router(CREDS, fake), "c2t2pv", False))
        self.assertNotIn("allProviders", [x for x in fake.calls if x[0] == "PUT"][0][2])
        put = [x for x in fake.calls if x[0] == "PUT"]
        self.assertEqual(put, [("PUT", "/v1/admin/policies/box_c2t2pv",
                                {"enabled": False, "tenantId": "c2t2pv", "monthlyBudgetMicros": 5, "providers": ["openai"]})])
        fake = FakeRouter([TEMPLATE, {**self.POLICY, "enabled": False}])
        self.assertIn("on", c.set_box_enabled(c.Router(CREDS, fake), "c2t2pv", True))

    def test_an_all_provider_policy_says_so_on_the_write(self):
        fake = FakeRouter([TEMPLATE, {**self.POLICY, "providers": []}])
        c.set_box_enabled(c.Router(CREDS, fake), "c2t2pv", False)
        body = [x for x in fake.calls if x[0] == "PUT"][0][2]
        self.assertEqual((body["providers"], body["allProviders"]), ([], True))

    def test_no_write_when_already_so_or_no_policy(self):
        for policies in ([TEMPLATE, dict(self.POLICY)], [TEMPLATE]):
            fake = FakeRouter(policies)
            c.set_box_enabled(c.Router(CREDS, fake), "c2t2pv", True)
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
            self.assertNotIn(path, note)
        self.assertFalse([x for x in fake.calls if x[0] != "GET"])

    def test_a_grant_with_a_credential_field_is_not_written(self):
        fake = FakeRouter([TEMPLATE], grants=[{"key": "k", "credential": "x"}])
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(c.Refused):
                c.snapshot(c.Router(CREDS, fake), d)
            self.assertEqual(os.listdir(d), [])

class FakeBatch:
    """Records the listed steps and the steps run; a mint writes the 1 hour key file."""

    def __init__(self, steps, fail_at=None):
        self.steps, self.ran, self.done, self.fail_at, self.closed = steps, [], 0, fail_at, False

    def step(self, args):
        assert list(args) == self.steps[self.done], (args, self.steps[self.done])
        if self.fail_at == args[0]:
            raise c.Stopped(1, f" at step {self.done + 1}", args[0])
        if args[0] == "mint":
            path = args[args.index("--env-file") + 1]
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write("CLOUDFLARE_API_TOKEN=cf-one-hour-token-value\n")
        self.ran.append(args[0])
        self.done += 1

    def close(self):
        self.closed = True


class RotateAdminToken(unittest.TestCase):
    TOKEN = "cd" * 32

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = self.dir.name
        self.job = os.path.join(self.root, "rotate-job")
        self.path = os.path.join(self.root, "admin-token")
        self.puts, self.checked, self.batches = [], [], []
        self.live, self.lag = None, False  # the hash on the Worker; lag: a new version not yet serving

    def tearDown(self):
        self.dir.cleanup()

    def check(self, token):
        self.checked.append(token)
        if self.lag or hashlib.sha256(token.encode()).hexdigest() != self.live:
            raise c.HTTPError(401)

    def batch(self, fail_at=None):
        def make(steps):
            b = FakeBatch(steps, fail_at)
            self.batches.append(b)
            return b
        return make

    def put(self, status=None):
        def call(cf, digest):
            assert cf == "cf-one-hour-token-value"
            self.puts.append(digest)
            if status is None or status >= 500:
                self.live = digest  # a 5xx can still have landed
            if status:
                raise c.HTTPError(status)
        return call

    def rotate(self, fail_at=None, status=None, name="platform-clawrouter-admin-" + "0" * 32):
        return c.rotate_admin_token(self.check, job=self.job, token_path=self.path, batch=self.batch(fail_at),
                                    put=self.put(status), new_token=lambda: self.TOKEN, name=name,
                                    sleep=lambda _: None)

    def files(self):
        return sorted(os.listdir(self.root)), sorted(os.listdir(self.job))

    def test_sets_only_the_hash_and_writes_the_token_root_only(self):
        said = self.rotate()
        self.assertIn("rotated", said)
        self.assertEqual(self.puts, [hashlib.sha256(self.TOKEN.encode()).hexdigest()])
        with open(self.path) as f:
            self.assertEqual(f.read(), self.TOKEN + "\n")
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o600)
        b = self.batches[0]
        self.assertEqual([step[0] for step in b.steps], ["mint", "revoke"])
        self.assertEqual(b.ran, ["mint", "revoke"])
        mint = b.steps[0]
        self.assertEqual(mint[mint.index("--perm") + 1], "Workers Scripts Write")
        self.assertEqual(mint[mint.index("--ttl") + 1], "1h")
        self.assertEqual(mint[mint.index("--allow-ip") + 1], c.GATEWAY_IP)
        self.assertEqual(b.steps[1], ["revoke", mint[1], "--only-ip", c.GATEWAY_IP, "--missing-ok"])
        # No key file, no marker, no new-token file is left.
        self.assertEqual(self.files(), (["admin-token", "rotate-job"], []))

    def test_an_earlier_run_token_is_revoked_first_in_the_same_approval(self):
        os.makedirs(self.job, mode=0o700)
        earlier = "platform-clawrouter-admin-" + "1" * 32
        c.exclusive(os.path.join(self.job, "token.pending"), json.dumps({"token": earlier}))
        self.rotate()
        b = self.batches[0]
        self.assertEqual([(s[0], s[1]) for s in b.steps][0], ("revoke", earlier))
        self.assertEqual(b.ran, ["revoke", "mint", "revoke"])

    def test_a_refused_change_keeps_the_old_token_and_ends_the_key(self):
        with open(os.open(self.path, os.O_WRONLY | os.O_CREAT, 0o600), "w") as f:
            f.write("old-admin-token-value\n")
        with self.assertRaisesRegex(c.Refused, "refused the secret change .HTTP 403.; nothing changed"):
            self.rotate(status=403)
        with open(self.path) as f:
            self.assertEqual(f.read(), "old-admin-token-value\n")
        self.assertEqual(self.batches[0].ran, ["mint", "revoke"])
        self.assertEqual(self.files(), (["admin-token", "rotate-job"], []))

    def test_an_unknown_result_keeps_the_new_token_for_the_next_run(self):
        with self.assertRaisesRegex(c.Refused, "not known"):
            self.rotate(status=502)
        self.assertEqual(self.batches[0].ran, ["mint", "revoke"])
        self.assertEqual(self.files(), (["admin-token.new", "rotate-job"], []))
        # The next run finds that the router takes it: kept, with no approval.
        said = self.rotate()
        self.assertIn("no approval", said)
        self.assertEqual(len(self.batches), 1)
        self.assertEqual(self.files(), (["admin-token", "rotate-job"], []))

    def test_a_new_token_the_router_does_not_take_is_dropped(self):
        os.makedirs(self.job, mode=0o700)
        c.exclusive(self.path + ".new", "ef" * 32 + "\n")  # its hash never reached the Worker
        self.rotate()
        self.assertEqual(self.checked[0], "ef" * 32)
        self.assertEqual(len(self.batches), 1)
        with open(self.path) as f:
            self.assertEqual(f.read(), self.TOKEN + "\n")

    def test_a_stopped_mint_leaves_the_name_for_the_next_revoke(self):
        with self.assertRaises(c.Stopped):
            self.rotate(fail_at="mint")
        self.assertEqual(self.puts, [])
        self.assertEqual(self.batches[0].ran, [])
        _, job = self.files()
        self.assertEqual(job, ["token.pending"])
        self.batches.clear()
        self.rotate(name="platform-clawrouter-admin-" + "2" * 32)
        self.assertEqual([s[0] for s in self.batches[0].steps], ["revoke", "mint", "revoke"])
        self.assertEqual(self.batches[0].steps[0][1], "platform-clawrouter-admin-" + "0" * 32)

    def test_a_change_the_router_does_not_take_yet_says_so(self):
        self.lag = True
        with self.assertRaisesRegex(c.Refused, "does not take the new token yet"):
            self.rotate()
        self.assertEqual(self.batches[0].ran, ["mint", "revoke"])
        self.assertTrue(os.path.exists(self.path))

    def test_the_worker_secret_call(self):
        calls = []

        def call(method, url, headers, body=None):
            calls.append((method, url, headers, body))
            return {"success": True}
        c.put_admin_secret("cf-one-hour-token-value", "a" * 64, call=call)
        self.assertEqual(calls, [("PUT", f"{c.CLOUDFLARE}/accounts/{c.ACCOUNT}/workers/scripts/clawrouter-edge/secrets",
                                  {"Authorization": "Bearer cf-one-hour-token-value"},
                                  {"name": "CLAWROUTER_ADMIN_TOKEN_SHA256", "text": "a" * 64, "type": "secret_text"})])
        with self.assertRaises(c.Refused):
            c.put_admin_secret("cf-one-hour-token-value", "a" * 64, call=lambda *a, **k: {"success": False})

    def test_the_bundle_compares_the_sha256_of_the_bearer(self):
        bundle = (REPO / "tofu/clawrouter-router/bundle/index.js").read_text()
        self.assertRegex(bundle, r"const actual = (\w+) && expected2 \? await sha256Hex\(\1\) : null;")
        self.assertIn("!safeEqual(actual, expected2)", bundle)
        self.assertIn("env.CLAWROUTER_ADMIN_TOKEN_SHA256", bundle)
        # The admin token sign-in form stays closed while Access is set.
        self.assertIn("if (env.CLAWROUTER_ACCESS_TEAM_DOMAIN || env.CLAWROUTER_ACCESS_AUD) return false;", bundle)


if __name__ == "__main__":
    unittest.main()
