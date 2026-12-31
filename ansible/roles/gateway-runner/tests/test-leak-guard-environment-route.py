#!/usr/bin/env python3
"""Actual shell lifecycle/filesystem/admission; offline provider and ownership fixtures.

Root uid/gid metadata alone is replaced for unprivileged fixtures. Actual modes,
links, guard, hashing, persistence and consumed-plan transitions run unchanged.
"""
import contextlib
import copy
import fcntl
import hashlib
import importlib.machinery
import importlib.util
import itertools
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[4]
SCRIPT = ROOT / "ansible/roles/gateway-runner/files/platform-tofu"
SOURCE = SCRIPT.read_text()
SHA = "a" * 40
ID = "b" * 64

def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


ROBOFORGE_HOST = load(
    "operator_host", Path(__file__).with_name("fixtures") / "operator-host.py"
).roboforge_host()

forced = load("env_forced", ROOT / "ansible/roles/gateway-runner/files/platform-operator-command")
client = load("env_client", ROOT / "scripts/gateway/operator-client.py")
reviewed = load("env_reviewed", ROOT / "ansible/roles/gateway-runner/files/platform-reviewed-apply")
guard_test = load("env_fixture", SCRIPT.parent.parent / "tests/test-leak-guard-cut.py")

class Route(unittest.TestCase):
    def test_exact_parser_identity_sudo_and_hardware_gate(self):
        import jinja2
        templates = jinja2.Environment(loader=jinja2.FileSystemLoader(str(SCRIPT.parent.parent / "templates")))
        for mode in ("plan", "apply", "reconcile"):
            wire = f"1646 leak-guard-environment-{mode} {SHA}" + (f" {ID}" if mode != "plan" else "")
            rows = forced.commands(wire)
            self.assertEqual(rows, [("/usr/local/sbin/platform-reviewed-apply", f"leak-guard-environment-{mode}", SHA,
                                    *((ID,) if mode != "plan" else ()))])
            self.assertEqual(forced.needs_go(rows), mode == "apply")
            self.assertIsNone(forced.gate(wire, rows))  # installed owner consumes its turn
            self.assertEqual(forced.owner_go(rows), mode == "apply")
            for account, allowed in (("arc-operator", True), ("aegis-operator", False), ("roboforge-operator", False)):
                self.assertEqual(forced.admitted(rows, account), allowed)
                rendered = templates.get_template("openclaw-operator-sudoers.j2").render(
                    ansible_managed="fixture", platform_cert_operator={"account": account})
                self.assertEqual("^leak-guard-environment-" in rendered, allowed)
                if allowed:
                    pattern = re.search(r"/usr/local/sbin/platform-reviewed-apply (\^leak-guard-environment-" + mode + r"[^,\n]+)", rendered)[1]
                    self.assertRegex(" ".join(rows[0][1:]), pattern)
                    self.assertIsNone(re.fullmatch(pattern, " ".join(rows[0][1:]) + " --other"))
            for form in (wire, "admit " + wire, "job-start-as arc in env-cut " + wire):
                with self.assertRaisesRegex(KeyError, "gateway_host"):
                    client.request(form, {"machine_identity": "prod-arc-haven"})
                for identity in ("prod-arc-maint-01", ROBOFORGE_HOST):
                    with self.assertRaises(client.Refused):
                        client.request(form, {"machine_identity": identity})
        wire = f"1646 leak-guard-environment-apply {SHA} {ID}"
        sitting = forced.commands("sitting - - | " + wire)
        for account in ("arc-operator", "roboforge-operator", "aegis-operator"):
            self.assertEqual(forced.admitted(sitting, account), account == "arc-operator")
        for invalid in (wire.replace(SHA, "main"), wire.replace(SHA, SHA[:7]), wire.replace(ID, ID[:40]),
                        wire + " extra", wire.replace("apply", "plan"), wire.rsplit(" ", 1)[0],
                        wire.replace(ID, "../" + ID), wire.replace("1646 ", "1118 ")):
            with self.subTest(wire=invalid):
                with self.assertRaises(ValueError): forced.commands(invalid)
                with self.assertRaises(client.Refused): client.request(invalid, {})

    def test_dispatcher_selects_only_fixed_registered_environment_modes(self):
        for args in (["leak-guard-environment-plan", SHA], ["leak-guard-environment-apply", SHA, ID], ["leak-guard-environment-reconcile", SHA, ID]):
            with patch.object(reviewed.os, "geteuid", return_value=0), patch.object(reviewed, "environment_dispatch", return_value=0) as dispatch:
                self.assertEqual(reviewed.main(args), 0)
                dispatch.assert_called_once_with(args)
                # Actual context/clean env/saved-plan/source behavior is proved
                # by test-platform-job-context's real main/process flow.
        for args in (["leak-guard-environment-plan", SHA, ID], ["leak-guard-environment-apply", SHA],
                     ["leak-guard-environment-apply", SHA, ID, "--other"], ["leak-guard-environment-plan", "main"]):
            with patch.object(reviewed.os, "geteuid", return_value=0), patch.object(reviewed.subprocess, "run") as run:
                with self.assertRaises(SystemExit): reviewed.main(args)
                run.assert_not_called()
        with patch.object(reviewed.os, "geteuid", return_value=1000), patch.object(reviewed.subprocess, "run") as run:
            with self.assertRaises(SystemExit): reviewed.main(["leak-guard-environment-plan", SHA])
            run.assert_not_called()

    def test_reconcile_exact_arity_no_options_or_hardware_grant(self):
        wire = f"1646 leak-guard-environment-reconcile {SHA} {ID}"
        for invalid in (wire.rsplit(" ", 1)[0], wire + " --apply", wire.replace(SHA, "main"),
                        wire.replace(ID, ID[:40]), wire.replace(ID, "../" + ID), wire.replace("1646", "1118")):
            with self.assertRaises(ValueError): forced.commands(invalid)
            with self.assertRaises(client.Refused): client.request(invalid, {})
        for args in (["leak-guard-environment-reconcile", SHA], ["leak-guard-environment-reconcile", SHA, ID, "--apply"]):
            with patch.object(reviewed.subprocess, "run") as run:
                with self.assertRaises(SystemExit): reviewed.main(args)
                run.assert_not_called()
        rows = forced.commands(wire)
        self.assertEqual(forced.lane_key(rows), "reviewed-apply.leak-guard-environment-reconcile")
        self.assertFalse(forced.needs_go(rows))
        # A no-stop read must not be turned into a hardware sitting/grant.
        with self.assertRaisesRegex(ValueError, "only YubiKey"):
            forced.commands("sitting - - | " + wire)

    def test_gate_failure_prevents_owner_execution(self):
        wire = f"1646 leak-guard-environment-apply {SHA} {ID}"
        with patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), \
                patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name="arc-operator")), \
                patch.object(forced.sys, "argv", ["selector"]), \
                patch.object(forced.subprocess, "run", return_value=subprocess.CompletedProcess([], 5)) as run, \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(forced.main(), 5)
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[0], ["/usr/bin/sudo", "-n", *forced.commands(wire)[0]])

class ObservationCodes(unittest.TestCase):
    """Exercise the actual private-plan parser without credentials or providers."""
    def observe(self, raw, rc="0", shown="true", missing=False):
        code = SOURCE.split("<<'LEAK_GUARD_OBSERVE'", 1)[1].split("\nLEAK_GUARD_OBSERVE", 1)[0]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plan.json"
            if not missing:
                path.write_text(raw)
            result = subprocess.run(["python3", "-I", "-", rc, shown, str(path), str(path)],
                                    input=code, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("never-print", result.stdout + result.stderr)
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout)

    def noop(self):
        plan = guard_test.plan()
        for row in plan["resource_changes"]:
            change = row["change"]
            change.update(actions=["no-op"], before=copy.deepcopy(change["after"]), after_unknown={})
        return plan

    def test_every_success_plan_refusal_category_is_fixed_and_deterministic(self):
        cases = [
            ("json-syntax", "never-print-invalid"),
            ("json-duplicate", '{"never-print-key":1,"never-print-key":2}'),
            ("json-nonfinite", '{"never-print-key":NaN}'),
            ("json-nonfinite", '{"never-print-key":Infinity}'),
            ("json-nonfinite", '{"never-print-key":-Infinity}'),
            ("json-depth", '[' * 100000 + '0' + ']' * 100000),
            ("plan-type", '[]'),
            ("missing-rows", '{}'),
            ("rows-type", '{"resource_changes":null}'),
            ("row-shape", '{"resource_changes":[null]}'),
        ]
        def add(code, mutate, rc="0"):
            plan = self.noop()
            mutate(plan, plan["resource_changes"][0], plan["resource_changes"][0]["change"])
            cases.append((code, json.dumps(plan), rc))
        for key, value in (("errored", True), ("deferred_changes", ["never-print"])):
            add("plan-flags", lambda p, r, c, k=key, v=value: p.update({k: v}))
        add("output-changes", lambda p, r, c: p.update(output_changes={"never-print": "never-print"}))
        add("resource-drift", lambda p, r, c: p.update(resource_drift=["never-print"]))
        for mutate in (lambda p, r, c: r.pop("address"), lambda p, r, c: r.update(address=[]),
                       lambda p, r, c: r.update(change=[]), lambda p, r, c: r.pop("change"),
                       lambda p, r, c: c.pop("actions")):
            add("row-shape", mutate)
        add("duplicate-resource", lambda p, r, c: p["resource_changes"].append(copy.deepcopy(r)))
        for mutate in (lambda p, r, c: r.update(previous_address="never-print"),
                       lambda p, r, c: r.update(deposed="never-print"),
                       lambda p, r, c: c.update(importing="never-print"),
                       lambda p, r, c: c.update(generated_config="never-print")):
            add("resource-metadata", mutate)
        add("unexpected-resource-action", lambda p, r, c: p["resource_changes"].append(
            dict(address="never-print", change=dict(actions=["delete"]))))
        for actions in (["delete"], None, "never-print", {"never-print": True}):
            add("resource-actions", lambda p, r, c, a=actions: c.update(actions=a))
        for mutate in (lambda p, r, c: c.pop("after"), lambda p, r, c: c.pop("before"),
                       lambda p, r, c: c.update(after=[]), lambda p, r, c: c.update(before=[])):
            add("resource-shape", mutate)
        for key in ("before", "after"):
            add("resource-fields", lambda p, r, c, k=key: c[k].update({"never-print-key": "never-print-value"}))
        add("missing-wanted", lambda p, r, c: c["after"].pop("repository"))
        add("wanted-mismatch", lambda p, r, c: c["after"].update(repository="never-print"))
        add("wanted-mismatch", lambda p, r, c: c["after"].update(can_admins_bypass=0))
        add("unknown-values", lambda p, r, c: c.update(after_unknown={"never-print": True}))
        for key in ("after_unknown", "after_sensitive", "before_sensitive"):
            add("metadata-type", lambda p, r, c, k=key: c.update({k: {"never-print": "never-print"}}))
        for key in ("after_sensitive", "before_sensitive"):
            add("sensitive-values", lambda p, r, c, k=key: c.update({k: {"never-print": True}}))
        add("action-state-mismatch", lambda p, r, c: c.update(before=None))
        add("action-state-mismatch", lambda p, r, c: c.update(actions=["create"]))
        add("action-state-mismatch", lambda p, r, c: c["before"].update(can_admins_bypass=True))
        add("missing-targets", lambda p, r, c: p["resource_changes"].pop(0))
        add("exit-mismatch", lambda p, r, c: None, "2")
        add("exit-mismatch", lambda p, r, c: c.update(actions=["update"]))
        for index, case in enumerate(cases):
            code, raw, *rc = case
            with self.subTest(code=code, index=index):
                first = self.observe(raw, rc=rc[0] if rc else "0")
                # Python 3.14 can parse this deep array without recursion.
                # Both parser paths must refuse it and disclose no input.
                if code == "json-depth":
                    self.assertIn(first["refusal_code"], ("json-depth", "plan-type"))
                    code = first["refusal_code"]
                expected = dict(exit_code=int(rc[0]) if rc else 0,
                    classification="refused", resources=[], refusal_code=code)
                if code == "resource-drift":
                    expected["drift_facts"] = dict(status="unavailable", resources=[], unrelated_count=0)
                self.assertEqual(first, expected)
                self.assertEqual(first, self.observe(raw, rc=rc[0] if rc else "0"))
        for code, kwargs in (("show-failed", dict(shown="false")), ("json-read", dict(missing=True))):
            self.assertEqual(self.observe("{}", **kwargs), dict(exit_code=0,
                classification="refused", resources=[], refusal_code=code))

    def drift(self, rows):
        plan = self.noop()
        plan["resource_drift"] = rows
        result = self.observe(json.dumps(plan))
        self.assertEqual(result["classification"], "refused")
        self.assertEqual(result["refusal_code"], "resource-drift")
        self.assertEqual(result["resources"], [])
        return result["drift_facts"]

    def test_refresh_drift_facts_are_bounded_and_never_values(self):
        rows = copy.deepcopy(self.noop()["resource_changes"])
        row = rows[0]
        row["change"]["actions"] = ["update"]
        row["change"]["before"]["can_admins_bypass"] = True
        row["change"]["before"]["never-print-field"] = "never-print-value"
        row["change"]["after"]["repository"] = "never-print-value"
        rows.append(dict(address="never-print-address", change=dict(
            actions=["never-print-action"], before={}, after={})))
        facts = self.drift(rows)
        self.assertEqual(facts["status"], "available")
        self.assertEqual(facts["unrelated_count"], 1)
        self.assertEqual(len(facts["resources"]), 2)
        found = next(r for r in facts["resources"] if r["address"] == row["address"])
        self.assertEqual(found["unknown_field_count"], 1)
        self.assertEqual(found["action"], "update")
        fields = {f["field"]: f for f in found["changed_fields"]}
        self.assertFalse(fields["can_admins_bypass"]["before_desired_match"])
        self.assertTrue(fields["can_admins_bypass"]["after_desired_match"])
        self.assertFalse(fields["repository"]["after_desired_match"])
        row["change"]["before"]["prevent_self_review"] = 0
        type_fields = self.drift([row])["resources"][0]["changed_fields"]
        self.assertIn("prevent_self_review", [field["field"] for field in type_fields])
        row["change"]["actions"] = ["never-print-action"]
        self.assertEqual(next(r for r in self.drift([row])["resources"])["action"], "other")
        for actions, category in ((["delete", "create"], "replace"), (["create", "delete"], "replace"),
                                  (["read"], "read"), (["delete"], "delete")):
            row["change"]["actions"] = actions
            self.assertEqual(self.drift([row])["resources"][0]["action"], category)

    def test_refresh_drift_malformed_limits_and_sensitive_are_all_or_nothing(self):
        row = copy.deepcopy(self.noop()["resource_changes"][0])
        unavailable = dict(status="unavailable", resources=[], unrelated_count=0)
        cases = ["never-print", {"never-print": True}, [None], [row, row], [row] * 65]
        for key, value in (("actions", "never-print"), ("actions", []), ("actions", [1]),
                           ("actions", ["update"] * 3), ("before", []), ("after", 1),
                           ("after", {str(i): "never-print" for i in range(65)})):
            bad = copy.deepcopy(row)
            bad["change"][key] = value
            cases.append([bad])
        for key in ("after_sensitive", "before_sensitive", "after_unknown"):
            for value in ({"never-print": True}, {"never-print": "never-print"}, 1):
                bad = copy.deepcopy(row)
                bad["change"][key] = value
                cases.append([bad])
        bad = copy.deepcopy(row)
        bad["address"] = []
        cases.extend(([bad], [row, dict(address="never-print", change={})]))
        for rows in cases:
            with self.subTest(index=cases.index(rows)):
                self.assertEqual(self.drift(rows), unavailable)

    def refresh_plan(self, before=None, after=0):
        plan = self.noop()
        row = copy.deepcopy(plan["resource_changes"][0])
        row.update(mode="managed", type="github_repository_environment", name="leak_guard",
                   provider_name="registry.opentofu.org/integrations/github")
        row["change"].update(actions=["update"], before_sensitive={}, after_sensitive={})
        row["change"]["before"]["wait_timer"] = before
        row["change"]["after"]["wait_timer"] = after
        plan["resource_drift"] = [row]
        return plan

    def test_exact_no_delay_refresh_both_directions(self):
        for before, after in ((None, 0), (0, None)):
            plan = self.refresh_plan(before, after)
            result = self.observe(json.dumps(plan))
            self.assertEqual(result["classification"], "empty")
            self.assertNotIn("refusal_code", result)
            self.assertEqual(result["recognized_refresh"], dict(code="wait-timer-null-zero",
                address=guard_test.ENV, field="wait_timer", canonical="no-delay"))
            facts = result["drift_facts"]
            self.assertEqual(facts["unrelated_count"], 0)
            resource = facts["resources"][0]
            self.assertEqual(resource["unknown_field_count"], 0)
            self.assertEqual(resource["changed_fields"], [dict(field="wait_timer",
                before_present=True, after_present=True, before_desired_match=True, after_desired_match=True)])
            row = plan["resource_drift"][0]
            row["change"]["after_unknown"] = dict(wait_timer=False, id=False,
                deployment_branch_policy=[dict(custom_branch_policies=False)])
            self.assertEqual(self.observe(json.dumps(plan))["classification"], "empty")

    def test_no_delay_refresh_refuses_all_other_shapes(self):
        cases = []
        def add(mutate):
            plan = self.refresh_plan()
            mutate(plan, plan["resource_drift"][0], plan["resource_drift"][0]["change"])
            cases.append(plan)
        for key in ("before", "after"):
            for value in (1, False, True, 0.0):
                add(lambda p, r, c, k=key, v=value: c[k].update(wait_timer=v))
            add(lambda p, r, c, k=key: c[k].pop("wait_timer"))
            for field, value in (("id", "never-print"), ("repository_id", 1),
                                 ("can_admins_bypass", 0), ("repository", "never-print"),
                                 ("never-print", False)):
                add(lambda p, r, c, k=key, f=field, v=value: c[k].update({f: v}))
        for value in (None, 0):
            add(lambda p, r, c, v=value: (c["before"].update(wait_timer=v), c["after"].update(wait_timer=v)))
        for field in ("id", "repository_id"):
            add(lambda p, r, c, f=field: (c["before"].update({f: 0}), c["after"].update({f: False})))
        add(lambda p, r, c: p["resource_drift"].append(copy.deepcopy(r)))
        add(lambda p, r, c: p["resource_drift"].append(dict(address="never-print", change={})))
        add(lambda p, r, c: r.update(address=guard_test.BRANCH))
        for field in ("previous_address", "deposed", "index", "never-print"):
            add(lambda p, r, c, f=field: r.update({f: None}))
        for field in ("importing", "generated_config", "replace_paths", "never-print"):
            add(lambda p, r, c, f=field: c.update({f: None}))
        for field in ("mode", "type", "name", "provider_name"):
            add(lambda p, r, c, f=field: r.update({f: "never-print"}))
        for field in ("after_unknown", "before_sensitive", "after_sensitive"):
            for value in (True, 0, None, [], {"wait_timer": True}, {"wait_timer": 0},
                          {"never-print": False}, {"id": {}}, {"reviewers": [False]},
                          {"deployment_branch_policy": [{"never-print": False}]},
                          {"deployment_branch_policy": [False, False]}):
                add(lambda p, r, c, f=field, v=value: c.update({f: v}))
        for actions in (["no-op"], ["create"], ["delete"], ["update", "update"]):
            add(lambda p, r, c, a=actions: c.update(actions=a))
        for index, plan in enumerate(cases):
            with self.subTest(index=index):
                result = self.observe(json.dumps(plan))
                self.assertEqual(result["classification"], "refused")
                self.assertEqual(result["refusal_code"], "resource-drift")
                self.assertNotIn("recognized_refresh", result)

    def test_recognized_refresh_never_replaces_noop_exit_and_policy_proof(self):
        plan = self.refresh_plan()
        plan.pop("resource_changes")
        self.assertEqual(self.observe(json.dumps(plan))["refusal_code"], "missing-rows")
        plan = self.refresh_plan()
        self.assertEqual(self.observe(json.dumps(plan), rc="2")["classification"], "refused")
        plan["resource_changes"][0]["change"]["actions"] = ["update"]
        self.assertEqual(self.observe(json.dumps(plan), rc="2")["classification"], "bounded-drift")
        self.assertEqual(self.observe(json.dumps(plan))["refusal_code"], "exit-mismatch")
        for key in ("before", "after"):
            plan = self.refresh_plan()
            plan["resource_changes"][0]["change"][key]["can_admins_bypass"] = 0
            self.assertEqual(self.observe(json.dumps(plan))["classification"], "refused")

    def test_refusal_arguments_are_source_literals_not_provider_data(self):
        import ast
        code = SOURCE.split("<<'LEAK_GUARD_OBSERVE'", 1)[1].split("\nLEAK_GUARD_OBSERVE", 1)[0]
        for node in ast.walk(ast.parse(code)):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "refuse":
                self.assertFalse(node.keywords)
                self.assertLessEqual(len(node.args), 1)
                if node.args:
                    self.assertIsInstance(node.args[0], ast.Constant)
                    self.assertRegex(node.args[0].value, r"^[a-z]+(?:-[a-z]+)*$")

    def test_noop_and_bounded_drift_still_pass_without_refusal(self):
        plan = self.noop()
        result = self.observe(json.dumps(plan))
        self.assertEqual(result["classification"], "empty")
        self.assertNotIn("refusal_code", result)
        change = plan["resource_changes"][0]["change"]
        change.update(actions=["update"])
        change["before"]["can_admins_bypass"] = True
        result = self.observe(json.dumps(plan), rc="2")
        self.assertEqual(result["classification"], "bounded-drift")
        self.assertNotIn("refusal_code", result)

class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.base.chmod(0o700)
        self.plan = guard_test.plan()
        self.plan["resource_changes"].append(dict(address="github_issue_label.private", change=dict(
            actions=["no-op"], before={"private": "never-print-fixture"}, after={"private": "never-print-fixture"})))
        (self.base / "provider-plan.json").write_text(json.dumps(self.plan))
        (self.base / "state").write_text('{"serial":1,"lineage":"fixture"}')
        (self.base / "saved").mkdir(mode=0o700)
        (self.base / "work").mkdir()
        (self.base / "record-driver.py").write_text("""import os,sys,types
from pathlib import Path
from unittest.mock import patch
original = Path.lstat
def owned(path, *args, **kwargs):
    st = original(path, *args, **kwargs)
    bad = os.environ.get('BAD_OWNER') == str(path)
    return types.SimpleNamespace(st_uid=1 if bad else 0,st_gid=0,st_mode=st.st_mode,
                                 st_nlink=st.st_nlink,st_size=st.st_size)
with patch.object(Path, 'lstat', owned):
    exec(compile(sys.stdin.read(), '<actual-record>', 'exec'))
""")
        (self.base / "provider.py").write_text("""import os,sys,hashlib,json
from pathlib import Path
base=Path(sys.argv[1]); args=sys.argv[2:]
with (base/'events').open('a') as f:f.write('tofu:'+ ' '.join(args)+'\\n')
if args[0]=='state': print((base/'state').read_text())
elif args[0]=='show':
    if os.environ.get('SHOW_FAIL') and Path(args[-1]).name=='postplan':
        print('never-print-show-error',file=sys.stderr); sys.exit(1)
    print(Path(args[-1]).read_text())
elif args[0]=='plan':
    if os.environ.get('REQUIRE_ACTIONS_TOKEN') and '-json' in args:
        assert os.environ.get('GITHUB_TOKEN') == 'ghs_' + 'A'*40, 'provider needs Actions read'
    # R2 read credentials cannot create the remote state-lock object.
    if os.environ.get('READONLY_BACKEND') and '-lock=false' not in args:
        print('read-only backend cannot create lock',file=sys.stderr); sys.exit(1)
    out=next((x[5:] for x in args if x.startswith('-out=')),None)
    if out:
        assert '-target=github_repository_environment_deployment_policy.leak_guard_main' in args
        if '-detailed-exitcode' in args:
            if (base/'postplan.json').exists(): data=(base/'postplan.json').read_bytes()
            else:
                data=json.loads((base/'provider-plan.json').read_text())
                for row in data['resource_changes']:
                    change=row['change']; change.update(actions=['no-op'],before=change['after'],after_unknown={})
                data=json.dumps(data).encode()
            Path(out).write_bytes(data)
            if (base/'diagnostics.jsonl').exists():
                assert '-json' in args
                sys.stdout.buffer.write((base/'diagnostics.jsonl').read_bytes())
            else:
                print('never-print-postplan-secret')
                print('never-print-postplan-diagnostic',file=sys.stderr)
            sys.exit(int(os.environ.get('POSTPLAN_EXIT','0')))
        Path(out).write_bytes((base/'provider-plan.json').read_bytes())
        if os.environ.get('CHANGE_DURING_PLAN'): (base/'state').write_text('changed')
        if (base/'state-after-plan').exists(): (base/'state').write_bytes((base/'state-after-plan').read_bytes())
        if os.environ.get('PROVIDER_ERROR'): print('never-print-provider-error',file=sys.stderr)
    else: sys.exit(int(os.environ.get('POSTPLAN_EXIT','0')))
elif args[0]=='apply':
    saved=Path(args[-1]); assert (saved.parent/'status').read_text()=='applying\\n'
    assert (base/'floor').read_text().strip()=='a'*40
    (base/'applied-bytes').write_text(hashlib.sha256(saved.read_bytes()).hexdigest())
    with (base/'events').open('a') as f:f.write('effect\\n')
    sys.exit(int(os.environ.get('APPLY_EXIT','0')))
elif args[0]!='init': raise AssertionError(args)
""")
        broker = self.base / "platform-github-token"
        broker.write_text('#!/bin/bash\nprintf "mint:%s\\n" "$1" >>"$BASE/events"\n'
                          '[ -z "${MINT_FAIL-}" ] || { echo never-print-mint-error >&2; exit 1; }\n'
                          'printf "%s\\n" "${MINT_OUTPUT-ghs_' + "A" * 40 + '}"\n')
        broker.chmod(0o700)
        functions = "check_leak_guard_plan() {" + SOURCE.split("check_leak_guard_plan() {", 1)[1].split("\napply() {", 1)[0]
        functions = functions.replace('python3 -I - "$@" "$SELF" "$state_hash"',
                                      'python3 -I "$BASE/record-driver.py" "$@" "$SELF" "$state_hash"')
        (self.base / "functions").write_text(functions)
        (self.base / "harness").write_text(r'''set -euo pipefail
umask 077
BASE="$1"; action="$2"; ident="$3"; SELF="$4"
export BASE; LIBEXEC="$BASE"
TOOLS=/opt/platform-tools/releases/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
LEAK_GUARD_SAVED_DIR="$BASE/saved"; tmp="$(mktemp -d "$BASE/work/job.XXXXXX")"
trap 'rm -rf "$tmp"' EXIT
workspace=""; applied="$BASE/floor"
source "$BASE/functions"
die() { echo "$*" >&2; exit 1; }
usage() { exit 2; }
main_commit() { [[ "$1" =~ ^[0-9a-f]{40}$ ]] || exit 2; }
lock() { echo lock >>"$BASE/events"; exec 9>"$BASE/stack.lock"; flock -x 9; exec 8>"$BASE/role.lock"; flock -s 8; }
main_source() {
  echo source >>"$BASE/events"
  src="$tmp/source"; mkdir -p "$src/tree/tofu/github" "$src/tree/ansible/roles/gateway-runner/files"
  cp "$SELF" "$src/tree/ansible/roles/gateway-runner/files/platform-tofu"
  [ -z "$(printenv FAIL_SOURCE || true)" ] || echo mismatch >>"$src/tree/ansible/roles/gateway-runner/files/platform-tofu"
  cd "$src/tree"
}
root_dir() { [ -d "$1" ] && [ ! -L "$1" ]; }
trusted() { :; }
load_env() { echo credentials >>"$BASE/events"; if [ "$1" = plan ]; then echo readonly >>"$BASE/events"; export READONLY_BACKEND=1; else unset READONLY_BACKEND; fi; }
leak_guard_reconcile_ancestry() { echo ancestry >>"$BASE/events"; [ -z "$(printenv FAIL_ANCESTRY || true)" ]; }
leak_guard_preflight() { echo "preflight:$1" >>"$BASE/events"; [ "$(printenv FAIL_PREFLIGHT || true)" != "$1" ]; }
applied_commit() { echo floor >>"$BASE/events"; printf '%s\n' "$1" >"$applied"; }
tofu() { python3 -I "$BASE/provider.py" "$BASE" "$@"; }
if [ "$action" = plan ]; then leak_guard_environment plan aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
else leak_guard_environment "$action" aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa "$ident"; fi
''')

    def run_route(self, action, ident="", **env):
        return subprocess.run(["bash", str(self.base / "harness"), str(self.base), action, ident, str(SCRIPT)],
                              env={"PATH": "/usr/bin:/bin", "MINT_FAIL": "", "MINT_OUTPUT": "ghs_" + "A" * 40, **env}, text=True, capture_output=True)

    def prepare(self):
        result = self.run_route("plan")
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertNotIn("never-print-fixture", result.stdout + result.stderr)
        self.assertEqual(len(receipt["resources"]), 2)
        self.assertEqual(receipt["source"], SHA)
        ident = receipt["plan_id"]
        self.assertRegex(ident, "^[0-9a-f]{64}$")
        return ident, self.base / "saved" / ident

    def checked_state(self):
        return dict(version=4, terraform_version="1.13.1", serial=1, lineage="fixture", number=1,
                    outputs={"fixture": {"value": ["one", "two"], "type": ["list", "string"]}},
                    resources=[{"type": "fixture", "instances": [
                        {"attributes": {"private": "never-print-state", "values": [1, 2]}},
                        {"attributes": {"id": "second"}}]}, {"type": "other", "instances": []}],
                    check_results=[
                        {"object_kind": kind, "config_addr": address, "status": "pass", "objects": [
                            {"object_addr": address + '["one"]', "status": "pass"},
                            {"object_addr": address + '["two"]', "status": "pass"}]}
                        for kind, address in (("resource", "fixture.a"), ("resource", "fixture.b"),
                                              ("var", "var.input"))])

    def state_permutations(self):
        state = self.checked_state()
        # Each outer permutation includes independently reversed object results.
        for index, checks in enumerate(itertools.permutations(state["check_results"])):
            changed = copy.deepcopy(state)
            changed["check_results"] = copy.deepcopy(list(checks))
            for row_index, row in enumerate(changed["check_results"]):
                if (index + row_index) % 2:
                    row["objects"].reverse()
            yield changed

    def test_check_order_permutations_pass_plan_and_saved_apply(self):
        for state in self.state_permutations():
            with self.subTest(order=[r["config_addr"] for r in state["check_results"]]):
                (self.base / "state").write_text(json.dumps(self.checked_state()))
                (self.base / "state-after-plan").write_text(json.dumps(state, sort_keys=True, indent=2))
                ident, saved = self.prepare()
                # Planning saw both serializations; saved apply must bind the same state too.
                (self.base / "state").write_text(json.dumps(state))
                result = self.run_route("apply", ident)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual((saved / "status").read_text(), "applied\n")
                self.assertNotIn("never-print-state", result.stdout + result.stderr)
                (self.base / "floor").unlink()

    def state_changes(self):
        base = self.checked_state()
        changes = [
            ("serial", lambda s: s.update(serial=2)),
            ("lineage", lambda s: s.update(lineage="different")),
            ("resource value", lambda s: s["resources"][0]["instances"][0]["attributes"].update(private="different")),
            ("resource order", lambda s: s["resources"].reverse()),
            ("instance order", lambda s: s["resources"][0]["instances"].reverse()),
            ("attribute array order", lambda s: s["resources"][0]["instances"][0]["attributes"]["values"].reverse()),
            ("output order", lambda s: s["outputs"]["fixture"]["value"].reverse()),
            ("check status", lambda s: s["check_results"][0].update(status="fail")),
            ("object status", lambda s: s["check_results"][0]["objects"][0].update(status="fail")),
            ("check identity", lambda s: s["check_results"][0].update(config_addr="fixture.changed")),
            ("check kind", lambda s: s["check_results"][0].update(object_kind="output")),
            ("object identity", lambda s: s["check_results"][0]["objects"][0].update(object_addr="fixture.changed")),
            ("extra check value", lambda s: s["check_results"][0].update(extra=["new"])),
            ("precision", lambda s: s.update(number=1.0000000000000002)),
        ]
        for label, mutate in changes:
            changed = copy.deepcopy(base)
            mutate(changed)
            yield label, json.dumps(changed)

    def malformed_states(self):
        base = self.checked_state()
        changes = [
            ("checks not list", lambda s: s.update(check_results={})),
            ("check not object", lambda s: s["check_results"].append(None)),
            ("duplicate check", lambda s: s["check_results"].append(copy.deepcopy(s["check_results"][0]))),
            ("duplicate object", lambda s: s["check_results"][0]["objects"].append(copy.deepcopy(s["check_results"][0]["objects"][0]))),
            ("objects not list", lambda s: s["check_results"][0].update(objects={})),
            ("object not object", lambda s: s["check_results"][0]["objects"].append(None)),
        ]
        for field in ("object_kind", "config_addr"):
            for invalid in (None, "", " ", 1, [], {}):
                changes.append((f"bad {field} {invalid!r}",
                                lambda s, f=field, v=invalid: s["check_results"][0].update({f: v})))
            changes.append((f"missing {field}", lambda s, f=field: s["check_results"][0].pop(f)))
        for invalid in (None, "", " ", 1, [], {}):
            changes.append((f"bad object_addr {invalid!r}",
                            lambda s, v=invalid: s["check_results"][0]["objects"][0].update(object_addr=v)))
        changes.append(("missing object_addr", lambda s: s["check_results"][0]["objects"][0].pop("object_addr")))
        for label, mutate in changes:
            changed = copy.deepcopy(base)
            mutate(changed)
            yield label, json.dumps(changed)
        raw = json.dumps(base)
        yield "duplicate top key", raw[:-1] + ',"serial":1}'
        yield "duplicate nested key", raw.replace('"status": "pass"', '"status": "fail", "status": "pass"', 1)
        for invalid in ("null", "[]", "not-json", '{"number":NaN}', '{"number":Infinity}'):
            yield invalid, invalid

    def assert_state_refused_in_both_modes(self, label, raw):
        initial = json.dumps(self.checked_state())
        (self.base / "state").write_text(initial)
        ident, saved = self.prepare()
        (self.base / "events").write_text("")
        (self.base / "state").write_text(raw)
        result = self.run_route("apply", ident)
        self.assertNotEqual(result.returncode, 0, label)
        self.assertEqual((saved / "status").read_text(), "ready\n")
        self.assertFalse((self.base / "floor").exists())
        self.assertNotIn("effect", (self.base / "events").read_text().splitlines())
        self.assertNotIn("never-print-state", result.stdout + result.stderr)
        (self.base / "state").write_text(initial)
        (self.base / "state-after-plan").write_text(raw)
        retained = set((self.base / "saved").iterdir())
        result = self.run_route("plan")
        self.assertNotEqual(result.returncode, 0, label)
        self.assertEqual(set((self.base / "saved").iterdir()), retained)
        self.assertNotIn("never-print-state", result.stdout + result.stderr)
        (self.base / "state-after-plan").unlink()
        # Clean this disposable failed-ready fixture to keep the test cap bounded.
        for path in saved.iterdir():
            path.unlink()
        saved.rmdir()

    def test_substantive_state_changes_refuse_plan_and_saved_apply(self):
        for label, raw in self.state_changes():
            with self.subTest(change=label):
                self.assert_state_refused_in_both_modes(label, raw)

    def test_malformed_or_ambiguous_state_refuses_plan_and_saved_apply(self):
        for label, raw in self.malformed_states():
            with self.subTest(malformed=label):
                self.assert_state_refused_in_both_modes(label, raw)

    def test_exact_numeric_values_and_optional_checks_remain_bound(self):
        # Exercise the actual helper for numeric spellings beyond binary-float precision.
        state = self.checked_state()
        path = self.base / "state"
        def fingerprint(raw):
            path.write_text(raw)
            result = subprocess.run(["bash", "-c", 'source "$1"; leak_guard_state_fingerprint "$2"',
                                     "fixture", str(self.base / "functions"), str(path)],
                                    env={"PATH": "/usr/bin:/bin"}, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertRegex(result.stdout.strip(), "^[0-9a-f]{64}$")
            return result.stdout
        raw = json.dumps(state)
        baseline = fingerprint(raw)
        self.assertEqual(baseline, fingerprint(raw.replace('"number": 1,', '"number": 1.0000,')))
        self.assertNotEqual(baseline, fingerprint(raw.replace('"number": 1,', '"number": 1.00000000000000001,')))
        state.pop("check_results")
        absent = fingerprint(json.dumps(state))
        state["check_results"] = None
        null = fingerprint(json.dumps(state))
        state["check_results"] = []
        empty = fingerprint(json.dumps(state))
        self.assertEqual(len({absent, null, empty}), 3)
        state = self.checked_state()
        state["check_results"][0].pop("objects")
        absent = fingerprint(json.dumps(state))
        state["check_results"][0]["objects"] = None
        null = fingerprint(json.dumps(state))
        state["check_results"][0]["objects"] = []
        empty = fingerprint(json.dumps(state))
        self.assertEqual(len({absent, null, empty}), 3)

    def test_review_then_exact_saved_bytes_apply_once_no_preapply_replan(self):
        ident, saved = self.prepare()
        expected = hashlib.sha256((saved / "tfplan").read_bytes()).hexdigest()
        events = (self.base / "events").read_text().splitlines()
        self.assertEqual(events[:3], ["lock", "source", "credentials"])
        self.assertNotIn("effect", events)
        (self.base / "events").write_text("")
        result = self.run_route("apply", ident)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["result"], "verified")
        self.assertEqual((self.base / "applied-bytes").read_text(), expected)
        self.assertEqual((saved / "status").read_text(), "applied\n")
        events = (self.base / "events").read_text().splitlines()
        effect = events.index("effect")
        self.assertFalse(any(line.startswith("tofu:plan") for line in events[:effect]))
        self.assertTrue(any(line.startswith("tofu:plan") for line in events[effect + 1:]))
        self.assertLess(events.index("preflight:fresh"), effect)
        self.assertLess(events.index("floor"), effect)
        self.assertIn("preflight:verify", events)
        self.assertNotEqual(self.run_route("apply", ident).returncode, 0)
        self.assertEqual((self.base / "events").read_text().splitlines().count("effect"), 1)

    def test_concurrent_apply_of_one_identity_has_one_effect(self):
        ident, saved = self.prepare()
        argv = ["bash", str(self.base / "harness"), str(self.base), "apply", ident, str(SCRIPT)]
        children = [subprocess.Popen(argv, env={"PATH": "/usr/bin:/bin"}, text=True,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(2)]
        for child in children:
            child.communicate(timeout=20)
        self.assertEqual(sorted(child.returncode for child in children), [0, 1])
        self.assertEqual((saved / "status").read_text(), "applied\n")
        self.assertEqual((self.base / "events").read_text().splitlines().count("effect"), 1)

    def test_resume_and_apply_preflight_refusal_leave_plan_unconsumed(self):
        self.plan = guard_test.plan(resume=True)
        (self.base / "provider-plan.json").write_text(json.dumps(self.plan))
        ident, saved = self.prepare()
        result = self.run_route("apply", ident, FAIL_PREFLIGHT="resume")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((saved / "status").read_text(), "ready\n")
        self.assertFalse((self.base / "floor").exists())
        self.assertNotIn("effect", (self.base / "events").read_text().splitlines())
        self.assertEqual(self.run_route("apply", ident).returncode, 0)

    def test_failure_after_claim_is_consumed_and_never_replayed(self):
        ident, saved = self.prepare()
        result = self.run_route("apply", ident, APPLY_EXIT="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((saved / "status").read_text(), "applying\n")
        self.assertNotEqual(self.run_route("apply", ident).returncode, 0)
        self.assertEqual((self.base / "events").read_text().splitlines().count("effect"), 1)

    def test_postapply_drift_or_readback_failure_never_reports_verified(self):
        for env in (dict(POSTPLAN_EXIT="2"), dict(FAIL_PREFLIGHT="verify")):
            with self.subTest(env=env):
                ident, saved = self.prepare()
                result = self.run_route("apply", ident, **env)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn('"result":"verified"', result.stdout)
                self.assertEqual((saved / "status").read_text(), "applying\n")
                (self.base / "floor").unlink()

    def test_changed_state_floor_bytes_manifest_modes_links_owner_identity_expiry_shelf(self):
        for case in ("state", "floor", "bytes", "manifest", "mode", "symlink", "hardlink", "owner", "id", "expired", "shelf", "tool", "parent-mode", "directory-mode"):
            with self.subTest(case=case):
                ident, saved = self.prepare(); extra = {}; target = saved / "tfplan"
                if case == "state": (self.base / "state").write_text("changed")
                elif case == "floor": (self.base / "floor").write_text("c" * 40)
                elif case == "bytes": target.write_bytes(target.read_bytes() + b" ")
                elif case in ("manifest", "expired", "shelf", "tool"):
                    p = saved / "manifest.json"; data = json.loads(p.read_text())
                    if case == "expired": data.update(created=0, expires=3600)
                    if case == "shelf": data["shelf"] = "/other-shelf"
                    if case == "tool": data["tool_sha256"] = "0" * 64
                    if case == "manifest": data["source"] = "c" * 40
                    raw = json.dumps(data, sort_keys=True, separators=(",", ":")).encode(); p.write_bytes(raw)
                    if case != "manifest":
                        ident = hashlib.sha256(raw).hexdigest(); new_saved = saved.with_name(ident)
                        saved.rename(new_saved); saved = new_saved
                elif case == "mode": target.chmod(0o644)
                elif case == "symlink":
                    actual = saved / "other"; target.rename(actual); target.symlink_to(actual)
                elif case == "hardlink": os.link(target, saved / "other")
                elif case == "owner": extra["BAD_OWNER"] = str(target)
                elif case == "parent-mode": (self.base / "saved").chmod(0o755)
                elif case == "directory-mode": saved.chmod(0o755)
                elif case == "id": ident = "d" * 64
                result = self.run_route("apply", ident, **extra)
                self.assertNotEqual(result.returncode, 0, case)
                self.assertNotIn("effect", (self.base / "events").read_text().splitlines())
                (self.base / "state").write_text('{"serial":1,"lineage":"fixture"}')
                if (self.base / "floor").exists(): (self.base / "floor").unlink()
                (self.base / "saved").chmod(0o700)

    def test_source_preflight_and_plan_surprises_refuse_before_retention_or_effect(self):
        for env in (dict(FAIL_SOURCE="yes"), dict(FAIL_PREFLIGHT="fresh"), dict(CHANGE_DURING_PLAN="yes")):
            with self.subTest(env=env):
                result = self.run_route("plan", **env)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(list((self.base / "saved").iterdir()), [])
                self.assertNotIn("effect", (self.base / "events").read_text().splitlines())
                (self.base / "state").write_text('{"serial":1,"lineage":"fixture"}')
        self.plan["resource_changes"][0]["change"]["actions"] = ["update"]
        (self.base / "provider-plan.json").write_text(json.dumps(self.plan))
        result = self.run_route("plan", PROVIDER_ERROR="yes")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("never-print-provider-error", result.stdout + result.stderr)
        self.assertEqual(list((self.base / "saved").iterdir()), [])

    def consume(self):
        ident, saved = self.prepare()
        result = self.run_route("apply", ident, APPLY_EXIT="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((saved / "status").read_text(), "applying\n")
        return ident, saved

    def noop_plan(self):
        data = copy.deepcopy(self.plan)
        for row in data["resource_changes"]:
            change = row["change"]
            change.update(actions=["no-op"], before=copy.deepcopy(change["after"]), after_unknown={})
        return data

    def test_post_apply_observation_uses_existing_actions_read_without_replay(self):
        ident, saved = self.prepare()
        result = self.run_route("apply", ident, REQUIRE_ACTIONS_TOKEN="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["result"], "verified")
        self.assertEqual((saved / "status").read_text(), "applied\n")
        events = (self.base / "events").read_text().splitlines()
        self.assertEqual(events.count("effect"), 1)
        self.assertEqual([e for e in events if e.startswith("mint:")], ["mint:platform:actions=read"])
        self.assertNotIn("ghs_", result.stdout + result.stderr)

    def test_reconcile_uses_fixed_existing_actions_read_scope_and_refuses_bad_mint(self):
        ident, saved = self.consume()
        snapshot = {p.name: p.read_bytes() for p in saved.iterdir()}
        floor = (self.base / "floor").read_bytes()
        result = self.run_route("reconcile", ident, REQUIRE_ACTIONS_TOKEN="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["result"], "verified-read-only")
        events = (self.base / "events").read_text().splitlines()
        self.assertEqual([e for e in events if e.startswith("mint:")], ["mint:platform:actions=read"])
        self.assertNotIn("ghs_", result.stdout + result.stderr)
        for env in ({"MINT_FAIL": "1"}, {"MINT_OUTPUT": "never-print-invalid"},
                    {"MINT_OUTPUT": "ghs_" + "A" * 40 + "\nnever-print-extra"}):
            (self.base / "events").write_text("")
            result = self.run_route("reconcile", ident, REQUIRE_ACTIONS_TOKEN="1", **env)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("tofu:plan", (self.base / "events").read_text())
            self.assertNotIn("never-print", result.stdout + result.stderr)
        self.assertEqual(snapshot, {p.name: p.read_bytes() for p in saved.iterdir()})
        self.assertEqual((self.base / "floor").read_bytes(), floor)

    def diagnostic(self, summary, detail="never-print-private-detail", severity="error"):
        # OpenTofu machine UI envelope, with deliberately unsafe optional fields.
        return {"@level": "warn" if severity == "warning" else "error", "@message": "never-print-message",
                "@module": "tofu.ui", "@timestamp": "2026-12-02T11:31:36Z",
                "type": "diagnostic", "diagnostic": {
                    "severity": severity, "summary": summary, "detail": detail,
                    "address": "never-print-private-resource",
                    "range": {"filename": "never-print-source-path",
                              "start": {"line": 1, "column": 1, "byte": 0},
                              "end": {"line": 1, "column": 2, "byte": 1}},
                    "snippet": {"code": "never-print-source-value",
                                "values": [{"value": "never-print-secret"}]}}}

    def assert_error_observation(self, ident, raw, expected):
        (self.base / "diagnostics.jsonl").write_bytes(raw)
        result = self.run_route("reconcile", ident, POSTPLAN_EXIT="1")
        self.assertEqual(result.returncode, 1, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["observation"], dict(
            exit_code=1, classification="plan-error", resources=[], diagnostics=expected))
        self.assertTrue(receipt["live_verified"])
        self.assertEqual(receipt["result"], "needs-reconciliation")
        self.assertNotIn("never-print", result.stdout + result.stderr)

    def test_reconcile_machine_diagnostics_are_constant_bounded_categories_only(self):
        ident, saved = self.consume()
        snapshot = {p.name: p.read_bytes() for p in saved.iterdir()}
        floor = (self.base / "floor").read_bytes()
        cases = [(summary, code, []) for summary, code in (
            ("No value for required variable", "missing-variable"),
            ("Unsupported argument", "invalid-config"),
            ("Unsupported block type", "invalid-config"),
            ("Missing required argument", "invalid-config"),
            ("Invalid expression", "invalid-config"),
            ("Error acquiring the state lock", "state-lock"),
            ("Provider produced inconsistent final plan", "provider-inconsistent"),
            ("Provider produced invalid plan", "provider-inconsistent"),
            ("never-print-unknown 403 authentication error", "unclassified"))]
        cases += [(f"GET https://api.github.com/repos/never-print-private: {status} never-print-response []",
                   "provider-auth" if status in (401, 403) else "provider-read", [status])
                  for status in (401, 403, 404, 429, 500, 503, 599)]
        for summary, code, statuses in cases:
            with self.subTest(code=code, statuses=statuses):
                raw = (json.dumps(self.diagnostic(summary)) + "\n").encode()
                self.assert_error_observation(ident, raw, [dict(
                    code=code, severity="error", count=1, http_statuses=statuses)])
        self.assertEqual(snapshot, {p.name: p.read_bytes() for p in saved.iterdir()})
        self.assertEqual((self.base / "floor").read_bytes(), floor)
        self.assertEqual((self.base / "events").read_text().splitlines().count("effect"), 1)

    def test_reconcile_diagnostic_aggregation_and_no_ambiguous_auth_claim(self):
        ident, _ = self.consume()
        rows = [self.diagnostic("Error loading state",
                    f"Unable to access never-print-object: operation error S3: GetObject, https response error StatusCode: {status}, RequestID: never-print-id")
                for status in (401, 403, 503)]
        rows += [self.diagnostic(summary, severity="warning") for summary in (
            "GET https://example.test/never-print-private: 403 forbidden",
            "GET https://api.github.com/never-print-private: 200 success",
            "GET https://api.github.com/never-print-private: 4030 invalid",
            "No value for required variable never-print-guess")]
        rows += [self.diagnostic("Error loading state", "never-print-other 403")]
        rows.insert(0, {"type": "version", "@level": "info", "@message": "never-print-version"})
        rows.append({"type": "planned_change", "change": {"resource": "never-print-private"}})
        raw = "\n".join(json.dumps(row) for row in rows) + "\n"
        self.assert_error_observation(ident, raw.encode(), [
            dict(code="backend-auth", severity="error", count=2, http_statuses=[401, 403]),
            dict(code="unclassified", severity="error", count=2, http_statuses=[503]),
            dict(code="unclassified", severity="warning", count=4, http_statuses=[])])

    def test_reconcile_invalid_diagnostic_stream_discards_partial_categories(self):
        ident, _ = self.consume()
        valid = json.dumps(self.diagnostic("No value for required variable")).encode() + b"\n"
        malformed = self.diagnostic("never-print-summary")
        malformed["diagnostic"]["severity"] = "never-print-severity"
        cases = [b"", b"never-print-not-json\n", valid[:-1], valid + b"{\n",
                 valid + b"never-print-stderr\n", b"[]\n", b"null\n",
                 b'{"type":"diagnostic","type":"version"}\n',
                 valid.replace(b'"detail":', b'"detail":"never-print-duplicate","detail":'),
                 valid.replace(b'"detail":', b'"detail":NaN,"unsafe":', 1),
                 valid.replace(b'"summary":', b'"summary":null,"unsafe":', 1),
                 valid.replace(b'"@level": "error"', b'"@level": "warning"'),
                 json.dumps(malformed).encode() + b"\n",
                 valid.replace(b'"severity": "error"', b'"severity": null'),
                 b'{"type":"diagnostic","diagnostic":null}\n',
                 valid + bytes([255]) + b"\n", b" " * 65537 + b"\n", valid * 1025,
                 b" " * 1048577 + b"\n",
                 b'{"type":"version","x":' + b"[" * 2000 + b"0" + b"]" * 2000 + b"}\n"]
        fallback = [dict(code="unclassified", severity="unknown", count=0, http_statuses=[])]
        for index, raw in enumerate(cases):
            with self.subTest(case=index):
                self.assert_error_observation(ident, raw, fallback)

    def test_reconcile_exit_zero_one_two_and_independent_live_verification(self):
        ident, saved = self.consume()
        snapshot = {p.name: p.read_bytes() for p in saved.iterdir()}
        floor = (self.base / "floor").read_bytes()
        for rc, live, classification in ((0, True, "empty"), (1, True, "plan-error"),
                                         (2, True, "bounded-drift"), (0, False, "empty")):
            data = self.noop_plan()
            if rc == 2:
                change = data["resource_changes"][0]["change"]
                change["actions"] = ["update"]
                change["before"]["can_admins_bypass"] = True
            (self.base / "postplan.json").write_text(json.dumps(data))
            result = self.run_route("reconcile", ident, POSTPLAN_EXIT=str(rc),
                                    FAIL_PREFLIGHT="" if live else "verify")
            receipt = json.loads(result.stdout)
            self.assertEqual(result.returncode, 0 if rc == 0 and live else 1, result.stderr)
            self.assertEqual(receipt["operation"], "leak-guard-environment-reconcile")
            self.assertEqual(receipt["observation"]["exit_code"], rc)
            self.assertEqual(receipt["observation"]["classification"], classification)
            if rc in (0, 2):
                self.assertNotIn("diagnostics", receipt["observation"])
            self.assertEqual(receipt["live_verified"], live)
            if rc == 2:
                self.assertEqual(receipt["observation"]["resources"][0]["changed_fields"], ["can_admins_bypass"])
            self.assertEqual(snapshot, {p.name: p.read_bytes() for p in saved.iterdir()})
            self.assertEqual((self.base / "floor").read_bytes(), floor)
            self.assertNotIn("never-print", result.stdout + result.stderr)
        events = (self.base / "events").read_text().splitlines()
        self.assertEqual(events.count("effect"), 1)
        self.assertEqual(events.count("readonly"), 4)
        self.assertEqual(events.count("preflight:verify"), 4)
        self.assertNotEqual(self.run_route("apply", ident).returncode, 0)

    def test_reconcile_refuses_malformed_unexpected_output_drift_and_redacts_everything(self):
        ident, saved = self.consume()
        for case in ("malformed", "duplicate", "unexpected", "outputs", "drift", "deferred", "errored",
                     "extra-field", "unknown", "bad-metadata", "sensitive", "numeric-policy", "delete", "move", "missing", "bad-exit", "show-fail"):
            with self.subTest(case=case):
                data = self.noop_plan()
                change = data["resource_changes"][0]["change"]
                rc = 0
                if case == "unexpected":
                    data["resource_changes"].append(dict(address="never-print-private-address", change=dict(actions=["update"])))
                    rc = 2
                elif case == "outputs": data["output_changes"] = {"never-print-output": {"after": "never-print-value"}}
                elif case == "drift": data["resource_drift"] = [{"address": "never-print-drift"}]
                elif case == "deferred": data["deferred_changes"] = [{"never-print": "never-print-value"}]
                elif case == "errored": data["errored"] = True
                elif case == "extra-field": change["after"]["never-print-field"] = "never-print-value"
                elif case == "unknown": change["after_unknown"] = {"id": True}
                elif case == "bad-metadata": change["after_unknown"] = {"id": "never-print-value"}
                elif case == "sensitive": change["after_sensitive"] = {"environment": True}
                elif case == "numeric-policy": change["after"]["deployment_branch_policy"][0]["custom_branch_policies"] = 1
                elif case == "delete": change["actions"] = ["delete"]; rc = 2
                elif case == "move": data["resource_changes"][0]["previous_address"] = "never-print-old"
                elif case == "missing": data["resource_changes"].pop(0)
                elif case == "bad-exit": rc = 7
                raw = json.dumps(data)
                if case == "malformed": raw = "never-print-invalid-json"
                if case == "duplicate": raw = raw[:-1] + ',"resource_changes":[]}'
                (self.base / "postplan.json").write_text(raw)
                result = self.run_route("reconcile", ident, POSTPLAN_EXIT=str(rc), SHOW_FAIL="yes" if case == "show-fail" else "")
                receipt = json.loads(result.stdout)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(receipt["observation"]["resources"], [])
                codes = {
                    "malformed": "json-syntax", "duplicate": "json-duplicate",
                    "unexpected": "unexpected-resource-action", "outputs": "output-changes",
                    "drift": "resource-drift", "deferred": "plan-flags", "errored": "plan-flags",
                    "extra-field": "resource-fields", "unknown": "unknown-values",
                    "bad-metadata": "metadata-type", "sensitive": "sensitive-values",
                    "numeric-policy": "wanted-mismatch", "delete": "resource-actions",
                    "move": "resource-metadata", "missing": "missing-targets",
                    "show-fail": "show-failed",
                }
                if case in codes:
                    self.assertEqual(receipt["observation"]["refusal_code"], codes[case])
                else:
                    self.assertNotIn("refusal_code", receipt["observation"])
                self.assertEqual(receipt["live_verified"], True)
                self.assertNotIn("never-print", result.stdout + result.stderr)
                self.assertEqual((saved / "status").read_text(), "applying\n")

    def test_reconcile_expired_consumed_old_shelf_and_tool_do_not_authorize_replay(self):
        ident, saved = self.consume()
        manifest = saved / "manifest.json"
        data = json.loads(manifest.read_text())
        data.update(created=0, expires=3600, shelf="/opt/platform-tools/releases/" + "d" * 40,
                    tool_sha256="e" * 64, source="c" * 40)
        raw = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
        manifest.write_bytes(raw)
        ident = hashlib.sha256(raw).hexdigest()
        destination = saved.with_name(ident)
        saved.rename(destination); saved = destination
        result = self.run_route("reconcile", ident)
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["consumed"]["source"], "c" * 40)
        self.assertEqual(receipt["result"], "verified-read-only")
        self.assertEqual((saved / "status").read_text(), "applying\n")
        self.assertNotEqual(self.run_route("apply", ident).returncode, 0)
        # An already-applied consumed record is observable, not reset either.
        (saved / "status").write_text("applied\n")
        self.assertEqual(self.run_route("reconcile", ident).returncode, 0)
        self.assertEqual((saved / "status").read_text(), "applied\n")
        self.assertNotEqual(self.run_route("apply", ident).returncode, 0)

    def test_reconcile_waits_for_stack_and_shared_role_locks(self):
        ident, saved = self.consume()
        (self.base / "events").write_text("")
        with (self.base / "stack.lock").open("w") as stack, (self.base / "role.lock").open("w") as role:
            fcntl.flock(stack, fcntl.LOCK_EX)
            fcntl.flock(role, fcntl.LOCK_EX)
            child = subprocess.Popen(["bash", str(self.base / "harness"), str(self.base), "reconcile", ident, str(SCRIPT)],
                                     env={"PATH": "/usr/bin:/bin"}, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                time.sleep(0.1)
                self.assertIsNone(child.poll())
                self.assertNotIn("credentials", (self.base / "events").read_text().splitlines())
                fcntl.flock(stack, fcntl.LOCK_UN)
                time.sleep(0.1)
                self.assertIsNone(child.poll())
                self.assertNotIn("credentials", (self.base / "events").read_text().splitlines())
                fcntl.flock(role, fcntl.LOCK_UN)
                out, err = child.communicate(timeout=20)
                self.assertEqual(child.returncode, 0, err)
                self.assertEqual(json.loads(out)["result"], "verified-read-only")
                self.assertEqual((saved / "status").read_text(), "applying\n")
            finally:
                if child.poll() is None:
                    child.kill(); child.communicate(timeout=20)

    def test_reconcile_custody_and_source_refuse_before_read_credentials(self):
        ident, saved = self.consume()
        for case in ("ready", "status", "bytes", "manifest", "symlink", "hardlink", "owner", "mode", "source", "ancestry"):
            with self.subTest(case=case):
                target = saved / "tfplan"
                original = target.read_bytes()
                manifest = (saved / "manifest.json").read_bytes()
                env = {}
                if case == "ready": (saved / "status").write_text("ready\n")
                elif case == "status": (saved / "status").write_text("unknown\n")
                elif case == "bytes": target.write_bytes(original + b" ")
                elif case == "manifest": (saved / "manifest.json").write_bytes(manifest + b" ")
                elif case == "symlink": target.rename(saved / "other"); target.symlink_to(saved / "other")
                elif case == "hardlink": os.link(target, saved / "other")
                elif case == "owner": env["BAD_OWNER"] = str(target)
                elif case == "mode": target.chmod(0o644)
                elif case == "source": env["FAIL_SOURCE"] = "yes"
                elif case == "ancestry": env["FAIL_ANCESTRY"] = "yes"
                (self.base / "events").write_text("")
                result = self.run_route("reconcile", ident, **env)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("credentials", (self.base / "events").read_text().splitlines())
                if case == "symlink": target.unlink(); (saved / "other").rename(target)
                if case == "hardlink": (saved / "other").unlink()
                target.write_bytes(original); target.chmod(0o600)
                (saved / "manifest.json").write_bytes(manifest)
                (saved / "status").write_text("applying\n")


class StrictMainSource(unittest.TestCase):
    """Actual source helper and resolver: main ancestry cannot fall back to release."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.helper = load("env_actual_source", SCRIPT.with_name("platform-tofu-source"))
        self.rs = load("env_actual_role", SCRIPT.with_name("platform-role-self"))
        self.config = self.base / "runner.json"
        self.config.write_text(json.dumps({"repo": "arcforgelabs/platform"}))
        self.rs.CONFIG = str(self.config)
        snapshots = load("strict_installed_fixture", SCRIPT.parent.parent / "tests/test-approved-source.py")
        self.installed = snapshots.SourceSnapshots()
        self.installed.setUp()
        self.addCleanup(self.installed.doCleanups)
        (self.installed.source / "tofu/github").mkdir(parents=True)
        self.installed.activate()
        self.approved = snapshots.a

        self.api = []
        self.tarballs = []
        self.permissions = []
        self.status = "diverged"
        self.floor_status = "ahead"
        self.floor = "f" * 40
        self.train = "release/2026.12.1"
        self.pick = "c" * 40
        self.merge_base = "d" * 40
        self.patch_body = [{"filename": "fixture.tf", "status": "modified", "patch": "+fixture"}]
        repo = "/repos/arcforgelabs/platform"

        def github(method, path, token):
            self.api.append(path)
            if path == f"{repo}/compare/{SHA}...main?per_page=1":
                return {"status": self.status}
            if path == f"{repo}/git/matching-refs/heads/release/":
                return [{"ref": "refs/heads/" + self.train}]
            if path == f"{repo}/compare/{SHA}...{self.train}?per_page=1":
                return {"status": "identical"}
            if path == f"{repo}/compare/main...{self.train}?per_page=100":
                return {"commits": [{"sha": SHA, "commit": {"message": f"fixture\n\n(cherry picked from commit {self.pick})"}}],
                        "ahead_by": 1, "merge_base_commit": {"sha": self.merge_base}}
            if path == f"{repo}/compare/{self.pick}...main?per_page=1":
                return {"status": "ahead"}
            if path == f"{repo}/compare/{self.merge_base}...{self.pick}?per_page=1":
                return {"status": "ahead"}
            if path in (f"{repo}/commits/{SHA}", f"{repo}/commits/{self.pick}"):
                return {"files": self.patch_body}
            if "/check-runs?" in path:
                return {"check_runs": [{"name": "platform/ci-gate", "head_sha": SHA, "status": "completed",
                                        "conclusion": "success", "app": {"slug": "github-actions"}}]}
            if path == f"{repo}/compare/{self.floor}...{SHA}?per_page=1":
                return {"status": self.floor_status}
            raise AssertionError(path)

        def token(permissions):
            self.permissions.append(permissions)
            return "synthetic-source-token"

        def tarball(repo, token, sha):
            import tarfile
            self.tarballs.append(sha)
            stream = io.BytesIO()
            with tarfile.open(fileobj=stream, mode="w:gz") as archive:
                top = f"arcforgelabs-platform-{sha}"
                for name in (top, top + "/tofu", top + "/tofu/github"):
                    info = tarfile.TarInfo(name)
                    info.type = tarfile.DIRTYPE
                    archive.addfile(info)
            stream.seek(0)
            return stream

        tools = types.SimpleNamespace(github=github, installation_token=token)
        def installed_helper(name, path):
            if name == "platform_github_token": return tools
            if name == "platform_job_context":
                # Live transport is covered by process tests; this fixture uses
                # the ACTUAL activated immutable store and copies/hashes.
                return types.SimpleNamespace(authorize=lambda **kw: {"authority": {"kind":"installed", "snapshot":self.approved.snapshot(SHA)}})
            if name == "platform_approved_source": return self.approved
            raise AssertionError("candidate fetch is forbidden")
        self.rs.load = installed_helper
        for p in (patch.object(self.helper, "load_role_self", return_value=self.rs),
                  patch.object(self.helper.os, "geteuid", return_value=0)):
            p.start()
            self.addCleanup(p.stop)

    def invoke(self, strict=True, floor=None):
        dest = self.base / ("source-" + str(len(self.api)))
        args = [SHA, str(dest), *([floor] if floor else []), *(["--strict-main"] if strict else [])]
        with contextlib.redirect_stderr(io.StringIO()):
            result = self.helper.main(args)
        return result, dest

    def test_release_only_commit_is_rejected_but_default_release_caller_unchanged(self):
        # Real resolver admits a reviewed release pick that has diverged from main.
        result, dest = self.invoke(strict=False)
        self.assertEqual(result, 0)
        self.assertTrue((dest / "tofu/github").is_dir())
        self.assertEqual(self.permissions, [])  # already installed, no candidate/release fetch
        self.assertEqual(self.tarballs, [])
        self.api.clear(); self.tarballs.clear(); self.permissions.clear()
        dest.rename(dest.with_name("legacy-release"))
        for status in ("diverged", "behind", None):
            with self.subTest(status=status):
                self.status = status
                result, dest = self.invoke()
                self.assertEqual(result, 1)
                self.assertFalse(dest.exists())
        self.assertEqual(self.tarballs, [])
        self.assertTrue(all("...main?" in path for path in self.api))
        self.assertEqual(self.permissions, [{"contents": "read"}] * 3)

    def test_strict_main_accepts_current_and_ancestor_commits_preserves_floor(self):
        for status in ("identical", "ahead"):
            self.status = status
            result, dest = self.invoke(floor=self.floor)
            self.assertEqual(result, 0)
            self.assertTrue((dest / "tofu/github").is_dir())
        self.floor_status = "behind"
        count = len(self.tarballs)
        result, dest = self.invoke(floor=self.floor)
        self.assertEqual(result, 1)
        self.assertFalse(dest.exists())
        self.assertEqual(len(self.tarballs), count)

    def test_malformed_internal_options_refuse_before_any_api(self):
        for args in (["--strict-main"], [SHA, str(self.base / "dest"), "--strict-main", "--strict-main"],
                     [SHA, str(self.base / "dest"), "--release"], [SHA, str(self.base / "dest"), "--strict-main", self.floor]):
            with self.assertRaises(SystemExit): self.helper.main(args)
        self.assertEqual(self.api, [])

    def test_both_environment_modes_use_actual_main_source_before_stack_credentials(self):
        # Execute the route and actual main_source shell function. Only host
        # paths/root checks and the external process boundary are replaced;
        # the invoked Python source helper and role resolver remain actual.
        main_source = "main_source() {" + SOURCE.split("main_source() {", 1)[1].split("\n}\n", 1)[0] + "\n}\n"
        environment = "leak_guard_environment() {" + SOURCE.split("leak_guard_environment() {", 1)[1].split("\n}\n", 1)[0] + "\n}\n"
        bridge = self.base / "bridge.py"
        bridge.write_text("""import importlib.machinery,importlib.util,io,json,os,sys,types
from pathlib import Path
from unittest.mock import patch
root=Path(sys.argv[1])
def load(name,path):
    loader=importlib.machinery.SourceFileLoader(name,str(path)); spec=importlib.util.spec_from_loader(name,loader)
    module=importlib.util.module_from_spec(spec); loader.exec_module(module); return module
files=root/'ansible/roles/gateway-runner/files'
helper=load('actual_helper',files/'platform-tofu-source'); rs=load('actual_role',files/'platform-role-self')
rs.CONFIG=sys.argv[2]+'/runner.json'; argv=sys.argv[3:]
# argv is sha dest [floor] --strict-main, forwarded unchanged by actual shell.
with open(Path(rs.CONFIG).parent/'calls','a') as stream:stream.write(json.dumps(argv)+'\\n')
def github(method,path,token):
    with open(Path(rs.CONFIG).parent/'api','a') as stream:stream.write(path+'\\n')
    if '...main?' in path:return {'status':'diverged'}
    raise AssertionError('strict route attempted release fallback')
tool=types.SimpleNamespace(github=github,installation_token=lambda permissions:'synthetic-token')
approved=load('actual_approved',files/'platform-approved-source')
approved.SOURCES=INSTALLED_SOURCES
original_lstat=os.lstat
def root_metadata(path,*args,**kwargs):
    info=original_lstat(path,*args,**kwargs); fields=list(info); fields[4]=0
    if str(path)=='/tmp':fields[0]&=~0o022
    return os.stat_result(fields)
def installed_helper(name,path):
    if name=='platform_github_token':return tool
    if name=='platform_job_context':return types.SimpleNamespace(authorize=lambda **kw:{'authority':{'kind':'installed','snapshot':approved.snapshot(argv[0])}})
    if name=='platform_approved_source':return approved
    raise AssertionError('candidate fetch is forbidden')
rs.load=installed_helper
os.lstat=root_metadata
with patch.object(helper,'load_role_self',return_value=rs),patch.object(helper.os,'geteuid',return_value=0):
    sys.exit(helper.main(argv))
""".replace("INSTALLED_SOURCES", repr(str(self.installed.sources))))
        harness = self.base / "harness"
        harness.write_text('''set -euo pipefail
base="$1"; action="$2"; workspace=""; mode="leak-guard-environment-$action"
SOURCE_DIR="$base/source"; APPLIED_DIR="$base/applied"; LIBEXEC=/fixture
PATH=/usr/bin:/bin; export PATH
usage() { exit 2; }
die() { echo "$*" >&2; exit 1; }
main_commit() { :; }
lock() { :; }
trusted() { :; }
root_dir() { :; }
load_env() { echo credentials >>"$base/credentials"; }
env() {
  shift
  while [[ "$1" == *=* ]]; do shift; done
  [ "$1" = /fixture/platform-tofu-source ]; shift
  /usr/bin/python3 -B -I "$base/bridge.py" "REPO_FIXTURE" "$base" "$@"
}
'''.replace("REPO_FIXTURE", str(ROOT)) + main_source + environment +
            '\nif [ "$action" = plan ]; then leak_guard_environment plan ' + SHA +
            '; else leak_guard_environment "$action" ' + SHA + ' ' + ID + '; fi\n')
        for action in ("plan", "apply", "reconcile"):
            result = subprocess.run(["bash", str(harness), str(self.base), action], text=True, capture_output=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn("no source", result.stderr)
            self.assertFalse((self.base / "credentials").exists())
        calls = [json.loads(line) for line in (self.base / "calls").read_text().splitlines()]
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(args[0] == SHA and args[-1] == "--strict-main" for args in calls))
        self.assertEqual((self.base / "api").read_text().splitlines(),
                         [f"/repos/arcforgelabs/platform/compare/{SHA}...main?per_page=1"] * 3)

    def test_reconcile_actual_strict_resolver_and_every_ancestry_link(self):
        # Execute the actual embedded reconciliation admission, source helper,
        # and role resolver; replace only the external App/API boundary.
        program = SOURCE.split("<<'LEAK_GUARD_ANCESTRY'\n", 1)[1].split("\nLEAK_GUARD_ANCESTRY", 1)[0]
        paths, permissions = [], []
        original_floor, old, floor, selected = "b" * 40, SHA, "c" * 40, "d" * 40
        prefix = "/repos/arcforgelabs/platform/compare/"
        expected = [prefix + old + "...main?per_page=1", prefix + original_floor + "..." + old + "?per_page=1",
                    prefix + old + "..." + floor + "?per_page=1", prefix + floor + "..." + selected + "?per_page=1"]
        denied = None
        def github(method, path, token):
            self.assertEqual(method, "GET")
            paths.append(path)
            if path not in expected:
                raise AssertionError("unexpected API")
            return {"status": "diverged" if path == denied else "ahead"}
        def token(perms):
            permissions.append(perms)
            return "synthetic-source-token"
        self.rs.load = lambda *args: types.SimpleNamespace(github=github, installation_token=token)
        original = importlib.machinery.SourceFileLoader.exec_module
        def install(loader, module):
            original(loader, module)
            if loader.name == "reconcile_source":
                module.load_role_self = lambda: self.rs
        record = json.dumps(dict(source=old, floor=original_floor))
        for denied in (None, *expected):
            paths.clear(); permissions.clear()
            with self.subTest(denied=denied), \
                    patch.object(importlib.machinery.SourceFileLoader, "exec_module", install), \
                    patch.object(reviewed.sys, "argv", ["observe", str(SCRIPT.with_name("platform-tofu-source")), record, selected, floor]), \
                    contextlib.redirect_stderr(io.StringIO()):
                if denied:
                    with self.assertRaises(SystemExit): exec(compile(program, "<actual-ancestry>", "exec"), {})
                else:
                    exec(compile(program, "<actual-ancestry>", "exec"), {})
                    self.assertEqual(paths, expected)
                self.assertEqual(permissions, [{"contents": "read"}])
                self.assertTrue(all(path in expected for path in paths))
        self.assertEqual(self.tarballs, [])


class InventoryTokenContract(unittest.TestCase):
    """Actual mint CLI, shell validator and environment handoff; no real keys/API."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.libexec = self.base / "libexec"
        self.libexec.mkdir()
        (self.base / "tree/tofu/github").mkdir(parents=True)
        (self.base / "github-app.json").write_text(json.dumps({"app_id": 123, "installation_id": 456}))
        (self.base / "runner.json").write_text(json.dumps({"repo": "arcforgelabs/platform", "secrets_dir": str(self.base)}))
        # Replace only signing and API transport. Actual CLI parsing, token
        # mint request construction and newline stdout contract all still run.
        driver = self.libexec / "platform-github-token"
        driver.write_text("""#!/usr/bin/python3 -I
import importlib.machinery,importlib.util,json,os,sys
from pathlib import Path
from unittest.mock import patch
base=Path(__file__).resolve().parent.parent
loader=importlib.machinery.SourceFileLoader('actual_mint',REPO_HELPER)
module=importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name,loader))
loader.exec_module(module)
module.CONFIG=str(base/'runner.json')
def github(method,path,token,body):
    assert method=='POST' and path=='/app/installations/456/access_tokens'
    assert token=='synthetic-jwt'
    assert body=={'repositories':['platform'],'permissions':{'actions':'read'}}
    (base/'mint-called').write_text('fixed request verified')
    response=json.loads((base/'response.json').read_text())
    if response.get('fail'):raise ValueError('synthetic-private-error')
    return response
with patch.object(module.os,'geteuid',return_value=0),patch.object(module,'app_jwt',return_value='synthetic-jwt'),patch.object(module,'github',github):
    module.main()
""".replace("REPO_HELPER", repr(str(SCRIPT.with_name("platform-github-token")))))
        driver.chmod(0o700)
        consumer = self.base / "tree/tofu/github/leak_guard_preflight.py"
        consumer.write_text("""import json,os,sys
from pathlib import Path
base=Path(__file__).resolve().parents[3]
assert sys.argv[1] in ('fresh','resume','verify')
assert os.environ['GITHUB_TOKEN']==json.loads((base/'response.json').read_text())['token']
(base/'consumer-called').write_text(sys.argv[1])
sys.exit(int(os.environ.get('CONSUMER_EXIT','0')))
""")
        function = "leak_guard_read_token() {" + SOURCE.split("leak_guard_read_token() {", 1)[1].split("# OpenTofu serializes", 1)[0]
        self.harness = self.base / "harness"
        self.harness.write_text('set -euo pipefail' + chr(10) + function +
                                'LIBEXEC="$1/libexec"; src="$1"; leak_guard_preflight "$2"' + chr(10))

    def invoke(self, token, mode="fresh", fail=False, consumer_exit=0):
        for name in ("mint-called", "consumer-called"):
            (self.base / name).unlink(missing_ok=True)
        (self.base / "response.json").write_text(json.dumps({"token": token, "fail": fail}))
        return subprocess.run(["bash", str(self.harness), str(self.base), mode], text=True, capture_output=True,
                              env={"PATH": "/usr/bin:/bin", "GITHUB_TOKEN": "inherited-must-not-be-used",
                                   "CONSUMER_EXIT": str(consumer_exit)})

    def test_classic_and_documented_stateless_tokens_reach_preflight_unchanged(self):
        # GitHub's documented ghs_[A-Za-z0-9.\-_]{36,} pattern is opaque:
        # no JWT decoding, fixed-length assumption, or forced classic header.
        # https://github.blog/changelog/2026-05-15-github-app-installation-tokens-per-request-override-header/
        tokens = ("ghs_" + "A" * 36, "ghs_123_" + "A" * 150 + "." + "B_-" * 65 + "." + "C" * 170,
                  "ghs_123_" + "A_-" * 600 + ".opaque.signature")
        for token in tokens:
            for mode in ("fresh", "resume", "verify"):
                with self.subTest(length=len(token), mode=mode):
                    result = self.invoke(token, mode)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout + result.stderr, "")
                    self.assertTrue((self.base / "mint-called").exists())
                    self.assertEqual((self.base / "consumer-called").read_text(), mode)

    def test_malformed_wrong_kind_and_multiline_tokens_never_reach_preflight(self):
        valid = "ghs_" + "A" * 36
        invalid = ("", "A" * 40, "ghu_" + "A" * 36, "ghs_" + "A" * 35,
                   " " + valid, valid + " ", valid + chr(10) + "extra", valid + chr(13),
                   valid + chr(9), valid + ";id", valid + "/", valid + "$()", valid + "é")
        for token in invalid:
            with self.subTest(case=invalid.index(token)):
                result = self.invoke(token)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, "")
                self.assertIn("token mint returned invalid output", result.stderr)
                self.assertNotIn(valid, result.stderr)
                self.assertNotIn("inherited-must-not-be-used", result.stderr)
                self.assertFalse((self.base / "consumer-called").exists())

    def test_mint_failure_is_sanitized_and_does_not_call_preflight(self):
        result = self.invoke("ghs_" + "A" * 36, fail=True)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("token mint failed", result.stderr)
        self.assertNotIn("synthetic-private-error", result.stderr)
        self.assertFalse((self.base / "consumer-called").exists())

    def test_preflight_failure_remains_a_failure(self):
        result = self.invoke("ghs_" + "A" * 36, consumer_exit=7)
        self.assertEqual(result.returncode, 7)
        self.assertEqual(result.stdout + result.stderr, "")
        self.assertTrue((self.base / "consumer-called").exists())

if __name__ == "__main__":
    unittest.main()
