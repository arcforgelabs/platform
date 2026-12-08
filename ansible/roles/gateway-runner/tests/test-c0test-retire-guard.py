#!/usr/bin/env python3
"""Local checks for fixed retirement refusal messages. No provider calls."""
import ast
import json
from pathlib import Path
import runpy
import subprocess
import sys
import unittest

GUARD = Path(__file__).resolve().parents[1] / "files/platform-c0test-retire-guard"
OWNER = runpy.run_path(str(GUARD))
CANARY = "private-plan-value-do-not-disclose"


def plan():
    changes = []
    for address, ident in OWNER["DELETE"].items():
        before = {"id": ident}
        firewall = address.endswith("linode_firewall.gateway")
        if firewall:
            before["devices"] = []
        changes.append(dict(address=address, mode="managed",
                            type="linode_firewall" if firewall else "cloudflare_record",
                            change=dict(actions=["delete"], before=before, after=None)))
    changes.append(dict(address=OWNER["LOCAL_SECRET"], mode="managed", type="random_bytes",
                        change=dict(actions=["delete"], before={"length": 32}, after=None)))
    bucket = {"id": OWNER["BUCKET_ID"], "name": OWNER["BUCKET_ID"]}
    changes.append(dict(address=OWNER["BUCKET"], previous_address=OWNER["OLD_BUCKET"],
                        mode="managed", type="cloudflare_r2_bucket",
                        change=dict(actions=["no-op"], before=bucket, after=bucket)))
    outputs = {name: dict(actions=["update"], before={"c0test": CANARY}, after={})
               for name in ("gateways", "host_secrets")}
    outputs["build_service_token"] = dict(actions=["no-op"], before=CANARY, after=CANARY)
    return dict(format_version="1.2", checks=[dict(status="pass", instances=[])],
                resource_changes=changes, output_changes=outputs)


def invoke(value):
    return subprocess.run([sys.executable, "-I", str(GUARD)], input=json.dumps(value),
                          capture_output=True, text=True, timeout=5, check=False)


class RefusalOutput(unittest.TestCase):
    def test_valid_retirement_stays_valid(self):
        result = invoke(plan())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["deletes"], OWNER["DELETE"])
        self.assertNotIn(CANARY, result.stdout + result.stderr)

    def test_fixed_reason_hides_plan_values(self):
        # Each disclosed reason must come from a literal in the trusted guard.
        tree = ast.parse(GUARD.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "need":
                self.assertIsInstance(node.args[1], ast.Constant)
                self.assertIsInstance(node.args[1].value, str)
        value = plan()
        value["complete"] = False
        result = invoke(value)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr.strip(),
                         "c0test retirement: incomplete or unsupported plan; no plan data disclosed")
        self.assertNotIn(CANARY, result.stderr)

    def test_saved_bool_input_labels_do_not_change_refusal(self):
        # OpenTofu 1.13.1 saves environment input before module conversion.
        cases = [(True, "boolean-true"), (False, "boolean-false"),
                 ("true", "string-true"), ("false", "string-false"),
                 (CANARY, "other"), (1, "other"), ({"value": CANARY}, "other")]
        for raw, label in cases:
            with self.subTest(label=label, raw=raw):
                value = plan()
                value["variables"] = {"c0test_retirement": {"value": raw}}
                value["resource_changes"].append(dict(
                    address="cloudflare_zero_trust_device_default_profile.warp[0]",
                    mode="managed", type="cloudflare_zero_trust_device_default_profile",
                    change=dict(actions=["update"], before={"policy_id": CANARY},
                                after={}, after_unknown={"policy_id": True})))
                result = invoke(value)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, "")
                self.assertIn("saved-retirement-input/" + label, result.stderr)
                self.assertIn("policy-id-mask/true", result.stderr)
                self.assertIn("unknown planned resource value", result.stderr)
                self.assertNotIn(CANARY, result.stderr)

    def test_profile_schema_fields_are_named_without_values(self):
        value = plan()
        value["resource_changes"].append(dict(
            address="cloudflare_zero_trust_device_default_profile.warp[0]",
            change=dict(actions=["update"], before={},
                        after={"service_mode_v2": CANARY,
                               "enable_device_credential_authentication": CANARY},
                        after_unknown={"policy_id": True})))
        result = invoke(value)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("saved-retirement-input/missing", result.stderr)
        self.assertIn("warp-profile/service_mode_v2/missing", result.stderr)
        self.assertIn("warp-profile/enable_device_credential_authentication/missing", result.stderr)
        self.assertNotIn(CANARY, result.stderr)

    def test_schema_failure_keeps_generic_message(self):
        result = invoke({CANARY: CANARY})
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr.strip(),
                         "c0test retirement: plan does not prove the fixed retirement; no plan data disclosed")
        self.assertNotIn(CANARY, result.stderr)


if __name__ == "__main__":
    unittest.main()
