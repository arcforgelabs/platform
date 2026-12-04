#!/usr/bin/env python3
"""Offline reset boundary proof. No sudo, provider, credentials or live writes."""
import copy
import ast
import hashlib
import inspect
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import types
import unittest
from unittest.mock import patch

FILES = Path(__file__).resolve().parent.parent / "files"
ROOT = FILES.parents[3]
SHA = "d" * 40


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


ra = load("reset_owner", FILES / "platform-reviewed-apply")
oldtests = load("preserving_tests", FILES.parent / "tests/test-platform-reviewed-apply.py")


class Reset(unittest.TestCase):
    def host(self, after=False):
        plan = oldtests.C0testRebuild().fixture(after=after)
        body = plan["resource_changes"][0]["change"]
        # Full Linode 4.7 shape: computed-only AND optional+computed values.
        defaults = {"capabilities": ["Linodes", "Metadata"], "locks": [], "lke_cluster_id": 0,
                    "status": "running", "ip_address": body["before"]["ipv4"][0],
                    "private_ip_address": "", "host_uuid": "synthetic-host", "has_user_data": True,
                    "specs": [{"disk": 81920, "memory": 4096, "vcpus": 2, "transfer": 4000}],
                    "backups": [{"enabled": True, "available": True}], "boot_config_label": "My Ubuntu Disk",
                    "maintenance_policy": "migrate", "swap_size": 512, "booted": True, "shared_ipv4": [],
                    "interface_generation": "legacy_config", "disk_encryption": "enabled",
                    "alerts": [{"cpu": 90, "network_in": 10, "network_out": 10, "transfer_quota": 80, "io": 10000}],
                    "watchdog_enabled": True, "metadata": [{"user_data": "synthetic-userdata"}],
                    "config": [], "disk": [], "private_ip": False, "resize_disk": False,
                    "migration_type": "cold", "authorized_users": [], "root_pass": None,
                    "backup_id": None, "stackscript_id": None, "stackscript_data": {}, "kernel": None,
                    "boot_size": None, "firewall_id": 123, "network_helper": False,
                    "placement_group": [], "placement_group_externally_managed": False}
        body["before"].update(copy.deepcopy(defaults)); body["after"].update(copy.deepcopy(defaults))
        body["before_sensitive"] = body["after_sensitive"] = {"root_pass": True, "stackscript_data": True}
        plan.update(format_version="1.2", terraform_version="1.13.1", errored=False,
                    timestamp="2026-12-02T10:24:28Z")
        resource = {"address": "linode_instance.gateway", "expressions": {k: {"references": ["var." + k]}
            for k in ("label", "region", "type", "image", "tags", "authorized_keys", "backups_enabled", "firewall_id", "metadata")}}
        host_module = {"resources": [resource]}
        gateway_module = {"module_calls": {"host": {"module": host_module}}}
        plan["configuration"] = {"root_module": {"module_calls": {"gateway": {"module": gateway_module}}}}
        return plan

    def output(self, changed=True):
        plan, old, new = oldtests.C0testRebuild().output_fixture(changed=changed)
        saved = {}
        planned = {}
        for name, body in plan["output_changes"].items():
            def cty(value):
                if type(value) is bool: return "bool"
                if isinstance(value, str): return "string"
                if isinstance(value, dict): return ["object", {k: cty(v) for k, v in value.items()}]
                if isinstance(value, list): return ["tuple", [cty(v) for v in value]]
                raise AssertionError("fixture needs a concrete output type")
            kind = cty(body["before"])
            saved[name] = {"type": kind, "sensitive": body["before_sensitive"], "value": body["before"]}
            planned[name] = {"type": kind, "sensitive": body["after_sensitive"], "value": body["after"]}
        # Real refresh-only semantics: prior already has refreshed NEW values.
        plan["prior_state"]["values"]["outputs"] = copy.deepcopy(planned)
        plan["planned_values"] = {"outputs": planned, "root_module": {}}
        plan.update(format_version="1.2", terraform_version="1.13.1", errored=False,
                    timestamp="2026-12-02T10:24:28Z")
        # Like actual module.json: unchanged sensitive output is ONLY in prior.
        del plan["output_changes"]["host_secrets"]
        del plan["planned_values"]["outputs"]["host_secrets"]
        if not changed:
            del plan["output_changes"]
            del plan["planned_values"]["outputs"]
            del plan["resource_changes"]
        return plan, old, new, saved

    def drift(self):
        before = {"id": "tunnel-fixed", "account_id": ra.WARP_ACCOUNT, "name": "old-name-kept",
                  "config_src": "cloudflare", "tunnel_secret": "synthetic", "status": "healthy",
                  "connections": [{"id": "old-connection"}]}
        after = dict(before, connections=[], status="inactive")
        return {"address": ra.C0TEST_TUNNEL, "mode": "managed", "change": {
            "actions": ["update"], "before": before, "after": after,
            "before_sensitive": {"tunnel_secret": True}, "after_sensitive": {"tunnel_secret": True}}}

    def test_incomplete_diagnostics_never_include_plan_values(self):
        secret = "DO-NOT-PRINT-SYNTHETIC"
        for plan in (None, {"complete": False}, {"errored": secret},
                     {"checks": [{"status": "unknown", "message": secret},
                                 {"status": secret}, {"status": []}, secret]},
                     {"checks": {"private": secret}}, {"resource_changes": secret},
                     {"resource_drift": secret}, {"deferred_changes": [secret]},
                     {"action_invocations": [secret]}):
            with self.subTest(plan=plan), self.assertRaises(ra.Refused) as failure:
                ra.c0test_reset_complete(plan)
            message = str(failure.exception)
            self.assertNotIn(secret, message)
            detail = json.loads(message.split(": ", 1)[1])
            self.assertIsInstance(detail, dict)
        with self.assertRaises(ra.Refused) as failure:
            ra.c0test_reset_complete({"checks": [{"status": "unknown"}, {"status": "pass"}]})
        self.assertEqual(json.loads(str(failure.exception).split(": ", 1)[1])[
            "check_status_counts"], {"pass": 1, "unknown": 1, "fail": 0, "error": 0, "other": 0})

    def test_known_host_only_and_all_incomplete_states_refuse(self):
        self.assertEqual(ra.c0test_reset_host_check(self.host(), replacement=True), ra.C0TEST_OLD_ID)
        for field, value in (("errored", True), ("complete", False), ("deferred_changes", [{}]),
                             ("action_invocations", [{}]), ("checks", [{"status": "unknown"}]),
                             ("checks", [{"status": "fail"}]), ("resource_drift", [self.drift()])):
            bad = self.host(); bad[field] = value
            with self.subTest(field=field), self.assertRaises(ra.Refused):
                ra.c0test_reset_host_check(bad, replacement=True)
        for field, value in (("metadata", [{"user_data": "changed"}]), ("disk_encryption", "unknown")):
            bad = self.host()
            if field == "metadata": bad["resource_changes"][0]["change"]["after"][field] = value
            else: bad["resource_changes"][0]["change"]["after_unknown"] = {"metadata": True}
            with self.assertRaises(ra.Refused): ra.c0test_reset_host_check(bad, replacement=True)

    def test_host_configuration_refusal_has_only_fixed_changed_field_facts(self):
        secret = "DO-NOT-PRINT-HOST-SECRET-CANARY"
        plan = self.host(); host = plan["resource_changes"][0]["change"]
        host["after"]["metadata"] = [{secret: secret}]
        host["after"]["root_pass"] = secret
        del host["after"]["authorized_users"]
        host["after"][secret] = {secret: secret}
        host["before"][secret + "-removed"] = None
        host["after_sensitive"] = {"root_pass": False, "stackscript_data": True,
                                   "metadata": [{secret: True}], secret: True}
        with self.assertRaises(ra.Refused) as failure:
            ra.c0test_reset_host_check(plan, replacement=True)
        message = str(failure.exception)
        self.assertNotIn(secret, message)
        detail = json.loads(message.split(": ", 1)[1])
        # Additional bounded contracts have their own table below; retain the
        # exact original changed-field/sensitivity diagnostic contract here.
        for key in ("private_ip", "metadata", "mask_summaries", "disk_schema_paths"):
            detail.pop(key)
        self.assertEqual(detail, {
            "fields": {
                "metadata": {"before_present": True, "after_present": True,
                             "before_type": "list", "after_type": "list"},
                "root_pass": {"before_present": True, "after_present": True,
                              "before_type": "null", "after_type": "str"},
                "authorized_users": {"before_present": True, "after_present": False,
                                     "before_type": "list", "after_type": "null"}},
            "unknown_changed_count": 2, "sensitivity_changed": True,
            "sensitivity_fields": {
                "root_pass": {"before_present": True, "after_present": True,
                              "before_type": "bool", "after_type": "bool"},
                "metadata": {"before_present": False, "after_present": True,
                             "before_type": "null", "after_type": "list"}},
            "sensitivity_unknown_changed_count": 1,
            "before_sensitive_type": "dict", "after_sensitive_type": "dict"})
        # Early deploy-identity refusal remains earlier than this diagnostic.
        plan = self.host(); plan["resource_changes"][0]["change"]["after"]["authorized_keys"] = [secret]
        with self.assertRaisesRegex(ra.Refused, "changes its deploy identity$"):
            ra.c0test_reset_host_check(plan, replacement=True)
        # The fixed diagnostic label still handles that field without keys/values.
        detail = json.loads(str(ra.c0test_reset_host_difference(plan["resource_changes"][0]["change"], set())).split(": ", 1)[1])
        self.assertEqual(set(detail["fields"]), {"authorized_keys"})
        self.assertNotIn(secret, json.dumps(detail))
        host = {"before": {}, "after": {secret + str(i): secret for i in range(1000)}}
        message = str(ra.c0test_reset_host_difference(host, set()))
        self.assertNotIn(secret, message)
        self.assertLess(len(message), 10000)
        detail = json.loads(message.split(": ", 1)[1])
        self.assertEqual(detail["fields"], {})
        self.assertEqual(detail["unknown_changed_count"], 1000)

    def test_host_refusal_private_ip_and_metadata_facts_at_guard(self):
        secret = "DO-NOT-PRINT-BOUNDED-USERDATA-CANARY"
        single = [{"user_data": secret}]
        cases = (
            (False, None, single, single, "one", True, True, True),
            (True, None, single, [{"user_data": secret + "-changed"}], "one", True, True, False),
            (0, False, single, [], "zero", False, False, False),
            (1, True, single, single * 2, "multiple", False, False, False),
            (secret, None, single, {secret: secret}, "not_list", False, False, False),
            (False, None, single, [secret], "one", False, False, False),
            (None, None, single, [{"user_data": 1}], "one", True, False, False),
            (False, None, single, [{"user_data": secret, secret: secret}], "one", False, True, True),
        )
        for old_ip, new_ip, old_metadata, new_metadata, category, only, string, equal in cases:
            with self.subTest(category=category, old_ip_type=type(old_ip).__name__):
                plan = self.host(); host = plan["resource_changes"][0]["change"]
                host["before"].update(private_ip=old_ip, metadata=old_metadata)
                host["after"].update(private_ip=new_ip, metadata=new_metadata)
                host["after"]["root_pass"] = secret  # Always reach this refusal.
                with self.assertRaises(ra.Refused) as failure:
                    ra.c0test_reset_host_check(plan, replacement=True)
                message = str(failure.exception)
                self.assertNotIn(secret, message)
                self.assertNotIn(hashlib.sha256(secret.encode()).hexdigest(), message)
                detail = json.loads(message.split(": ", 1)[1])
                self.assertEqual(detail["private_ip"], {
                    "before_private_ip_is_false": old_ip is False,
                    "before_private_ip_is_true": old_ip is True,
                    "after_private_ip_is_null": new_ip is None})
                self.assertEqual(detail["metadata"], {
                    "before": {"list_length_category": "one", "single_user_data_only": True,
                               "user_data_is_string": True},
                    "after": {"list_length_category": category, "single_user_data_only": only,
                              "user_data_is_string": string},
                    "full_user_data_equal": equal})
        del host["before"]["private_ip"]; del host["after"]["private_ip"]
        with self.assertRaises(ra.Refused) as failure:
            ra.c0test_reset_host_check(plan, replacement=True)
        self.assertEqual(json.loads(str(failure.exception).split(": ", 1)[1])["private_ip"], {
            "before_private_ip_is_false": False, "before_private_ip_is_true": False,
            "after_private_ip_is_null": False})

    def test_host_refusal_mask_facts_are_bounded_and_never_expose_labels(self):
        secret = "DO-NOT-PRINT-MASK-KEY-OR-VALUE-CANARY"
        deep = False
        for _ in range(70): deep = [deep]
        cases = ((False, 0, False), ([], 0, False), ([{secret: False}], 0, False),
                 ([{secret: [True, False, {secret: True}]}], 2, False),
                 ([{secret: secret}], 0, True), (None, 0, True), (0, 0, True),
                (deep, 0, True), ([True] * 10000, None, True))
        for marker, count, malformed in cases:
            with self.subTest(count=count, malformed=malformed):
                plan = self.host(); host = plan["resource_changes"][0]["change"]
                host["after"]["root_pass"] = secret
                # Unknowns for these fields must remain false here to reach the
                # configuration refusal rather than an earlier unknown guard.
                host["after_unknown"] = {"ipv4": False}
                host["after_unknown"]["capabilities"] = [False, {secret: True}]
                host["before_sensitive"] = {"root_pass": True}
                host["after_sensitive"] = {key: marker for key in
                    ("alerts", "backups", "capabilities", "config", "disk", "ipv4", "specs")}
                with self.assertRaises(ra.Refused) as failure:
                    ra.c0test_reset_host_check(plan, replacement=True)
                message = str(failure.exception)
                self.assertNotIn(secret, message)
                self.assertLess(len(message), 10000)
                summaries = json.loads(message.split(": ", 1)[1])["mask_summaries"]
                self.assertEqual(set(summaries), {"alerts", "backups", "capabilities", "config", "disk", "ipv4", "specs"})
                for key, summary in summaries.items():
                    actual_count = summary["after_sensitive"]["true_leaf_count"]
                    if count is None:
                        self.assertGreater(actual_count, 0)
                        self.assertLessEqual(actual_count, 4096)
                    else:
                        self.assertEqual(actual_count, count)
                    self.assertEqual(summary, {
                        "before_sensitive": {"present": False, "true_leaf_count": 0,
                                             "malformed": False, "all_false": True},
                        "after_sensitive": {"present": True, "true_leaf_count": actual_count,
                                            "malformed": malformed, "all_false": actual_count == 0 and not malformed},
                        "after_unknown": {"present": key in ("ipv4", "capabilities"),
                                          "true_leaf_count": 1 if key == "capabilities" else 0,
                                          "malformed": False, "all_false": key != "capabilities"}})
        # A true unknown remains an earlier refusal, not a diagnostic exemption.
        host["after_unknown"]["ipv4"] = True
        with self.assertRaisesRegex(ra.Refused, "unknown configured fields$"):
            ra.c0test_reset_host_check(plan, replacement=True)

    def test_disk_schema_path_facts_do_not_admit_sensitive_mask_changes(self):
        secret = "DO-NOT-PRINT-DISK-PATH-CANARY"
        disk = {"root_pass": None, "stackscript_data": {}, "label": secret,
                "authorized_keys": [secret]}
        marker = {"root_pass": True, "stackscript_data": True, "authorized_keys": [False]}
        cases = [([disk, disk], [marker, marker], True, False, 2, 2, 0),
                 ([], [], True, False, 0, 0, 0),
                 ([disk], [dict(marker, root_pass=False)], False, False, 0, 1, 0),
                 ([disk], [dict(marker, stackscript_data={secret: True})], False, False, 1, 0, 1),
                 ([disk], [dict(marker, label=True)], False, False, 1, 1, 1),
                 ([disk], [dict(marker, **{secret: secret})], False, True, 1, 1, 0),
                 ([disk], [dict(marker, **{secret + str(i): False for i in range(50000)})],
                  False, True, 0, 0, 0),
                 ([disk], [True], False, True, 0, 0, 0),
                 ([disk], [], False, True, 0, 0, 0),
                 ([disk] * 65, [marker] * 65, False, True, 0, 0, 0)]
        for disks, markers, expected, malformed, root, stack, unexpected in cases:
            with self.subTest(count=len(disks), expected=expected, malformed=malformed):
                plan = self.host(); host = plan["resource_changes"][0]["change"]
                host["before"]["disk"] = disks
                host["after"]["disk"] = None
                host.setdefault("after_unknown", {})["disk"] = True
                host["before_sensitive"] = dict(host["before_sensitive"], disk=markers)
                host["after_sensitive"] = dict(host["after_sensitive"], disk=[])
                host["after"]["metadata"] = [{"user_data": secret}]
                with self.assertRaises(ra.Refused) as failure:
                    ra.c0test_reset_host_check(plan, replacement=True)
                message = str(failure.exception)
                self.assertNotIn(secret, message)
                self.assertNotIn(hashlib.sha256(secret.encode()).hexdigest(), message)
                facts = json.loads(message.split(": ", 1)[1])["disk_schema_paths"]
                self.assertEqual(facts, {
                    "before_disk_is_list": True,
                    "before_disk_count": len(disks) if len(disks) <= 64 else None,
                    "bounded_limit_exceeded": len(disks) > 64,
                    "mask_cardinality_coherent": len(disks) <= 64 and len(disks) == len(markers),
                    "root_pass_true_count": root, "stackscript_data_true_count": stack,
                    "unexpected_true_count": unexpected, "expected_true_paths_only": expected,
                    "malformed": malformed, "after_disk_whole_unknown": True,
                    "after_disk_absent_or_null": True, "after_sensitive_is_empty_list": True,
                    "configuration_observed": True, "disk_configuration_absent": True,
                    "private_ip_configuration_absent": True})
        # A configured field still refuses. The diagnostic must not claim absence.
        plan = self.host(); host = plan["resource_changes"][0]["change"]
        host["after"]["root_pass"] = secret
        config = ra.c0test_reset_host_config(plan)
        config.update(disk={"constant_value": []}, private_ip={"constant_value": False})
        with self.assertRaises(ra.Refused) as failure:
            ra.c0test_reset_host_check(plan, replacement=True)
        facts = json.loads(str(failure.exception).split(": ", 1)[1])["disk_schema_paths"]
        self.assertTrue(facts["configuration_observed"])
        self.assertFalse(facts["disk_configuration_absent"])
        self.assertFalse(facts["private_ip_configuration_absent"])

    def test_host_refusal_fixed_shapes_malformed_markers_and_diagnostic_failure(self):
        secret = "DO-NOT-PRINT-MALFORMED-CANARY"
        for value, kind in ((None, "null"), (secret, "str"), (True, "bool"), (1, "int"),
                            ([secret], "list"), ({secret: secret}, "dict"), (1.25, "other"),
                            (type(secret, (), {})(), "other")):
            host = {"before": {}, "after": {"root_pass": value},
                    "before_sensitive": None, "after_sensitive": value}
            message = str(ra.c0test_reset_host_difference(host, set()))
            self.assertNotIn(secret, message)
            detail = json.loads(message.split(": ", 1)[1])
            self.assertEqual(detail["fields"]["root_pass"], {
                "before_present": False, "after_present": True,
                "before_type": "null", "after_type": kind})
            self.assertEqual(detail["after_sensitive_type"], kind)
        for host in (None, [], secret, {"before": secret, "after": [secret]},
                     {"before_sensitive": [secret], "after_sensitive": {secret: secret}}):
            failure = ra.c0test_reset_host_difference(host, set())
            self.assertIsInstance(failure, ra.Refused)
            self.assertNotIn(secret, str(failure))
            self.assertIsInstance(json.loads(str(failure).split(": ", 1)[1]), dict)
        plan = self.host(); plan["resource_changes"][0]["change"]["after"]["root_pass"] = secret
        with patch.object(ra.json, "dumps", side_effect=ValueError(secret)):
            with self.assertRaisesRegex(ra.Refused, r'changes host configuration: {"diagnostic_available":false}$'):
                ra.c0test_reset_host_check(plan, replacement=True)

    def test_host_diagnostic_preserves_original_predicate_and_guard_outcomes(self):
        source = inspect.getsource(ra.c0test_reset_host_check)
        tree = ast.parse(source)
        guard = next(node for node in ast.walk(tree) if isinstance(node, ast.If)
                     and len(node.body) == 1 and isinstance(node.body[0], ast.Raise)
                     and isinstance(node.body[0].exc, ast.Call)
                     and isinstance(node.body[0].exc.func, ast.Name)
                     and node.body[0].exc.func.id == "c0test_reset_host_difference")
        original_predicate = ast.parse('''
({k: v for k, v in before.items() if k not in skip}
 != {k: v for k, v in after.items() if k not in skip}
 or host.get("before_sensitive") != host.get("after_sensitive"))
''', mode="eval").body
        self.assertEqual(ast.dump(guard.test), ast.dump(original_predicate))
        # Execute the same entry point with only the old refusal restored.
        old_source = source.replace('raise c0test_reset_host_difference(host, skip, configured=c0test_reset_host_config(plan))',
                                    'raise Refused("c0test reset changes host configuration")')
        namespace = dict(vars(ra)); exec(compile(old_source, "original_host_guard", "exec"), namespace)
        old_check = namespace["c0test_reset_host_check"]
        secret = "DO-NOT-PRINT-METAMORPHIC-CANARY"
        values = (None, secret, True, 1, [], [secret], {}, {secret: secret})
        def outcome(check, plan, replacement=True):
            try:
                return ("accepted", check(plan, replacement=replacement))
            except Exception as failure:
                self.assertNotIn(secret, str(failure))
                return ("refused", type(failure))
        for field in ("metadata", "private_ip", "root_pass", secret):
            for before in values:
                for after in values:
                    for sensitive in (False, True):
                        plan = self.host(); host = plan["resource_changes"][0]["change"]
                        if sensitive:
                            host["before_sensitive"], host["after_sensitive"] = before, after
                        else:
                            host["before"][field], host["after"][field] = before, after
                        with self.subTest(field=field, sensitive=sensitive):
                            self.assertEqual(outcome(ra.c0test_reset_host_check, plan), outcome(old_check, plan))
        # Missing vs null, computed/default unknown exemptions and malformed plans.
        plans = [None, {}, {"resource_changes": secret}, self.host(), self.host(True)]
        for field in ("root_pass", secret):
            plan = self.host(); host = plan["resource_changes"][0]["change"]
            host["before"].pop(field, None); host["after"][field] = None; plans.append(plan)
        for field in ("id", "ipv4", "booted", "metadata"):
            plan = self.host(); host = plan["resource_changes"][0]["change"]
            host["after"][field] = None; host["after_unknown"] = {field: True}; plans.append(plan)
        for plan in plans:
            for replacement in (False, True):
                self.assertEqual(outcome(ra.c0test_reset_host_check, plan, replacement),
                                 outcome(old_check, plan, replacement))

    def test_target_refresh_connection_only_and_old_global_guard_unchanged(self):
        plan, old, new, saved = self.output()
        plan["resource_drift"] = [self.drift()]
        plan["prior_state"]["values"]["root_module"]["resources"] = [
            {"address": ra.C0TEST_TUNNEL, "mode": "managed", "values": copy.deepcopy(self.drift()["change"]["after"])}]
        self.assertTrue(ra.c0test_reset_output_check(plan, old, new, saved))
        with self.assertRaises(ra.Refused): ra.c0test_output_check(plan, old, new)
        for key, value in (("name", "rename"), ("id", "other"), ("account_id", "other"),
                           ("config_src", "local"), ("tunnel_secret", "other"), ("arbitrary", "new")):
            bad = copy.deepcopy(plan); bad["resource_drift"][0]["change"]["after"][key] = value
            with self.subTest(key=key), self.assertRaises(ra.Refused): ra.c0test_reset_output_check(bad, old, new, saved)
        for address in ('module.gateway["other"].module.edge.tunnel', 'cloudflare_zero_trust_device_default_profile.warp[0]',
                        'cloudflare_zero_trust_gateway_logging.warp[0]', ra.C0TEST_HOST):
            bad = copy.deepcopy(plan); bad["resource_drift"][0]["address"] = address
            with self.subTest(address=address), self.assertRaises(ra.Refused): ra.c0test_reset_output_check(bad, old, new, saved)

    def test_readonly_data_actions_are_not_false_positive_writes(self):
        plan, old, new, saved = self.output()
        plan["resource_changes"]=[{"address":'module.gateway["c0test"].data.provider.read',"mode":"data",
                                   "change":{"actions":["read"],"before":None,"after":{"id":"synthetic"}}}]
        self.assertTrue(ra.c0test_reset_output_check(plan,old,new,saved))
        plan["resource_changes"][0]["mode"]="managed"
        with self.assertRaises(ra.Refused):ra.c0test_reset_output_check(plan,old,new,saved)

    def test_output_unknown_types_sensitivity_other_fields_and_actions_refuse(self):
        plan, old, new, saved = self.output()
        bads = []
        for field, value in (("after_unknown", True), ("after_sensitive", True)):
            bad = copy.deepcopy(plan); bad["output_changes"]["gateways"][field] = value; bads.append(bad)
        bad = copy.deepcopy(plan); bad["planned_values"]["outputs"]["gateways"]["type"] = "string"; bads.append(bad)
        bad = copy.deepcopy(plan); del bad["prior_state"]["values"]["outputs"]["host_secrets"]; bads.append(bad)
        for action in (["update"], ["delete"], ["create"], ["delete", "create"]):
            bad = copy.deepcopy(plan); bad["resource_changes"] = [{"address": ra.C0TEST_TUNNEL, "change": {"actions": action}}]; bads.append(bad)
        for bad in bads:
            with self.assertRaises(ra.Refused): ra.c0test_reset_output_check(bad, old, new, saved)
        badnew = copy.deepcopy(new); badnew["c0test"]["tunnel_id"] = "other"
        with self.assertRaises(ra.Refused): ra.c0test_reset_output_check(plan, old, badnew, saved)

    def test_target_output_saved_plan_applies_and_proves_convergence(self):
        plan, old, new, saved = self.output()
        steady=copy.deepcopy(plan)
        steady["output_changes"]["gateways"].update(actions=["no-op"],before=new,after=new)
        steady["prior_state"]["values"]["outputs"]["gateways"]["value"]=new
        del steady["output_changes"]
        del steady["planned_values"]["outputs"]
        steady.pop("resource_changes", None)
        steady["timestamp"] = "2026-12-02T10:24:31Z"
        converged = copy.deepcopy(saved); converged["gateways"]["value"] = new
        shown=[plan,steady];calls=[]; outputs=[saved,converged,converged,converged]
        def boundary(dest,stack,*args,**kw):
            calls.append(args)
            result=json.dumps(shown.pop(0)) if args[0]=="show" else json.dumps(outputs.pop(0)) if args[0]=="output" else ""
            return subprocess.CompletedProcess([],0,stdout=result)
        with patch.object(ra,"tofu",side_effect=boundary):ra.c0test_reset_outputs("unused",old,new,apply=True)
        self.assertEqual(sum(a[0]=="apply" for a in calls),1)
        for args in calls:
            if args[0]=="plan":
                self.assertIn("-refresh-only",args)
                self.assertIn('-target=module.gateway["c0test"]',args)
        with patch.object(ra,"tofu",side_effect=lambda d,s,*a,**kw:subprocess.CompletedProcess([],0,stdout=json.dumps(saved if a[0]=="output" else plan))):
            with self.assertRaises(ra.Refused):ra.c0test_reset_outputs("unused",old,new,apply=False)

    def test_actual_noop_omissions_need_no_invented_gateway_update(self):
        plan, old, new, saved = self.output(False)
        self.assertNotIn("output_changes", plan)
        self.assertNotIn("resource_changes", plan)
        self.assertEqual(plan["planned_values"], {"root_module": {}})
        self.assertFalse(ra.c0test_reset_output_check(plan, old, new, saved))
        # If an ID/IP update IS expected, omission must never be normalized.
        changed, old, new, saved = self.output()
        for field in ("output_changes", "planned_values"):
            bad = copy.deepcopy(changed); del bad[field]
            with self.subTest(field=field), self.assertRaises(ra.Refused):
                ra.c0test_reset_output_check(bad, old, new, saved)

    def test_prior_is_refreshed_after_not_persisted_before(self):
        plan, old, new, saved = self.output()
        self.assertEqual(plan["prior_state"]["values"]["outputs"]["gateways"]["value"], new)
        self.assertTrue(ra.c0test_reset_output_check(plan, old, new, saved))
        bad = copy.deepcopy(plan)
        bad["prior_state"]["values"]["outputs"]["gateways"]["value"] = old
        with self.assertRaises(ra.Refused): ra.c0test_reset_output_check(bad, old, new, saved)
        for field, value in (("value", "wrong-secret"), ("type", "number"), ("sensitive", False)):
            bad = copy.deepcopy(plan)
            bad["prior_state"]["values"]["outputs"]["host_secrets"][field] = value
            with self.subTest(field=field), self.assertRaises(ra.Refused):
                ra.c0test_reset_output_check(bad, old, new, saved)
        bad_saved = copy.deepcopy(saved); bad_saved["gateways"]["value"] = new
        with self.assertRaises(ra.Refused): ra.c0test_reset_output_check(plan, old, new, bad_saved)
        bad = copy.deepcopy(plan); bad["output_changes"]["gateways"]["before"] = new
        with self.assertRaises(ra.Refused): ra.c0test_reset_output_check(bad, old, new, saved)
        for name in ("gateways", "host_secrets"):
            bad_saved = copy.deepcopy(saved); del bad_saved[name]["value"]
            with self.subTest(name=name), self.assertRaises(ra.Refused):
                ra.c0test_reset_output_check(plan, old, new, bad_saved)

    def test_noop_snapshot_precedes_plan_and_false_persisted_output_refuses(self):
        for corrupt in (None, "value", "type", "sensitive"):
            plan, before, expected, saved = self.output(False)
            persisted = copy.deepcopy(saved)
            if corrupt == "value": persisted["gateways"]["value"] = {"wrong": {}}
            if corrupt == "type": persisted["host_secrets"]["type"] = "number"
            if corrupt == "sensitive": persisted["host_secrets"]["sensitive"] = False
            snapshots = [saved, persisted]; calls = []
            def boundary(dest, stack, *args, **kw):
                calls.append(args)
                result = snapshots.pop(0) if args[0] == "output" else plan if args[0] == "show" else ""
                return subprocess.CompletedProcess([], 0, stdout=json.dumps(result))
            with self.subTest(corrupt=corrupt), patch.object(ra, "tofu", side_effect=boundary):
                if corrupt:
                    with self.assertRaises(ra.Refused): ra.c0test_reset_outputs("unused", before, expected, apply=False)
                else: ra.c0test_reset_outputs("unused", before, expected, apply=False)
            self.assertEqual(calls[0], ("output", "-json"))
            self.assertEqual(calls[1][0], "plan")
            self.assertFalse(any(a[0] == "apply" for a in calls))

    def test_only_top_level_valid_timestamp_is_nonsemantic(self):
        first = self.host(); second = copy.deepcopy(first)
        second["timestamp"] = "2026-12-02T10:25:31Z"
        self.assertEqual(ra.c0test_reset_semantics(first), ra.c0test_reset_semantics(second))
        # Nested times and every other field remain part of the comparison.
        second["resource_changes"][0]["change"]["after"]["timestamp"] = "new"
        self.assertNotEqual(ra.c0test_reset_semantics(first), ra.c0test_reset_semantics(second))
        for stamp in (None, "ignored", "2026-99-02T10:24:28Z", {"unknown": True}):
            second["timestamp"] = stamp
            with self.subTest(stamp=stamp), self.assertRaises(ra.Refused): ra.c0test_reset_semantics(second)

    def test_linode47_computed_only_and_optional_defaults_are_distinct(self):
        plan = self.host(); host = plan["resource_changes"][0]["change"]
        computed = ("id", "capabilities", "locks", "lke_cluster_id", "status", "ip_address", "ipv6",
                    "private_ip_address", "host_uuid", "has_user_data", "specs", "backups")
        host["after_unknown"] = {k: True for k in computed}
        for key in computed: host["after"].pop(key, None)
        self.assertEqual(ra.c0test_reset_host_check(plan, replacement=True), ra.C0TEST_OLD_ID)
        defaults = ("ipv4", "boot_config_label", "maintenance_policy", "swap_size", "booted", "shared_ipv4",
                    "interface_generation", "disk_encryption", "alerts", "config", "disk")
        for key in defaults:
            with self.subTest(key=key):
                plan = self.host(); body = plan["resource_changes"][0]["change"]
                body["after_unknown"] = {key: True}; body["after"].pop(key)
                self.assertEqual(ra.c0test_reset_host_check(plan, replacement=True), ra.C0TEST_OLD_ID)
                expressions = ra.c0test_reset_host_config(plan)
                expressions[key] = {"constant_value": body["before"][key]}
                with self.assertRaises(ra.Refused): ra.c0test_reset_host_check(plan, replacement=True)
                del expressions[key]
                del plan["configuration"]
                with self.assertRaises(ra.Refused): ra.c0test_reset_host_check(plan, replacement=True)
        # No known change, even of an unconfigured optional+computed field,
        # gets a named exemption. watchdog_enabled isn't computed at all.
        for key, value in (("alerts", [{"cpu": 1}]), ("watchdog_enabled", False),
                           ("disk_encryption", "disabled"), ("ipv4", ["45.76.10.99"]),
                           ("group", "changed"), ("created", "changed"), ("updated", "changed")):
            plan = self.host(); plan["resource_changes"][0]["change"]["after"][key] = value
            with self.subTest(key=key), self.assertRaises(ra.Refused): ra.c0test_reset_host_check(plan, replacement=True)

    def test_host_tunnel_restart_drift_is_exact_and_refreshed_identity_bound(self):
        for replacement in (True, False):
            plan = self.host(after=not replacement)
            plan["resource_drift"] = [self.drift()]
            tunnel = {"address": ra.C0TEST_TUNNEL, "mode": "managed",
                      "values": copy.deepcopy(self.drift()["change"]["after"])}
            plan["prior_state"] = {"values": {"root_module": {"child_modules": [{"resources": [tunnel]}]}}}
            expected = ra.C0TEST_OLD_ID if replacement else "220000001"
            self.assertEqual(ra.c0test_reset_host_check(plan, replacement=replacement), expected)
            for mutation in ("identity", "refreshed", "dependency", "sensitivity", "unknown", "account"):
                bad = copy.deepcopy(plan); row = bad["resource_drift"][0]
                if mutation == "identity":
                    row["change"]["before"]["id"] = row["change"]["after"]["id"] = "other"
                if mutation == "account":
                    row["change"]["before"]["account_id"] = row["change"]["after"]["account_id"] = "other"
                if mutation == "refreshed": del bad["prior_state"]
                if mutation == "dependency": row["address"] = "cloudflare_zero_trust_gateway_logging.warp[0]"
                if mutation == "sensitivity": row["change"]["after_sensitive"] = {}
                if mutation == "unknown": row["change"]["after_unknown"] = True
                with self.subTest(replacement=replacement, mutation=mutation), self.assertRaises(ra.Refused):
                    ra.c0test_reset_host_check(bad, replacement=replacement)

    def test_raw_gate_exact_module_default_state_only(self):
        text = (FILES / "platform-tofu").read_text()
        fn = text.split("# >>> reviewed-apply-args\n")[1].split("# <<< reviewed-apply-args")[0]
        args = ["plan", "-refresh-only", "-input=false", "-no-color", '-target=module.gateway["c0test"]', '-out=reviewed.tfplan']
        for stack, workspace, tail, expected in (("tofu/customers", "", args, 0),
             ("tofu/customers", "box-c0test", args, 1), ("tofu/grafana", "", args, 1),
             ("tofu/customers", "", [a.replace("c0test", "other") for a in args], 1),
             ("tofu/customers", "", args + ["-refresh=false"], 1)):
            run = subprocess.run(["bash", "-c", fn + 'reviewed_apply_args "$@"', "test", stack, *tail],
                                 env=dict(os.environ, workspace=workspace), timeout=5)
            self.assertEqual(run.returncode, expected)
        # All-root snapshot is mandatory for true persisted before values.
        for stack, workspace, tail, expected in (
                ("tofu/customers", "", ["output", "-json"], 0),
                ("tofu/customers", "box-c0test", ["output", "-json"], 1),
                ("tofu/grafana", "", ["output", "-json"], 1),
                ("tofu/customers", "", ["output", "-json", "other"], 1)):
            run = subprocess.run(["bash", "-c", fn + 'reviewed_apply_args "$@"', "test", stack, *tail],
                                 env=dict(os.environ, workspace=workspace), timeout=5)
            self.assertEqual(run.returncode, expected, "reset all-root output snapshot admission")

    def test_exact_build_token_target_admission_is_fixed_profile_and_readonly(self):
        text = (FILES / "platform-tofu").read_text()
        fn = text.split("# >>> reviewed-apply-args\n")[1].split("# <<< reviewed-apply-args")[0]
        for replace in (True, False):
            args = ["plan", "-input=false", "-no-color"]
            if replace: args += ["-replace=" + ra.C0TEST_HOST]
            args += ["-target=" + ra.C0TEST_HOST, "-target=" + ra.C0TEST_BUILD_TOKEN, "-out=reviewed.tfplan"]
            cases = [("c0test-exact-proof", "tofu/customers", "", args, 0),
                     ("", "tofu/customers", "", args, 1),
                     ("c0test-exact-proof", "tofu/customers", "box-c0test", args, 1),
                     ("c0test-exact-proof", "tofu/grafana", "", args, 1)]
            for extra in ("-target=unrelated.resource", "-target=" + ra.C0TEST_BUILD_TOKEN,
                          "-replace=" + ra.C0TEST_BUILD_TOKEN, "-destroy", "-refresh=false",
                          "-state=arbitrary", "-var=arbitrary", "-out=other.tfplan"):
                cases.append(("c0test-exact-proof", "tofu/customers", "", args + [extra], 1))
            for bad in (ra.C0TEST_BUILD_TOKEN.replace('[0]', '[1]'), ra.C0TEST_MODULE,
                        'data.cloudflare_zero_trust_access_identity_providers.all'):
                cases.append(("c0test-exact-proof", "tofu/customers", "",
                    ["-target=" + bad if a == "-target=" + ra.C0TEST_BUILD_TOKEN else a for a in args], 1))
            for profile, stack, workspace, tail, expected in cases:
                result = subprocess.run(["bash", "-c", fn + 'reviewed_apply_args "$@"', "test", stack, *tail],
                    env=dict(os.environ, workspace=workspace, PLATFORM_TOFU_PROFILE=profile), timeout=5)
                with self.subTest(replace=replace, stack=stack, workspace=workspace, args=tail):
                    self.assertEqual(result.returncode, expected)

    def test_build_token_target_never_widens_host_mutation_allowlist(self):
        token = {"address": ra.C0TEST_BUILD_TOKEN, "mode": "managed", "change": {
            "actions": ["no-op"], "before": {"id": "synthetic"}, "after": {"id": "synthetic"},
            "after_unknown": {}, "before_sensitive": {}, "after_sensitive": {}}}
        for replacement in (True, False):
            plan = self.host(after=not replacement)
            plan['resource_changes'].append(copy.deepcopy(token))
            ra.c0test_reset_host_check(plan, replacement=replacement)
            for kind in ('update', 'create', 'delete', 'replace', 'read', 'unknown', 'changed', 'sensitive'):
                bad = copy.deepcopy(plan)
                body = bad['resource_changes'][-1]['change']
                if kind == 'replace': body['actions'] = ['delete', 'create']
                elif kind in ('update', 'create', 'delete', 'read'): body['actions'] = [kind]
                elif kind == 'unknown': body['after_unknown']['id'] = True
                elif kind == 'changed': body['after']['id'] = 'changed'
                else: body['after_sensitive']['id'] = True
                with self.subTest(replacement=replacement, kind=kind), self.assertRaises(ra.Refused):
                    ra.c0test_reset_host_check(bad, replacement=replacement)

    def test_route_and_embedded_sitting_are_arc_only_exact_go(self):
        oc = load("reset_dispatch", FILES / "platform-operator-command")
        for mode in ("c0test-reset-plan", "c0test-reset"):
            rows = oc.route(mode + " " + SHA)
            self.assertEqual(rows, [("/usr/local/sbin/platform-reviewed-apply", mode, SHA)])
            self.assertEqual(oc.lane_key(rows), "reviewed-apply." + mode)
            self.assertEqual(oc.needs_go(rows), mode == "c0test-reset")
            self.assertTrue(oc.admitted(rows, "arc-operator"))
            for account in ("roboforge-operator", "aegis-operator"): self.assertFalse(oc.admitted(rows, account))
        rows = oc.sitting_rows("sitting - - | c0test-reset " + SHA)
        self.assertTrue(oc.admitted(rows, "arc-operator"))
        self.assertFalse(oc.admitted(rows, "roboforge-operator"))
        for wire in ("c0test-reset main", "c0test-reset " + SHA + " extra", "other-reset " + SHA):
            with self.assertRaises(ValueError): oc.route(wire)

    def test_exact_proof_state_read_has_no_general_command_admission(self):
        text = (FILES / "platform-tofu").read_text()
        fn = text.split("# >>> reviewed-apply-args\n")[1].split("# <<< reviewed-apply-args")[0]
        for profile, stack, workspace, args, expected in (
                ("c0test-exact-proof", "tofu/customers", "", ["state", "pull"], 0),
                ("", "tofu/customers", "", ["state", "pull"], 1),
                ("c0test-exact-proof", "tofu/customers", "box-c0test", ["state", "pull"], 1),
                ("c0test-exact-proof", "tofu/grafana", "", ["state", "pull"], 1),
                ("c0test-exact-proof", "tofu/customers", "", ["state", "push", "arbitrary"], 1),
                ("c0test-exact-proof", "tofu/customers", "", ["state", "pull", "-state=arbitrary"], 1),
                ("c0test-exact-proof", "tofu/customers", "", ["apply", "pure.tfplan"], 1)):
            result = subprocess.run(["bash", "-c", fn + 'reviewed_apply_args "$@"', "test", stack, *args],
                                    env=dict(os.environ, workspace=workspace, PLATFORM_TOFU_PROFILE=profile), timeout=5)
            self.assertEqual(result.returncode, expected)

    def test_sudo_literal_is_arc_only(self):
        from jinja2 import Template
        template = (FILES.parent / "templates/openclaw-operator-sudoers.j2").read_text()
        for account in ("arc-operator", "roboforge-operator", "aegis-operator"):
            rendered=Template(template).render(ansible_managed="fixture",platform_cert_operator={"account":account})
            self.assertEqual("^c0test-reset(-plan)? [0-9a-f]{40}$" in rendered, account=="arc-operator")

    def test_client_arc_only_even_job_wrapped_or_window_embedded(self):
        client = load("reset_client", ROOT / "scripts/gateway/operator-client.py")
        for wire in ("c0test-reset-plan " + SHA, "c0test-reset " + SHA,
                     "job-start in reset-record c0test-reset " + SHA,
                     "sitting - - | c0test-reset " + SHA):
            with self.subTest(wire=wire):
                with self.assertRaisesRegex(KeyError, "gateway_host"):
                    client.request(wire, {"machine_identity": "prod-arc-haven"})
                for identity in ("prod-gw-c235hc-01", "prod-arc-maint-01"):
                    with self.assertRaises(client.Refused):client.request(wire, {"machine_identity": identity})

    def test_full_owner_preview_and_write_sequence_and_failures(self):
        for mode in ("preview", "apply", "config-refusal", "authority-fail", "host-fail", "post-drift-fail", "post-address-fail", "output-fail", "purge-fail"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                dest=Path(directory); tools=dest/"tools"; (tools/"sbin").mkdir(parents=True)
                selected=dest/"ansible/roles/gateway-runner/files";selected.mkdir(parents=True)
                for name in ("platform-reviewed-apply", "platform-tofu", "platform-customer-gateway", "platform-role-self"):
                    data=(FILES/name).read_bytes();(selected/name).write_bytes(data);(tools/"sbin"/name).write_bytes(data)
                helpers = tools/"libexec/platform-runner"; helpers.mkdir(parents=True)
                for name in ("platform-c0test-check-proof", "c0test-check-projection.json"):
                    data=(FILES/name).read_bytes();(selected/name).write_bytes(data);(helpers/name).write_bytes(data)
                (dest/"scripts/cloudflare").mkdir(parents=True)
                data=(ROOT/"scripts/cloudflare/mint-token").read_bytes()
                (dest/"scripts/cloudflare/mint-token").write_bytes(data);(tools/"sbin/mint-token").write_bytes(data)
                _, saved, _, _=self.output(False)
                effects=[]; receipts=[]; plan_calls=[]; first=self.host(); second=copy.deepcopy(first)
                if mode == "config-refusal":
                    host = first["resource_changes"][0]["change"]
                    host["after"]["metadata"] = [{"user_data": "SECRET-CANARY"}]
                    host["after"]["private_ip"] = None
                    host["after_sensitive"] = dict(host["before_sensitive"], **{
                        key: [False] for key in ("alerts", "backups", "capabilities", "config", "disk", "ipv4", "specs")})
                second["timestamp"]="2026-12-02T10:24:31Z"
                post=self.host(True)
                post["resource_drift"]=[self.drift()]
                post["prior_state"]={"values":{"root_module":{"resources":[{"address":ra.C0TEST_TUNNEL,
                    "mode":"managed","values":copy.deepcopy(self.drift()["change"]["after"])}]}}}
                if mode == "post-drift-fail": post["resource_drift"][0]["change"]["after"]["name"] = "wrong"
                if mode == "post-address-fail":
                    post["resource_changes"][0]["change"]["before"]["ipv4"] = []
                    post["resource_changes"][0]["change"]["after"]["ipv4"] = []
                plans=[first,second,post]
                def boundary(dest,stack,*args,**kw):
                    if args[0] == "plan": plan_calls.append(args)
                    if args[0]=="apply":
                        effects.append("host-apply")
                        if mode=="host-fail": raise ra.Refused("fixture failure")
                    if args[0] == "output" and mode == "output-fail" and "host-apply" in effects:
                        return subprocess.CompletedProcess([], 0, stdout=json.dumps({"wrong": {}}))
                    result=json.dumps(plans.pop(0)) if args[0]=="show" else json.dumps(saved) if args[0]=="output" else ""
                    return subprocess.CompletedProcess([],0,stdout=result)
                def rebind(*args,**kw):
                    effects.append("rebind" if kw else "authority")
                    if mode=="authority-fail":raise ra.Refused("fixture failure")
                def purge():
                    effects.append("purge")
                    if mode=="purge-fail":raise ra.Refused("fixture failure")
                    return {"verified_count":True,"empty":True,"token_revoked":True}
                def receipt(body, **kw):
                    receipts.append(copy.deepcopy(body))
                    effects.append("reserve" if kw else body["phase"])
                # The exact evaluator/ledger has its own real-Tofu suite. This
                # harness exercises unchanged mutation/receipt boundaries; its
                # ticket still enforces the original all-pass fixture guard.
                ticket=types.SimpleNamespace(validate=lambda plan:ra.c0test_reset_complete(plan))
                checks=types.SimpleNamespace(prove=lambda *a:ticket,start_context=lambda **kw:None,
                                             acquire=lambda generate:types.SimpleNamespace(plan=generate()))
                proof_owner=types.SimpleNamespace(Proof=lambda *a,**kw:checks)
                source=types.SimpleNamespace(PATH="/usr/bin:/bin",load=lambda name,*a:proof_owner if name=="c0test_check_proof" else object(),record=lambda *a:effects.append("floor"))
                with patch.multiple(ra,TOOLS=str(tools),TOFU=str(tools/"sbin/platform-tofu"),ROLE_SELF=str(tools/"sbin/platform-role-self"),RS=source,C0TEST_RESET_RECEIPT=str(dest/"receipt.json")), \
                     patch.object(ra,"SOURCE_SHA",SHA,create=True),patch.object(ra,"c0test_pin",return_value=["old-pin"]), \
                     patch.object(ra.shutil,"which",return_value="/installed/tofu"), \
                     patch.object(ra,"c0test_reset_module_plan",return_value=({}, {})), \
                     patch.object(ra,"tofu",side_effect=boundary),patch.object(ra,"c0test_reset_outputs",side_effect=lambda *a,**kw:effects.append("outputs")), \
                     patch.object(ra,"c0test_receipt",side_effect=receipt), \
                     patch.object(ra,"c0test_backup_rebind",side_effect=rebind),patch.object(ra,"c0test_reset_purge",side_effect=purge), \
                     patch.object(ra,"c0test_first_boot",side_effect=lambda *a:effects.append("first-boot")):
                    if mode == "config-refusal":
                        with self.assertRaisesRegex(ra.Refused, "changes host configuration") as failure:
                            ra.c0test_reset(str(dest), preview=False)
                        self.assertNotIn("SECRET-CANARY", str(failure.exception))
                        detail = json.loads(str(failure.exception).split(": ", 1)[1])
                        self.assertEqual(set(detail["fields"]), {"metadata", "private_ip"})
                        self.assertEqual(detail["private_ip"], {"before_private_ip_is_false": True,
                            "before_private_ip_is_true": False, "after_private_ip_is_null": True})
                        self.assertFalse(detail["metadata"]["full_user_data_equal"])
                        for summary in detail["mask_summaries"].values():
                            self.assertTrue(summary["before_sensitive"]["all_false"])
                            self.assertTrue(summary["after_sensitive"]["all_false"])
                    elif mode.endswith("fail"):
                        with self.assertRaises(ra.Applied):ra.c0test_reset(str(dest),preview=False)
                    else:self.assertEqual(ra.c0test_reset(str(dest),preview=mode=="preview"),0)
                for args in plan_calls:
                    self.assertEqual([a for a in args if a.startswith("-target=")],
                                     ["-target=" + ra.C0TEST_HOST, "-target=" + ra.C0TEST_BUILD_TOKEN])
                if mode == "config-refusal":
                    self.assertEqual(effects, []); self.assertEqual(receipts, [])
                    self.assertEqual(len(plan_calls), 1)
                    continue
                if mode == "apply": self.assertEqual(len(plan_calls), 3)
                if mode=="preview":self.assertEqual(effects,["outputs"])
                else:
                    self.assertLess(effects.index("reserve"),effects.index("authority"))
                    digest = hashlib.sha256(json.dumps(second, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
                    self.assertEqual(receipts[0]["plan_sha256"], digest)
                    if mode in ("post-drift-fail", "post-address-fail", "output-fail", "purge-fail", "apply"):
                        self.assertEqual(receipts[-1]["new_id"], "220000001")
                        self.assertIn("provider-identity-verified", effects)
                    if "purge" in effects:self.assertLess(effects.index("host-apply"),effects.index("purge"))
                    if mode=="purge-fail":
                        self.assertNotIn("rebind",effects);self.assertNotIn("first-boot",effects)
                        self.assertEqual(receipts[-1]["new_id"], "220000001")
                    if mode=="apply":self.assertLess(effects.index("purge"),effects.index("rebind"));self.assertEqual(effects[-1],"first-boot")


if __name__ == "__main__": unittest.main()
