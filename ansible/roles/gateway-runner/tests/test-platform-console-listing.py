#!/usr/bin/env python3
"""Offline fixed-listing guards and saved-plan flow. No provider or credentials."""
import runpy
import contextlib
import copy
import importlib.machinery
import importlib.util
import io
import json
from pathlib import Path
import stat
import tempfile
import types
import unittest
from unittest.mock import patch

operator_hosts = runpy.run_path(str(Path(__file__).with_name("fixtures") / "operator-host.py"))
TEAM_BOX = operator_hosts["roboforge_box"]()
REHEARSAL_BOX = operator_hosts["rehearsal_box"]()

FILES = Path(__file__).resolve().parents[1] / "files"
loader = importlib.machinery.SourceFileLoader("listing_owner", str(FILES / "platform-reviewed-apply"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(m)
OLD = [{"name": "c0test", "label": "private fixture", "groups": ["claw:c0test"]}]
ENTRY = {"name": REHEARSAL_BOX, "label": "Arc restore rehearsal", "hostname": f"{REHEARSAL_BOX}.arcforge.space",
         "groups": [f"claw:{REHEARSAL_BOX}"], "account": TEAM_BOX}
IDENTITY = {"account_id": m.WARP_ACCOUNT, "namespace_id": "namespace", "key_name": "claws", "id": "resource-id"}
REQUIRED_CHECKS = (
    {"kind": "resource", "mode": "managed", "type": "cloudflare_workers_kv",
     "name": "claws", "to_display": m.CONSOLE_LISTING_KV},
    {"kind": "var", "name": "console_listing_preserve", "to_display": "var.console_listing_preserve"},
)
PRUNED_CHECKS = (
    {"kind": "check", "name": "file_names", "to_display": "check.file_names"},
    {"kind": "resource", "mode": "managed", "type": "cloudflare_workers_script",
     "name": "console", "to_display": "cloudflare_workers_script.console"},
    {"kind": "var", "name": "checkout_open", "to_display": "var.checkout_open"},
)


def passed_check(address):
    return {"address": dict(address), "status": "pass",
            "instances": [{"address": {"to_display": address["to_display"]}, "status": "pass"}]}


def plan(before, after, *, full=False):
    before, after = ({**IDENTITY, "value": json.dumps(value)} for value in (before, after))
    kv = {"address": m.CONSOLE_LISTING_KV, "type": "cloudflare_workers_kv", "mode": "managed",
          "change": {"actions": ["no-op"] if before == after else ["update"],
                     "before": before, "after": after, "after_unknown": {}}}
    worker = {"address": 'cloudflare_workers_script.console["console"]', "mode": "managed",
              "change": {"actions": ["update"], "before": {"content": "old"}, "after": {"content": "new"}}}
    checks = [passed_check(address) for address in REQUIRED_CHECKS]
    checks.extend(passed_check(address) if full else {"address": dict(address), "status": "unknown"}
                  for address in PRUNED_CHECKS)
    return {"resource_changes": [kv, worker] if full else [kv], "checks": checks}


class Guard(unittest.TestCase):
    def test_source_label_and_existing_exact_noop(self):
        self.assertEqual(m.console_listing_expected(OLD, [ENTRY]), OLD + [ENTRY])
        self.assertEqual(m.console_listing_expected(OLD + [ENTRY], [ENTRY]), OLD + [ENTRY])
        full, residual = m.console_listing_plan(plan(OLD, [ENTRY], full=True))
        self.assertEqual(full[:2], (OLD, [ENTRY]))
        m.console_listing_plan(plan(OLD + [ENTRY], OLD + [ENTRY]), selected=True, full_checks=residual["checks"])

    def test_only_pruned_checks_with_a_full_pass_are_accepted(self):
        full = plan(OLD, [ENTRY], full=True)
        selected = plan(OLD, OLD + [ENTRY])
        m.console_listing_plan(selected, selected=True, full_checks=full["checks"])
        with self.assertRaises(m.Refused):
            m.console_listing_plan(selected, selected=True, full_checks=full["checks"][:-1])
        for index, status in ((0, "unknown"), (1, "unknown"), (2, "fail"), (2, "error")):
            bad = copy.deepcopy(selected)
            bad["checks"][index] = {"address": bad["checks"][index]["address"], "status": status}
            with self.subTest(index=index, status=status), self.assertRaises(m.Refused):
                m.console_listing_plan(bad, selected=True, full_checks=full["checks"])
        bad = copy.deepcopy(selected)
        bad["checks"][-1]["instances"] = [{"status": "unknown"}]
        with self.assertRaises(m.Refused):
            m.console_listing_plan(bad, selected=True, full_checks=full["checks"])
        bad = copy.deepcopy(selected)
        dependency = copy.deepcopy(full["resource_changes"][1])
        dependency["change"].update(actions=["no-op"], after=dependency["change"]["before"])
        bad["resource_changes"].append(dependency)
        with self.assertRaises(m.Refused):
            m.console_listing_plan(bad, selected=True, full_checks=full["checks"])
        full["checks"][-1]["status"] = "unknown"
        with self.assertRaises(m.Refused):
            m.console_listing_plan(full)

    def test_invalid_inventory(self):
        for raw in ('[]', '{}', f'[{{"name":"c0test","name":"{REHEARSAL_BOX}"}}]',
                    json.dumps(OLD * 2), json.dumps([{"name": "../bad"}]), '[NaN]'):
            with self.subTest(raw=raw), self.assertRaises(m.Refused):
                m.console_listing_inventory(raw)

    def test_conflicting_existing_or_wrong_source(self):
        for entry in ({**ENTRY, "account": "other"}, {**ENTRY, "hostname": "other.invalid"},
                      {**ENTRY, "groups": []}, {**ENTRY, "label": ""}, {**ENTRY, "extra": True}):
            with self.subTest(entry=entry), self.assertRaises(m.Refused):
                m.console_listing_expected(OLD, [entry])
        with self.assertRaises(m.Refused):
            m.console_listing_expected(OLD + [{**ENTRY, "label": "conflict"}], [ENTRY])

    def test_refreshed_inventory_drift_is_observed_but_identity_drift_refuses(self):
        full = plan(OLD, [ENTRY], full=True)
        drift = copy.deepcopy(full["resource_changes"][0])
        drift["change"]["before"]["value"] = json.dumps([{"name": "b00000"}])
        drift["change"]["after"] = copy.deepcopy(full["resource_changes"][0]["change"]["before"])
        full["resource_drift"] = [drift]
        m.console_listing_plan(full)
        drift["change"]["before"]["namespace_id"] = "changed"
        with self.assertRaises(m.Refused):
            m.console_listing_plan(full)

    def test_selected_effects_unknowns_identity_and_checks_refuse(self):
        mutations = [
            lambda p: p.update(errored=True),
            lambda p: p.update(complete=False),
            lambda p: p.update(deferred_changes=[{}]),
            lambda p: p.update(action_invocations=[{}]),
            lambda p: p.update(checks=[{"status": "unknown"}]),
            lambda p: p.update(output_changes={"x": {"actions": ["update"]}}),
            lambda p: p.update(resource_drift=[p["resource_changes"][0]]),
            lambda p: p["resource_changes"].append(copy.deepcopy(p["resource_changes"][0])),
            lambda p: p["resource_changes"][0].update(previous_address="old"),
            lambda p: p["resource_changes"][0]["change"].update(importing={}),
            lambda p: p["resource_changes"][0]["change"].update(after_unknown={"value": True}),
            lambda p: p["resource_changes"][0]["change"].update(actions=["delete", "create"]),
            lambda p: p["resource_changes"][0]["change"]["after"].update(namespace_id="other"),
            lambda p: p["resource_changes"].append(plan(OLD, [ENTRY], full=True)["resource_changes"][1]),
        ]
        for mutate in mutations:
            bad = plan(OLD, OLD + [ENTRY])
            mutate(bad)
            with self.subTest(mutate=mutate), self.assertRaises(m.Refused):
                m.console_listing_plan(bad, selected=True, full_checks=plan(OLD, [ENTRY], full=True)["checks"])


class SavedFlow(unittest.TestCase):
    def test_fixed_main_arguments_and_exact_hardware_gate_precede_provider(self):
        sha = "a" * 40
        with patch.object(m.importlib.machinery, "SourceFileLoader") as load:
            for args in ([f"console-list-{REHEARSAL_BOX}", "main"], [f"console-list-{REHEARSAL_BOX}", sha, "extra"],
                         ["console-list-other", sha]):
                with self.assertRaises(SystemExit):
                    m.main(args)
            load.assert_not_called()
        with tempfile.TemporaryDirectory() as work:
            owner = Path(work, "owner")
            owner.write_text("from types import SimpleNamespace\n"
                             "def installed_source(): return SimpleNamespace(snapshot=lambda sha: None)\n"
                             "def operation_requires_go(*a): return False\n"
                             "class Refused(Exception): pass\n"
                             "def require_owner_go(tool, args):\n"
                             "    assert tool == 'platform-reviewed-apply'\n"
                             f"    assert args == ['console-list-{REHEARSAL_BOX}', '" + sha + "']\n"
                             "    raise Refused('hardware approval required')\n")
            with patch.dict(m.__dict__), patch.object(m, "ROLE_SELF", str(owner)), patch.object(m.os, "geteuid", return_value=0), patch.object(m, "provider_run") as run, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(m.main([f"console-list-{REHEARSAL_BOX}", sha]), 1)
                run.assert_not_called()

    def exercise(self, *, existing=False, bad=None, after_bad=False):
        before = OLD + [ENTRY] if existing else OLD
        expected = OLD + [ENTRY]
        plans = [plan(before, [ENTRY], full=True), plan(before, expected),
                 plan(expected, expected), plan(expected, [ENTRY], full=True)]
        if bad:
            bad(plans[1])
        if after_bad:
            plans[3]["resource_changes"][1]["change"]["after"] = {"content": "different"}
        calls, phase = [], -1
        with tempfile.TemporaryDirectory() as work:
            Path(work, "tofu/console").mkdir(parents=True)
            def tofu(dest, stack, *args, **kwargs):
                nonlocal phase
                self.assertEqual(stack, "tofu/console")
                calls.append(args)
                self.assertTrue(kwargs.get("quiet"))
                if args[0] == "plan":
                    phase += 1
                    expected_args = ["plan", "-input=false", "-no-color", "-out=reviewed.tfplan"]
                    if phase in (1, 2):
                        expected_args += ["-var-file=console-listing.tfvars.json", "-target=cloudflare_workers_kv.claws"]
                        private = Path(work, "tofu/console/console-listing.tfvars.json")
                        self.assertEqual(stat.S_IMODE(private.stat().st_mode), 0o600)
                        self.assertEqual(json.loads(private.read_text()), {"console_listing_preserve": before})
                    self.assertEqual(list(args), expected_args)
                if args[0] == "apply":
                    self.assertEqual(phase, 1)
                    self.assertEqual(args, ("apply", "-input=false", "-no-color", "reviewed.tfplan"))
                return types.SimpleNamespace(stdout=json.dumps(plans[phase]).encode(), returncode=0)
            stderr = io.StringIO()
            with patch.object(m, "tofu", side_effect=tofu), patch.object(m, "RS") as rs, patch.object(m, "_JOB") as job, contextlib.redirect_stderr(stderr):
                if bad or after_bad:
                    with self.assertRaises(m.Applied if after_bad else m.Refused):
                        m.run_console_listing(work)
                else:
                    self.assertEqual(m.run_console_listing(work), 0)
                rs.record.assert_not_called()
                job.accept_console_listing_input.assert_called_once_with()
            self.assertNotIn("private fixture", stderr.getvalue())
            self.assertNotIn("Source label", stderr.getvalue())
        return calls

    def test_apply_inspected_binary_then_selected_and_normal_readback(self):
        self.assertEqual([args[0] for args in self.exercise()],
                         ["init", "plan", "show", "plan", "show", "apply", "plan", "show", "plan", "show"])

    def test_exact_existing_listing_has_no_apply(self):
        self.assertNotIn("apply", [args[0] for args in self.exercise(existing=True)])

    def test_cannot_drop_existing_or_add_unrelated_box(self):
        for value in ([ENTRY], OLD + [ENTRY, {"name": "b00000"}]):
            calls = self.exercise(bad=lambda p: p["resource_changes"][0]["change"]["after"].update(value=json.dumps(value)))
            self.assertNotIn("apply", [args[0] for args in calls])

    def test_changed_deferred_effect_after_apply_is_uncertain(self):
        self.exercise(after_bad=True)

    def test_private_file_is_exclusive(self):
        with tempfile.TemporaryDirectory() as work:
            private = Path(work, "tofu/console/console-listing.tfvars.json")
            private.parent.mkdir(parents=True)
            private.write_text("caller data")
            with patch.object(m, "tofu", return_value=types.SimpleNamespace(stdout=json.dumps(plan(OLD, [ENTRY], full=True)))):
                with self.assertRaises(FileExistsError):
                    m.run_console_listing(work)
            self.assertEqual(private.read_text(), "caller data")

    def test_inherits_console_state_lock_and_fixed_profile(self):
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(m, "CONSOLE_LISTING_MODE", True))
            stack.enter_context(patch.object(m, "STATE_LOCK", 91, create=True))
            stack.enter_context(patch.object(m, "RS", types.SimpleNamespace(PATH="/fixed")))
            run = stack.enter_context(patch.object(m, "provider_run", return_value=types.SimpleNamespace(returncode=0)))
            self.assertTrue(m.own_state("tofu/console"))
            m.tofu("/source", "tofu/console", "show", "-json", "reviewed.tfplan")
            self.assertEqual(run.call_args.kwargs["pass_fds"], (91,))
            self.assertEqual(run.call_args.kwargs["env"]["PLATFORM_TOFU_PROFILE"], f"console-list-{REHEARSAL_BOX}")
            self.assertEqual(run.call_args.kwargs["env"]["PLATFORM_TOFU_STATE_LOCK"], "91")


if __name__ == "__main__":
    unittest.main()
