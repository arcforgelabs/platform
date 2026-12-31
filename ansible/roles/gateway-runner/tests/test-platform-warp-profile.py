#!/usr/bin/env python3
"""Fixed shared-profile boundary proof. No credential, sudo or provider call."""
import copy
import importlib.machinery
import importlib.util
import json
import io
import tarfile
import os
from pathlib import Path
import subprocess
import tempfile
import types
import unittest
from unittest.mock import patch
from jinja2 import Template

FILES = Path(__file__).resolve().parent.parent / "files"
ROOT = FILES.parents[3]
SHA = "a" * 40

def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


ROBOFORGE_HOST = load(
    "operator_host", Path(__file__).with_name("fixtures") / "operator-host.py"
).roboforge_host()

ra = load("profile_apply", FILES / "platform-reviewed-apply")
oc = load("profile_operator", FILES / "platform-operator-command")
client = load("profile_client", ROOT / "scripts/gateway/operator-client.py")

def profile(current=False):
    hosts = ["*.arcforge.space", "accounts.arcforge.au", (ra.NEW_TEAM if current else ra.OLD_TEAM) + ".cloudflareaccess.com"]
    before = {"account_id": ra.WARP_ACCOUNT, "id": ra.WARP_ACCOUNT, "policy_id": "measured-computed-id",
              "include": [{"host": host, "address": None, "description": str(n)} for n, host in enumerate(hosts)],
              "exclude": [], "allowed_to_leave": True, "allow_updates": True}
    after = copy.deepcopy(before)
    after["policy_id"] = None
    after["include"][-1]["host"] = ra.NEW_TEAM + ".cloudflareaccess.com"
    return {"address": ra.PROFILE, "type": "cloudflare_zero_trust_device_default_profile",
            "change": {"actions": ["update"], "before": before, "after": after,
                       "after_unknown": {"policy_id": True, "include": [{}, {}, {}]}}}

def deferred():
    before = {"account_id": ra.WARP_ACCOUNT, "id": "fixed-tunnel", "tunnel_id": "fixed-tunnel",
              "config": {"ingress": [{"hostname": "c0test.arcforge.space", "service": "http://localhost:18789",
                         "origin_request": {"access": {"required": True, "team_name": ra.OLD_TEAM, "aud_tag": ["fixed-aud"]}}},
                         {"service": "http_status:404"}]}, "source": "cloudflare", "version": 2, "created_at": "fixed-time"}
    after = copy.deepcopy(before)
    after["config"]["ingress"][0]["origin_request"]["access"]["team_name"] = ra.NEW_TEAM
    after.update(source=None, version=None, created_at=None)
    return {"address": ra.DEFERRED_TUNNEL, "type": "cloudflare_zero_trust_tunnel_cloudflared_config",
            "change": {"actions": ["update"], "before": before, "after": after,
                       "after_unknown": {"source": True, "version": True, "created_at": True}}}

def plan(*rows):
    return {"resource_changes": list(rows)}

class ProfileValidation(unittest.TestCase):
    def test_selected_and_full_plans_keep_the_residual_separate(self):
        self.assertEqual(ra.checked_profile_plan(plan(profile())), (1, []))
        count, residual = ra.checked_profile_plan(plan(profile(), deferred()), full=True)
        self.assertEqual(count, 1)
        self.assertEqual(residual[0][0], ra.DEFERRED_TUNNEL)
        with self.assertRaises(ra.Refused):
            ra.checked_profile_plan(plan(profile(), deferred()))

    def test_readback_accepts_only_computed_drift_not_a_writable_change(self):
        self.assertEqual(ra.checked_profile_plan(plan(profile(True))), (0, []))
        readback = profile(True)
        readback["change"]["actions"] = ["no-op"]
        readback["change"]["after"] = copy.deepcopy(readback["change"]["before"])
        readback["change"]["after_unknown"] = {}
        self.assertEqual(ra.checked_profile_plan(plan(readback)), (0, []))
        for key, value in (("allow_updates", False), ("exclude", [{"address": "0.0.0.0/0"}]), ("policy_id", "another-id")):
            bad = profile(True)
            bad["change"]["after"][key] = value
            with self.subTest(key=key), self.assertRaises(ra.Refused):
                ra.checked_profile_plan(plan(bad))

    def test_other_rows_fields_unknowns_moves_and_outputs_stop(self):
        cases = []
        for actions in (["create"], ["delete"], ["delete", "create"], ["forget"]):
            bad = profile(); bad["change"]["actions"] = actions; cases.append(plan(bad))
        for key, value in (("allow_updates", False), ("account_id", "another-account"), ("id", "another-id")):
            bad = profile(); bad["change"]["after"][key] = value; cases.append(plan(bad))
        for marker in ({"include": [{"host": True}]}, {"allow_updates": True}, {"policy_id": 1}):
            bad = profile(); bad["change"]["after_unknown"] = marker; cases.append(plan(bad))
        for key, value in (("description", "changed"), ("host", "evil.example")):
            bad = profile(); bad["change"]["after"]["include"][0][key] = value; cases.append(plan(bad))
        bad = profile(); bad["previous_address"] = "old.profile"; cases.append(plan(bad))
        bad = profile(); bad["change"]["importing"] = {"id": "import"}; cases.append(plan(bad))
        cases.extend([plan(), plan(profile(), profile()), {**plan(profile()), "output_changes": {"gateways": {"actions": ["update"]}}},
                      {**plan(profile()), "checks": [{"status": "fail"}]},
                      plan(profile(), {"address": "cloudflare_dns_record.unrelated", "change": {"actions": ["update"]}})])
        for bad in cases:
            with self.subTest(plan=bad), self.assertRaises(ra.Refused):
                ra.checked_profile_plan(bad, full=True)

    def test_the_full_plan_does_not_hide_other_tunnel_changes(self):
        for change in ("aud", "service", "unknown", "other box", "known metadata"):
            bad = deferred()
            if change == "aud": bad["change"]["after"]["config"]["ingress"][0]["origin_request"]["access"]["aud_tag"] = []
            if change == "service": bad["change"]["after"]["config"]["ingress"][0]["service"] = "http://elsewhere"
            if change == "unknown": bad["change"]["after_unknown"]["config"] = True
            if change == "other box": bad["address"] = bad["address"].replace("c0test", "cw42km")
            if change == "known metadata": bad["change"]["after_unknown"]["version"] = False
            with self.subTest(change=change), self.assertRaises(ra.Refused):
                ra.checked_profile_plan(plan(profile(), bad), full=True)

class ProfileTransaction(unittest.TestCase):
    def run_plans(self, plans):
        calls, selected = [], [False]
        def boundary(dest, stack, *args, **kwargs):
            self.assertEqual(stack, "tofu/customers")
            calls.append(args)
            if args[0] == "plan": selected[0] = args[-1] == "-target=" + ra.PROFILE
            if args[0] == "apply": self.assertTrue(selected[0], "never apply the full plan")
            return subprocess.CompletedProcess([], 0, stdout=json.dumps(plans.pop(0)) if args[0] == "show" else "")
        return calls, boundary

    def test_only_the_selected_saved_plan_applies_once(self):
        calls, boundary = self.run_plans([plan(profile(), deferred()), plan(profile()), plan(profile(True)), plan(profile(True), deferred())])
        rs = types.SimpleNamespace(record=lambda *args: None)
        with patch.object(ra, "tofu", side_effect=boundary), patch.object(ra, "RS", rs), patch.object(ra, "SOURCE_SHA", SHA, create=True):
            self.assertEqual(ra.run_profile("/unused"), 0)
        self.assertEqual([c for c in calls if c[0] == "apply"], [("apply", "-input=false", "-no-color", "reviewed.tfplan")])

    def test_changes_between_plans_or_during_apply_are_detected(self):
        changed_selected = profile()
        changed_live = profile(True)
        for row in (changed_selected, changed_live):
            row["change"]["before"]["unmanaged_setting"] = "changed"
            row["change"]["after"]["unmanaged_setting"] = "changed"
        sequences = (([plan(profile(), deferred()), plan(changed_selected)], ra.Refused, 0),
                     ([plan(profile(), deferred()), plan(profile()), plan(changed_live), plan(profile(True), deferred())], ra.Applied, 1))
        for sequence, error, writes in sequences:
            calls, boundary = self.run_plans(sequence)
            with patch.object(ra, "tofu", side_effect=boundary), patch.object(ra, "RS", types.SimpleNamespace(record=lambda *a: None)), patch.object(ra, "SOURCE_SHA", SHA, create=True), self.assertRaises(error):
                ra.run_profile("/unused")
            self.assertEqual(sum(c[0] == "apply" for c in calls), writes)

    def test_preapply_surprise_never_writes_and_postapply_surprise_never_retries(self):
        bad = deferred(); bad["change"]["after"]["config"]["ingress"][0]["service"] = "changed"
        for sequence, expected, writes in (([plan(profile(), bad)], ra.Refused, 0),
                                            ([plan(profile(), deferred()), plan(profile()), plan(profile(True)), plan(profile(True), bad)], ra.Applied, 1)):
            calls, boundary = self.run_plans(sequence)
            with patch.object(ra, "tofu", side_effect=boundary), patch.object(ra, "RS", types.SimpleNamespace(record=lambda *a: None)),                     patch.object(ra, "SOURCE_SHA", SHA, create=True), self.assertRaises(expected):
                ra.run_profile("/unused")
            self.assertEqual(sum(c[0] == "apply" for c in calls), writes)

class FixedEntry(unittest.TestCase):
    def test_exact_wire_and_existing_yubikey_lane(self):
        for mode, tool in (("plan", "platform-reviewed-plan"), ("apply", "platform-reviewed-apply")):
            wire = "1118 warp-profile-" + mode + " " + SHA
            rows = oc.commands(wire)
            self.assertEqual(rows, [("/usr/local/sbin/" + tool, "warp-profile", SHA)])
            self.assertEqual(oc.needs_go(rows), mode == "apply")
            if mode == "apply": self.assertEqual(oc.lane_key(rows), "reviewed-apply.apply-customers")
            for account in ("roboforge-operator", "aegis-operator"):
                self.assertFalse(oc.admitted(rows, account))
            self.assertTrue(oc.admitted(rows, "arc-operator"))
            for bad in (wire + " 0 1", wire + " -target=x", wire.replace(SHA, "main"), wire + " tofu/customers@box-c0test", wire + "\n"):
                with self.assertRaises(ValueError): oc.commands(bad)
                with self.assertRaises(client.Refused): client.request(bad, {})
            for form in (wire, "admit " + wire, "job-start-as arc in warp-test " + wire):
                with self.assertRaisesRegex(KeyError, "gateway_host"): client.request(form, {"machine_identity": "prod-arc-haven"})
                for identity in (ROBOFORGE_HOST, "prod-arc-maint-01"):
                    with self.assertRaises(client.Refused): client.request(form, {"machine_identity": identity})
        sitting = oc.commands("sitting - - | 1118 warp-profile-apply " + SHA)
        self.assertTrue(oc.admitted(sitting, "arc-operator"))
        self.assertFalse(oc.admitted(sitting, "roboforge-operator"))

    def test_sudo_grants_only_the_exact_arc_profile_modes(self):
        template = Template((FILES.parent / "templates/openclaw-operator-sudoers.j2").read_text())
        for account in ("arc-operator", "roboforge-operator", "aegis-operator"):
            rendered = template.render(ansible_managed="fixture", platform_cert_operator={"account": account})
            grants = [line for line in rendered.splitlines() if "NOPASSWD:" in line and "^warp-profile " in line]
            self.assertEqual(len(grants), 2 if account == "arc-operator" else 0)

    def test_real_shared_lock_fd_is_required_for_the_whole_profile_mode(self):
        import fcntl
        text = (FILES / "platform-tofu").read_text()
        fn = text[text.index("\nlock() {") + 1:text.index("# After init, never before")]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "customers.lock"
            with path.open("w") as held:
                fcntl.flock(held, fcntl.LOCK_EX)
                script = 'die() { exit 7; }; root_dir() { :; }; role_shared() { :; }; no_apply_running() { :; }; ' + fn + 'lock customers'
                env = {**os.environ, "LOCK_DIR": directory, "workspace": "", "PLATFORM_TOFU_JOB": "reviewed-apply",
                       "PLATFORM_TOFU_PROFILE": "warp-include", "PLATFORM_TOFU_STATE_LOCK": str(held.fileno())}
                self.assertEqual(subprocess.run(["bash", "-c", script], env=env, pass_fds=(held.fileno(),)).returncode, 0)
                env["LOCK_DIR"] = directory + "/wrong"
                self.assertEqual(subprocess.run(["bash", "-c", script], env=env, pass_fds=(held.fileno(),)).returncode, 7)

    def test_internal_target_gate_is_fixed_to_shared_customers(self):
        text = (FILES / "platform-tofu").read_text()
        fn = text.split("# >>> reviewed-apply-args\n")[1].split("# <<< reviewed-apply-args")[0]
        def allowed(stack, target, flag="warp-include", workspace=""):
            return subprocess.run(["bash", "-c", fn + 'reviewed_apply_args "$@"', "x", stack,
                                   "plan", "-input=false", "-no-color", "-out=reviewed.tfplan", "-target=" + target],
                                  env={**os.environ, "PLATFORM_TOFU_PROFILE": flag, "workspace": workspace}).returncode == 0
        self.assertTrue(allowed("tofu/customers", ra.PROFILE))
        for args in (("tofu/grafana", ra.PROFILE), ("tofu/customers", ra.DEFERRED_TUNNEL),
                     ("tofu/customers", ra.PROFILE, ""), ("tofu/customers", ra.PROFILE, "warp-include", "box-c0test")):
            self.assertFalse(allowed(*args), args)

class SandboxProfileProof(unittest.TestCase):
    def test_real_worker_runs_full_then_fixed_plan_and_never_apply(self):
        with tempfile.TemporaryDirectory() as directory:
            top = Path(directory)
            (top / "bin").mkdir(); (top / "creds").mkdir()
            (top / "creds/provider").write_text("CLOUDFLARE_API_TOKEN=synthetic-plan-only\n")
            (top / "creds/state-passphrase").write_text("synthetic-passphrase")
            log = top / "commands"
            fake = top / "bin/tofu"
            fake.write_text("#!/usr/bin/python3\nimport json,sys\nwith open(" + repr(str(log)) + ", 'a') as f:f.write(json.dumps(sys.argv[1:])+'\\n')\n")
            fake.chmod(0o755)
            payload = io.BytesIO()
            with tarfile.open(fileobj=payload, mode="w") as tar:
                entry = tarfile.TarInfo("tofu/customers/main.tf")
                data = b"# synthetic fixture"
                entry.size = len(data); tar.addfile(entry, io.BytesIO(data))
            body = (FILES / "platform-tofu-sandbox").read_text()
            body = body.replace("export PATH=/opt/platform-tools/bin:/usr/bin:/bin", "export PATH=" + str(top / "bin") + ":/usr/bin:/bin")
            body = body.replace("/tmp/plan.XXXXXX", str(top / "plan.XXXXXX")).replace("/tmp/home.XXXXXX", str(top / "home.XXXXXX"))
            worker = top / "worker"; worker.write_text(body)
            env = {"PATH": "/usr/bin:/bin", "CREDENTIALS_DIRECTORY": str(top / "creds")}
            def run(*args):
                return subprocess.run(["bash", str(worker), *args], input=payload.getvalue(), capture_output=True, env=env)
            result = run("warp-profile-plan", "tofu/customers")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual([json.loads(line) for line in log.read_text().splitlines()], [
                ["init", "-input=false", "-lockfile=readonly", "-no-color"],
                ["plan", "-input=false", "-lock=false", "-no-color"],
                ["plan", "-input=false", "-lock=false", "-no-color", "-target=" + ra.PROFILE]])
            for bad in (("warp-profile-plan", "tofu/grafana"), ("warp-profile-plan", "tofu/customers", "box-c0test"),
                        ("warp-profile-plan", "tofu/customers", "", "-target=x")):
                self.assertNotEqual(run(*bad).returncode, 0)
            self.assertEqual(len(log.read_text().splitlines()), 3)


# #1997 fixtures use the actual reviewed strings. The older profile() fixture
# deliberately keeps synthetic, unchanged descriptions for hostname regression.
def label_profile(current=False, first_current=False, second_current=False):
    row = profile(True)
    old = ("Agent boxes", "Arc Forge sign-in (tofu/keycloak issuer_host)", "Cloudflare Access team domain")
    new = ("Arc Forge gateway domains", "Arc Forge sign-in", old[2])
    for index, entry in enumerate(row["change"]["before"]["include"]):
        entry["description"] = new[index] if current or (index == 0 and first_current) or (index == 1 and second_current) else old[index]
    for index, entry in enumerate(row["change"]["after"]["include"]):
        entry["description"] = new[index]
    return row


def label_refusals():
    cases = []
    def add(name, edit):
        candidate = plan(label_profile())
        edit(candidate, candidate["resource_changes"][0], candidate["resource_changes"][0]["change"])
        cases.append((name, candidate))
    for index in range(3):
        for side in ("before", "after"):
            for value in ("unexpected label", None, ""):
                add("label-%s-%s-%s" % (index, side, value), lambda p, r, c, i=index, s=side, v=value: c[s]["include"][i].update(description=v))
        add("unknown-label-%s" % index, lambda p, r, c, i=index: c.update(after_unknown={"include": [{"description": i == j} for j in range(3)]}))
    add("reverse-label", lambda p, r, c: c["after"]["include"][0].update(description="Agent boxes"))
    add("third-description", lambda p, r, c: c["after"]["include"][2].update(description="Other team label"))
    add("team-label-unchanged-but-unknown", lambda p, r, c: [c[s]["include"][2].update(description="Other team label") for s in ("before", "after")])
    for side in ("before", "after"):
        add("extra-host-" + side, lambda p, r, c, s=side: c[s]["include"].append({"host": "extra.example", "description": "extra"}))
        add("missing-host-" + side, lambda p, r, c, s=side: c[s]["include"].pop())
        add("duplicate-host-" + side, lambda p, r, c, s=side: c[s]["include"][1].update(host="*.arcforge.space"))
        add("changed-host-" + side, lambda p, r, c, s=side: c[s]["include"][2].update(host=ra.OLD_TEAM + ".cloudflareaccess.com"))
        add("null-host-" + side, lambda p, r, c, s=side: c[s]["include"][0].update(host=None))
        for field in ("account_id", "id"):
            add(side + field, lambda p, r, c, s=side, f=field: c[s].update({f: "another-identity"}))
    for field, value in (("allow_updates", False), ("allowed_to_leave", False), ("exclude", [{"address": "0.0.0.0/0"}]), ("unmanaged_setting", True)):
        add(field, lambda p, r, c, f=field, v=value: c["after"].update({f: v}))
    for field, value in (("address", "10.0.0.0/8"), ("other", "writable")):
        add("include-" + field, lambda p, r, c, f=field, v=value: c["after"]["include"][0].update({f: v}))
    add("unknown-setting", lambda p, r, c: c.update(after_unknown={"allow_updates": True}))
    add("invalid-unknown", lambda p, r, c: c.update(after_unknown={"include": 1}))
    for actions in (["create"], ["delete"], ["delete", "create"], ["forget"], ["read"], ["no-op"]):
        add("action-" + str(actions), lambda p, r, c, a=actions: c.update(actions=a))
    add("import", lambda p, r, c: c.update(importing={"id": "not-adopted"}))
    add("move", lambda p, r, c: r.update(previous_address="old.profile"))
    add("deposed", lambda p, r, c: r.update(deposed="old-instance"))
    add("duplicate-profile", lambda p, r, c: p["resource_changes"].append(copy.deepcopy(r)))
    add("unrelated-resource", lambda p, r, c: p["resource_changes"].append({"address": "other.resource", "change": {"actions": ["update"]}}))
    add("output", lambda p, r, c: p.update(output_changes={"x": {"actions": ["update"]}}))
    add("hidden-output", lambda p, r, c: p.update(output_changes={"x": {"actions": ["no-op"], "before": 1, "after": 2}}))
    add("unknown-output", lambda p, r, c: p.update(output_changes={"x": {"actions": ["no-op"], "after_unknown": True}}))
    for key, value in (("errored", True), ("complete", False), ("deferred_changes", [{}]), ("action_invocations", [{}]), ("checks", [{"status": "fail"}])):
        add(key, lambda p, r, c, k=key, v=value: p.update({k: v}))
    bad_tunnel = deferred()
    bad_tunnel["change"]["after"]["config"]["ingress"][0]["service"] = "http://elsewhere"
    cases.append(("unrelated-residual", plan(label_profile(), bad_tunnel)))
    return cases


class ProfileLabels(unittest.TestCase):
    run_plans = ProfileTransaction.run_plans

    def test_label_only_and_partially_current_labels(self):
        for first in (False, True):
            for second in (False, True):
                row = label_profile(first_current=first, second_current=second)
                with self.subTest(first=first, second=second):
                    self.assertEqual(ra.checked_profile_plan(plan(row)), (int(not (first and second)), []))
                    count, residual = ra.checked_profile_plan(plan(row, deferred()), full=True)
                    self.assertEqual(count, int(not (first and second)))
                    self.assertEqual([r[0] for r in residual], [ra.DEFERRED_TUNNEL])
        readback = label_profile(True)
        readback["change"].update(actions=["no-op"], after=copy.deepcopy(readback["change"]["before"]), after_unknown={})
        self.assertEqual(ra.checked_profile_plan(plan(readback)), (0, []))

    def test_opentofu_1_13_1_metadata_keeps_full_and_target_plans_valid(self):
        # v1.13.1 internal/command/jsonplan/plan.go emits errored but no
        # complete field, including for a fixed-target saved plan.
        metadata = {"format_version": "1.2", "terraform_version": "1.13.1", "errored": False}
        for full in (False, True):
            shown = {**plan(label_profile(), *([deferred()] if full else [])), **metadata}
            count, residual = ra.checked_profile_plan(shown, full=full)
            self.assertEqual(count, 1)
            self.assertEqual(len(residual), int(full))
        shown["errored"] = True
        with self.assertRaises(ra.Refused):
            ra.checked_profile_plan(shown, full=True)

    def test_unknown_historical_labels_are_not_normalized(self):
        row = profile(True)
        for entry, approved in zip(row["change"]["after"]["include"], ("Arc Forge gateway domains", "Arc Forge sign-in", "Cloudflare Access team domain")):
            entry["description"] = approved
        with self.assertRaises(ra.Refused):
            ra.checked_profile_plan(plan(row))
        # Historical hostname-only repair still preserves synthetic labels.
        self.assertEqual(ra.checked_profile_plan(plan(profile())), (1, []))

    def test_all_label_host_and_setting_surprises_refuse_before_write(self):
        for name, bad in label_refusals():
            with self.subTest(case=name):
                with self.assertRaises(ra.Refused):
                    ra.checked_profile_plan(bad, full=True)
                calls, boundary = self.run_plans([copy.deepcopy(bad)])
                with patch.object(ra, "tofu", side_effect=boundary), patch.object(ra, "RS", types.SimpleNamespace(record=lambda *a: self.fail("record before validation"))), self.assertRaises(ra.Refused):
                    ra.run_profile("/unused")
                self.assertFalse(any(c[0] == "apply" for c in calls))

    def test_label_plan_applies_once_then_reads_back_with_residual_unapplied(self):
        for first, second in ((False, False), (True, False), (False, True)):
            row = label_profile(first_current=first, second_current=second)
            calls, boundary = self.run_plans([plan(row, deferred()), plan(row), plan(label_profile(True)), plan(label_profile(True), deferred())])
            records = []
            with patch.object(ra, "tofu", side_effect=boundary), patch.object(ra, "RS", types.SimpleNamespace(record=lambda *a: records.append(a))), patch.object(ra, "SOURCE_SHA", SHA, create=True):
                self.assertEqual(ra.run_profile("/unused"), 0)
            self.assertEqual([c for c in calls if c[0] == "apply"], [("apply", "-input=false", "-no-color", ra.PLAN)])
            self.assertEqual([c[-1] == "-target=" + ra.PROFILE for c in calls if c[0] == "plan"], [False, True, True, False])
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0][0], SHA)

    def test_already_current_never_writes_and_selected_drift_never_writes(self):
        selected = label_profile()
        for side in ("before", "after"):
            selected["change"][side]["unmanaged_setting"] = "drift"
        for sequence in ([plan(label_profile(True), deferred()), plan(label_profile(True))],
                         [plan(label_profile(), deferred()), plan(selected)]):
            calls, boundary = self.run_plans(sequence)
            with patch.object(ra, "tofu", side_effect=boundary), patch.object(ra, "RS", types.SimpleNamespace(record=lambda *a: self.fail("unexpected record"))), self.assertRaises(ra.Refused):
                ra.run_profile("/unused")
            self.assertFalse(any(c[0] == "apply" for c in calls))

    def test_postapply_drift_and_uncertain_apply_never_retry(self):
        bad_readback = label_profile(True)
        bad_readback["change"]["after"]["include"][0]["description"] = "unexpected"
        calls, boundary = self.run_plans([plan(label_profile(), deferred()), plan(label_profile()), plan(bad_readback)])
        with patch.object(ra, "tofu", side_effect=boundary), patch.object(ra, "RS", types.SimpleNamespace(record=lambda *a: None)), patch.object(ra, "SOURCE_SHA", SHA, create=True), self.assertRaises(ra.Applied):
            ra.run_profile("/unused")
        self.assertEqual(sum(c[0] == "apply" for c in calls), 1)
        calls, boundary = self.run_plans([plan(label_profile(), deferred()), plan(label_profile())])
        def uncertain(dest, stack, *args, **kwargs):
            result = boundary(dest, stack, *args, **kwargs)
            if args[0] == "apply":
                raise ra.Refused("uncertain write")
            return result
        with patch.object(ra, "tofu", side_effect=uncertain), patch.object(ra, "RS", types.SimpleNamespace(record=lambda *a: None)), patch.object(ra, "SOURCE_SHA", SHA, create=True), self.assertRaises(ra.Applied):
            ra.run_profile("/unused")
        self.assertEqual(sum(c[0] == "apply" for c in calls), 1)


if __name__ == "__main__":
    unittest.main()
