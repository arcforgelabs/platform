#!/usr/bin/env python3
"""Offline tests for platform-reviewed-apply (#1118). No credentials, sudo or provider.

Gate: the job applies only the saved plan whose counts are exactly the Deploy
record's add/change, refuses any replace and any delete, forget, import or
move off the stack's fixed lists, and
reports a second plan that is not empty. platform-tofu's gate admits only its
four commands on its named stacks. Only the platform-tofu boundary is replaced.
"""
import hashlib
import importlib.machinery
import importlib.util
import json
import copy
import os
import tempfile
from pathlib import Path
import re
import subprocess
import types
import unittest
import runpy
from unittest.mock import patch
from jinja2 import Template

operator_hosts = runpy.run_path(str(Path(__file__).with_name("fixtures") / "operator-host.py"))
TEAM_BOX = operator_hosts["roboforge_box"]()
REEF_BOX = operator_hosts["reef_box"]()
REHEARSAL_BOX = operator_hosts["rehearsal_box"]()

FILES = Path(__file__).resolve().parent.parent / "files"
# Keep the fixed repair boundary in this existing CI entrypoint.
_key_dates_tests = runpy.run_path(str(Path(__file__).with_name("test-platform-grafana-key-dates.py")))
for _name, _value in _key_dates_tests.items():
    if isinstance(_value, type) and issubclass(_value, unittest.TestCase):
        globals()["KeyDates" + _name] = _value
SHA = "d" * 40
STACKS = ("prod-forge-openbao", "grafana", "stripe", "console", "clawrouter-access", "clawrouter-router", "keycloak", "keycloak-host", "vultr-identities", "ci-runner", "chatwoot-host", "sure-host", "tailscale", "website", "edge-rules", "github", "customers")


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


ra = load("reviewed_apply", FILES / "platform-reviewed-apply")


def row(address, actions, **extra):
    body = {"actions": actions}
    if "importing" in extra:
        body["importing"] = extra.pop("importing")
    return {"address": address, "change": body, **extra}


def plan(*rows):
    return {"resource_changes": list(rows)}


SIX = plan(*[row(f'linode_instance.voter["{n}"]', ["create"]) for n in range(6)],
           row("data.cloudflare_zone.this", ["read"]), row("linode_firewall.main", ["no-op"]))


class Counts(unittest.TestCase):
    def test_tofu_github_applies_only_the_release_rulesets(self):
        ra.github_rows(plan(row("github_repository_ruleset.release_branches", ["update"]),
                            row("github_repository_ruleset.release_tags", ["create"]),
                            row("github_repository_ruleset.main", ["no-op"])))
        for address, actions in (("github_repository_ruleset.main", ["update"]),
                                 ("github_repository_ruleset.ci_gate", ["update"]),
                                 ("github_actions_repository_permissions.platform", ["update"]),
                                 ("github_repository_ruleset.release_branches", ["delete"]),
                                 ("github_repository_ruleset.release_branches", ["delete", "create"])):
            with self.subTest(address=address, actions=actions), self.assertRaisesRegex(ra.Refused, "only the release rulesets"):
                ra.github_rows(plan(row(address, actions)))

    def test_creates_and_updates_are_counted(self):
        self.assertEqual(ra.counts(SIX), (6, 0))
        self.assertEqual(ra.counts(plan(row("a.b", ["update"]), row("a.c", ["create"]))), (1, 1))
        self.assertEqual(ra.counts(plan()), (0, 0))

    def test_adopting_a_live_keycloak_tunnel_secret_changes_only_that_tunnel(self):
        stack = "tofu/keycloak-host"
        tunnel = "cloudflare_zero_trust_tunnel_cloudflared.keycloak"
        state = {"id": "tunnel-id", "account_id": "account-id", "name": "prod-keycloak",
                 "config_src": "cloudflare", "tunnel_secret": None}
        update = row(tunnel, ["update"])
        update["change"].update(before=state, after=dict(state), after_unknown={"tunnel_secret": True})
        secret = row("random_bytes.tunnel_secret", ["create"])
        self.assertEqual(ra.counts(plan(update, secret), stack), (1, 1))
        ra.check_keycloak_tunnel_rotation(plan(update, secret), required=True)
        unrelated = plan(row("another.resource", ["create"]), row("also.unrelated", ["update"]))
        with self.assertRaises(ra.Refused):
            ra.check_keycloak_tunnel_rotation(unrelated, required=True)
        for wrong in (row("cloudflare_dns_record.accounts", ["update"]),
                      row(tunnel, ["delete", "create"])):
            with self.subTest(row=wrong), self.assertRaises(ra.Refused):
                ra.counts(plan(secret, wrong), stack)
        with self.assertRaises(ra.Refused):
            ra.counts(plan(secret, update, row("cloudflare_dns_record.accounts", ["update"])), stack)
        for field in ("id", "account_id", "name", "config_src"):
            update["change"]["after"] = {**state, field: "different"}
            with self.subTest(field=field), self.assertRaises(ra.Refused):
                ra.counts(plan(secret, update), stack)

    def test_a_failed_check_block_of_the_stack_stops_the_apply(self):
        four = [row(f"cloudflare_zero_trust_access_application.a{n}", ["create"]) for n in range(4)]
        check = {"address": {"kind": "check", "name": "no_hand_built_app_on_host", "to_display": "check.no_hand_built_app_on_host"}}
        for status, good in (("pass", True), ("unknown", True), ("fail", False), ("error", False)):
            shown = {"resource_changes": four, "checks": [dict(check, status=status)]}
            if good:
                self.assertEqual(ra.counts(shown), (4, 0))
            else:
                with self.assertRaisesRegex(ra.Refused, "check.no_hand_built_app_on_host"):
                    ra.counts(shown)
        self.assertEqual(ra.counts({"resource_changes": four, "checks": None}), (4, 0))

    def test_tunnel_rotation_targets_the_same_tunnel_before_and_after_apply(self):
        tunnel = "cloudflare_zero_trust_tunnel_cloudflared.keycloak"
        settings = dict(id="tunnel-id", account_id="account-id", name="prod-keycloak",
                        config_src="cloudflare", tunnel_secret=None)
        update = row(tunnel, ["update"])
        update["change"].update(before=settings, after=settings, after_unknown={"tunnel_secret": True})
        initial = plan(row("random_bytes.tunnel_secret", ["create"]), update)
        initial.update(complete=False, output_changes={"host_secrets": dict(actions=["update"], after_sensitive=True)})
        changes = [initial, plan()]
        commands = []

        def tofu(_dest, _stack, *args, **_options):
            commands.append(args)
            if args[0] == "show":
                return types.SimpleNamespace(stdout=json.dumps(changes.pop(0)))

        with patch.object(ra, "tofu", tofu):
            self.assertEqual(ra.run("tofu/keycloak-host", (1, 1), "test", rotation=True), 0)
            plans = [args for args in commands if args[0] == "plan"]
            self.assertEqual(plans, [("plan", "-input=false", "-no-color", "-out=reviewed.tfplan", f"-target={tunnel}")] * 2)

            initial["resource_changes"].append(row('linode_instance.peer["prod-keycloak-2"]', ["create"]))
            changes.append(initial)
            commands.clear()
            with self.assertRaisesRegex(ra.Refused, "update its existing tunnel"):
                ra.run("tofu/keycloak-host", (1, 1), "test", rotation=True)
            self.assertNotIn("apply", [args[0] for args in commands])

    def test_delete_replace_import_move_and_forget_are_refused(self):
        bad = [row("a.b", ["delete"]), row("a.b", ["delete", "create"]), row("a.b", ["create", "delete"]),
               row("a.b", ["forget"]), row("a.b", ["no-op"], importing={"id": "x"}),
               row("a.b", ["no-op"], previous_address="a.old")]
        for one in bad:
            with self.subTest(row=one), self.assertRaises(ra.Refused):
                ra.counts(plan(*SIX["resource_changes"], one))

    def test_only_a_listed_import_of_its_own_stack_is_allowed(self):
        # #1196: the hand-built ClawRouter Console app comes into code once, maybe with an update.
        app = "cloudflare_zero_trust_access_application.console"
        rows = [row("cloudflare_zero_trust_access_policy.gateway", ["create"]), row("cloudflare_zero_trust_access_policy.router", ["create"])]
        for actions, want in ((["no-op"], (2, 0)), (["update"], (2, 1))):
            shown = plan(*rows, row(app, actions, importing={"id": "x"}))
            self.assertEqual(ra.counts(shown, "tofu/clawrouter-access"), want)
            # The same import on another stack, or with no stack, is refused.
            for stack in ("tofu/console", ""):
                with self.subTest(stack=stack), self.assertRaisesRegex(ra.Refused, "imports"):
                    ra.counts(shown, stack)
        # Another address, or the listed one with a delete, replace or forget, is refused.
        for bad in (row("cloudflare_zero_trust_access_application.other", ["no-op"], importing={"id": "x"}),
                    row(app, ["delete", "create"], importing={"id": "x"}), row(app, ["forget"], importing={"id": "x"}),
                    row(app, ["no-op"], importing={"id": "x"}, previous_address="a.old")):
            with self.subTest(row=bad), self.assertRaises(ra.Refused):
                ra.counts(plan(*rows, bad), "tofu/clawrouter-access")
        # After the apply, the import block is a no-op: a plan with no import still passes.
        self.assertEqual(ra.counts(plan(row(app, ["no-op"])), "tofu/clawrouter-access"), (0, 0))
        self.assertEqual(set(ra.IMPORTS), {"tofu/clawrouter-access", "tofu/clawrouter-router", "tofu/website"})
        # The website DMARC import (#1491) passes with its one update, on its own stack only.
        dmarc = plan(row("cloudflare_dns_record.root_dmarc", ["update"], importing={"id": "x"}))
        self.assertEqual(ra.counts(dmarc, "tofu/website"), (0, 1))
        with self.assertRaisesRegex(ra.Refused, "imports"):
            ra.counts(dmarc, "tofu/console")
        self.assertTrue(set(ra.IMPORTS) <= set(ra.STACKS))

    def test_a_listed_delete_forget_or_move_passes_only_on_its_own_stack(self):
        retired = {"tofu/keycloak": (("a.gone", "delete"), ("a.kept", "forget"))}
        moves = {"tofu/keycloak": (("a.old", "a.new"),)}
        listed = [row("a.gone", ["delete"]), row("a.kept", ["forget"]), row("a.new", ["no-op"], previous_address="a.old")]
        with patch.object(ra, "RETIRED", retired), patch.object(ra, "MOVES", moves):
            self.assertEqual(ra.counts(plan(row("a.b", ["update"]), *listed), "tofu/keycloak"), (0, 1))
            for one in listed:
                with self.subTest(row=one), self.assertRaises(ra.Refused):
                    ra.counts(plan(one), "tofu/keycloak-host")
            for bad in (row("a.gone", ["delete", "create"]), row("a.gone", ["forget"]), row("a.kept", ["delete"]),
                        row("a.kept", ["forget"], importing={"id": "x"}), row("a.other", ["delete"]),
                        row("a.new", ["delete", "create"], previous_address="a.old"), row("a.x", ["no-op"], previous_address="a.old")):
                with self.subTest(row=bad), self.assertRaises(ra.Refused):
                    ra.counts(plan(bad), "tofu/keycloak")

    def test_a_listed_move_may_carry_an_update(self):
        moves = {"tofu/keycloak": (("a.old", "a.new"),)}
        with patch.object(ra, "MOVES", moves):
            self.assertEqual(ra.counts(plan(row("a.new", ["update"], previous_address="a.old")), "tofu/keycloak"), (0, 1))
            for bad in (["create"], ["delete"], ["forget"], ["delete", "create"]):
                with self.subTest(actions=bad), self.assertRaises(ra.Refused):
                    ra.counts(plan(row("a.new", bad, previous_address="a.old")), "tofu/keycloak")

    def test_no_delete_or_forget_is_listed_today_and_only_the_customers_count_moves(self):
        # The #1191 rows were for one apply (Deploy #1301); a row that comes back must not be deleted silently.
        self.assertEqual(ra.RETIRED, {})
        self.assertEqual(set(ra.MOVES), {"tofu/customers"})
        self.assertEqual(len(ra.MOVES["tofu/customers"]), 2)


GOLDEN = "module.gateway[\"c0test\"]."


def typed(address, actions, **extra):
    return row(address, actions, type=address.rsplit(".", 2)[-2].split("[")[0], **extra)


class Customers(unittest.TestCase):
    """#1439: the shared state of tofu/customers, Cloudflare Access rows only."""

    GOLDEN_TEST = plan(
        typed(GOLDEN + "cloudflare_zero_trust_access_application.gateway", ["update"]),
        typed("cloudflare_zero_trust_access_application.ssh[\"c0test\"]", ["update"]),
        typed(GOLDEN + "cloudflare_zero_trust_access_group.staff", ["update"]),
        typed("cloudflare_zero_trust_access_group.support[0]", ["update"],
              previous_address="cloudflare_zero_trust_access_group.support"),
        typed("cloudflare_zero_trust_access_service_token.build[0]", ["no-op"],
              previous_address="cloudflare_zero_trust_access_service_token.build"),
        typed(GOLDEN + "linode_instance.gateway", ["no-op"]),
        typed(GOLDEN + "module.edge.cloudflare_r2_bucket.backups", ["no-op"]),
        typed("data.cloudflare_zero_trust_access_group.support", ["read"]))

    def test_the_golden_test_plan_is_0_add_4_change(self):
        self.assertEqual(ra.counts(self.GOLDEN_TEST, "tofu/customers"), (0, 4))

    def test_a_change_to_anything_but_access_is_refused(self):
        for bad in (typed(GOLDEN + "linode_instance.gateway", ["update"]),
                    typed(GOLDEN + "module.edge.cloudflare_r2_bucket.backups", ["update"]),
                    typed(GOLDEN + "cloudflare_zero_trust_tunnel_cloudflared_config.gateway", ["update"]),
                    typed(GOLDEN + "cloudflare_dns_record.gateway", ["create"]),
                    typed(GOLDEN + "random_bytes.tunnel_secret", ["create"]),
                    typed("cloudflare_zero_trust_access_service_token.build[0]", ["update"],
                          previous_address="cloudflare_zero_trust_access_service_token.build"),
                    row("cloudflare_zero_trust_access_group.x", ["update"])):
            with self.subTest(row=bad["address"]), self.assertRaisesRegex(ra.Refused, "changes only"):
                ra.counts(plan(bad), "tofu/customers")

    def test_the_golden_test_hooks_name_is_the_one_dns_row_allowed(self):
        # #1783: c0test was built before every box had a hooks host.
        host = "c0test-hooks.arcforge.space"
        address = GOLDEN + f'module.edge.cloudflare_dns_record.gateway["{host}"]'
        record = {"name": host, "type": "CNAME", "proxied": True, "content": "t.cfargotunnel.com"}
        def dns(addr=address, after=record, unknown=None):
            r = row(addr, ["create"], type="cloudflare_dns_record")
            r["change"].update({"before": None, "after": after, "after_unknown": unknown or {"id": True}})
            return r
        self.assertEqual(ra.counts(plan(dns()), "tofu/customers"), (1, 0))
        self.assertEqual(ra.counts(plan(dns(), *self.GOLDEN_TEST["resource_changes"]), "tofu/customers"), (1, 4))
        bad = {
            "other box": dns(address.replace("c0test", "cacme0").replace("cacme0-hooks", "c0test-hooks")),
            "other name": dns(address.replace("-hooks", "-voice")),
            "not proxied": dns(after=dict(record, proxied=False)),
            "elsewhere": dns(after=dict(record, content="evil.example")),
            "name unknown": dns(unknown={"name": True}),
        }
        for name, r in bad.items():
            with self.subTest(name), self.assertRaises(ra.Refused):
                ra.counts(plan(r), "tofu/customers")
        update = row(address, ["update"], type="cloudflare_dns_record")
        with self.assertRaisesRegex(ra.Refused, "changes only"):
            ra.counts(plan(update), "tofu/customers")
        with self.assertRaisesRegex(ra.Refused, "changes only"):
            ra.counts(plan(typed(GOLDEN + "module.edge.cloudflare_zero_trust_tunnel_cloudflared_config.gateway", ["update"]), dns()),
                      "tofu/customers")
        self.assertEqual(ra.SHARED_HOOKS, ("c0test",))

    def test_the_warp_account_settings_pass_in_the_shared_state(self):
        # #1842: Connect a computer with WARP (tofu/customers warp.tf).
        rows = plan(typed("cloudflare_zero_trust_device_default_profile.warp[0]", ["create"]),
                    typed("cloudflare_zero_trust_gateway_logging.warp[0]", ["create"]),
                    typed("cloudflare_zero_trust_access_application.warp_enrol[0]", ["create"]),
                    typed("cloudflare_zero_trust_access_policy.warp_enrol[0]", ["create"]),
                    typed(GOLDEN + "cloudflare_zero_trust_access_application.gateway", ["update"]))
        self.assertEqual(ra.counts(rows, "tofu/customers"), (4, 1))
        for actions in (["delete"], ["delete", "create"]):
            with self.subTest(actions=actions), self.assertRaises(ra.Refused):
                ra.counts(plan(typed("cloudflare_zero_trust_device_default_profile.warp[0]", actions)), "tofu/customers")

    def test_access_rows_still_never_delete_or_replace(self):
        for actions in (["delete"], ["delete", "create"], ["create", "delete"], ["forget"]):
            with self.subTest(actions=actions), self.assertRaises(ra.Refused):
                ra.counts(plan(typed(GOLDEN + "cloudflare_zero_trust_access_application.gateway", actions)), "tofu/customers")

    def test_the_type_bound_is_for_customers_only(self):
        self.assertEqual(set(ra.ONLY_TYPES), {"tofu/customers"})
        self.assertEqual(ra.counts(plan(typed("linode_instance.gateway", ["update"])), "tofu/grafana"), (0, 1))

    def test_arguments_are_fixed(self):
        for argv in ([], ["tofu/grafana", SHA, "1"], ["tofu/other", SHA, "1", "0"],
                     ["tofu/estate", SHA, "1", "0"], ["tofu/customers@box-c0test", SHA, "1", "0"],
                     ["tofu/../grafana", SHA, "1", "0"], ["grafana", SHA, "1", "0"],
                     ["tofu/grafana", "main", "1", "0"], ["tofu/grafana", SHA.upper(), "1", "0"],
                     ["tofu/grafana", SHA[:-1], "1", "0"], ["tofu/grafana", SHA, "-1", "0"],
                     ["tofu/grafana", SHA, "01", "0"], ["tofu/grafana", SHA, "1000", "0"],
                     ["tofu/grafana", SHA, "1", "0", "0"],
                     ["tofu/grafana", SHA, "1", "0 -destroy"]):
            with self.subTest(argv=argv), patch.object(ra.subprocess, "run") as run, self.assertRaises(SystemExit):
                ra.main(argv)
            run.assert_not_called()


class SupportOwnState(unittest.TestCase):
    """The activation may only add the existing support attachment to SSH."""

    def test_installed_own_state_owner_claim_precedes_credentials_and_provider(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            owner = Path(folder) / "role-self"
            owner.write_text("from types import SimpleNamespace\ndef installed_source(): return SimpleNamespace(snapshot=lambda sha: None)\ndef operation_requires_go(*a): return True\nclass Refused(Exception): pass\ndef require_owner_go(tool, args): raise ValueError('required YubiKey denied')\n")
            for args in ([ra.SUPPORT_STACK, "a" * 40, "0", "1"], ["roboforge-repair-output", "a" * 40],
                         ["hooks", ra.SUPPORT_STACK, "a" * 40], ["warp", ra.SUPPORT_STACK, "a" * 40]):
                with self.subTest(args=args), patch.dict(ra.__dict__), patch.object(ra, "ROLE_SELF", str(owner)), \
                        patch.object(ra.os, "geteuid", return_value=0), patch.object(ra.subprocess, "run") as run:
                    self.assertEqual(ra.main(args), 1)
                    run.assert_not_called()

    def shown(self):
        before = {"domain": f"{TEAM_BOX}-ssh.example", "policies": [{"id": "build", "precedence": 1}]}
        after = dict(before, policies=[*before["policies"], {"id": "support", "precedence": 2}])
        shown = plan(typed(ra.SUPPORT_SSH, ["update"]))
        shown["resource_changes"][0]["change"].update(before=before, after=after, after_unknown={"id": False})
        shown["planned_values"] = {"root_module": {"child_modules": [{"resources": [{
            "address": f'module.team_server["{TEAM_BOX}"].module.edge.cloudflare_zero_trust_access_policy.support',
            "values": {"id": "support"}}]}]}}
        return shown

    def test_saved_support_plan_and_distinct_authority_escapes(self):
        shown = self.shown()
        self.assertEqual(ra.counts(shown, ra.SUPPORT_STACK), (0, 1))
        bad = []
        for address in (ra.SUPPORT_SSH.replace(TEAM_BOX, "c0test"), ra.SUPPORT_SSH.replace("ssh[0]", "gateway")):
            x = copy.deepcopy(shown); x["resource_changes"][0]["address"] = address; bad.append(x)
        for actions in (["create"], ["delete"], ["delete", "create"], ["forget"]):
            x = copy.deepcopy(shown); x["resource_changes"][0]["change"]["actions"] = actions; bad.append(x)
        for field, value in (("domain", "open.example"), ("policies", [{"id": "outsider", "precedence": 1}])):
            x = copy.deepcopy(shown); x["resource_changes"][0]["change"]["after"][field] = value; bad.append(x)
        x = copy.deepcopy(shown); x["resource_changes"][0]["change"]["after_unknown"] = {"policies": True}; bad.append(x)
        x = copy.deepcopy(shown); x["resource_changes"].append(typed("linode_instance.host", ["update"])); bad.append(x)
        for x in bad:
            with self.subTest(plan=x), self.assertRaises(ra.Refused):
                ra.counts(x, ra.SUPPORT_STACK)

    def test_exact_saved_plan_apply_records_floor_and_reconciles(self):
        calls = []
        shown = [self.shown(), plan()]
        ra.SOURCE_SHA = SHA
        ra.STATE_LOCK = 8
        ra.RS = types.SimpleNamespace(PATH="/usr/bin:/bin", record=lambda sha, path: calls.append(("floor", sha)))
        def boundary(argv, **kwargs):
            self.assertEqual(argv[2], f"tofu/customers@box-{TEAM_BOX}")
            self.assertEqual(kwargs["pass_fds"], (8,))
            calls.append((argv[3],))
            return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(shown.pop(0)) if argv[3] == "show" else "")
        with patch.object(ra.subprocess, "run", side_effect=boundary):
            self.assertEqual(ra.run(ra.SUPPORT_STACK, (0, 1), "/unused"), 0)
        self.assertEqual(calls, [("init",), ("plan",), ("show",), ("floor", SHA), ("apply",), ("plan",), ("show",)])

    def test_refusal_distinguishes_policy_shapes_without_disclosing_values(self):
        # Cloudflare v5.27.0 PoliciesModel has these optional fields. This
        # synthetic shape is schema-derived, not evidence of the live plan.
        optional = ("decision", "include", "name", "connection_rules", "exclude", "mfa_config", "require")
        shown = self.shown()
        # Refuse a non-null inline field, even when all the others are null.
        added = shown["resource_changes"][0]["change"]["after"]["policies"][1]
        added.update(dict.fromkeys(optional))
        added["name"] = "inline-policy"
        with self.assertRaises(ra.Refused) as error:
            ra.counts(shown, ra.SUPPORT_STACK)
        detail = json.loads(str(error.exception).split("; shape=", 1)[1])
        self.assertTrue(detail["support_id_known"])
        self.assertEqual(detail["before"]["count_capped_at_4"], 1)
        self.assertEqual(detail["after"]["count_capped_at_4"], 2)
        added = detail["after"]["entries_first_3"][1]
        self.assertTrue(added["trusted_support_id_match"])
        self.assertEqual(added["precedence"], "2")
        self.assertCountEqual(added["null_fields"], [field for field in optional if field != "name"])
        sentinel = "DO-NOT-DISCLOSE-PRIVATE-VALUE"
        many = [{"id": sentinel, "precedence": sentinel, sentinel: sentinel, "name": sentinel}] * 100
        encoded = ra.support_policy_shape(many, many, [sentinel, sentinel])
        self.assertNotIn(sentinel, encoded)
        self.assertLess(len(encoded), 3000)
        redacted = json.loads(encoded)
        self.assertFalse(redacted["support_id_known"])
        self.assertEqual(redacted["before"]["count_capped_at_4"], 4)
        self.assertEqual(len(redacted["after"]["entries_first_3"]), 3)
        self.assertEqual(redacted["after"]["entries_first_3"][0]["precedence"], "other")
        self.assertTrue(redacted["after"]["entries_first_3"][0]["other_fields"])
        self.assertEqual(json.loads(ra.support_policy_shape(None, [], []))["before"], {"list": False})

    def test_measured_optional_null_shape_preserves_exact_security_boundary(self):
        # Measured bounded receipt: Deploy #1559 job 20261118T040846Z-4dc2b6d8.
        optional = ("decision", "include", "name", "connection_rules", "exclude", "mfa_config", "require")
        shown = self.shown()
        body = shown["resource_changes"][0]["change"]
        body["before"] = copy.deepcopy(body["before"])
        for entry in [*body["before"]["policies"], *body["after"]["policies"]]:
            entry.update(dict.fromkeys(optional))
        self.assertEqual(ra.counts(shown, ra.SUPPORT_STACK), (0, 1))
        mixed = copy.deepcopy(shown)
        for field in optional:
            del mixed["resource_changes"][0]["change"]["after"]["policies"][1][field]
            self.assertEqual(ra.counts(mixed, ra.SUPPORT_STACK), (0, 1))
        # Each schema field must be absent or precisely null, never merely falsy.
        for field in optional:
            for value in (False, "", [], {}, "inline"):
                bad = copy.deepcopy(shown)
                bad["resource_changes"][0]["change"]["after"]["policies"][1][field] = value
                with self.subTest(field=field, value=value), self.assertRaises(ra.Refused):
                    ra.counts(bad, ra.SUPPORT_STACK)
        for index, field, value in ((1, "extra", None), (1, "id", "outsider"),
                                    (1, "precedence", 2.0), (1, "precedence", True),
                                    (0, "precedence", 1.0), (0, "precedence", True),
                                    (0, "name", "changed-build"), (0, "id", "changed-build")):
            bad = copy.deepcopy(shown)
            bad["resource_changes"][0]["change"]["after"]["policies"][index][field] = value
            if index == 0 and field == "precedence":
                bad["resource_changes"][0]["change"]["before"]["policies"][0][field] = value
            with self.subTest(index=index, field=field, value=value), self.assertRaises(ra.Refused):
                ra.counts(bad, ra.SUPPORT_STACK)
        bad = copy.deepcopy(shown)
        bad["resource_changes"][0]["change"]["after"]["policies"][0]["precedence"] = 1.0
        with self.assertRaises(ra.Refused):
            ra.counts(bad, ra.SUPPORT_STACK)

    def test_real_shell_lock_handoff_rejects_a_different_state(self):
        text = (FILES / "platform-tofu").read_text()
        fn = text[text.index("\nlock() {") + 1:text.index("# After init, never before")]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / f"customers@box-{TEAM_BOX}.lock"
            with path.open("w") as held:
                __import__("fcntl").flock(held, __import__("fcntl").LOCK_EX)
                script = ('die() { exit 7; }; root_dir() { :; }; role_shared() { :; }; no_apply_running() { :; }; '
                          + fn + 'lock customers')
                env = dict(os.environ, LOCK_DIR=directory, workspace=f"box-{TEAM_BOX}",
                           PLATFORM_TOFU_JOB="reviewed-apply", PLATFORM_TOFU_STATE_LOCK=str(held.fileno()))
                self.assertEqual(subprocess.run(["bash", "-c", script], env=env, pass_fds=(held.fileno(),)).returncode, 0)
                env["LOCK_DIR"] = directory + "/wrong"
                self.assertEqual(subprocess.run(["bash", "-c", script], env=env, pass_fds=(held.fileno(),)).returncode, 7)


class Run(unittest.TestCase):
    def setUp(self):
        ra.RS = types.SimpleNamespace(PATH="/usr/bin:/bin")
        self.calls = []

    def boundary(self, plans):
        def run(argv, cwd, env, stdin, stdout):
            self.assertEqual(argv[:3], ["/usr/local/sbin/platform-tofu", "tofu", "tofu/prod-forge-openbao"])
            self.assertEqual(env["PLATFORM_TOFU_JOB"], "reviewed-apply")
            self.assertEqual(set(env), {"PATH", "HOME", "LANG", "PLATFORM_TOFU_JOB"})
            self.assertEqual(stdin, subprocess.DEVNULL)
            self.calls.append(argv[3:])
            out = json.dumps(plans.pop(0)) if argv[3] == "show" else ""
            return subprocess.CompletedProcess(argv, 0, stdout=out)
        return run

    def test_exact_counts_apply_the_saved_plan_then_check_an_empty_plan(self):
        with patch.object(ra.subprocess, "run", side_effect=self.boundary([SIX, plan()])):
            self.assertEqual(ra.run("tofu/prod-forge-openbao", (6, 0), "/unused"), 0)
        self.assertEqual(self.calls, [
            ["init", "-input=false", "-lockfile=readonly", "-no-color"],
            ["plan", "-input=false", "-no-color", "-out=reviewed.tfplan"],
            ["show", "-json", "reviewed.tfplan"],
            ["apply", "-input=false", "-no-color", "reviewed.tfplan"],
            ["plan", "-input=false", "-no-color", "-out=reviewed.tfplan"],
            ["show", "-json", "reviewed.tfplan"],
        ])

    def test_other_counts_or_a_delete_never_apply(self):
        for got in (plan(*SIX["resource_changes"][:5]), plan(*SIX["resource_changes"], row("a.b", ["update"])),
                    plan(*SIX["resource_changes"], row("a.b", ["delete"]))):
            self.calls = []
            with self.subTest(plan=got), patch.object(ra.subprocess, "run", side_effect=self.boundary([got])), \
                    self.assertRaises(ra.Refused):
                ra.run("tofu/prod-forge-openbao", (6, 0), "/unused")
            self.assertNotIn("apply", [c[0] for c in self.calls])

    def test_a_second_plan_with_changes_is_reported(self):
        with patch.object(ra.subprocess, "run", side_effect=self.boundary([SIX, plan(row("a.b", ["update"]))])), \
                self.assertRaises(ra.Applied) as caught:
            ra.run("tofu/prod-forge-openbao", (6, 0), "/unused")
        self.assertIn("second plan", str(caught.exception))

    def test_zero_zero_applies_only_an_output_change(self):
        # #1415: the provider erred after its changes were made; only an output was left to save.
        outputs = dict(plan(row("a.b", ["no-op"])), output_changes={"box_price_ids": {"actions": ["update"]}})
        with patch.object(ra.subprocess, "run", side_effect=self.boundary([outputs, plan()])):
            self.assertEqual(ra.run("tofu/prod-forge-openbao", (0, 0), "/unused"), 0)
        self.assertIn(["apply", "-input=false", "-no-color", "reviewed.tfplan"], self.calls)

    def test_zero_zero_with_no_output_change_or_with_a_resource_change_never_applies(self):
        unchanged = dict(plan(), output_changes={"box_price_ids": {"actions": ["no-op"]}})
        update = dict(plan(row("a.b", ["update"])), output_changes={"box_price_ids": {"actions": ["update"]}})
        for got in (plan(), unchanged, update):
            self.calls = []
            with self.subTest(plan=got), patch.object(ra.subprocess, "run", side_effect=self.boundary([got])), \
                    self.assertRaises(ra.Refused):
                ra.run("tofu/prod-forge-openbao", (0, 0), "/unused")
            self.assertNotIn("apply", [c[0] for c in self.calls])

    def test_a_second_plan_with_an_output_change_is_reported(self):
        outputs = dict(plan(), output_changes={"box_price_ids": {"actions": ["update"]}})
        with patch.object(ra.subprocess, "run", side_effect=self.boundary([SIX, outputs])), \
                self.assertRaises(ra.Applied) as caught:
            ra.run("tofu/prod-forge-openbao", (6, 0), "/unused")
        self.assertIn("outputs changed", str(caught.exception))

    def test_a_failed_apply_says_it_may_have_changed_the_stack(self):
        def run(argv, **kwargs):
            out = json.dumps(SIX) if argv[3] == "show" else ""
            return subprocess.CompletedProcess(argv, 1 if argv[3] == "apply" else 0, stdout=out)
        with patch.object(ra.subprocess, "run", side_effect=run), self.assertRaises(ra.Applied):
            ra.run("tofu/prod-forge-openbao", (6, 0), "/unused")

    def test_a_failed_tofu_command_stops_the_run(self):
        def run(argv, **kwargs):
            self.calls.append(argv[3:])
            return subprocess.CompletedProcess(argv, 1 if argv[3] == "plan" else 0, stdout="")
        with patch.object(ra.subprocess, "run", side_effect=run), self.assertRaises(ra.Refused):
            ra.run("tofu/prod-forge-openbao", (6, 0), "/unused")
        self.assertEqual([c[0] for c in self.calls], ["init", "plan"])


class RoboForgeOutputRepair(unittest.TestCase):
    """Exercise the repair owner with only the OpenTofu process replaced."""

    instance = "abcdef01-2345-6789-abcd-ef0123456789"

    def shown(self, *, repaired=False):
        host = f"prod-gw-{TEAM_BOX}-01"
        entry = dict(account=TEAM_BOX, host=host, linode_id=None,
                     ssh_hostname=f"{TEAM_BOX}-ssh.arcforge.space")
        before = {TEAM_BOX: dict(entry, server_id=self.instance if repaired else None)}
        after = {TEAM_BOX: dict(entry, server_id=self.instance)}
        resource = row(f'module.team_server["{TEAM_BOX}"].vultr_bare_metal_server.gateway',
                       ["no-op"], mode="managed")
        identity = dict(id=self.instance, label=host, hostname=host)
        resource["change"].update(before=identity.copy(), after=identity.copy())
        shown = plan(resource)
        shown["prior_state"] = {"values": {"outputs": {
            "gateways": {"sensitive": False, "value": copy.deepcopy(after)}}}}
        shown["output_changes"] = {} if repaired else {"gateways": {
            "actions": ["update"], "before": before, "after": after,
            "before_sensitive": False, "after_sensitive": False, "after_unknown": False}}
        return shown

    def run_fixture(self, plans):
        calls = []
        dest = "/unused"
        with tempfile.TemporaryDirectory() as floor_dir:
            def record(sha, path):
                Path(path).write_text(sha)

            def boundary(argv, **kwargs):
                self.assertEqual(argv[2], f"tofu/customers@box-{TEAM_BOX}")
                self.assertEqual(kwargs["pass_fds"], (8,))
                self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
                command = argv[3]
                calls.append(argv[3:])
                if command == "apply":
                    self.assertEqual(Path(floor_dir, f"customers@box-{TEAM_BOX}").read_text(), SHA)
                return subprocess.CompletedProcess(
                    argv, 0, stdout=json.dumps(plans.pop(0)) if command == "show" else "")

            with patch.multiple(ra, RS=types.SimpleNamespace(PATH="/usr/bin:/bin", record=record),
                                SOURCE_SHA=SHA, STATE_LOCK=8, APPLIED_DIR=floor_dir, create=True), \
                    patch.object(ra.subprocess, "run", side_effect=boundary):
                try:
                    result = ra.repair_roboforge_output(dest)
                except (ra.Refused, ra.Applied) as error:
                    result = error
            return result, calls, Path(floor_dir, f"customers@box-{TEAM_BOX}").exists()

    def test_applies_only_the_saved_plan_and_rechecks_the_same_id(self):
        result, calls, recorded = self.run_fixture([self.shown(), self.shown(repaired=True)])
        self.assertEqual(result, 0)
        self.assertTrue(recorded)
        self.assertEqual([call[0] for call in calls], ["init", "plan", "show", "apply", "plan", "show"])
        self.assertEqual(calls[3], ["apply", "-input=false", "-no-color", "reviewed.tfplan"])

    def test_refuses_before_apply_or_floor_on_unreviewed_effect(self):
        cases = {
            "errored": lambda p: p.update(errored=True),
            "drift": lambda p: p.update(resource_drift=[row("cloudflare_dns_record.other", ["update"], mode="managed")]),
            "incomplete": lambda p: p.update(complete=False),
            "deferred": lambda p: p.update(deferred_changes=[{}]),
            "action": lambda p: p.update(action_invocations=[{}]),
            "unproven check": lambda p: p.update(checks=[{"status": "unknown"}]),
            "update": lambda p: p["resource_changes"][0]["change"].update(actions=["update"]),
            "move": lambda p: p["resource_changes"][0].update(previous_address="other.host"),
            "import": lambda p: p["resource_changes"][0]["change"].update(importing={"id": self.instance}),
            "wrong box": lambda p: p["resource_changes"][0].update(address="different.gateway"),
            "bad new id": lambda p: p["output_changes"]["gateways"]["after"][TEAM_BOX].update(server_id="wrong"),
            "other output": lambda p: p["output_changes"].update(other={"actions": ["create"]}),
            "other field": lambda p: p["output_changes"]["gateways"]["after"][TEAM_BOX].update(account="other"),
            "sensitive": lambda p: p["output_changes"]["gateways"].update(after_sensitive=True),
            "unknown output": lambda p: p["output_changes"]["gateways"].update(after_unknown=True),
            "existing id": lambda p: p["output_changes"]["gateways"]["before"][TEAM_BOX].update(
                server_id=self.instance),
        }
        for label, change in cases.items():
            with self.subTest(label=label):
                shown = self.shown()
                change(shown)
                result, calls, recorded = self.run_fixture([shown])
                self.assertIsInstance(result, ra.Refused)
                self.assertEqual([call[0] for call in calls], ["init", "plan", "show"])
                self.assertFalse(recorded)

    POLICY = f'module.team_server["{TEAM_BOX}"].module.edge.cloudflare_zero_trust_access_policy.support'
    TUNNEL = f'module.team_server["{TEAM_BOX}"].module.edge.cloudflare_zero_trust_tunnel_cloudflared.gateway'

    def drifted(self, shown, address, actions=("no-op",)):
        resource = row(address, list(actions), mode="managed")
        resource["change"].update(before={}, after={})
        shown["resource_changes"].append(resource)
        shown.setdefault("resource_drift", []).append(copy.deepcopy(resource))
        return shown

    def test_catches_up_state_for_drift_the_plan_does_not_change(self):
        shown = self.drifted(self.drifted(self.shown(), self.POLICY), self.TUNNEL)
        result, calls, recorded = self.run_fixture([shown, self.shown(repaired=True)])
        self.assertEqual(result, 0)
        self.assertTrue(recorded)
        self.assertEqual([call[0] for call in calls], ["init", "plan", "show", "apply", "plan", "show"])

    def test_refuses_drift_with_a_change_or_without_a_no_op_row(self):
        def no_row():
            shown = self.drifted(self.shown(), self.TUNNEL)
            shown["resource_changes"].pop()
            return shown

        def data_drift():
            shown = self.drifted(self.shown(), self.TUNNEL)
            shown["resource_drift"][0]["mode"] = "data"
            return shown

        cases = {
            "policy update": lambda: self.drifted(self.shown(), self.POLICY, actions=("update",)),
            "drift with no plan row": no_row,
            "drift that is not managed": data_drift,
            "malformed drift": lambda: (lambda p: p.update(resource_drift=["x"]) or p)(self.shown()),
        }
        for label, make in cases.items():
            with self.subTest(label=label):
                result, calls, recorded = self.run_fixture([make()])
                self.assertIsInstance(result, ra.Refused)
                self.assertEqual([call[0] for call in calls], ["init", "plan", "show"])
                self.assertFalse(recorded)

    def with_after_field(self, name, value, *, repaired=False):
        shown = self.shown(repaired=repaired)
        if repaired:
            shown["prior_state"]["values"]["outputs"]["gateways"]["value"][TEAM_BOX][name] = value
        else:
            shown["output_changes"]["gateways"]["after"][TEAM_BOX][name] = value
        return shown

    def test_accepts_a_new_output_field_only_when_it_is_empty(self):
        for value in ("", None):
            with self.subTest(value=value):
                result, calls, recorded = self.run_fixture([
                    self.with_after_field("hooks_hostname", value),
                    self.with_after_field("hooks_hostname", value, repaired=True)])
                self.assertEqual(result, 0)
                self.assertTrue(recorded)

    def test_restores_server_id_when_the_saved_output_has_no_such_field(self):
        # Job 20261124T211810Z-ce6177e8: the saved team output had no server_id key at all.
        shown = self.with_after_field("hooks_hostname", "")
        del shown["output_changes"]["gateways"]["before"][TEAM_BOX]["server_id"]
        result, calls, recorded = self.run_fixture(
            [shown, self.with_after_field("hooks_hostname", "", repaired=True)])
        self.assertEqual(result, 0)
        self.assertTrue(recorded)

    def test_refuses_a_wrong_server_id_when_the_saved_output_has_no_such_field(self):
        shown = self.shown()
        del shown["output_changes"]["gateways"]["before"][TEAM_BOX]["server_id"]
        shown["output_changes"]["gateways"]["after"][TEAM_BOX]["server_id"] = "wrong"
        result, calls, recorded = self.run_fixture([shown])
        self.assertIsInstance(result, ra.Refused)
        self.assertIn("server_id differs", str(result))
        self.assertFalse(recorded)

    def test_names_the_output_field_that_breaks_the_repair(self):
        removed = self.shown()
        del removed["output_changes"]["gateways"]["after"][TEAM_BOX]["linode_id"]
        cases = {
            "new non-empty hooks_hostname": self.with_after_field("hooks_hostname", f"{TEAM_BOX}-hooks.arcforge.space"),
            "removed linode_id": removed,
            "changed account": self.with_after_field("account", "other"),
        }
        for label, shown in cases.items():
            with self.subTest(label=label):
                result, calls, recorded = self.run_fixture([shown])
                self.assertIsInstance(result, ra.Refused)
                self.assertIn(label.split(" ", 1)[0] if label.startswith("new") else label.split()[0], str(result))
                self.assertIn(label.rsplit(" ", 1)[1], str(result))
                self.assertNotIn("arcforge.space", str(result))
                self.assertEqual([call[0] for call in calls], ["init", "plan", "show"])
                self.assertFalse(recorded)

    def test_names_every_failed_guard_without_plan_values(self):
        shown = self.shown()
        drift = copy.deepcopy(shown["resource_changes"][0])
        drift["address"] = "cloudflare_dns_record.other"
        drift["change"]["before"]["other"] = "private-before"
        shown.update(errored=True, complete=False, resource_drift=[drift],
                     deferred_changes=[{"detail": "private-deferred"}],
                     action_invocations=[{"detail": "private-invocation"}],
                     checks=[
                         {"address": {"to_display": "check.file_names"}, "status": "pass"},
                         {"address": {"to_display": "check.box_ids"}, "status": "unknown",
                          "instances": [{"problem": "private-check"}]},
                     ])
        result, calls, recorded = self.run_fixture([shown])
        self.assertIsInstance(result, ra.Refused)
        self.assertEqual([call[0] for call in calls], ["init", "plan", "show"])
        self.assertFalse(recorded)
        self.assertEqual(str(result), (
            "RoboForge output plan refused: errored; incomplete; "
            "resource_drift (cloudflare_dns_record.other); "
            "deferred_changes; action_invocations; check (check.box_ids: unknown)"
        ))

    def test_reports_uncertain_result_if_postcheck_does_not_confirm_repair(self):
        wrong = self.shown(repaired=True)
        wrong["prior_state"]["values"]["outputs"]["gateways"]["value"][TEAM_BOX]["account"] = "other"
        for label, after in (("pending change", self.shown()), ("wrong saved output", wrong)):
            with self.subTest(label=label):
                result, calls, recorded = self.run_fixture([self.shown(), after])
                self.assertIsInstance(result, ra.Applied)
                self.assertIn("postcheck", str(result))
                self.assertTrue(recorded)
                self.assertEqual([call[0] for call in calls].count("apply"), 1)


class Count(unittest.TestCase):
    """#1191: count mode plans with the apply keys and prints addresses only; it never applies."""

    def setUp(self):
        ra.RS = types.SimpleNamespace(PATH="/usr/bin:/bin")
        self.calls = []

    def boundary(self, shown):
        def run(argv, cwd, env, stdin, stdout):
            self.assertEqual(argv[:3], ["/usr/local/sbin/platform-tofu", "tofu", "tofu/keycloak"])
            self.assertEqual(env["PLATFORM_TOFU_JOB"], "reviewed-apply")
            self.calls.append((argv[3:], stdout))
            out = json.dumps(shown) if argv[3] == "show" else ""
            return subprocess.CompletedProcess(argv, 0, stdout=out)
        return run

    def test_count_prints_addresses_and_counts_and_never_applies(self):
        shown = plan(row("keycloak_role.rule", ["create"]), row("keycloak_role.key", ["create"]),
                     row("cloudflare_zero_trust_access_identity_provider.arcforge", ["update"]),
                     row("keycloak_group.old", ["delete"]), row("data.cloudflare_zone.site", ["read"]),
                     row("keycloak_realm.arcforge", ["no-op"]))
        shown["resource_changes"][0]["change"]["after"] = {"secret": "VALUE-SECRET"}
        with patch.object(ra.subprocess, "run", side_effect=self.boundary(shown)), \
                patch.object(ra.sys, "stderr", new_callable=__import__("io").StringIO) as err:
            self.assertEqual(ra.count("tofu/keycloak", "/unused"), 0)
        self.assertEqual([c[0][0] for c in self.calls], ["init", "plan", "show"])
        # The init and plan text goes nowhere.
        self.assertEqual([c[1] for c in self.calls][:2], [subprocess.DEVNULL, subprocess.DEVNULL])
        text = err.getvalue()
        self.assertIn("count: create: keycloak_role.rule", text)
        self.assertIn("count: update: cloudflare_zero_trust_access_identity_provider.arcforge", text)
        self.assertIn("count: delete: keycloak_group.old", text)
        self.assertIn("count: 2 add, 1 change, 1 other; nothing was applied", text)
        self.assertNotIn("VALUE-SECRET", text)
        self.assertNotIn("data.cloudflare_zone.site", text)
        self.assertNotIn("keycloak_realm.arcforge", text)

    def test_count_arguments_are_fixed(self):
        for argv in (["count", "tofu/stripe", SHA], ["count", "tofu/grafana", "main"], ["count", "tofu/keycloak", "main"], ["count", "tofu/keycloak"],
                     ["count", "tofu/keycloak", SHA, "0"], ["count", "keycloak", SHA], ["count", "tofu/keycloak/../stripe", SHA],
                     ["tofu/keycloak", "count", SHA]):
            with self.subTest(argv=argv), patch.object(ra.subprocess, "run") as run, self.assertRaises(SystemExit):
                ra.main(argv)
            run.assert_not_called()


class PlatformTofuGate(unittest.TestCase):
    """platform-tofu's reviewed-apply gate: four commands, named stacks."""

    @classmethod
    def setUpClass(cls):
        text = (FILES / "platform-tofu").read_text()
        cls.fn = text.split("# >>> reviewed-apply-args\n")[1].split("# <<< reviewed-apply-args")[0]

    def allowed(self, *args):
        return subprocess.run(["bash", "-c", self.fn + 'reviewed_apply_args "$@"', "x", *args]).returncode == 0

    def test_the_four_commands_on_the_named_stacks(self):
        for stack in STACKS:
            for args in (["init", "-input=false", "-lockfile=readonly", "-no-color"],
                         ["plan", "-input=false", "-no-color", "-out=reviewed.tfplan"],
                         ["show", "-json", "reviewed.tfplan"],
                         ["apply", "-input=false", "-no-color", "reviewed.tfplan"]):
                with self.subTest(stack=stack, args=args):
                    self.assertTrue(self.allowed("tofu/" + stack, *args))

    def test_everything_else_is_refused(self):
        cases = [
            ["tofu/estate", "show", "-json", "reviewed.tfplan"],
            ["tofu/customers@box-c0test", "show", "-json", "reviewed.tfplan"],
            ["tofu/grafana/../customers", "show", "-json", "reviewed.tfplan"],
            ["tofu/grafana", "apply", "-input=false", "-no-color", "-auto-approve"],
            ["tofu/grafana", "apply", "-input=false", "-no-color", "/tmp/reviewed.tfplan"],
            ["tofu/grafana", "apply", "-input=false", "-no-color", "reviewedXtfplan"],
            ["tofu/grafana", "apply", "-input=false", "-no-color", "reviewed.tfplan", "-destroy"],
            ["tofu/grafana", "plan", "-input=false", "-no-color", "-out=reviewed.tfplan", "-destroy"],
            ["tofu/grafana", "plan", "-input=false", "-no-color", "-out=reviewed.tfplan -destroy"],
            ["tofu/grafana", "destroy", "-auto-approve"],
            ["tofu/grafana", "state", "rm", "x"],
            ["tofu/grafana", "import", "a", "b"],
            ["tofu/grafana", "output", "-json"],
        ]
        for args in cases:
            with self.subTest(args=args):
                self.assertFalse(self.allowed(*args))

    def test_keycloak_rotation_accepts_only_the_fixed_tunnel_target(self):
        args = ("plan", "-input=false", "-no-color", "-out=reviewed.tfplan")
        target = "-target=cloudflare_zero_trust_tunnel_cloudflared.keycloak"
        self.assertTrue(self.allowed("tofu/keycloak-host", *args, target))
        self.assertFalse(self.allowed("tofu/console", *args, target))
        self.assertFalse(self.allowed("tofu/keycloak-host", *args, target, "-destroy"))
        self.assertFalse(self.allowed("tofu/keycloak-host", *args, "-target=cloudflare_dns_record.accounts"))

    def test_customers_is_its_shared_state_or_one_box_state(self):
        # A box's own state passes this gate only for platform-reviewed-apply's
        # fixed own-state jobs (#1534, #1722), which check each row of the plan.
        args = ["show", "-json", "reviewed.tfplan"]
        self.assertTrue(self.allowed("tofu/customers", *args))
        def in_workspace(workspace):
            return subprocess.run(["bash", "-c", f"workspace='{workspace}'; " + self.fn + 'reviewed_apply_args "$@"', "x",
                                   "tofu/customers", *args]).returncode == 0
        for workspace in (f"box-{TEAM_BOX}", "box-c0test", f"box-{REEF_BOX}"):
            self.assertTrue(in_workspace(workspace), workspace)
        for workspace in ("default", "box-", "box-cw42k", "box-cw42kmm", "box-aw42km", "box-cw42kl", "box-../x", "box-c0test x"):
            self.assertFalse(in_workspace(workspace), workspace)

    def test_stack_lists_match(self):
        text = (FILES / "platform-tofu").read_text()
        listed = re.search(r'case "\$stack" in (tofu/prod-forge-openbao[^)]*)\)', text)[1]
        self.assertEqual((*(s.strip() for s in listed.split("|")), "tofu/customers"), ra.STACKS)
        self.assertEqual(ra.STACKS, tuple("tofu/" + s for s in STACKS))


class SudoGrant(unittest.TestCase):
    def test_only_arc_gets_the_apply_on_named_stacks_and_counts(self):
        template = Template((FILES.parent / "templates/openclaw-operator-sudoers.j2").read_text())
        for account in ("arc-operator", "aegis-operator"):
            rendered = template.render(ansible_managed="offline", platform_cert_operator={"account": account})
            grants = []
            for line in rendered.splitlines():
                if "NOPASSWD:" in line:
                    for rule in line.split("NOPASSWD:", 1)[1].split(", "):
                        path, _, args = rule.strip().partition(" ")
                        grants.append((path, args.strip("^$") if args.startswith("^") else args))
            def allowed(args):
                return any(p == "/usr/local/sbin/platform-reviewed-apply" and re.fullmatch(pattern, args)
                           for p, pattern in grants)
            for stack in (*STACKS, "customers@box-c0test", "estate", "other", "../grafana"):
                for tail in (SHA + " 6 0", SHA + " 0 3", "main 6 0", SHA + " 6", SHA + " 6 0 0", SHA + " 6 0 --destroy"):
                    good = account == "arc-operator" and stack in STACKS and tail in (SHA + " 6 0", SHA + " 0 3")
                    with self.subTest(account=account, stack=stack, tail=tail):
                        self.assertEqual(allowed("tofu/" + stack + " " + tail), good)
            for stack in ("keycloak", "keycloak-host", "grafana", "stripe", "../keycloak"):
                for tail in (SHA, "main", SHA + " 0", SHA + " --x"):
                    good = account == "arc-operator" and stack in ("keycloak", "keycloak-host", "grafana") and tail == SHA
                    with self.subTest(account=account, count=stack, tail=tail):
                        self.assertEqual(allowed("count tofu/" + stack + " " + tail), good)
            self.assertFalse(any(path == "/usr/local/sbin/platform-tofu" for path, args in grants))


VI = "tofu/vultr-identities"


def user_update(user, old, new, **other):
    before = {"name": f"svc-{user}", "acl": old, "api_enabled": True, "service_user": True}
    after = dict(before, acl=new, **other)
    return row(f'vultr_user.service["{user}"]', ["update"], type="vultr_user",
               change_extra={"before": before, "after": after, "after_unknown": {}})


def fix(r):
    extra = r.pop("change_extra", None)
    if extra:
        r["change"].update(extra)
    return r


CREATES = [row(a, ["create"]) for a in ra.EXACT[VI]["create"]]
CUSTOMERS = fix(user_update("customers", ["provisioning", "subscriptions", "subscriptions_view"],
                            ["provisioning", "subscriptions", "subscriptions_view", "firewall"]))


class VultrIdentitiesExact(unittest.TestCase):
    """Deploy #1701: the Vultr users apply checks exact addresses and an ACL-only diff before the write."""

    def setUp(self):
        ra.RS = types.SimpleNamespace(PATH="/usr/bin:/bin")
        self.calls = []

    def boundary(self, plans):
        def run(argv, cwd, env, stdin, stdout):
            self.assertEqual(argv[:3], ["/usr/local/sbin/platform-tofu", "tofu", VI])
            self.calls.append(argv[3:])
            out = json.dumps(plans.pop(0)) if argv[3] == "show" else ""
            return subprocess.CompletedProcess(argv, 0, stdout=out)
        return run

    def applied(self, first):
        with patch.object(ra.subprocess, "run", side_effect=self.boundary([first, plan()])):
            code = ra.run(VI, (4, 0), "/unused")
        return code, [c[0] for c in self.calls]

    def test_the_reviewed_list_applies_only_the_two_sure_users(self):
        self.assertEqual(
            {item["address"] for item in CREATES},
            {f'{kind}["{user}"]'
             for user in ("sure-host", "sure-host-read")
             for kind in ("vultr_user.service", "random_password.user")},
        )
        self.assertEqual(self.applied(plan(*CREATES)), (0, ["init", "plan", "show", "apply", "plan", "show"]))

    def test_anything_off_the_list_never_applies(self):
        other_acl = fix(user_update("customers", ["provisioning"], ["provisioning", "firewall", "dns"]))
        removes = fix(user_update("customers", ["provisioning", "firewall", "subscriptions"], ["provisioning", "firewall"]))
        removes_more = fix(user_update("customers", ["provisioning", "firewall", "registry", "objstore"],
                                       ["provisioning", "firewall"]))
        renamed = fix(user_update("customers", ["provisioning"], ["provisioning", "firewall"], name="svc-other"))
        wazuh = fix(user_update("wazuh-host", ["provisioning"], ["provisioning", "firewall"]))
        bad = [
            plan(*CREATES[:-1], row('vultr_user.service["other"]', ["create"])),  # an unlisted user
            plan(*CREATES[:-1]),  # a listed user missing
            plan(*CREATES, CUSTOMERS),  # an unrelated ACL change
            plan(*CREATES, other_acl), plan(*CREATES, removes), plan(*CREATES, removes_more), plan(*CREATES, renamed),
            plan(*CREATES, wazuh), plan(*CREATES[1:], wazuh),
            plan(*CREATES, row('vultr_user.service["customers"]', ["delete", "create"], type="vultr_user")),
        ]
        for first in bad:
            self.calls = []
            with self.subTest(plan=first), patch.object(ra.subprocess, "run", side_effect=self.boundary([first])), \
                    self.assertRaises(ra.Refused):
                ra.run(VI, (4, 0), "/unused")
            self.assertNotIn("apply", [c[0] for c in self.calls])

    def test_the_lines_name_addresses_and_acl_names_only(self):
        import io
        from contextlib import redirect_stderr
        err = io.StringIO()
        with redirect_stderr(err):
            self.applied(plan(*CREATES))
        text = err.getvalue()
        self.assertIn('reviewed: create: vultr_user.service["sure-host"]', text)
        self.assertNotIn("svc-customers", text)

    def test_other_stacks_keep_counts_only(self):
        self.assertEqual(set(ra.EXACT), {VI})
        self.assertEqual(ra.counts(plan(row("a.b", ["update"]), row("a.c", ["create"])), "tofu/stripe"), (1, 1))



BOX = REEF_BOX
HOST = f"{BOX}-hooks.arcforge.space"
EDGE = f'module.team_cloud["{BOX}"].module.edge.'
DNS = EDGE + f'cloudflare_dns_record.gateway["{HOST}"]'
TUNNEL = EDGE + "cloudflare_zero_trust_tunnel_cloudflared_config.gateway"
INGRESS = [
    {"hostname": f"{BOX}.arcforge.space", "service": "http://localhost:18789", "path": None,
     "origin_request": {"access": {"required": True}}},
    {"hostname": f"{BOX}-widgets.arcforge.space", "service": "http://localhost:18790", "path": None, "origin_request": None},
    {"hostname": f"{BOX}-ssh.arcforge.space", "service": "ssh://localhost:2222", "path": None, "origin_request": None},
    {"hostname": None, "service": "http_status:404", "path": None, "origin_request": None},
]
HOOK = {"hostname": HOST, "path": "^/hubspot/webhook$", "service": "http://localhost:18789", "origin_request": None}


def hooks_plan(ingress=None, dns=None, extra=(), dns_unknown=None):
    tunnel = {"account_id": "a", "tunnel_id": "t", "config": {"ingress": INGRESS, "warp_routing": None}}
    after = copy.deepcopy(tunnel)
    after["config"]["ingress"] = ingress if ingress is not None else INGRESS[:2] + [HOOK] + INGRESS[2:]
    record = dns or {"name": HOST, "type": "CNAME", "proxied": True, "content": "t.cfargotunnel.com", "ttl": 1}
    rows = [
        row(DNS, ["create"], type="cloudflare_dns_record"),
        row(TUNNEL, ["update"], type="cloudflare_zero_trust_tunnel_cloudflared_config"),
        row(EDGE + "cloudflare_zero_trust_tunnel_cloudflared.gateway", ["no-op"]),
        *extra,
    ]
    rows[0]["change"].update({"before": None, "after": record, "after_unknown": dns_unknown or {}})
    rows[1]["change"].update({"before": tunnel, "after": after, "after_unknown": {}})
    return plan(*rows)


class HooksApply(unittest.TestCase):
    """#1722: one box's own state, only the hooks DNS record and its one ingress rule."""

    stack = f"tofu/customers@box-{BOX}"

    def test_the_hooks_host_is_one_add_and_one_change(self):
        self.assertEqual(ra.hooks_counts(hooks_plan(), self.stack), (1, 1))
        self.assertEqual(ra.hooks_counts(plan(row(TUNNEL, ["no-op"])), self.stack), (0, 0))
        server = hooks_plan()
        for r in server["resource_changes"]:
            r["address"] = r["address"].replace("team_cloud", "team_server")
        self.assertEqual(ra.hooks_counts(server, self.stack), (1, 1))

    def test_an_old_box_gets_the_hooks_name_only(self):
        # #1783: a box built before every box had a hooks host; no webhook plugin on,
        # so the tunnel config does not change and the name has no route.
        old = plan(*hooks_plan(dns_unknown={"id": True, "created_on": True})["resource_changes"][:1],
                   row(TUNNEL, ["no-op"], type="cloudflare_zero_trust_tunnel_cloudflared_config"))
        for r in old["resource_changes"]:
            r["address"] = r["address"].replace("team_cloud", "team_server")
        self.assertEqual(ra.hooks_counts(old, self.stack), (1, 0))

    def test_the_tunnel_update_may_have_computed_fields(self):
        # 24 Nov, Deploy #1722: a real update plan has created_at, source and version
        # unknown until apply, and leaves them out of "after".
        shown = hooks_plan()
        change = shown["resource_changes"][1]["change"]
        change["before"].update({"id": "t", "created_at": "2026-11-01T00:00:00Z", "source": "cloudflare", "version": 7})
        change["after"].update({"id": "t"})
        change["after_unknown"] = {"created_at": True, "source": True, "version": True, "config": {"ingress": [{}, {}, {}, {}, {}]}}
        self.assertEqual(ra.hooks_counts(shown, self.stack), (1, 1))

    def test_a_new_dns_record_may_have_computed_fields(self):
        # 24 Nov: a real create plan has id, created_on and modified_on unknown until apply.
        computed = {"id": True, "created_on": True, "modified_on": True, "meta": True, "settings": {}}
        self.assertEqual(ra.hooks_counts(hooks_plan(dns_unknown=computed), self.stack), (1, 1))

    def test_another_box_row_or_change_is_refused(self):
        other = hooks_plan()
        for r in other["resource_changes"]:
            r["address"] = r["address"].replace(BOX, TEAM_BOX)
        widened = INGRESS[:2] + [dict(HOOK, path=None)] + INGRESS[2:]
        moved = INGRESS[:2] + [dict(HOOK, service="http://localhost:3334")] + INGRESS[2:]
        two = INGRESS[:2] + [HOOK, HOOK] + INGRESS[2:]
        lost = INGRESS[:1] + [HOOK] + INGRESS[2:]
        access_off = copy.deepcopy(INGRESS)
        access_off[0]["origin_request"] = None
        cases = {
            "other box": other,
            "no path": hooks_plan(widened),
            "other service": hooks_plan(moved),
            "two rules": hooks_plan(two),
            "a rule lost": hooks_plan(lost),
            "access dropped": hooks_plan(access_off[:2] + [HOOK] + access_off[2:]),
            "dns not proxied": hooks_plan(dns={"name": HOST, "type": "CNAME", "proxied": False, "content": "t.cfargotunnel.com"}),
            "dns elsewhere": hooks_plan(dns={"name": HOST, "type": "CNAME", "proxied": True, "content": "evil.example"}),
            "extra create": hooks_plan(extra=[row(EDGE + "cloudflare_zero_trust_access_application.ssh[0]", ["update"])]),
            "delete": hooks_plan(extra=[row(EDGE + 'cloudflare_dns_record.gateway["x"]', ["delete"])]),
            "replace": plan(row(DNS, ["delete", "create"])),
            "route only": plan(*hooks_plan()["resource_changes"][1:]),
            "dns only, other name": plan(*hooks_plan(dns={"name": "x-hooks.arcforge.space", "type": "CNAME", "proxied": True, "content": "t.cfargotunnel.com"})["resource_changes"][:1]),
        }
        tunnel_field = hooks_plan()
        tunnel_field["resource_changes"][1]["change"]["after"]["tunnel_id"] = "other"
        cases["tunnel field"] = tunnel_field
        unknown = hooks_plan()
        unknown["resource_changes"][1]["change"]["after_unknown"] = {"config": {"ingress": [True]}}
        cases["unknown"] = unknown
        for field, value in (("config", True), ("config", {"ingress": [True]}), ("tunnel_id", True), ("account_id", True)):
            shown = hooks_plan()
            shown["resource_changes"][1]["change"]["after_unknown"] = {"version": True, field: value}
            cases[f"tunnel {field} unknown {value}"] = shown
        moved = hooks_plan()
        moved["resource_changes"][1]["change"]["before"]["source"] = "cloudflare"
        moved["resource_changes"][1]["change"]["after"]["source"] = "local"
        cases["tunnel source changed"] = moved
        for field in ("name", "type", "proxied", "content"):
            cases[f"dns {field} unknown"] = hooks_plan(dns_unknown={"id": True, field: True})
        for name, shown in cases.items():
            with self.subTest(name), self.assertRaises(ra.Refused):
                ra.hooks_counts(shown, self.stack)

    def test_only_the_hooks_argv_selects_the_hooks_check(self):
        self.assertTrue(ra.own_state(self.stack))
        self.assertTrue(ra.own_state(ra.SUPPORT_STACK))
        self.assertFalse(ra.own_state("tofu/customers"))
        self.assertFalse(ra.own_state("tofu/customers@box-aw42km"))
        with patch.object(ra, "HOOKS_MODE", False), self.assertRaises(ra.Refused):
            ra.counts(hooks_plan(), ra.STACKS[-1])

    def apply_hooks(self, stack, first):
        # Deploy #1790: the hooks job names no counts; the plan decides 1/1 or 1/0.
        calls, shown = [], [first, plan()]
        ra.SOURCE_SHA, ra.STATE_LOCK = SHA, 8
        ra.RS = types.SimpleNamespace(PATH="/usr/bin:/bin", record=lambda sha, path: calls.append(("floor", path)))
        def boundary(argv, **kwargs):
            self.assertEqual(argv[2], stack)
            calls.append((argv[3],))
            return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(shown.pop(0)) if argv[3] == "show" else "")
        with patch.object(ra, "HOOKS_MODE", True), patch.object(ra.subprocess, "run", side_effect=boundary):
            code = ra.run(stack, None, "/unused")
        return code, calls

    def name_only(self, box):
        old = plan(*hooks_plan()["resource_changes"][:1],
                   row(TUNNEL, ["no-op"], type="cloudflare_zero_trust_tunnel_cloudflared_config"))
        for r in old["resource_changes"]:
            r["address"] = r["address"].replace(f'team_cloud["{BOX}"]', f'team_server["{box}"]').replace(BOX, box)
            if r["change"].get("after"):
                r["change"]["after"]["name"] = f"{box}-hooks.arcforge.space"
        return old

    def test_the_hooks_job_applies_one_one_or_the_name_only(self):
        self.assertEqual(self.apply_hooks(self.stack, hooks_plan())[0], 0)
        code, calls = self.apply_hooks(ra.SUPPORT_STACK, self.name_only(TEAM_BOX))
        self.assertEqual(code, 0)
        self.assertEqual(calls, [("init",), ("plan",), ("show",), ("floor", ra.APPLIED_DIR + f"/customers@box-{TEAM_BOX}"),
                                 ("apply",), ("plan",), ("show",)])

    def test_the_hooks_job_refuses_an_empty_plan(self):
        with self.assertRaisesRegex(ra.Refused, "nothing to apply"):
            self.apply_hooks(self.stack, plan(row(TUNNEL, ["no-op"])))

    def test_the_roboforge_hooks_job_is_not_held_to_the_support_counts(self):
        # Job 20261125T012909Z-63403ecf stopped on "support activation requires
        # exactly 0 add, 1 change" before any source checkout. Now it reaches the
        # next gate (root) and the support activation keeps its 0/1 rule.
        self.addCleanup(setattr, ra, "HOOKS_MODE", False)
        with patch.object(ra.os, "geteuid", return_value=1000):
            with self.assertRaisesRegex(SystemExit, "run as root"):
                ra.main(["hooks", ra.SUPPORT_STACK, SHA])
            with self.assertRaisesRegex(SystemExit, "0 add, 1 change"):
                ra.main([ra.SUPPORT_STACK, SHA, "1", "0"])

    def test_a_role_self_refusal_prints_its_reason(self):
        # #1867 05c: not_older refused an old pin with platform-role-self's own Refused,
        # and the receipt said only "stopped (Refused)".
        import contextlib, io
        with tempfile.TemporaryDirectory() as folder:
            fake = Path(folder, "platform-role-self")
            fake.write_text("from types import SimpleNamespace\ndef installed_source(): return SimpleNamespace(snapshot=lambda sha: None)\ndef operation_requires_go(*a): return False\ndef require_owner_go(*a): pass\nclass Refused(Exception):\n    pass\nLOCK_DIR = '/x'\nROLE_LOCK = 'r'\n"
                            "def host_lock(*a, **k):\n    raise Refused('2fb83daca178 is not newer than 8525043, the commit this host installed last')\n")
            err = io.StringIO()
            # main() sets the module's RS; patch it so the fake does not reach other tests.
            with patch.object(ra, "ROLE_SELF", str(fake)), patch.object(ra.os, "geteuid", return_value=0), \
                    patch.object(ra, "RS", ra.RS), patch.object(ra, "WARP_MODE", False), contextlib.redirect_stderr(err):
                self.assertEqual(ra.main(["warp", self.stack, SHA]), 1)
            self.assertIn("refused: 2fb83daca178 is not newer than 8525043", err.getvalue())
            self.assertNotIn("stopped (", err.getvalue())

    def test_sudo_and_operator_routes_name_one_box_and_a_sha(self):
        template = Template((FILES.parent / "templates/openclaw-operator-sudoers.j2").read_text())
        rendered = template.render(ansible_managed="offline", platform_cert_operator={"account": "arc-operator"})
        rules = [r.strip() for line in rendered.splitlines() if "NOPASSWD:" in line
                 for r in line.split("NOPASSWD:", 1)[1].split(", ")]
        def allowed(args):
            return any(r.partition(" ")[0] == "/usr/local/sbin/platform-reviewed-apply"
                       and re.fullmatch(r.partition(" ")[2].strip("^$"), args) for r in rules)
        self.assertTrue(allowed(f"hooks tofu/customers@box-{BOX} {SHA}"))
        for bad in (f"hooks tofu/customers {SHA}", f"hooks tofu/customers@box-{BOX} main",
                    f"hooks tofu/customers@box-{BOX} {SHA} 1 1", f"hooks tofu/grafana {SHA}"):
            self.assertFalse(allowed(bad), bad)
        oc = load("operator_command", FILES / "platform-operator-command")
        self.assertEqual(oc.route(f"1722 hooks-apply {BOX} {SHA}"),
                         [("/usr/local/sbin/platform-reviewed-apply", "hooks", f"tofu/customers@box-{BOX}", SHA)])
        self.assertEqual(oc.lane_key([("/usr/local/sbin/platform-reviewed-apply", "hooks", f"tofu/customers@box-{BOX}", SHA)]),
                         "reviewed-apply.hooks")


APP = EDGE + "cloudflare_zero_trust_access_application.gateway"


def warp_plan(before=None, after=None, unknown=None, extra=()):
    app = {"account_id": "a", "name": f"{BOX} OpenClaw", "domain": f"{BOX}.arcforge.space", "type": "self_hosted",
           "id": "x", "aud": "y", "policies": [{"id": "p", "precedence": 1}]}
    old = dict(app, allow_authenticate_via_warp=None) if before is None else before
    new = dict(app, allow_authenticate_via_warp=True) if after is None else after
    r = row(APP, ["update"], type="cloudflare_zero_trust_access_application")
    r["change"].update({"before": old, "after": new, "after_unknown": unknown or {}})
    return plan(r, row(EDGE + "cloudflare_zero_trust_tunnel_cloudflared.gateway", ["no-op"]), *extra)


class WarpApply(unittest.TestCase):
    """#1842: one box's own state, only the WARP sign-in switch of its gateway Access app."""

    stack = f"tofu/customers@box-{BOX}"

    def test_the_switch_is_one_change(self):
        self.assertEqual(ra.warp_counts(warp_plan(), self.stack), (0, 1))
        self.assertEqual(ra.warp_counts(plan(row(APP, ["no-op"])), self.stack), (0, 0))
        off = warp_plan()
        off["resource_changes"][0]["change"]["before"]["allow_authenticate_via_warp"] = False
        self.assertEqual(ra.warp_counts(off, self.stack), (0, 1))
        for kind in ("gateway", "team_server"):
            other = warp_plan()
            for r in other["resource_changes"]:
                r["address"] = r["address"].replace("team_cloud", kind)
            self.assertEqual(ra.warp_counts(other, self.stack), (0, 1))

    def test_anything_else_is_refused(self):
        base = warp_plan()["resource_changes"][0]["change"]
        other_box = warp_plan()
        for r in other_box["resource_changes"]:
            r["address"] = r["address"].replace(BOX, TEAM_BOX)
        cases = {
            "other box": other_box,
            "switch off": warp_plan(before=dict(base["before"], allow_authenticate_via_warp=True),
                                    after=dict(base["after"], allow_authenticate_via_warp=False)),
            "other field": warp_plan(after=dict(base["after"], domain="evil.example")),
            "policies": warp_plan(after=dict(base["after"], policies=[])),
            "unknown": warp_plan(unknown={"policies": True}),
            "extra update": warp_plan(extra=[row(EDGE + "cloudflare_zero_trust_access_application.ssh[0]", ["update"])]),
            "delete": warp_plan(extra=[row(EDGE + 'cloudflare_dns_record.gateway["x"]', ["delete"])]),
            "replace": plan(row(APP, ["delete", "create"])),
            "ssh app": plan(*[dict(r, address=r["address"].replace(".gateway", ".ssh[0]"))
                              for r in warp_plan()["resource_changes"][:1]]),
        }
        moved = warp_plan()
        moved["resource_changes"][0]["previous_address"] = "x"
        cases["moved"] = moved
        for name, shown in cases.items():
            with self.subTest(name), self.assertRaises(ra.Refused):
                ra.warp_counts(shown, self.stack)

    def test_the_warp_job_applies_exactly_zero_one(self):
        calls, shown = [], [warp_plan(), plan()]
        ra.SOURCE_SHA, ra.STATE_LOCK = SHA, 8
        ra.RS = types.SimpleNamespace(PATH="/usr/bin:/bin", record=lambda sha, path: calls.append(("floor", path)))
        def boundary(argv, **kwargs):
            calls.append((argv[3],))
            return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(shown.pop(0)) if argv[3] == "show" else "")
        with patch.object(ra, "WARP_MODE", True), patch.object(ra.subprocess, "run", side_effect=boundary):
            self.assertEqual(ra.run(self.stack, (0, 1), "/unused"), 0)
        self.assertEqual(calls, [("init",), ("plan",), ("show",), ("floor", ra.APPLIED_DIR + f"/customers@box-{BOX}"),
                                 ("apply",), ("plan",), ("show",)])

    def test_the_warp_job_refuses_an_empty_plan(self):
        ra.SOURCE_SHA, ra.STATE_LOCK = SHA, 8
        ra.RS = types.SimpleNamespace(PATH="/usr/bin:/bin", record=lambda sha, path: None)
        def boundary(argv, **kwargs):
            return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(plan()) if argv[3] == "show" else "")
        with patch.object(ra, "WARP_MODE", True), patch.object(ra.subprocess, "run", side_effect=boundary), \
                self.assertRaisesRegex(ra.Refused, "not 0/1"):
            ra.run(self.stack, (0, 1), "/unused")

    def test_arguments_are_fixed(self):
        for argv in (["warp", "tofu/customers", SHA], ["warp", self.stack, "main"], ["warp", self.stack, SHA, "0", "1"],
                     ["warp", "tofu/grafana", SHA]):
            with self.subTest(argv=argv), patch.object(ra.subprocess, "run") as run, self.assertRaises(SystemExit):
                ra.main(argv)
            run.assert_not_called()

    def test_sudo_and_operator_routes_name_one_box_and_a_sha(self):
        for account in ("arc-operator", "roboforge-operator"):
            template = Template((FILES.parent / "templates/openclaw-operator-sudoers.j2").read_text())
            rendered = template.render(ansible_managed="offline", platform_cert_operator={"account": account})
            rules = [r.strip() for line in rendered.splitlines() if "NOPASSWD:" in line and line.startswith(account)
                     for r in line.split("NOPASSWD:", 1)[1].split(", ")]
            def allowed(tool, args):
                return any(r.partition(" ")[0] == tool and re.fullmatch(r.partition(" ")[2].strip("^$"), args) for r in rules)
            self.assertTrue(allowed("/usr/local/sbin/platform-reviewed-apply", f"warp tofu/customers@box-{BOX} {SHA}"), account)
            self.assertTrue(allowed("/usr/local/sbin/platform-order-setup", f"customers-key-scopes {SHA}"), account)
            for bad in (f"warp tofu/customers {SHA}", f"warp tofu/customers@box-{BOX} main",
                        f"warp tofu/customers@box-{BOX} {SHA} 0 1"):
                self.assertFalse(allowed("/usr/local/sbin/platform-reviewed-apply", bad), bad)
        oc = load("operator_command", FILES / "platform-operator-command")
        wire = [("/usr/local/sbin/platform-reviewed-apply", "warp", f"tofu/customers@box-{BOX}", SHA)]
        self.assertEqual(oc.route(f"1842 warp-apply {BOX} {SHA}"), wire)
        self.assertEqual(oc.lane_key(wire), "reviewed-apply.warp")
        keys = [("/usr/local/sbin/platform-order-setup", "customers-key-scopes", SHA)]
        self.assertEqual(oc.route(f"1842 customers-key-scopes {SHA}"), keys)
        self.assertEqual(oc.lane_key(keys), "order-setup.customers-key-scopes")
        self.assertTrue(oc.needs_go(wire) and oc.needs_go(keys))


# The field names of the live read on #1867 (05w, 26 Nov 2026), synthetic values.
ORG = {"name": "Arc Forge", "auth_domain": "arcforge.cloudflareaccess.com", "session_duration": "24h",
       "allow_authenticate_via_warp": False, "auto_redirect_to_identity": False, "is_ui_read_only": False,
       "login_design": {"header_text": "Arc Forge"}, "custom_pages": {}, "warp_auth_session_duration": None,
       "cache_device_posture": False, "has_migrated_private_apps": True, "trusted_accounts": ["acct-1"],
       "warp_auth_non_browser_401": False,
       "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-11-26T00:00:00Z"}


def org_api(before, after=None, refuse=0):
    """A fake GET/PUT of the organization: GET gives before, then after (default: before plus the PUT body).
    The first `refuse` PUTs get a 4xx and write nothing."""
    state = {"now": dict(before), "puts": [], "refuse": refuse}

    def call(body=None):
        if body is None:
            return dict(state["now"])
        state["puts"].append(body)
        if state["refuse"]:
            state["refuse"] -= 1
            raise ra.WriteRefused("HTTP 400, codes 12000")
        state["now"] = dict(before, **body) if after is None else dict(after)
        return dict(state["now"])
    return call, state


class WarpSession(unittest.TestCase):
    """#1842: one account setting, written back with every other field unchanged."""

    def test_sets_only_the_session_duration_and_sends_back_every_other_field(self):
        call, state = org_api(ORG)
        self.assertEqual(ra.warp_session(call), 0)
        [body] = state["puts"]
        self.assertEqual(body["warp_auth_session_duration"], "24h")
        # The four fields of the live read go back as they were, except the computed trusted_accounts.
        for name in ("cache_device_posture", "has_migrated_private_apps", "warp_auth_non_browser_401"):
            self.assertEqual(body[name], ORG[name], name)
        for name in ("trusted_accounts", "created_at", "updated_at"):
            self.assertNotIn(name, body)
        self.assertEqual({k: v for k, v in body.items() if k != "warp_auth_session_duration"},
                         {k: v for k, v in ORG.items() if k not in ra.ORG_READ_ONLY and v is not None
                          and k != "warp_auth_session_duration"})

    def test_a_refused_full_body_retries_once_with_the_provider_fields(self):
        call, state = org_api(ORG, refuse=1)
        self.assertEqual(ra.warp_session(call), 0)
        self.assertEqual(len(state["puts"]), 2)
        self.assertTrue(set(state["puts"][1]) <= set(ra.ORG_FIELDS))
        self.assertNotIn("has_migrated_private_apps", state["puts"][1])
        self.assertIn("warp_auth_non_browser_401", state["puts"][1])
        call, state = org_api(ORG, refuse=2)
        with self.assertRaisesRegex(ra.Refused, "refused the write again"):
            ra.warp_session(call)
        self.assertEqual(state["now"], ORG)

    def test_a_4xx_on_the_put_is_a_refusal_and_other_errors_are_not(self):
        import io, urllib.error
        def fail(code, body=b'{"errors": [{"code": 12130}]}'):
            def urlopen(request, timeout):
                raise urllib.error.HTTPError(request.full_url, code, "x", {}, io.BytesIO(body))
            return urlopen
        call = ra.cloudflare_org("tok")
        with patch.object(ra.urllib.request, "urlopen", fail(400)), self.assertRaisesRegex(ra.WriteRefused, "HTTP 400, codes 12130"):
            call({"name": "x"})
        with patch.object(ra.urllib.request, "urlopen", fail(400, b"not json")), self.assertRaisesRegex(ra.WriteRefused, "codes none"):
            call({"name": "x"})
        for code, body in ((500, {"name": "x"}), (403, None)):
            with self.subTest(code=code), patch.object(ra.urllib.request, "urlopen", fail(code)), \
                    self.assertRaises(urllib.error.HTTPError):
                call(body)

    def test_an_off_token_inactivity_goes_back_as_the_full_object(self):
        # #1867 05w: Cloudflare 12062 refuses {"enabled": false} alone on the PUT (both bodies).
        live = dict(ORG, service_token_inactivity={"enabled": False})
        state = {"now": dict(live), "puts": []}

        def strict(body=None):
            if body is None:
                return dict(state["now"])
            state["puts"].append(body)
            if set(body.get("service_token_inactivity", {})) != {"enabled", "action", "inactivity_threshold_days"}:
                raise ra.WriteRefused("HTTP 400, codes 12062: access.api.error.invalid_org_config")
            # The read may give back only enabled, as before the write.
            state["now"] = dict(live, warp_auth_session_duration=body["warp_auth_session_duration"])
            return dict(state["now"])
        self.assertEqual(ra.warp_session(strict), 0)
        [body] = state["puts"]
        self.assertEqual(body["service_token_inactivity"],
                         {"enabled": False, "action": "disable", "inactivity_threshold_days": 90})
        # The read-back may also show the full object: still off, so not a moved field.
        call, _ = org_api(live)
        self.assertEqual(ra.warp_session(call), 0)
        # The retry body keeps the full object; values that were read win over the defaults.
        call, state = org_api(live, refuse=1)
        self.assertEqual(ra.warp_session(call), 0)
        self.assertEqual(state["puts"][1]["service_token_inactivity"], state["puts"][0]["service_token_inactivity"])
        part = dict(ORG, service_token_inactivity={"enabled": False, "action": "notify", "inactivity_threshold_days": None})
        call, state = org_api(part)
        self.assertEqual(ra.warp_session(call), 0)
        self.assertEqual(state["puts"][0]["service_token_inactivity"],
                         {"enabled": False, "action": "notify", "inactivity_threshold_days": 90})
        # An off rule that comes back with other values than were sent is a moved field.
        call, _ = org_api(live, after=dict(live, warp_auth_session_duration="24h", service_token_inactivity={
            "enabled": False, "action": "notify", "inactivity_threshold_days": 30}))
        with self.assertRaisesRegex(ra.Applied, "service_token_inactivity"):
            ra.warp_session(call)
        # A missing or other-shaped field is left alone.
        for other in ("x", None):
            call, state = org_api(dict(ORG, service_token_inactivity=other))
            self.assertEqual(ra.warp_session(call), 0)
            self.assertEqual(state["puts"][0].get("service_token_inactivity"), other)
        # An inactivity rule that is on is never filled in, and turning it on is a moved field.
        on = dict(ORG, service_token_inactivity={"enabled": True, "action": "notify", "inactivity_threshold_days": 30})
        call, state = org_api(on)
        self.assertEqual(ra.warp_session(call), 0)
        self.assertEqual(state["puts"][0]["service_token_inactivity"], on["service_token_inactivity"])
        call, _ = org_api(live, after=dict(on, warp_auth_session_duration="24h"))
        with self.assertRaisesRegex(ra.Applied, "service_token_inactivity"):
            ra.warp_session(call)

    def test_a_refusal_names_cloudflares_own_reason(self):
        import io, urllib.error
        reply = {"errors": [{"code": 12062, "message": "access.api.error.invalid_org_config", "error_chain": [
            {"message": "service_token_inactivity must include enabled, inactivity_threshold_days, and action"}]}]}

        def urlopen(request, timeout):
            raise urllib.error.HTTPError(request.full_url, 400, "x", {}, io.BytesIO(json.dumps(reply).encode()))
        with patch.object(ra.urllib.request, "urlopen", urlopen), \
                self.assertRaisesRegex(ra.WriteRefused, "12062: access.api.error.invalid_org_config: "
                                       "service_token_inactivity must include"):
            ra.cloudflare_org("tok")({"name": "x"})
        self.assertEqual(ra.api_reasons({"errors": [{"code": 1, "message": "a\x1bb" + "c" * 300}]}), "1: ab" + "c" * 198)
        self.assertEqual(ra.api_reasons({"errors": [{"code": "a\nb", "error_chain": None, "message": 5}, "x"]}), "ab")
        for bad in ({}, {"errors": "x"}, {"errors": {}}, []):
            self.assertEqual(ra.api_reasons(bad), "none")

    def test_a_set_duration_is_left_alone(self):
        call, state = org_api(dict(ORG, warp_auth_session_duration="12h"))
        self.assertEqual(ra.warp_session(call), 0)
        self.assertEqual(state["puts"], [])

    def test_a_field_that_moved_stops_after_the_write(self):
        call, _ = org_api(ORG, after=dict(ORG, warp_auth_session_duration="24h", is_ui_read_only=True))
        with self.assertRaisesRegex(ra.Applied, "is_ui_read_only"):
            ra.warp_session(call)
        call, _ = org_api(ORG, after=dict(ORG, warp_auth_session_duration="24h", strict_service_token_auth=True))
        with self.assertRaisesRegex(ra.Applied, "strict_service_token_auth"):
            ra.warp_session(call)
        call, _ = org_api(ORG, after=dict(ORG))
        with self.assertRaisesRegex(ra.Applied, "warp_auth_session_duration"):
            ra.warp_session(call)

    def test_the_key_file_must_be_root_only_with_one_token(self):
        with tempfile.TemporaryDirectory() as folder:
            os.makedirs(f"{folder}/apply")
            path = f"{folder}/apply/customers.env"
            with open(path, "w") as out:
                out.write("AWS_ACCESS_KEY_ID=a\nCLOUDFLARE_API_TOKEN=tok\n")
            os.chmod(path, 0o600)
            if os.geteuid() == 0:
                self.assertEqual(ra.warp_key(folder), "tok")
            else:
                with self.assertRaisesRegex(ra.Refused, "root-only"):
                    ra.warp_key(folder)
            os.chmod(path, 0o644)
            with self.assertRaisesRegex(ra.Refused, "root-only"):
                ra.warp_key(folder)

    def test_arguments_are_fixed(self):
        for argv in (["warp-session"], ["warp-session", "main"], ["warp-session", SHA, "24h"],
                     ["warp-session", SHA.upper()]):
            with self.subTest(argv=argv), patch.object(ra.subprocess, "run") as run, self.assertRaises(SystemExit):
                ra.main(argv)
            run.assert_not_called()

    def test_sudo_and_operator_routes(self):
        for account in ("arc-operator", "roboforge-operator"):
            template = Template((FILES.parent / "templates/openclaw-operator-sudoers.j2").read_text())
            rendered = template.render(ansible_managed="offline", platform_cert_operator={"account": account})
            rules = [r.strip() for line in rendered.splitlines() if "NOPASSWD:" in line and line.startswith(account)
                     for r in line.split("NOPASSWD:", 1)[1].split(", ")]

            def allowed(args):
                return any(r.partition(" ")[0] == "/usr/local/sbin/platform-reviewed-apply"
                           and re.fullmatch(r.partition(" ")[2].strip("^$"), args) for r in rules)
            self.assertTrue(allowed(f"warp-session {SHA}"), account)
            for bad in ("warp-session main", f"warp-session {SHA} 12h", "warp-session"):
                self.assertFalse(allowed(bad), bad)
        oc = load("operator_command", FILES / "platform-operator-command")
        wire = [("/usr/local/sbin/platform-reviewed-apply", "warp-session", SHA)]
        self.assertEqual(oc.route(f"1842 warp-session {SHA}"), wire)
        self.assertEqual(oc.lane_key(wire), "reviewed-apply.warp-session")
        self.assertTrue(oc.needs_go(wire))


class SeatExpiry(unittest.TestCase):
    """#822: seat expiry after one month, the same one-field write as warp-session."""

    def test_sets_only_the_seat_expiry(self):
        call, state = org_api(ORG)
        self.assertEqual(ra.seat_expiry(call), 0)
        [body] = state["puts"]
        self.assertEqual(body["user_seat_expiration_inactive_time"], "730h")
        self.assertEqual({k: v for k, v in body.items() if k != "user_seat_expiration_inactive_time"},
                         {k: v for k, v in ORG.items() if k not in ra.ORG_READ_ONLY and v is not None
                          and k != "user_seat_expiration_inactive_time"})
        self.assertIn("user_seat_expiration_inactive_time", ra.ORG_FIELDS)

    def test_a_set_time_is_left_alone_and_a_moved_field_stops(self):
        call, state = org_api(dict(ORG, user_seat_expiration_inactive_time="2190h"))
        self.assertEqual(ra.seat_expiry(call), 0)
        self.assertEqual(state["puts"], [])
        call, _ = org_api(ORG, after=dict(ORG, user_seat_expiration_inactive_time="730h", warp_auth_session_duration="1h"))
        with self.assertRaisesRegex(ra.Applied, "warp_auth_session_duration"):
            ra.seat_expiry(call)
        call, _ = org_api(ORG, after=dict(ORG))
        with self.assertRaisesRegex(ra.Applied, "user_seat_expiration_inactive_time"):
            ra.seat_expiry(call)

    def test_arguments_sudo_and_operator_routes(self):
        for argv in (["seat-expiry"], ["seat-expiry", "main"], ["seat-expiry", SHA, "730h"]):
            with self.subTest(argv=argv), patch.object(ra.subprocess, "run") as run, self.assertRaises(SystemExit):
                ra.main(argv)
            run.assert_not_called()
        for account in ("arc-operator", "roboforge-operator"):
            template = Template((FILES.parent / "templates/openclaw-operator-sudoers.j2").read_text())
            rendered = template.render(ansible_managed="offline", platform_cert_operator={"account": account})
            rules = [r.strip() for line in rendered.splitlines() if "NOPASSWD:" in line and line.startswith(account)
                     for r in line.split("NOPASSWD:", 1)[1].split(", ")]

            def allowed(args):
                return any(r.partition(" ")[0] == "/usr/local/sbin/platform-reviewed-apply"
                           and re.fullmatch(r.partition(" ")[2].strip("^$"), args) for r in rules)
            self.assertTrue(allowed(f"seat-expiry {SHA}"), account)
            for bad in ("seat-expiry main", f"seat-expiry {SHA} 730h", "seat-expiry"):
                self.assertFalse(allowed(bad), bad)
        oc = load("operator_command", FILES / "platform-operator-command")
        wire = [("/usr/local/sbin/platform-reviewed-apply", "seat-expiry", SHA)]
        self.assertEqual(oc.route(f"822 seat-expiry {SHA}"), wire)
        self.assertEqual(oc.lane_key(wire), "reviewed-apply.seat-expiry")
        self.assertTrue(oc.needs_go(wire))


class C0testRebuild(unittest.TestCase):
    def fixture(self, *, after=False):
        body = {
            "id": "220000001" if after else ra.C0TEST_OLD_ID,
            "label": "prod-gw-c0test-01", "region": "ap-southeast",
            "type": "g6-standard-2", "image": "linode/ubuntu26.04",
            "backups_enabled": True, "firewall_id": 123,
            "authorized_keys": ["ssh-ed25519 synthetic"],
            "tags": ["customer", "env:prod", "client:c0test"],
            "ipv4": ["45.76.10.8" if after else "45.76.10.7"],
            "ipv6": "2001:19f0:5801::8/128" if after else "2001:19f0:5801::7/128",
        }
        return {"resource_changes": [{"address": ra.C0TEST_HOST, "change": {
            "actions": ["no-op"] if after else ["delete", "create"],
            "before": copy.deepcopy(body), "after": copy.deepcopy(body),
        }}]}

    def test_exact_old_host_and_new_identity(self):
        self.assertEqual(ra.c0test_rebuild_check(self.fixture(), replacement=True), ra.C0TEST_OLD_ID)
        self.assertEqual(ra.c0test_rebuild_check(self.fixture(after=True), replacement=False), "220000001")

    def test_replay_cannot_delete_the_new_host(self):
        bad = self.fixture()
        bad["resource_changes"][0]["change"]["before"]["id"] = "220000001"
        with self.assertRaises(ra.Refused):
            ra.c0test_rebuild_check(bad, replacement=True)
        bad = self.fixture(after=True)
        bad["resource_changes"][0]["change"]["before"]["id"] = ra.C0TEST_OLD_ID
        with self.assertRaises(ra.Refused):
            ra.c0test_rebuild_check(bad, replacement=False)

    def test_other_resources_and_destructive_modes_refuse(self):
        for address in ("cloudflare_zero_trust_device_default_profile.warp[0]",
                        'module.gateway["c0test"].module.edge.cloudflare_r2_bucket.backups',
                        f'module.gateway["{REEF_BOX}"].module.host.linode_instance.gateway'):
            for actions in (["create"], ["update"], ["delete"], ["delete", "create"], ["forget"]):
                bad = self.fixture()
                bad["resource_changes"].append(row(address, actions))
                with self.subTest(address=address, actions=actions), self.assertRaises(ra.Refused):
                    ra.c0test_rebuild_check(bad, replacement=True)
        for actions in (["create", "delete"], ["create"], ["delete"], ["no-op"]):
            bad = self.fixture()
            bad["resource_changes"][0]["change"]["actions"] = actions
            with self.subTest(actions=actions), self.assertRaises(ra.Refused):
                ra.c0test_rebuild_check(bad, replacement=True)

    def test_source_destination_and_security_settings_are_fixed(self):
        for key, value in (("type", "g6-standard-4"), ("region", "us-east"),
                           ("image", "linode/debian12"), ("label", "another-box"),
                           ("backups_enabled", False), ("firewall_id", 999),
                           ("authorized_keys", ["another-key"]), ("tags", ["another-owner"])):
            bad = self.fixture()
            bad["resource_changes"][0]["change"]["after"][key] = value
            with self.subTest(key=key), self.assertRaises(ra.Refused):
                ra.c0test_rebuild_check(bad, replacement=True)

    def test_failed_checks_imports_moves_and_duplicates_refuse(self):
        for key, value in (("previous_address", "old.address"), ("deposed", "a")):
            bad = self.fixture()
            bad["resource_changes"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ra.Refused):
                ra.c0test_rebuild_check(bad, replacement=True)
        bad = self.fixture()
        bad["resource_changes"][0]["change"]["importing"] = {"id": "other"}
        with self.assertRaises(ra.Refused):
            ra.c0test_rebuild_check(bad, replacement=True)
        bad = self.fixture()
        bad["resource_changes"] *= 2
        with self.assertRaises(ra.Refused):
            ra.c0test_rebuild_check(bad, replacement=True)
        for status in ("fail", "error"):
            bad = self.fixture()
            bad["checks"] = [{"status": status}]
            with self.assertRaises(ra.Refused):
                ra.c0test_rebuild_check(bad, replacement=True)

    def test_preview_has_no_apply_floor_receipt_or_host_enrollment(self):
        self.exercise(preview=True)

    def test_saved_plan_is_applied_once_then_first_boot_is_verified(self):
        self.exercise(preview=False)

    def exercise(self, *, preview):
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory)
            selected = dest / "ansible/roles/gateway-runner/files"
            selected.mkdir(parents=True)
            tools = dest / "tools"
            (tools / "sbin").mkdir(parents=True)
            for name in ("platform-reviewed-apply", "platform-tofu", "platform-customer-gateway"):
                data = (FILES / name).read_bytes()
                (selected / name).write_bytes(data)
                (tools / "sbin" / name).write_bytes(data)
            mint = FILES.parents[3] / "scripts/cloudflare/mint-token"
            (dest / "scripts/cloudflare").mkdir(parents=True)
            (dest / "scripts/cloudflare/mint-token").write_bytes(mint.read_bytes())
            (tools / "sbin/mint-token").write_bytes(mint.read_bytes())
            gateway = {"c0test": {"account": "c0test", "host": "prod-gw-c0test-01",
                                  "ssh_hostname": ra.C0TEST_SSH, "linode_id": ra.C0TEST_OLD_ID,
                                  "public_ips": ["45.76.10.7", "2001:19f0:5801::7"]}}
            calls, effects, plans = [], [], [self.fixture(), self.fixture(), self.fixture(after=True)]
            def boundary(dest, stack, *args, **options):
                self.assertEqual(stack, "tofu/customers")
                calls.append(args)
                result = json.dumps(plans.pop(0)) if args[0] == "show" else json.dumps(gateway) if args[0] == "output" else ""
                return subprocess.CompletedProcess([], 0, stdout=result)
            customer = types.SimpleNamespace(
                backup_keys=lambda box: effects.append("backup-key-read"),
                customer_backup=lambda box, initialize: effects.append("recovery-read"))
            source = types.SimpleNamespace(load=lambda name, path: customer,
                                           record=lambda *args: effects.append("floor"))
            with (
                patch.object(ra, "TOOLS", str(tools)),
                patch.object(ra, "TOFU", str(tools / "sbin/platform-tofu")),
                patch.object(ra, "RS", source),
                patch.object(ra, "SOURCE_SHA", SHA, create=True),
                patch.object(ra, "C0TEST_RECEIPT", str(dest / "receipt.json")),
                patch.object(ra, "c0test_pin", return_value=["old-public-pin"]),
                patch.object(ra, "tofu", side_effect=boundary),
                patch.object(ra, "c0test_receipt", side_effect=lambda *a, **kw: effects.append("receipt")),
                patch.object(ra, "c0test_first_boot", side_effect=lambda *a: effects.append("first-boot")),
                patch.object(ra, "c0test_backup_rebind", side_effect=lambda *a, **kw: effects.append("rebind")),
                patch.object(ra, "c0test_outputs", side_effect=lambda *a, **kw: effects.append("outputs")),
            ):
                self.assertEqual(ra.c0test_rebuild(str(dest), preview=preview), 0)
            selected_plans = [call for call in calls if call[0] == "plan"]
            self.assertIn("-replace=" + ra.C0TEST_HOST, selected_plans[0])
            self.assertIn("-target=" + ra.C0TEST_HOST, selected_plans[0])
            if preview:
                self.assertEqual(effects, ["backup-key-read", "recovery-read", "outputs"])
                self.assertFalse(any(call[0] == "apply" for call in calls))
            else:
                self.assertEqual(sum(call[0] == "apply" for call in calls), 1)
                self.assertIn(("apply", "-input=false", "-no-color", "reviewed.tfplan"), calls)
                self.assertNotIn("-replace=" + ra.C0TEST_HOST, selected_plans[-1])
                self.assertEqual(effects[-1], "first-boot")
                self.assertEqual(effects.count("rebind"), 2)
                self.assertLess(effects.index("rebind"), effects.index("floor"))

    def output_fixture(self, *, changed=True):
        old = {"c0test": {"account": "c0test", "host": "prod-gw-c0test-01",
                           "ssh_hostname": ra.C0TEST_SSH, "linode_id": ra.C0TEST_OLD_ID,
                           "public_ips": ["45.76.10.7", "2001:19f0:5801::7"], "tunnel_id": "keep"},
               "other": {"unchanged": True}}
        new = copy.deepcopy(old)
        if changed:
            new["c0test"].update(linode_id="220000001", public_ips=["45.76.10.8", "2001:19f0:5801::8"])
        host = self.fixture(after=changed)["resource_changes"][0]["change"]["before"]
        plan = {"resource_changes": [], "resource_drift": [],
                "prior_state": {"values": {"root_module": {"child_modules": [{"resources": [
                    {"address": ra.C0TEST_HOST, "mode": "managed", "values": host},
                    {"address": 'module.gateway["c0test"].module.edge.tunnel', "mode": "managed",
                     "values": {"id": "keep"}},
                ]}]}}}, "output_changes": {
                    "gateways": {"actions": ["update"] if changed else ["no-op"],
                                 "before": old, "after": new, "after_unknown": False,
                                 "before_sensitive": False, "after_sensitive": False},
                    "host_secrets": {"actions": ["no-op"], "before": "synthetic", "after": "synthetic",
                                     "before_sensitive": True, "after_sensitive": True}}}
        return plan, old, new

    def test_refresh_only_repairs_stale_output_with_untargeted_edge_dependencies(self):
        plan, old, new = self.output_fixture()
        self.assertTrue(ra.c0test_output_check(plan, old, new))
        steady, _, _ = self.output_fixture(changed=False)
        steady["prior_state"] = copy.deepcopy(plan["prior_state"])
        steady["output_changes"]["gateways"].update(before=new, after=new)
        calls, shown = [], [plan, steady]
        def boundary(dest, stack, *args, **kw):
            calls.append(args)
            result = json.dumps(shown.pop(0)) if args[0] == "show" else json.dumps(new) if args[0] == "output" else ""
            return subprocess.CompletedProcess([], 0, stdout=result)
        with patch.object(ra, "tofu", side_effect=boundary):
            ra.c0test_outputs("unused", old, new, apply=True)
        self.assertEqual(sum(call[0] == "apply" for call in calls), 1)
        self.assertEqual(sum(call[0] == "plan" for call in calls), 2)
        for call in calls:
            if call[0] == "plan":
                self.assertIn("-refresh-only", call)
                self.assertFalse(any(arg.startswith("-target") for arg in call))

    def test_output_refresh_rejects_resource_drift_and_unrelated_changes(self):
        plan, old, new = self.output_fixture()
        bads = []
        for field, value in (("resource_drift", [{"address": "edge", "change": {"actions": ["update"]}}]),
                             ("resource_changes", [row("unrelated", ["update"])]),
                             ("checks", [{"status": "unknown"}]), ("errored", True)):
            bad = copy.deepcopy(plan)
            bad[field] = value
            bads.append(bad)
        for field, value in (("tunnel_id", "other"), ("public_ips", ["45.76.10.7"]), ("linode_id", ra.C0TEST_OLD_ID)):
            bad = copy.deepcopy(plan)
            bad["output_changes"]["gateways"]["after"]["c0test"][field] = value
            bads.append(bad)
        bad = copy.deepcopy(plan)
        bad["output_changes"]["host_secrets"]["after_sensitive"] = False
        bads.append(bad)
        bad = copy.deepcopy(plan)
        bad["prior_state"]["values"]["root_module"]["child_modules"][0]["resources"][0]["values"]["id"] = ra.C0TEST_OLD_ID
        bads.append(bad)
        for index, bad in enumerate(bads):
            with self.subTest(index=index), self.assertRaises(ra.Refused):
                ra.c0test_output_check(bad, old, new)

    def test_output_refresh_names_drift_without_provider_values(self):
        plan, old, new = self.output_fixture()
        plan.update(errored=True, deferred_changes=[{"detail": "private-deferred"}],
                    resource_drift=[{"address": "cloudflare_dns_record.other", "change": {
                        "before": {"content": "private-before"}, "after": {"content": "private-after"}}},
                        {"address": "private\naddress", "change": {"before": {"bad\nkey": 1}, "after": {"bad\nkey": 2}}}])
        with self.assertRaises(ra.Refused) as error:
            ra.c0test_output_check(plan, old, new)
        self.assertIn("errored; deferred_changes; resource_drift (cloudflare_dns_record.other; fields: content)", str(error.exception))
        self.assertIn("resource_drift (unnamed; fields: unknown)", str(error.exception))
        self.assertNotIn("private", str(error.exception))
        self.assertNotIn("bad", str(error.exception))

    def test_output_refresh_handles_malformed_drift_diagnostics(self):
        for drift in ({"address": "private"}, True, [{"change": ["private"]}]):
            with self.subTest(drift=drift):
                plan, old, new = self.output_fixture()
                plan["resource_drift"] = drift
                with self.assertRaises(ra.Refused) as error:
                    ra.c0test_output_check(plan, old, new)
                self.assertIn("resource_drift", str(error.exception))
                self.assertNotIn("private", str(error.exception))

    def test_first_boot_success_failure_and_timeout_never_reset_twice(self):
        for mode in ("success", "identity", "cloud-init", "timeout"):
            calls, phases, pins = [], [], ["old-pin"]
            expected = {"hostname": "prod-gw-c0test-01", "provider_id": "220000001", "cloud_init": "done",
                        "metadata_guard": "active", "tunnel": "active", "ssh": "checked"}
            def run(args, **kw):
                calls.append((args, kw))
                if args[:2] == [ra.TOFU, "c0test-health-inputs"]:
                    result = {"account": "c0test", "ssh_hostname": ra.C0TEST_SSH}
                elif args[0] == "/usr/bin/ssh-keygen":
                    pins.clear()
                    return subprocess.CompletedProcess(args, 0, stdout=b"")
                elif args[-1] == "true":
                    if mode == "timeout":
                        raise subprocess.TimeoutExpired(args, 25)
                    pins.append("new-pin")
                    return subprocess.CompletedProcess(args, 0, stdout=b"")
                else:
                    self.assertIn("StrictHostKeyChecking=yes", args)
                    self.assertIn("cloud-init", kw["input"].decode())
                    result = dict(expected, provider_id="wrong") if mode == "identity" else expected
                    return subprocess.CompletedProcess(args, 1 if mode == "cloud-init" else 0,
                                                       stdout=json.dumps(result).encode())
                return subprocess.CompletedProcess(args, 0, stdout=json.dumps(result).encode())
            source = types.SimpleNamespace(PATH="/usr/bin:/bin")
            customer = types.SimpleNamespace(ssh_env=lambda route, env: env)
            with self.subTest(mode=mode), patch.object(ra, "RS", source), \
                    patch.object(ra, "STATE_LOCK", 9, create=True), \
                    patch.object(ra, "c0test_pin", side_effect=lambda: list(pins)), \
                    patch.object(ra, "c0test_receipt", side_effect=lambda receipt: phases.append(receipt["phase"])), \
                    patch.object(ra.subprocess, "run", side_effect=run), \
                    patch.object(ra.time, "monotonic", side_effect=[0, 301]):
                if mode == "success":
                    ra.c0test_first_boot("unused", "220000001", ["old-pin"], {}, customer)
                    self.assertEqual(phases[-1], "first-boot-verified")
                else:
                    with self.assertRaises(ra.Refused):
                        ra.c0test_first_boot("unused", "220000001", ["old-pin"], {}, customer)
            self.assertEqual(sum(args[0] == "/usr/bin/ssh-keygen" for args, kw in calls), 1)
            for args, kw in calls:
                if args[0] == "/usr/bin/ssh":
                    self.assertIn("ControlMaster=no", args)
                    self.assertIn("ControlPath=none", args)

    def test_shared_lock_fd_is_verified_without_reacquiring_it(self):
        text = (FILES / "platform-tofu").read_text()
        fn = text[text.index("\nlock() {") + 1:text.index("# After init, never before")]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "customers.lock"
            with path.open("w") as held:
                __import__("fcntl").flock(held, __import__("fcntl").LOCK_EX)
                script = ('die() { exit 7; }; root_dir() { :; }; role_shared() { :; }; '
                          'no_apply_running() { :; }; ' + fn + 'lock customers')
                env = dict(os.environ, LOCK_DIR=directory, workspace="",
                           PLATFORM_TOFU_JOB="reviewed-apply", PLATFORM_TOFU_STATE_LOCK=str(held.fileno()))
                good = subprocess.run(["bash", "-c", script], env=env, pass_fds=(held.fileno(),), timeout=5)
                self.assertEqual(good.returncode, 0)
                env["LOCK_DIR"] = directory + "/wrong"
                bad = subprocess.run(["bash", "-c", script], env=env, pass_fds=(held.fileno(),), timeout=5)
                self.assertEqual(bad.returncode, 7)

    def test_raw_gate_admits_only_the_fixed_target_and_default_state(self):
        text = (FILES / "platform-tofu").read_text()
        fn = text.split("# >>> reviewed-apply-args\n")[1].split("# <<< reviewed-apply-args")[0]
        target = "-target=" + ra.C0TEST_HOST
        replace = "-replace=" + ra.C0TEST_HOST
        args = ["plan", "-input=false", "-no-color", replace, target, "-out=reviewed.tfplan"]
        for stack, workspace, tail, wanted in (
            ("tofu/customers", "", args, 0),
            ("tofu/customers", "", [x for x in args if x != replace], 0),
            ("tofu/customers", "box-c0test", args, 1),
            ("tofu/grafana", "", args, 1),
            ("tofu/customers", "", args + ["-refresh=false"], 1),
            ("tofu/customers", "", [x.replace("c0test", REEF_BOX) for x in args], 1),
        ):
            result = subprocess.run(["bash", "-c", fn + 'reviewed_apply_args "$@"', "test", stack, *tail],
                                    env=dict(os.environ, workspace=workspace), timeout=5)
            with self.subTest(stack=stack, workspace=workspace, tail=tail):
                self.assertEqual(result.returncode, wanted)

    def test_pin_change_never_removes_any_key(self):
        source = types.SimpleNamespace(PATH="/usr/bin:/bin")
        with patch.object(ra, "RS", source), patch.object(ra, "c0test_pin", return_value=["different-pin"]):
            with patch.object(ra.subprocess, "run") as run, self.assertRaisesRegex(ra.Refused, "pin changed"):
                ra.c0test_first_boot("unused", "220000001", ["old-pin"], {}, None)
            run.assert_not_called()

    def test_wire_is_arc_only_and_apply_requires_exact_go(self):
        oc = load("rebuild_operator", FILES / "platform-operator-command")
        for mode in ("c0test-rebuild-plan", "c0test-rebuild"):
            rows = oc.route(f"{mode} {SHA}")
            self.assertEqual(rows, [("/usr/local/sbin/platform-reviewed-apply", mode, SHA)])
            self.assertEqual(oc.lane_key(rows), "reviewed-apply." + mode)
            self.assertEqual(oc.needs_go(rows), mode == "c0test-rebuild")
            self.assertTrue(oc.admitted(rows, "arc-operator"))
            for account in ("aegis-operator", "roboforge-operator"):
                self.assertFalse(oc.admitted(rows, account))
        for text in ("c0test-rebuild main", f"c0test-rebuild {SHA} extra", f"{REEF_BOX}-rebuild {SHA}"):
            with self.assertRaises(ValueError):
                oc.route(text)


class Console2766(unittest.TestCase):
    def setUp(self):
        self.direct = load("console_direct", FILES / "platform-role-direct")
        self.provider = load("console_provider", FILES / "platform-ordinary-provider")
        self.account = ra.WARP_ACCOUNT
        self.sha = SHA
        self.hash = self.direct.CONSOLE_WORKER
        self.old = [{"name": name, "account": TEAM_BOX} for name in (REHEARSAL_BOX, "b12345")]
        self.manifest = "04e6b84ba82d4ef3517614205af5d5b64b2ca7190675b15f72f920e5e50f2882"
        def listing(rows):
            return dict(account_id=self.account, namespace_id="kv", id="id", key_name="claws",
                        value=json.dumps(rows, separators=(",", ":")))
        worker = dict(account_id=self.account, script_name="arcforge-console", content_sha256="a7ce8f73ef4a3cb13ea8e5d6a03d11931f0aafa202a0d5290e9eceeafe2a199d",
                      content_file="bundle/dist-worker/index.js",
                      assets=dict(directory="bundle/dist", asset_manifest_sha256=self.manifest),
                      bindings=[dict(name="CLAWS", namespace_id="kv", type="kv_namespace"),
                                dict(name="CHECKOUT_DB", id="orders", type="d1")] + [
                                    dict(type="secret_text", name=name, text="fixture")
                                    for name in ("STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET")])
        worker["bindings"].append(dict(name="CONSOLE_PG_ADMIN", type="hyperdrive", id="admin"))
        worker["bindings"].extend(dict(name=f"FIXTURE_{i}", type="plain_text", text="on") for i in range(34))
        db = dict(id="orders", account_id=self.account, name="arcforge-console-orders")
        def resource(address, old, new):
            return dict(address=address, type=address.split(".")[0], mode="managed",
                        change=dict(before=old, after=copy.deepcopy(new),
                                    actions=["update" if old != new else "no-op"]))
        self.kv = resource(ra.CONSOLE_LISTING_KV, listing(self.old), listing(self.old))
        self.worker = resource('cloudflare_workers_script.console["console"]', worker,
                               dict(worker, content_sha256=self.hash))
        self.db = resource("cloudflare_d1_database.orders[0]", db, db)
        self.worker["change"]["after"]["assets"]["asset_manifest_sha256"] = "aa0973df04817da65bb546154eb52d4f2b9f4abc8c960d4c33cc63ab9bb9152f"
        self.plan = plan(self.kv, self.worker, self.db)
        self.plan["variables"] = {"staff_preview_api": {"value": False}}

    def test_staff_and_support_stay_off(self):
        for setting in (None, True, 0, "false"):
            bad = copy.deepcopy(self.plan)
            bad["variables"]["staff_preview_api"]["value"] = setting
            with self.assertRaises(ra.Refused):
                ra.console_2766_plan(bad)
        for name in ("STAFF_PREVIEW_ACCESS_AUD", "STAFF_PREVIEW_CLIENT_ID", "SUPPORT_FILES", "SUPPORT_FILE_SCANNER"):
            bad = copy.deepcopy(self.plan)
            for side in ("before", "after"):
                bad["resource_changes"][1]["change"][side]["bindings"][-1]["name"] = name
            with self.assertRaises(ra.Refused):
                ra.console_2766_plan(bad)

    def test_no_sandbox_even_if_already_bound(self):
        for name in ("SANDBOX_ORDER", "SANDBOX_CHECKOUT_KEY", "SANDBOX_WEBHOOK_SECRET"):
            with self.subTest(name=name):
                bad = copy.deepcopy(self.plan)
                change = bad["resource_changes"][1]["change"]
                for side in ("before", "after"):
                    change[side]["bindings"].append(dict(name=name, type="plain_text" if name == "SANDBOX_ORDER" else "secret_text", text="fixture"))
                with self.assertRaises(ra.Refused):
                    ra.console_2766_plan(bad)

    def test_private_comparison(self):
        ra.console_2766_plan(self.plan)
        for mutate in (
            lambda a: a[1]["change"]["before"].update(content_sha256="a"*64),
            lambda a: a[1]["change"]["before"]["assets"].update(asset_manifest_sha256="b"*64),
            lambda a: a[1]["change"]["before"].pop("content_sha256"),
            lambda a: a[1]["change"]["before"].update(content_sha256=None),
            lambda a: a[1]["change"]["before"]["assets"].pop("asset_manifest_sha256"),
            lambda a: a[1]["change"]["before"]["assets"].update(asset_manifest_sha256=None),
            lambda a: a[1]["change"]["before"]["assets"].update(asset_manifest_sha256="bad"),
            lambda a: a[1]["change"]["after"]["assets"].pop("asset_manifest_sha256"),
            lambda a: a[1]["change"]["after"]["assets"].update(asset_manifest_sha256="wrong"),
            lambda a: a[1]["change"].update(actions=["no-op"]),
            lambda a: a[1]["change"].update(after_unknown={"assets": {"asset_manifest_sha256": True}}),
            lambda a: a[1]["change"]["before"].update(content_sha256=self.hash),
            lambda a: a[1]["change"]["after"]["bindings"].pop(),
            lambda a: a[1]["change"]["after"]["bindings"][2].update(text="different"),
            lambda a: a[1]["change"].update(after_unknown={"bindings": True}),
            lambda a: a[1]["change"]["after"].update(content_sha256="other"),
            lambda a: a[0]["change"]["after"].update(value=json.dumps(self.old)),
            lambda a: a[0]["change"].update(actions=["update"]),
            lambda a: (a[0]["change"].update(actions=["update"]),
                       a[0]["change"]["after"].update(value=json.dumps(self.old[1:], separators=(",", ":")))),
            lambda a: a[2]["change"]["after"].update(id="other"),
            lambda a: a.append(row("unrelated", ["update"])),
            lambda a: a[1].update(previous_address="other"),
        ):
            bad = copy.deepcopy(self.plan)
            mutate(bad["resource_changes"])
            with self.assertRaises(ra.Refused):
                ra.console_2766_plan(bad)
        for side in ("before", "after"):
            self.worker["change"][side]["bindings"].append(dict(name="BILLING_SHADOW"))
        with self.assertRaises(ra.Refused):
            ra.console_2766_plan(self.plan)

    def test_only_refreshed_d1_statistics_are_allowed(self):
        for field in ("file_size", "num_tables"):
            plan = copy.deepcopy(self.plan)
            db = plan["resource_changes"][2]
            for side in ("before", "after"):
                db["change"][side][field] = 123
            row = copy.deepcopy(db)
            row["change"]["actions"] = ["update"]
            row["change"]["before"][field] = 100
            plan["resource_drift"] = [row]
            self.assertEqual(ra.console_2766_plan(plan), (field,))
            for change in (
                lambda r: r.update(previous_address="other"),
                lambda r: r.update(mode="data"),
                lambda r: r["change"].update(after_unknown={"id": True}),
                lambda r: r["change"].update(importing={}),
                lambda r: r["change"]["before"].update(name="other"),
                lambda r: r["change"]["before"].update(id="other"),
                lambda r: r["change"]["before"].update(read_replication={}),
                lambda r: r["change"]["after"].update({field: 124}),
                lambda r: r["change"]["before"].update({field: False}),
                lambda r: r["change"]["before"].update({field: -1}),
                lambda r: r["change"]["before"].update({field: None}),
            ):
                bad = copy.deepcopy(plan)
                change(bad["resource_drift"][0])
                with self.assertRaises(ra.Refused):
                    ra.console_2766_plan(bad)
            for extra in (row, dict(row, address="other")):
                with self.assertRaises(ra.Refused):
                    ra.console_2766_plan(dict(plan, resource_drift=[row, extra]))
            db["change"]["actions"] = ["update"]
            with self.assertRaises(ra.Refused):
                ra.console_2766_plan(plan)

    def test_private_refusal_labels(self):
        shell = (FILES / "platform-tofu").read_text()
        compare = shell[shell.index("console_2766_compare() {"):shell.index("\napply() {")]
        def check(raw, label=None, root=FILES):
            result = subprocess.run(["bash", "-c", compare + '\nTOOLS="$1"; console_2766_compare', "bash",
                                     str(root.parent)], input=raw, text=True, capture_output=True)
            self.assertEqual(result.stdout, "")
            self.assertEqual(result.returncode, int(label is not None))
            self.assertEqual(result.stderr, "" if label is None else
                             f"private Console comparison refused [{label}]; reconcile before apply\n")

        with tempfile.TemporaryDirectory() as tmp:
            shelf = Path(tmp) / "sbin"
            shelf.mkdir()
            check("private", "loader", shelf)
            (shelf / "platform-reviewed-apply").symlink_to((FILES / "platform-reviewed-apply").resolve())
            check("private", "input", shelf)
            check(json.dumps(self.plan), None, shelf)
            for name in ("CREDITS_MODE", "CREDIT_PACKS", "METRONOME_CONFIG", "METRONOME_API_KEY"):
                for sides in (("before", "after"), ("after",), ("before",)):
                    bad = copy.deepcopy(self.plan)
                    for side in sides:
                        bad["resource_changes"][1]["change"][side]["bindings"].append(
                            dict(name=name, type="secret_text", text="private"))
                    check(json.dumps(bad), "bindings" if len(sides) == 2 else "binding-change", shelf)
            for name in ("STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET"):
                for mutation in ("missing", "empty", "wrong-type"):
                    bad = copy.deepcopy(self.plan)
                    for side in ("before", "after"):
                        bindings = bad["resource_changes"][1]["change"][side]["bindings"]
                        item = next(b for b in bindings if b["name"] == name)
                        if mutation == "missing":
                            bindings.remove(item)
                        elif mutation == "empty":
                            item["text"] = ""
                        else:
                            item["type"] = "plain_text"
                    check(json.dumps(bad), "bindings", shelf)
            for label, change in (
                ("prior-ui", lambda b: b["before"]["assets"].update(asset_manifest_sha256="private")),
                ("prior-worker", lambda b: b["before"].update(content_sha256="private")),
                ("desired-worker", lambda b: b["after"].update(content_sha256="private")),
                ("binding-change", lambda b: b["after"]["bindings"][-1].update(text="private")),
                ("worker-unknown", lambda b: b.update(after_unknown={"private": True})),
                ("structure", lambda b: b.pop("actions")),
            ):
                bad = copy.deepcopy(self.plan)
                change(bad["resource_changes"][1]["change"])
                check(json.dumps(bad), label, shelf)

    def test_fixed_selector_outside_tool_shelf(self):
        role = FILES.parent
        fixed = "/usr/local/libexec/platform-runner/platform-operator-command"
        self.assertIn("platform_libexec_dir: " + str(Path(fixed).parent),
                      (role / "defaults/main.yml").read_text())
        self.assertIn('dest: "{{ platform_libexec_dir }}/platform-operator-command"',
                      (role / "tasks/scripts.yml").read_text())
        shell = (FILES / "platform-tofu").read_text()
        receipt = shell[shell.index("console_2766_receipt() {"):shell.index("console_2766_compare() {")]
        branch = shell[shell.index('  elif [ "$stack" = tofu/console ] &&\n'):]
        check = branch[:branch.index("    tofu plan")]
        self.assertIn('[ "$(sha256sum <bundle/dist-worker/index.js)" = "' + self.hash + '  -" ]', check)
        for name in ("platform-role-direct", "platform-role-self"):
            self.assertIn('trusted "$TOOLS/sbin/' + name + '"', check)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shelf = root / "opt/platform-tools/releases" / ("f" * 40)
            (shelf / "sbin").mkdir(parents=True)
            selector = root / fixed.lstrip("/")
            selector.parent.mkdir(parents=True)
            selector.write_bytes((FILES / "platform-operator-command").read_bytes())
            (shelf / "sbin/platform-role-self").write_bytes((FILES / "platform-role-self").read_bytes())
            # Retain the real journal loader. Stand in for root custody and the live ledger only.
            direct = (FILES / "platform-role-direct").read_text()
            self.assertIn(fixed, direct)
            (shelf / "sbin/platform-role-direct").write_text(direct + """
def trusted_file(path):
    assert path == %r
    return Path(%r)
def private_journal(path, trusted):
    assert path.parent.name == "samuel-direct-console-release"
def console_2766_receipt(journals, action, digest, status, sha):
    assert callable(journals.journal_entries) and callable(journals.journal_append)
    print(action, digest, status, sha)
""" % (fixed, str(selector)))
            script = receipt + 'console_2766_receipt review fixture 0 commit\n'
            def invoke():
                return subprocess.run(["bash", "-ec", script], capture_output=True, text=True,
                                      env={"TOOLS": str(shelf), "PATH": os.environ["PATH"]})
            result = invoke()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "review fixture 0 commit")
            misplaced = shelf / "libexec/platform-runner/platform-operator-command"
            misplaced.parent.mkdir(parents=True)
            selector.rename(misplaced)
            self.assertNotEqual(invoke().returncode, 0)

    def test_publication_guard_requires_active_commit_and_excludes_writer(self):
        shell = (FILES / "platform-tofu").read_text()
        guard = shell[shell.index("console_2766_active() {"):shell.index("console_2766_receipt() {")]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sbin").mkdir()
            (root / "sbin/platform-role-self").write_text(
                "class installed_source:\n    def selected(self): return 'active'\n")
            script = guard + """
die() { exit 1; }
LOCK_DIR="$1"; TOOLS="$1"
console_2766_active "$2"
if flock -xn "$1/gateway-tools.lock" true; then exit 2; fi
exit 0
"""
            for requested, result in (("retained", 1), ("active", 0)):
                self.assertEqual(subprocess.run(["bash", "-c", script, "bash", tmp, requested]).returncode, result)

            original = "8b65491560ea8354372433e2e0e051b5222f0ac4"
            fixture = """
class installed_source:
    def selected(self): return 'active'
    def snapshot(self, sha): return sha
    def verify_install(self, root, sha): return __file__.rsplit('/sbin/',1)[0]
    def manifest(self, root, immutable):
        files = { 'ansible/roles/gateway-runner/'+k: ['file',True,root] for k in
          ['files/platform-reviewed-apply','files/platform-tofu','tests/test-platform-reviewed-apply.py'] }
        files['customers/fixture'] = ['file',False,'same']
        return files
"""
            for source, result in ((fixture, 0), (fixture.replace("'same'", "root"), 1),
                                   (fixture.replace("True,root", "root=='active',root"), 1),
                                   (fixture.replace("return __file__", "return 'wrong'"), 1)):
                (root / "sbin/platform-role-self").write_text(source)
                self.assertEqual(subprocess.run(["bash", "-c", script, "bash", tmp, original]).returncode, result)

    def test_native_scope_and_journal(self):
        argv = ["apply", "tofu/console", self.sha]
        self.assertEqual(self.provider.CONSOLE_WORKER, self.direct.CONSOLE_WORKER)
        with tempfile.TemporaryDirectory() as source:
            worker = Path(source, "tofu/console/bundle/dist-worker/index.js")
            self.assertFalse(self.provider.console_release(argv, source))
            worker.parent.mkdir(parents=True)
            worker.write_bytes(b"development Worker")
            self.assertFalse(self.provider.console_release(argv, source))
            worker.write_bytes(b"reviewed Worker")
            with patch.object(self.provider, "CONSOLE_WORKER", hashlib.sha256(b"reviewed Worker").hexdigest()):
                self.assertTrue(self.provider.console_release(argv, source))
                self.assertFalse(self.provider.console_release(["apply", "tofu/github", self.sha], source))
        self.assertTrue(self.provider.console_apply(argv))
        for bad in (argv + ["extra"], argv[:2] + [SHA[:12]], ["apply", "tofu/github", self.sha]):
            self.assertFalse(self.provider.console_apply(bad))
        base = dict(journal=self.direct.CONSOLE_ORDER, source=self.sha, target="tofu/console")
        job = dict(base, job="console-2766-plan", caller="samuel", command="platform-tofu plan tofu/console")
        earlier = dict(journal="console-2688-release", job="console-2688-apply")
        entries = [dict(earlier, event="start"), dict(earlier, event="end", exit=0)]
        journals = types.SimpleNamespace(journal_file=lambda _: None, journal_entries=lambda *a, **kw: entries,
                                         journal_append=lambda _, value, durable: entries.append(value))
        def call(action, digest="a"*64, status="0", sha=self.sha):
            self.direct.console_2766_receipt(journals, action, digest, status, sha)
        with patch.object(self.direct, "private_journal"):
            with self.assertRaises(ValueError):
                call("start")
            entries.extend([dict(base, event="open", order="https://github.com/arcforgelabs/platform/issues/2766"),
                            dict(job, event="start"), dict(job, event="end", exit=0, provider_exit=0,
                            tail=["add=0 change=1 destroy=0", "resources=cloudflare_workers_script.console"])])
            call("review")
            # Another commit cannot use this order, and an unfinished earlier order blocks it.
            with self.assertRaises(ValueError):
                call("review", sha="b"*40)
            unfinished = entries.pop(1)
            with self.assertRaises(ValueError):
                call("review")
            entries.insert(1, unfinished)
            call("start")
            with self.assertRaises(ValueError):
                call("start")
            with self.assertRaises(ValueError):
                call("end", "b"*64)
            call("end", status="1")
            self.assertEqual(entries[-1]["exit"], 1)
            with self.assertRaises(ValueError):
                call("review")


class Console3045(unittest.TestCase):
    def setUp(self):
        Console2766.setUp(self)
        self.plan.update(checks=[dict(status="pass")])
        self.old[1]["name"] = REEF_BOX
        rows = self.old + [dict(name="bvmb6e"), dict(name="brtnrg")]
        self.plan["variables"]["console_listing_preserve"] = dict(value=rows)
        inventory = json.dumps(rows)
        for side in ("before", "after"):
            self.kv["change"][side]["value"] = inventory
            self.worker["change"][side]["bindings"].extend(
                dict(name=f"EXTRA_{i}", type="plain_text", text="on") for i in range(6))
            self.worker["change"][side]["bindings"][-1] = dict(
                name="STRIPE_TAX", type="plain_text", text="automatic")
        old, new = (self.worker["change"][k] for k in ("before", "after"))
        old["content_sha256"] = "73b1be93f0a8b4ef31140eb451bed6a4c76e340c2623cd6bb0d8357bfe976a33"
        old["assets"]["asset_manifest_sha256"] = "c43b81057c21c7dadfd47105aff94dc78b2ac00ba93e96e85bfb6bf90a969873"
        new["content_sha256"] = ra.CONSOLE_3045_WORKER
        new["assets"]["asset_manifest_sha256"] = "448f5c258f43f9f001c8d95d6931e1f05159641abdc9603f70ea9174430e9b6c"

    def test_only_exact_artifacts(self):
        ra.console_3045_plan(self.plan)
        with self.assertRaises(ra.Refused):
            ra.console_2766_plan(self.plan)
        for side in ("before", "after"):
            worker = self.worker["change"][side]
            for obj, key in ((worker, "content_sha256"), (worker["assets"], "asset_manifest_sha256")):
                with patch.dict(obj, {key: "0" * 64}), self.assertRaises(ra.Refused):
                    ra.console_3045_plan(self.plan)
        self.db["change"]["actions"] = ["delete"]
        with self.assertRaises(ra.Refused):
            ra.console_3045_plan(self.plan)

    def test_live_metadata_comparison(self):
        console = load("console_reader", FILES / "platform-console")
        bindings = ra.console_3045_plan(self.plan)
        versions = ["358015f8-7204-4e71-bf7e-59e0b6804c25", "0c698925-84d4-433b-97d6-9e7a883d4972"]
        deployments = [dict(id=v, versions=[dict(version_id=v, percentage=100)]) for v in versions]
        live = copy.deepcopy(bindings)
        def get(account, token, path):
            if path == "deployments":
                return dict(deployments=deployments)
            return dict(id=path.split("/")[-1], resources=dict(bindings=live))
        fields = console.binding_summary(versions[0], get(None, None, "versions/" + versions[0]))["bindings"]
        digest = hashlib.sha256(json.dumps(fields, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        history = list(range(54))
        console.history_manifest = lambda _: ("account", history)
        console.console_plan_token = lambda: None
        console.worker_get = get
        console.read_d1_history = lambda account, database: history[:]
        with patch.object(self.direct, "CONSOLE_3045_BINDINGS", digest):
            def check():
                self.direct.console_3045_evidence(console, ".", bindings)
            check()
            rows = self.plan["variables"]["console_listing_preserve"]["value"]
            report = self.direct.console_3045_review_evidence(
                ra, console, ".", self.plan, rows, "a"*64, "b"*64)
            self.assertEqual(report["unchanged_bindings"], 45)
            self.assertEqual(report["unchanged_registrations"], 4)
            self.assertEqual(report["after"]["worker"], ra.CONSOLE_3045_WORKER)
            for private in ("STRIPE_SECRET_KEY", "brtnrg", "CHECKOUT_DB", "namespace_id"):
                self.assertNotIn(private, json.dumps(report))
            with patch.dict(live[0], namespace_id="changed"), self.assertRaises(ValueError):
                check()
            with patch.dict(deployments[0]["versions"][0], version_id=versions[1]), self.assertRaises(ValueError):
                check()
            history.pop()
            with self.assertRaises(ValueError):
                check()

    def test_strict_full_plan(self):
        for changed in (dict(checks=[]), dict(checks=[dict(status="unknown")]),
                        dict(complete=False), dict(applyable=False), dict(resource_drift=[dict(address="x")])):
            with self.assertRaises(ra.Refused):
                ra.console_3045_plan(dict(self.plan, **changed))

    def test_project_only_the_observed_omission(self):
        var = self.plan["variables"]["console_listing_preserve"]
        old, var["value"] = var["value"], []
        body = self.kv["change"]
        body["actions"] = ["update"]
        body["after"]["value"] = json.dumps(old[:-1])
        self.assertEqual(ra.console_3045_inventory(self.plan), old)
        with self.assertRaises(ra.Refused):
            ra.console_3045_plan(self.plan)
        for desired in (old, old[1:], old[:-2], [dict(old[0], account="other"), *old[1:-1]]):
            body["after"]["value"] = json.dumps(desired)
            with self.assertRaises(ra.Refused):
                ra.console_3045_inventory(self.plan)

    def test_preserves_inventory(self):
        for side in ("before", "after"):
            self.kv["change"][side]["value"] = json.dumps(self.old)
            with self.assertRaises(ra.Refused):
                ra.console_3045_plan(self.plan)

    def test_no_billing_or_pilot(self):
        for name in ("CREDITS_MODE", "METRONOME_CONFIG", "PAYG_TEST_MODE", "TARGET2", "DEV_CREDIT"):
            for side in ("after", "before"):
                self.worker["change"][side]["bindings"][-2]["name"] = name
                with self.assertRaises(ra.Refused):
                    ra.console_3045_plan(self.plan)

    def test_console_drift_labels_hide_instance_and_private_fields(self):
        resource = "cloudflare_zero_trust_tunnel_cloudflared.self_hosted"
        row = dict(address=resource + '["private"]', change=dict(
            before=dict(status="private", connections=[], id="unchanged"),
            after=dict(status="connected", connections=["private"], id="unchanged", private=None)))
        baseline = set(ra.console_3045_diagnostic(self.plan).split(","))
        self.plan["resource_drift"] = [row]
        self.assertEqual(",".join(sorted(set(ra.console_3045_diagnostic(self.plan).split(",")) - baseline)),
                         ",".join([resource + "/" + field for field in ("connections", "other-field", "status")]))
        with self.assertRaises(ra.Refused):
            ra.console_3045_plan(self.plan)
        row["address"] = "private"
        self.assertEqual(sorted(ra.console_drift_labels(row)), ["other/connections", "other/other-field", "other/status"])

    def test_registration_diagnostic_requires_matching_prior_refresh_and_proposal(self):
        body = self.kv["change"]
        prior = copy.deepcopy(body["before"])
        prior["value"] = json.dumps([r for r in json.loads(prior["value"]) if r["name"] != "brtnrg"])
        body.update(actions=["update"], after=copy.deepcopy(prior))
        self.plan["variables"]["console_listing_preserve"]["value"] = []
        drift = copy.deepcopy(self.kv)
        drift["change"].update(before=prior, after=copy.deepcopy(body["before"]))
        self.plan["resource_drift"] = [drift]
        self.assertIn("listing-refresh-confirmed", ra.console_3045_diagnostic(self.plan))
        with self.assertRaises(ra.Refused):
            ra.console_3045_inventory(self.plan)
        drift["change"]["after"]["id"] = "different"
        self.assertNotIn("listing-refresh-confirmed", ra.console_3045_diagnostic(self.plan))

    def test_inventory_diagnostics_never_render_private_data(self):
        rows = self.plan["variables"]["console_listing_preserve"].pop("value")
        self.plan["variables"]["console_listing_preserve"]["value"] = []
        body = self.kv["change"]
        body["actions"] = ["update"]
        body["after"]["value"] = json.dumps([rows[1], dict(rows[0], label="private"), rows[2]])
        self.plan["resource_drift"] = [dict(address=ra.CONSOLE_LISTING_KV, change=dict(
            before=dict(value=json.dumps(rows[:-1])), after=dict(value=json.dumps(rows)))), dict(address="private")]
        self.assertEqual(ra.console_3045_diagnostic(self.plan),
                         "listing-drift,listing-refresh-invalid,other-drift,record-label,record-order,registered-only")
        with self.assertRaises(ra.Refused):
            ra.console_3045_inventory(self.plan)
        shell = (FILES / "platform-tofu").read_text()
        fn = shell[shell.index("console_3045_inventory() {"):shell.index("console_3045_compare() {")]
        with tempfile.TemporaryDirectory() as d:
            Path(d, "sbin").symlink_to(FILES)
            for value in (json.dumps(self.plan), "invalid private data"):
                result = subprocess.run(["bash", "-c", fn + 'TOOLS="$1"; tmp="$1"; console_3045_inventory',
                                         "bash", d], input=value, text=True, capture_output=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("private", result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertFalse(Path(d, "console-listing.tfvars.json").exists())

    def test_attended_refresh_requires_no_planned_tunnel_or_listing_change(self):
        registrations = self.plan["variables"]["console_listing_preserve"]["value"]
        listing = copy.deepcopy(self.kv)
        listing["change"]["actions"] = ["update"]
        listing["change"]["before"]["value"] = json.dumps(registrations[:-1])
        kind = "cloudflare_zero_trust_tunnel_cloudflared"
        key = "733341ec-98c9-4c36-ac79-4647cdc659ef"
        old = dict(account_id=ra.WARP_ACCOUNT, id="tunnel", config_src="cloudflare",
                   name="self-hosted-" + key, status="inactive", connections=[])
        new = dict(old, status="healthy", connections=[{}], conns_active_at="now", conns_inactive_at=None)
        row = dict(address=f'{kind}.self_hosted["{key}"]', type=kind, index=key,
                   mode="managed", change=dict(actions=["update"], before=old, after=new))
        planned = dict(row, change=dict(actions=["no-op"], before=new, after=new))
        self.plan["resource_changes"].append(planned)
        self.plan["resource_drift"] = [listing, row]
        ra.console_3045_refresh_evidence(self.plan, registrations)
        original = copy.deepcopy(self.plan)
        self.assertEqual(len(ra.console_3045_review(self.plan, registrations)), 45)
        self.assertEqual(original, self.plan)
        for obj, change in ((listing["change"]["before"], dict(id="changed")),
                            (self.plan, dict(resource_drift=[listing, row, row])),
                            (self.worker["change"]["after"], dict(content_sha256="0"*64)),
                            (self.db["change"], dict(actions=["delete"])),
                            (row, dict(previous_address="moved"))):
            with patch.dict(obj, change), self.assertRaises(ra.Refused):
                ra.console_3045_review(self.plan, registrations)
        with self.assertRaises(ra.Refused):
            ra.console_3045_plan(self.plan)
        for obj, change in ((old, dict(id="other")), (old, dict(config_src="other")),
                            (old, dict(tunnel_secret="other")), (row, dict(index="other")),
                            (planned["change"], dict(actions=["update"])),
                            (planned["change"], dict(after_unknown={"id": True})),
                            (listing["change"]["before"], dict(value=json.dumps(registrations[:2])))):
            with patch.dict(obj, change), self.assertRaises(ra.Refused):
                ra.console_3045_refresh_evidence(self.plan, registrations)
        with self.assertRaises(ra.Refused):
            ra.console_3045_refresh_evidence(self.plan, registrations[:-1])

    def test_observation_scope(self):
        root = Path("/private")
        inputs = ["cac9c0a8ad33deddb6a87dcc2ca2f2970be07f9b60a55032be44146aabf2c185",
                  "fdec11007c93a9b958bf7a348544a83167d981bb91e58ce9e4971406869bb97e"]
        inventory = "4986b15a2a83599079a67f90a4048e448c2ec8b69581c86fa31f3ccb4b5156c3"
        for stack, mode in ((self.direct.CONSOLE_3045_TREE, "comparison"), (inventory, "inventory-only")):
            with patch.object(self.direct, "access_digest", side_effect=inputs + [stack]):
                self.assertEqual(self.direct.console_observation_mode(root), mode)
        for index in range(3):
            changed = inputs + [inventory]
            changed[index] = "0"*64
            with patch.object(self.direct, "access_digest", side_effect=changed), self.assertRaises(ValueError):
                self.direct.console_observation_mode(root)
        shell = (FILES / "platform-tofu").read_text()
        branch = shell.split('  elif [ "$console_3045" = 1 ]; then', 1)[1].split("  elif ", 1)[0]
        stop = branch.index('[ "$observation" = comparison ] || die')
        self.assertLess(branch.index("console_3045_inventory"), stop)
        self.assertLess(stop, branch.index("tofu plan -input=false -var-file"))

    def test_attended_input_binding(self):
        state = dict(serial=55, lineage="733341ec-98c9-4c36-ac79-4647cdc659ef", resources=[dict(value=1)])
        original = self.direct.console_3045_state(state)
        self.assertNotEqual(original, self.direct.console_3045_state(dict(state, resources=[dict(value=2)])))
        for bad in (dict(serial=56), dict(lineage=""), dict(resources=[]), dict(resources="invalid")):
            with self.assertRaises(ValueError):
                self.direct.console_3045_state(state | bad)
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(ValueError):
            self.direct.console_3045_inputs(Path(directory))

    def test_attended_record_requires_durable_readback(self):
        history = []
        def append(account, row, *, durable):
            self.assertTrue(durable)
            history.append(dict(row, at="2026-12-30T00:00:00Z"))
        journals = types.SimpleNamespace(journal_file=lambda account: None,
                                         journal_entries=lambda account, strict: list(history),
                                         journal_append=append)
        identity = dict(source=SHA, plan="a"*64, state="b"*64, generation=7,
                        pause="733341ec-98c9-4c36-ac79-4647cdc659ef")
        with patch.object(self.direct, "private_journal"), patch.object(self.direct, "console_3045_prior") as prior:
            self.direct.console_3045_record(journals, "open", **identity)
            prior.assert_called_once_with(journals)
            self.direct.console_3045_record(journals, "review", **identity)
            journals.journal_append = lambda *args, **kwargs: None
            with self.assertRaises(ValueError):
                self.direct.console_3045_record(journals, "start", approval="e"*64, **identity)
            self.assertEqual([r["event"] for r in history], ["open", "review"])

    def test_attended_receipt_consumption_and_hold(self):
        history = []
        identity = dict(source=SHA, plan="a"*64, state="b"*64, generation=7,
                        pause="733341ec-98c9-4c36-ac79-4647cdc659ef")
        def step(action, **fields):
            return self.direct.console_3045_transition(history, action, **(identity | fields))
        for event in ("open", "review"):
            history.append(step(event))
        for change in (dict(source="e"*40), dict(generation=8), dict(state="c"*64), dict(plan="d"*64)):
            with self.assertRaises(ValueError):
                step("start", approval="f"*64, **change)
        with self.assertRaises(ValueError):
            step("start")
        history.insert(0, dict(journal="prior", proof_sha256="f"*64))
        with self.assertRaises(ValueError):
            step("start", approval="f"*64)
        history.append(step("start", approval="e"*64))
        with self.assertRaises(ValueError):
            step("start", approval="a"*64)
        history.append(step("end", result=1))
        with self.assertRaises(ValueError):
            step("verify", result=0, observation="a"*64)
        history.pop()
        history.append(step("end", result=0))
        with self.assertRaises(ValueError):
            step("close")
        history.append(step("verify", result=1, observation="a"*64))
        with self.assertRaises(ValueError):
            step("close")
        history.pop()
        history.append(step("verify", result=0, observation="a"*64))
        history.append(step("close"))
        with self.assertRaises(ValueError):
            step("open")

    def test_no_activation_or_journal_write(self):
        shell = (FILES / "platform-tofu").read_text()
        branch = shell.split('  elif [ "$console_3045" = 1 ]; then', 1)[1].split("  elif ", 1)[0]
        self.assertIn("console_3045_compare", branch)
        self.assertTrue(branch.rstrip().endswith('die "Console #3045 comparison passed. Activation requires a separate native order."'))
        self.assertNotIn("apply_saved_plan", branch)
        entries = []
        journals = types.SimpleNamespace(journal_file=lambda _: None, journal_entries=lambda *a, **kw: entries)
        with patch.object(self.direct, "private_journal"):
            def check():
                self.direct.console_3045_prior(journals)
            with self.assertRaises(ValueError):
                check()
            for event, job in (("open", None), ("start", "plan"), ("end", "plan"),
                               ("start", "apply"), ("end", "apply")):
                entries.append(dict(event=event, journal=self.direct.CONSOLE_ORDER,
                                    job=f"console-2766-{job}", order=self.direct.CONSOLE_ISSUE, exit=0))
            check()
            self.assertEqual(len(entries), 5)
            with patch.dict(entries[-1], exit=1), self.assertRaises(ValueError):
                check()
            entries.append(dict(event="start", journal="other", job="apply"))
            with self.assertRaises(ValueError):
                check()


class OperatorInstall(unittest.TestCase):
    stack = "tofu/customers@box-b00001"

    def setUp(self):
        box = "b00001"
        host = box + "-01-support.arcforge.space"
        browser = dict(hostname=box + ".arcforge.space", service="unix:/run/stage-2835-web.sock",
                       origin_request=dict(access=dict(required=True, team_name="arcforgelabs", aud_tag=["1"*64])))
        build = dict(hostname=box + "-01-build.arcforge.space", service="ssh://localhost:2222")
        before = dict(account_id="a", tunnel_id="t", config=dict(ingress=[build, browser, dict(service="http_status:404")]))
        self.expected = dict(account="a", zone="z", tunnel="t", operator="fixture", idp="i", posture="p",
                             browser_aud="1"*64, existing_config=before)
        after = copy.deepcopy(before)
        after["config"]["ingress"].insert(2, dict(hostname=host, service="ssh://127.0.0.1:2223",
            origin_request=dict(access=dict(required=True, team_name="arcforgelabs"))))
        self.rows = []
        for name, value in [
            ("cloudflare_zero_trust_tunnel_cloudflared_config.staff_stage", after),
            ("cloudflare_zero_trust_access_application.stage_operator", dict(account_id="a", type="self_hosted",
                domain=host, session_duration="15m", allowed_idps=["i"], allow_authenticate_via_warp=False,
                app_launcher_visible=False, destinations=[dict(type="public", uri=host)], policies=[dict(precedence=1)])),
            ("cloudflare_zero_trust_access_policy.stage_operator", dict(account_id="a", decision="allow",
                session_duration="15m", include=[dict(email=dict(email="fixture"))],
                require=[dict(login_method=dict(id="i")), dict(device_posture=dict(integration_uid="p")),
                         dict(auth_method=dict(auth_method="hwk"))])),
            ("cloudflare_dns_record.stage_operator", dict(name=host, zone_id="z", type="CNAME",
                proxied=True, ttl=1, content="t.cfargotunnel.com"))]:
            self.rows.append(dict(address=name+'["b00001"]', mode="managed", change=dict(
                actions=["create" if self.rows else "update"], before=None if self.rows else before, after=value)))
        self.after = copy.deepcopy(self.rows)
        config, app, policy, dns = [item["change"]["after"] for item in self.after]
        policy["id"], dns["id"] = "policy", "dns"
        app.update(id="app", aud="2"*64, policies=[dict(id="policy", precedence=1)])
        config["config"]["ingress"][2]["origin_request"]["access"]["aud_tag"] = [app["aud"]]
        for item in self.after:
            change = item["change"]
            change.update(actions=["no-op"], before=change["after"])
        self.rows[1]["change"]["after_unknown"] = {"policies": [{"id": True}]}
        self.rows[0]["change"]["after_unknown"] = {"config": {"ingress": [
            {}, {}, {"origin_request": {"access": {"aud_tag": [True]}}}, {}]}}
        names = [r["address"].split("[")[0] for r in self.rows]
        self.configuration = dict(root_module=dict(resources=[
            dict(address=names[1], expressions=dict(policies=dict(references=[names[2]]))),
            dict(address=names[0], expressions=dict(config=dict(references=[names[1]])))]))
        self.calls = []

    def install(self):
        reports = iter([self.rows, self.after])
        def fake(dest, stack, *args, out, quiet):
            self.assertEqual(stack, self.stack)
            self.assertTrue(quiet)
            self.calls.append(args[0])
            if args[0] == "show":
                return types.SimpleNamespace(stdout=json.dumps(dict(resource_changes=next(reports), configuration=self.configuration)))
            self.assertEqual(out, subprocess.DEVNULL)
            if args[0] == "apply":
                self.assertEqual(args, ("apply", "-input=false", "-no-color", ra.PLAN))
        with patch.object(ra, "SOURCE_SHA", SHA, create=True), patch.object(ra, "tofu", fake), \
                patch.object(ra, "RS", types.SimpleNamespace(record=lambda *a: None)):
            return ra.operator_install("/fixture", self.stack, self.expected)

    def test_saved_plan_and_refresh(self):
        self.assertEqual(self.install(), 0)
        self.assertEqual(self.calls, ["init", "plan", "show", "apply", "plan", "show"])

    def test_wrong_person(self):
        self.expected["operator"] = "other"
        self.assertRaises(ra.Refused, self.install)
        self.assertNotIn("apply", self.calls)

    def job_only(self):
        self.expected.update(approval="staff-job-v0", posture=None)
        for rows in (self.rows, self.after):
            rows[2]["change"]["after"]["require"].pop(1)

    def test_job_only_both_orders(self):
        self.job_only()
        self.after[2]["change"]["after"]["require"].reverse()
        self.assertEqual(self.install(), 0)

    def test_job_only_needs_hardware(self):
        self.job_only()
        self.rows[2]["change"]["after"]["require"].pop()
        self.assertRaises(ra.Refused, self.install)
        self.assertNotIn("apply", self.calls)

    def test_job_only_needs_staff_on_refresh(self):
        self.job_only()
        self.after[2]["change"]["after"]["require"].pop(0)
        self.assertRaises(ra.Applied, self.install)
        self.assertEqual(self.calls.count("apply"), 1)

    def test_job_only_must_be_explicit(self):
        self.job_only()
        for mode in ("device-v1", None, "other"):
            self.expected["approval"] = mode
            self.assertRaises(ra.Refused, self.install)
        self.assertNotIn("apply", self.calls)

    def test_job_only_cannot_mix_device_rule(self):
        self.expected.update(approval="staff-job-v0")
        self.assertRaises(ra.Refused, self.install)
        self.assertNotIn("apply", self.calls)

    def test_provider_set_order(self):
        self.rows[2]["change"]["after"]["require"].reverse()
        self.assertEqual(self.install(), 0)

    def test_duplicate_requirement(self):
        rules = self.rows[2]["change"]["after"]["require"]
        rules[0] = rules[1]
        self.assertRaises(ra.Refused, self.install)

    def test_no_hardware(self):
        self.rows[2]["change"]["after"]["require"].pop()
        self.assertRaises(ra.Refused, self.install)

    def test_existing_routes(self):
        for index in (0, 1):
            with self.subTest(index=index):
                self.rows[0]["change"]["after"]["config"]["ingress"][index]["service"] = "changed"
                self.assertRaises(ra.Refused, self.install)
                self.assertNotIn("apply", self.calls)
                self.rows[0]["change"]["after"]["config"]["ingress"][index] = self.expected["existing_config"]["config"]["ingress"][index]

    def test_extra_change(self):
        self.rows.append(dict(address="other", mode="managed", change=dict(actions=["delete"])))
        self.assertRaises(ra.Refused, self.install)

    def test_bad_readback_no_retry(self):
        self.after[1]["change"]["after"]["policies"][0]["id"] = "wrong"
        self.assertRaises(ra.Applied, self.install)
        self.assertEqual(self.calls.count("apply"), 1)

    def test_missing_readback(self):
        self.after.pop()
        self.assertRaises(ra.Applied, self.install)
        self.assertEqual(self.calls.count("apply"), 1)

    def test_wrong_workspace_before_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp, "staff-stage.tf")
            source.write_text('  staff_stage     = terraform.workspace == "box-b00001" ? { b00001 = "prod-gw-b00001-01" } : {}')
            approved = types.SimpleNamespace(approved_file=lambda sha, path: source)
            ra.operator_target(approved, SHA, self.stack)
            self.assertRaises(ra.Refused, ra.operator_target, approved, SHA, self.stack[:-1]+"2")

    def test_unknown_requirements(self):
        self.rows[2]["change"]["after_unknown"] = {"require": True}
        self.assertRaises(ra.Refused, self.install)
        self.assertNotIn("apply", self.calls)

    def test_failed_check(self):
        self.assertRaises(ra.Refused, ra.operator_check, dict(checks=[dict(status="fail")]),
                          "b00001", self.expected, readback=False)

    def test_no_placeholder_without_reference(self):
        self.configuration["root_module"]["resources"][0]["expressions"]["policies"]["references"] = []
        self.assertRaises(ra.Refused, self.install)
        self.assertNotIn("apply", self.calls)

    def test_empty_audience_marker(self):
        self.rows[0]["change"]["after_unknown"]["config"]["ingress"][2] = {}
        self.assertRaises(ra.Refused, self.install)
        self.assertNotIn("apply", self.calls)

    def test_unknown_readback(self):
        self.after[1]["change"]["after_unknown"] = {"id": True}
        self.assertRaises(ra.Applied, self.install)

    def test_deferred_readback(self):
        self.after.append(dict(address="lookup", mode="data", change=dict(actions=["read"])))
        self.assertRaises(ra.Applied, self.install)

    def test_owner(self):
        forced = load("operator_route", FILES / "platform-operator-command")
        claim = load("operator_claim", FILES / "platform-go-claim")
        args = ["operator-route-install", self.stack, SHA, "a"*40]
        wire = " ".join([args[0], "b00001", *args[2:]])
        rows = forced.route(wire)
        self.assertTrue(forced.needs_go(rows))
        self.assertTrue(forced.owner_go(rows))
        self.assertTrue(forced.admitted(rows, "arc-operator"))
        self.assertFalse(forced.admitted(rows, "haven-operator"))
        sitting = forced.commands("sitting - - | " + wire)
        self.assertTrue(forced.admitted(sitting, "arc-operator"))
        self.assertFalse(forced.admitted(sitting, "haven-operator"))
        self.assertRaises(ValueError, forced.commands, "sitting - - | " + wire + " | " + wire[:-1] + "f")
        with patch.object(claim, "forced_routes", return_value=forced):
            self.assertEqual(claim.owner_wire("platform-reviewed-apply", args), wire)
            self.assertIsNone(claim.owner_wire("platform-reviewed-apply", args[:-1]))
            self.assertIsNone(claim.owner_wire("platform-reviewed-apply", args + ["extra"]))


if __name__ == "__main__":
    # Keep passing fixture output out of public logs. Show diagnostics on failure.
    unittest.main(buffer=True)
