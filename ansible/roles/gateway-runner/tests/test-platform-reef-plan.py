#!/usr/bin/env python3
"""Scope and sandbox checks for the first shared Reef plan."""

import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest

operator_hosts = runpy.run_path(str(Path(__file__).with_name("fixtures") / "operator-host.py"))
REEF_BOX = operator_hosts["reef_box"]()
REHEARSAL_BOX = operator_hosts["rehearsal_box"]()


FILES = Path(__file__).resolve().parents[1] / "files"
ROOT = FILES.parents[3]
MOVE = ROOT / "tofu/customers/retired-c0test-move.tf"
GUARD = FILES / "platform-reef-plan-check"
HOST = "support-ssh-auth.arcforge.space"
WORKER = "arcforge-customer-support-ssh"
ACCOUNT = "fdc03af65091401927c0557d895df743"
FIXTURE_ROSTER = '["synthetic-operator@example.test"]'


def fixture_guard(directory):
    approved = runpy.run_path(str(GUARD))["PILOT_ROSTER_DIGEST"]
    fixture_digest = hashlib.sha256(FIXTURE_ROSTER.encode()).hexdigest()
    target = directory / GUARD.name
    target.write_text(GUARD.read_text().replace(approved, fixture_digest))
    return target


def plan():
    resources = {
        f'random_bytes.support_ssh_lookup["{REEF_BOX}"]': {"length": 32},
        "cloudflare_zero_trust_access_group.ssh_support[0]": {
            "account_id": ACCOUNT, "name": "Arc Forge staff SSH support",
        },
        "cloudflare_workers_script.support_ssh[0]": {
            "account_id": ACCOUNT, "script_name": WORKER,
            "content_sha256": "c045d9688aef2511cd0336f86ae650d693441fcb3569f6d52af3ebc5457528be",
            "main_module": "support-ssh.mjs", "compatibility_date": "2026-10-01",
        },
        "cloudflare_workers_custom_domain.support_ssh[0]": {
            "account_id": ACCOUNT, "hostname": HOST, "service": WORKER,
            "zone_id": "12fe42498f29eb06c3eefc6a147e5625",
        },
    }
    return {
        "format_version": "1.2", "errored": False,
        "resource_changes": [
            {"address": address, "mode": "managed", "change": {
                "actions": ["create"], "before": None, "after": after,
            }} for address, after in resources.items()
        ],
        "output_changes": {"support_ssh_lookup": {
            "actions": ["create"], "before": None, "after_sensitive": True,
            "after": {REEF_BOX: {"hostname": HOST}},
            "after_unknown": {REEF_BOX: {"token": True}},
        }},
    }


def check(value):
    return subprocess.run(
        [sys.executable, "-I", GUARD], input=json.dumps(value), text=True, capture_output=True,
    )


def plan_events():
    return [
        {"type": "version", "tofu": "1.13.1", "ui": "1.2"},
        *[
            {"type": "planned_change", "change": {"resource": {"addr": resource["address"]}, "action": "create"}}
            for resource in plan()["resource_changes"]
        ],
        {"type": "change_summary",
         "changes": {"add": 4, "change": 0, "import": 0, "remove": 0, "forget": 0, "operation": "plan"}},
        {"type": "outputs", "outputs": {"support_ssh_lookup": {"action": "update", "sensitive": True}}},
        {"type": "diagnostic",
         "diagnostic": {"severity": "warning", "summary": "Resource targeting is in effect", "detail": "private"}},
    ]


def plan_display():
    lines = []
    for resource in plan()["resource_changes"]:
        lines.append(f'  # {resource["address"]} will be created\n')
        for name, value in resource["change"]["after"].items():
            lines.append(f"      + {name} = {json.dumps(value)}\n")
        lines.append("    }\n")
    return "".join(lines)


def current_state(outputs=None):
    return {"version": 4, "serial": 23, "lineage": "fixture", "outputs": outputs or {}}


class ReefPlan(unittest.TestCase):
    def test_runner_template_cannot_be_activated_in_an_approved_tree(self):
        guard = runpy.run_path(str(GUARD))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for scope in guard["REEF_PATHS"]:
                (root / scope).mkdir(parents=True)
            stack = root / "tofu/customers"
            template = stack / "runner-canary-credentials.tfoverride"
            template.write_text("locals { pilot = {} }\n")
            tool = root / "guard"
            digest = guard["source_digest"](root, scopes=guard["REEF_PATHS"])
            tool.write_text(GUARD.read_text().replace(guard["REEF_APPLY_SOURCE_DIGESTS"][-1], digest))
            command = [sys.executable, "-I", tool, "--match-apply-source", root]
            self.assertEqual(subprocess.run(command).returncode, 0)
            override = stack / "runner-canary-credentials_override.tf"
            override.write_bytes(template.read_bytes())
            self.assertEqual(subprocess.run(command).returncode, 1)
            override.unlink()
            template.write_text("locals { pilot = { unexpected = {} } }\n")
            self.assertEqual(subprocess.run(command).returncode, 1)

    def test_reports_only_reef_additions(self):
        result = check(plan())
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(len(receipt["create"]), 4)
        self.assertEqual(receipt["update"], 0)
        self.assertEqual(receipt["delete"], 0)
        self.assertFalse(receipt["applied"])

    def test_refuses_a_move_even_with_no_op_actions(self):
        value = plan()
        value["resource_changes"].append({
            "address": "cloudflare_r2_bucket.retired_c0test[0]",
            "previous_address": "old.bucket", "mode": "managed",
            "change": {"actions": ["no-op"]},
        })
        self.assertNotEqual(check(value).returncode, 0)

    def test_refuses_delete_wrong_credential_and_unrelated_output(self):
        for case in ("delete", "wrong_box", "unrelated_output", "partial", "drift", "wrong_worker"):
            with self.subTest(case=case):
                value = plan()
                if case == "delete":
                    value["resource_changes"][0]["change"]["actions"] = ["delete"]
                elif case == "wrong_box":
                    value["output_changes"]["support_ssh_lookup"]["after"][REHEARSAL_BOX] = {}
                elif case == "unrelated_output":
                    value["output_changes"]["gateways"] = {"actions": ["update"]}
                elif case == "partial":
                    value["resource_changes"].pop()
                elif case == "drift":
                    value["resource_drift"] = [{"address": "other.resource"}]
                else:
                    value["resource_changes"][2]["change"]["after"]["content_sha256"] = "changed"
                result = check(value)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")

    def test_action_summary_refuses_extra_work_and_never_covers_an_apply(self):
        for case in ("clean", "move", "import", "drift", "extra", "forget", "output", "warning", "missing"):
            with self.subTest(case=case):
                events = plan_events()
                if case == "move":
                    events[1]["change"]["previous_resource"] = {"addr": "another_box"}
                elif case == "import":
                    events[1]["change"]["importing"] = {"id": "private"}
                elif case == "drift":
                    events.insert(1, {"type": "resource_drift"})
                elif case == "extra":
                    events[1]["change"]["resource"]["addr"] = "another_box"
                elif case == "forget":
                    events[-3]["changes"]["forget"] = 1
                elif case == "output":
                    events[-2]["outputs"]["gateways"] = {"action": "update"}
                elif case == "warning":
                    events[-1]["diagnostic"]["summary"] = "Check block assertion failed"
                elif case == "missing":
                    events.pop(-2)
                result = subprocess.run(
                    [sys.executable, "-I", GUARD, "--actions-only"],
                    input="".join(json.dumps(e) + "\n" for e in events), text=True, capture_output=True,
                )
                if case == "clean":
                    self.assertEqual(result.returncode, 0, result.stderr)
                    receipt = json.loads(result.stdout)
                    self.assertEqual(receipt["evidence"], "actions-only")
                    self.assertEqual(len(receipt["create"]), 4)
                    self.assertFalse(receipt["apply_ready"])
                    self.assertFalse(receipt["applied"])
                else:
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(result.stdout, "")
                self.assertNotIn("private", result.stdout + result.stderr)

    def test_saved_review_checks_values_and_retains_only_the_exact_ciphertext(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            events = root / "events"
            display = root / "display"
            state = root / "state"
            after = root / "after"
            saved = root / "plan"
            bundle = root / "bundle"
            output = root / "retained"
            output.mkdir(mode=0o700)
            events.write_text("".join(json.dumps(event) + "\n" for event in plan_events()))
            display.write_text(plan_display())
            state.write_text(json.dumps(current_state()))
            after.write_bytes(state.read_bytes())
            saved.write_text(json.dumps({"encryption_version": "v0", "meta": {}, "encrypted_data": "fixture"}))
            env = dict(os.environ, TF_VAR_support_ssh_members=FIXTURE_ROSTER)
            command = [sys.executable, "-I", fixture_guard(root), "--saved-evidence",
                       events, display, state, after, saved]
            result = subprocess.run(command, env=env, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            bundle.write_bytes(result.stdout)
            keep = [sys.executable, "-I", GUARD, "--retain-evidence", bundle, output, "a" * 40]
            result = subprocess.run(keep, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, b"")
            self.assertEqual((output / "plan").read_bytes(), saved.read_bytes())
            receipt = json.loads((output / "receipt.json").read_text())
            self.assertFalse(receipt["approved"])
            self.assertFalse(receipt["applied"])
            self.assertEqual(len(receipt["create"]), 4)
            for name in ("plan", "receipt.json"):
                (output / name).chmod(0o600)
            verify = [sys.executable, "-I", GUARD, "--verify-retained", output, receipt["plan_sha256"]]
            result = subprocess.run(verify, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), receipt)
            self.assertNotIn(b"fixture", result.stdout)
            wrong_id = subprocess.run(verify[:-1] + ["f" * 64], capture_output=True)
            self.assertEqual(wrong_id.returncode, 1)
            self.assertEqual(wrong_id.stdout, b"")
            (output / "plan").chmod(0o640)
            self.assertNotEqual(subprocess.run(verify, capture_output=True).returncode, 0)
            (output / "plan").chmod(0o600)
            (output / "plan").write_text(saved.read_text().replace("fixture", "different"))
            self.assertNotEqual(subprocess.run(verify, capture_output=True).returncode, 0)
            (output / "plan").unlink()
            (output / "plan").symlink_to(saved)
            self.assertNotEqual(subprocess.run(verify, capture_output=True).returncode, 0)

            bundle.write_bytes(bundle.read_bytes() + b"changed")
            self.assertNotEqual(subprocess.run(keep, capture_output=True).returncode, 0)
            for case in ("other-domain", "existing-lookup", "other-roster", "other-box-list"):
                with self.subTest(case=case):
                    display.write_text(plan_display())
                    state.write_text(json.dumps(current_state()))
                    fail_env = env.copy()
                    if case == "other-domain":
                        display.write_text(display.read_text().replace(HOST, "other.example"))
                    elif case == "existing-lookup":
                        state.write_text(json.dumps(current_state({"support_ssh_lookup": {
                            "value": {"another-box": "private"}, "sensitive": True,
                        }})))
                    elif case == "other-roster":
                        fail_env["TF_VAR_support_ssh_members"] = '["other@example.test"]'
                    else:
                        fail_env["TF_VAR_support_ssh_roster_file"] = "other-boxes.json"
                    after.write_bytes(state.read_bytes())
                    result = subprocess.run(command, env=fail_env, capture_output=True)
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(result.stdout, b"")
                    self.assertNotIn(b"private", result.stderr)

    def test_state_fingerprint_ignores_only_check_order(self):
        fingerprint = runpy.run_path(str(GUARD))["state_fingerprint"]
        with tempfile.TemporaryDirectory() as directory:
            initial = dict(current_state(), check_results=[
                {"object_kind": "resource", "config_addr": "a", "objects": [
                    {"object_addr": "first", "status": "pass"},
                    {"object_addr": "second", "status": "pass"},
                ]},
                {"object_kind": "check", "config_addr": "b", "objects": []},
            ])
            initial["resources"] = [{"field": [1, 2]}]
            state = Path(directory) / "state"
            state.write_text(json.dumps(initial))
            digest = fingerprint(state)[1]
            initial["check_results"].reverse()
            initial["check_results"][1]["objects"].reverse()
            state.write_text(json.dumps(initial, sort_keys=True))
            self.assertEqual(fingerprint(state)[1], digest)
            initial["check_results"][1]["objects"][0]["status"] = "fail"
            state.write_text(json.dumps(initial))
            self.assertNotEqual(fingerprint(state)[1], digest)
            initial["check_results"][1]["objects"][0]["status"] = "pass"
            initial["resources"][0]["field"].reverse()
            state.write_text(json.dumps(initial))
            self.assertNotEqual(fingerprint(state)[1], digest)

    def test_gateway_rejects_changed_state_before_printing_the_receipt(self):
        source = (FILES / "platform-tofu").read_text()
        verifier = source[source.index("verify_reef_plan() {"):source.index("# One installed target")]
        packer = source[source.index("pack() {"):source.index("# The deny list")]
        planner = source[source.index("plan() {"):source.index("save_reef_plan() {")]
        plan_id = "a" * 64
        recorded = "b" * 64
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            checkout = root / "checkout"
            for directory in ("tofu/customers/.terraform", "tofu/modules", "customers"):
                (checkout / directory).mkdir(parents=True)
            for path in ("tofu/customers/main.tf", "tofu/customers/.terraform/cache",
                         "customers/support-ssh.json", "not-stack.txt"):
                (checkout / path).touch()
            (root / GUARD.name).write_text(
                f'import json\nprint(json.dumps({{"state_sha256": "{recorded}", "approved": False, "applied": False}}))\n'
            )
            script = """
set -euo pipefail
src=""
workspace=""
trap 'printf "%s" "$src" >"$tmp/cleanup"' EXIT
die() { echo "$*" >&2; exit 1; }
trusted() { :; }
root_dir() { :; }
lock() { [ "$*" = customers ]; locked=true; }
state_passphrase() { [ "$locked" = true ] && [ "$1" = customers ]; }
credentials() { [ "$locked" = true ] && [ "$1:$2" = plan:customers ]; }
sandbox() {
  [ "$locked" = true ] && [ "$1:$2:$3" = reef-support-state:tofu/customers:customers ] || return 1
  pack "$4" "$1" | tar -tf - >"$tmp/archive-list"
  printf '%s\\n' "$CURRENT_STATE"
}
""" + packer + planner + verifier + '\nplan tofu/customers --reef-support-verify "$1"'
            (root / "runner.json").write_text(json.dumps({"repo": "o/code"}))
            env = dict(os.environ, LIBEXEC=str(root), REEF_SAVED_DIR=str(root), tmp=str(root),
                       CONFIG=str(root), LOCK_DIR=str(root),
                       SUDO_USER="samuel")
            outside = subprocess.run(["bash", "-c", script, "verify", plan_id], text=True, cwd=root,
                                     capture_output=True, env=dict(env, CURRENT_STATE=recorded))
            self.assertEqual(outside.returncode, 1)
            self.assertIn("reviewed Customers checkout", outside.stderr)
            self.assertFalse((root / "archive-list").exists())
            self.assertEqual((root / "cleanup").read_text(), "")
            good = subprocess.run(["bash", "-c", script, "verify", plan_id], text=True,
                                  capture_output=True, cwd=checkout, env=dict(env, CURRENT_STATE=recorded))
            self.assertEqual(good.returncode, 0, good.stderr)
            self.assertEqual(json.loads(good.stdout),
                             {"state_sha256": recorded, "approved": False, "applied": False,
                              "state_verified": True})
            archived = (root / "archive-list").read_text()
            self.assertIn("./tofu/customers/main.tf", archived)
            self.assertIn("./customers/support-ssh.json", archived)
            self.assertNotIn("not-stack.txt", archived)
            self.assertNotIn(".terraform", archived)
            changed = subprocess.run(["bash", "-c", script, "verify", plan_id], text=True,
                                     capture_output=True, cwd=checkout, env=dict(env, CURRENT_STATE="c" * 64))
            self.assertEqual(changed.returncode, 1)
            self.assertEqual(changed.stdout, "")
            self.assertIn("shared state changed", changed.stderr)
            self.assertNotIn("unbound variable", changed.stderr)

    def test_retained_apply_requires_exact_live_proof_and_uses_only_saved_bytes(self):
        shell_file = FILES / "platform-tofu"
        source = shell_file.read_text()
        apply = source[source.index("reef_support_apply() {"):source.index("# One installed target")]
        script = r"""
set -euo pipefail
umask 077
workspace=""
SELF="$CASE/installed"
LIBEXEC="$CASE"
REEF_SAVED_DIR="$CASE/saved"
APPLIED_DIR="$CASE"
tmp="$CASE/tmp"
die() { echo "$*" >&2; exit 1; }
usage() { die "bad arguments"; }
trusted() { :; }
root_dir() { :; }
root_only() { [ "$ADMISSION" = installed ]; }
main_commit() { [[ "$1" =~ ^[0-9a-f]{40}$ ]]; }
lock() { [ "$*" = customers ]; locked=true; }
job_check() {
  [ "$locked" = true ] && [ "$PWD" = "$CASE" ] && [ "$BASHPID" = "$$" ] &&
    { [ "$SCENARIO" != owner-lost ] || [ ! -e "$CASE/synced" ]; }
}
main_source() {
  [ "$*" = "$1 tofu/customers strict-main" ] && [ "$locked" = true ]
  src="$CASE/source"
  cd "$src/tree"
}
load_env() {
  [ "$2" = customers ] && [ "$locked" = true ]
  if [ "$1" = apply ]; then [ -f "$CASE/saved/$PLAN_ID/apply-attempt.json" ]; fi
  if [ "$1" = plan ]; then [ -z "${CLOUDFLARE_API_TOKEN:-}" ]; fi
  printf 'CLOUDFLARE_API_TOKEN=%s\n' "$1" >"$tmp/provider.env"
  export CLOUDFLARE_API_TOKEN="$1"
  credentials="$1"
  echo "credentials:$1" >>"$CASE/operations"
  [ "$1:$SCENARIO" != apply:credential-failed ]
}
applied_commit() { printf '%s\n' "$1" >"$CASE/floor"; }
sync() { touch "$CASE/synced"; }
date() {
  if [ "$SCENARIO" = expired-after-sync ] && [ -e "$CASE/synced" ]; then
    echo $(($(command date +%s) + 600))
  else
    command date "$@"
  fi
}
tofu() {
  printf '%s\n' "$*" >>"$CASE/operations"
  case "$*" in
    'init -input=false -lockfile=readonly -no-color') [ "$credentials" = plan ] ;;
    "show -no-color -plan=$CASE/saved/$PLAN_ID/plan")
      [ "$credentials" = plan ] && cat "$CASE/display" ;;
    'state pull')
      [ "$credentials" = plan ]
      if [ -e "$CASE/floor" ]; then cat "$CASE/after"; else cat "$CASE/state"; fi ;;
    "apply -input=false -no-color $CASE/saved/$PLAN_ID/plan")
      [ "$credentials" = apply ] && [ -e "$CASE/floor" ] &&
        [ -f "$CASE/saved/$PLAN_ID/apply-attempt.json" ]
      [ "$SCENARIO" != provider-failed ] ;;
    *) die "unexpected OpenTofu invocation" ;;
  esac
}
""" + apply + '\nreef_support_apply "$@"'
        for scenario in ("apply", "no-admission", "wrong-journal", "expired", "stale-state",
                         "bad-roster", "credential-failed", "expired-after-sync", "owner-lost",
                         "provider-failed", "wrong-output"):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                tool = fixture_guard(root)
                module = runpy.run_path(str(tool))
                checkout = root / "source" / "tree"
                for scope in module["REEF_PATHS"]:
                    (checkout / scope).mkdir(parents=True, exist_ok=True)
                move = checkout / "tofu/customers/retired-c0test-move.tf"
                move.write_text("fixture move")
                scope = module["source_digest"](checkout, scopes=module["REEF_PATHS"])
                tool.write_text(tool.read_text().replace(module["REEF_APPLY_SOURCE_DIGEST"], scope))
                names = checkout / "ansible/roles/gateway-runner/files"
                names.mkdir(parents=True)
                (names / tool.name).write_bytes(tool.read_bytes())
                (names / shell_file.name).write_bytes(shell_file.read_bytes())
                (root / "installed").write_bytes(shell_file.read_bytes())
                (root / "tmp").mkdir()
                (root / "display").write_text(plan_display())
                state = root / "state"
                state.write_text(json.dumps(current_state()))
                digest = module["state_fingerprint"](state)[1]
                output_box = REHEARSAL_BOX if scenario == "wrong-output" else REEF_BOX
                after = current_state({"support_ssh_lookup": {
                    "sensitive": True, "value": {output_box: {"hostname": HOST, "token": "a" * 64}},
                }})
                after["serial"] += 1
                (root / "after").write_text(json.dumps(after))
                if scenario == "stale-state":
                    state.write_text(json.dumps(after))
                ciphertext = b'{"encryption_version":"v0","meta":{},"encrypted_data":"fixture"}'
                ident = hashlib.sha256(ciphertext).hexdigest()
                saved = root / "saved" / ident
                saved.mkdir(parents=True)
                receipt = dict(box=REEF_BOX, source=module["REEF_SOURCE"], tools="b" * 40,
                               state_sha256=digest, plan_sha256=ident, create=sorted(module["RESOURCES"]),
                               approved=False, applied=False, update=0, delete=0)
                (saved / "plan").write_bytes(ciphertext)
                (saved / "receipt.json").write_text(json.dumps(receipt))
                for path in saved.iterdir():
                    path.chmod(0o600)
                sha, journal = "c" * 40, "reef-001"
                proof = dict(operation="reef-support-apply", box=REEF_BOX, source=sha,
                             journal="reef-other" if scenario == "wrong-journal" else journal,
                             plan_sha256=ident, state_sha256=digest, plan_source=receipt["source"],
                             tools=receipt["tools"], request_sha256="d" * 64,
                             expires_at=int(time.time()) + (-1 if scenario == "expired" else 240))
                env = dict(os.environ, CASE=str(root), PLAN_ID=ident, SCENARIO=scenario,
                           ADMISSION="" if scenario == "no-admission" else "installed",
                           TF_VAR_support_ssh_members="[]" if scenario == "bad-roster" else FIXTURE_ROSTER)
                command = ["bash", "-c", script, "apply", sha, journal, ident]
                result = subprocess.run(command, input=json.dumps(proof), env=env, cwd=root,
                                        capture_output=True, text=True)
                spent = (saved / "apply-attempt.json").exists()
                operations = (root / "operations").read_text().splitlines() if (root / "operations").exists() else []
                if scenario in ("apply", "credential-failed", "expired-after-sync", "owner-lost",
                                "provider-failed", "wrong-output"):
                    self.assertTrue(spent, result.stderr)
                    apply_command = f"apply -input=false -no-color {saved / 'plan'}"
                    self.assertEqual(operations.count(apply_command),
                                     int(scenario not in ("credential-failed", "expired-after-sync", "owner-lost")))
                    self.assertIn("credentials:apply", operations)
                    self.assertNotIn("fixture", result.stdout)
                    if scenario == "apply":
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(json.loads(result.stdout)["result"], "applied")
                        self.assertTrue((saved / "apply-result.json").exists())
                    else:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertFalse((saved / "apply-result.json").exists())
                    read_only = subprocess.run([sys.executable, "-I", tool, "--verify-retained", saved, ident],
                                               env=env, capture_output=True, text=True)
                    self.assertEqual(read_only.returncode, 1)
                    self.assertEqual(read_only.stdout, "")
                    self.assertIn("already has an apply attempt", read_only.stderr)
                    retry = subprocess.run(command, input=json.dumps(proof), env=env, cwd=root,
                                           capture_output=True, text=True)
                    self.assertNotEqual(retry.returncode, 0)
                    self.assertEqual((root / "operations").read_text().splitlines(), operations)
                    self.assertEqual((saved / "plan").read_bytes(), ciphertext)
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(spent)
                    self.assertNotIn("credentials:apply", operations)
                    self.assertEqual(result.stdout, "")

    def test_reef_route_read_reports_only_fresh_fixed_labels(self):
        source = (FILES / "platform-tofu-sandbox").read_text()
        block = source.split('if [ "$mode" = reef-routing-plan ]; then', 1)[1].split("\nfi\n", 1)[0]
        self.assertIn("-lock=false -no-color -refresh=true", block)
        self.assertNotIn("tofu apply", block)
        targets = [line.strip().split("'")[1] for line in block.splitlines() if "'-target=" in line]
        self.assertCountEqual(targets, [
            f'-target=module.team_cloud["{REEF_BOX}"].module.edge.cloudflare_zero_trust_tunnel_cloudflared_config.gateway',
            f'-target=cloudflare_zero_trust_tunnel_cloudflared_config.reef_move["{REEF_BOX}"]',
            f'-target=module.team_cloud["{REEF_BOX}"].module.edge.cloudflare_dns_record.gateway',
        ])
        code = block.split("python3 -I -c '", 1)[1].split("\n'\n", 1)[0]
        edge = f'module.team_cloud["{REEF_BOX}"].module.edge.'
        tunnel = "cloudflare_zero_trust_tunnel_cloudflared"
        other = f'.reef_move["{REEF_BOX}"]'
        rows = []

        def add(addr, **before):
            rows.append(dict(address=addr, mode="managed", change=dict(before=before, actions=["no-op"])))

        def run(ok):
            result = subprocess.run([sys.executable, "-I", "-c", code], text=True,
                                    input=json.dumps({"resource_changes": rows}), capture_output=True)
            self.assertEqual(result.returncode == 0, ok, result.stderr)
            self.assertNotIn("private", result.stdout + result.stderr)
            return result.stdout

        add(edge+tunnel+".gateway", id="private-old")
        add(tunnel+other, id="private-new")
        add(edge+tunnel+"_config.gateway", tunnel_id="private-old")
        add(tunnel+"_config"+other, tunnel_id="private-new")
        for suffix in ("", "-widgets", "-hooks"):
            host = REEF_BOX+suffix+".arcforge.space"
            add(edge+"cloudflare_dns_record.gateway["+json.dumps(host)+"]", name=host, type="CNAME",
                proxied=True, ttl=1, content="private-new.cfargotunnel.com")
        self.assertIn("widgets 02 unchanged", run(True))
        rows[3]["change"]["actions"] = ["update"]
        self.assertIn("02 ingress matched tunnel difference", run(False))
        rows[3]["change"]["actions"] = ["no-op"]
        rows[-1]["change"]["before"]["content"] = "private-old.cfargotunnel.com"
        self.assertIn("hooks 01", run(False))
        rows.pop()
        self.assertEqual(run(False), "")
        for args in (["tofu/customers", "box-brtnrg"], ["tofu/customers"], ["tofu/estate", f"box-{REEF_BOX}"]):
            result = subprocess.run(["bash", FILES / "platform-tofu-sandbox", "reef-routing-plan", *args],
                                    capture_output=True)
            self.assertEqual(result.returncode, 2)

    def test_sandbox_checks_the_projection_and_only_runs_read_only_commands(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            credentials = base / "credentials"
            credentials.mkdir()
            (credentials / "provider").write_text("")
            (credentials / "state-passphrase").write_text("not-a-secret")
            guard_script = fixture_guard(base)
            script = base / "sandbox"
            script.write_text((FILES / "platform-tofu-sandbox").read_text().replace(
                "export PATH=/opt/platform-tools/bin:/usr/bin:/bin", f'export PATH="{base}:/usr/bin:/bin"',
            ))
            tofu = base / "tofu"
            tofu.write_text(
                "#!/usr/bin/python3\n"
                "import json, os, sys\n"
                "from pathlib import Path\n"
                "args = sys.argv[1:]\n"
                "with open(os.environ['COMMANDS'], 'a') as out: out.write(json.dumps(args) + '\\n')\n"
                "assert not Path('retired-c0test-move.tf').exists()\n"
                "assert Path('retired-c0test.tf').is_file()\n"
                "assert args[0] in {'init', 'plan', 'show', 'state'}\n"
                "if args[0] == os.environ.get('FAIL_STAGE'):\n"
                "    if os.environ.get('FAIL_MOVE'):\n"
                "        print(json.dumps({'diagnostic': {'summary': 'Moved resource instances excluded by targeting'}}, separators=(',', ':')))\n"
                "    print('private provider diagnostic', file=sys.stderr)\n"
                "    sys.exit(1)\n"
                "if args == ['state', 'pull']:\n"
                "    state = json.loads(Path(os.environ['STATE']).read_text())\n"
                "    if Path(os.environ['COMMANDS']).read_text().count('[\"state\", \"pull\"]') > 1:\n"
                "        if os.environ.get('DRIFT'): state['serial'] += 1\n"
                "        if os.environ.get('PULL_ERROR'): sys.exit(1)\n"
                "    print(json.dumps(state))\n"
                "if args[0] == 'plan':\n"
                "    filename = next(arg[5:] for arg in args if arg.startswith('-out='))\n"
                "    Path(filename).write_text(Path(os.environ['ENCRYPTED']).read_text())\n"
                "    print(Path(os.environ['EVENTS']).read_text(), end='')\n"
                "if args[0] == 'show':\n"
                "    fixture = 'DISPLAY' if args[1] == '-no-color' else 'FIXTURE'\n"
                "    print(Path(os.environ[fixture]).read_text(), end='')\n"
            )
            tofu.chmod(0o755)
            fixture = base / "fixture.json"
            fixture.write_text(json.dumps(plan()))
            events = base / "events.jsonl"
            events.write_text("".join(json.dumps(event) + "\n" for event in plan_events()))
            commands = base / "commands.jsonl"
            state = base / "state.json"
            state.write_text(json.dumps(current_state()))
            display = base / "display"
            display.write_text(plan_display())
            encrypted = base / "encrypted"
            encrypted.write_text(json.dumps({"encryption_version": "v0", "meta": {}, "encrypted_data": "fixture"}))
            env = dict(os.environ, CREDENTIALS_DIRECTORY=str(credentials), COMMANDS=str(commands),
                       FIXTURE=str(fixture), EVENTS=str(events), STATE=str(state), DISPLAY=str(display),
                       ENCRYPTED=str(encrypted), TF_VAR_support_ssh_members=FIXTURE_ROSTER)
            for tamper in (False, True):
                archive = io.BytesIO()
                with tarfile.open(fileobj=archive, mode="w") as writer:
                    for path in (MOVE, MOVE.with_name("retired-c0test.tf")):
                        data = path.read_bytes()
                        if tamper and path == MOVE:
                            data += b"# unexpected edit\n"
                        entry = tarfile.TarInfo(f"tofu/customers/{path.name}")
                        entry.size = len(data)
                        writer.addfile(entry, io.BytesIO(data))
                result = subprocess.run(
                    ["bash", script, "reef-support-plan", "tofu/customers"],
                    input=archive.getvalue(), capture_output=True, env=env,
                )
                if tamper:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(b"directive has changed", result.stderr)
                    altered_archive = archive.getvalue()
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertFalse(json.loads(result.stdout)["applied"])
                    reviewed_archive = archive.getvalue()
            calls = [json.loads(line) for line in commands.read_text().splitlines()]
            self.assertEqual([args[0] for args in calls], ["init", "plan", "show"])
            self.assertIn("-lock=false", calls[1])
            self.assertEqual(
                {arg.removeprefix("-target=") for arg in calls[1] if arg.startswith("-target=")},
                {row["address"] for row in plan()["resource_changes"]},
            )
            for stage, reason in (
                ("init", "OpenTofu initialization failed"),
                ("plan", "OpenTofu planning failed"),
                ("move", "a pending state move blocks the selected resources"),
                ("show", "OpenTofu could not read the saved plan"),
            ):
                with self.subTest(stage=stage):
                    failure = dict(env, FAIL_STAGE="plan" if stage == "move" else stage)
                    if stage == "move":
                        failure["FAIL_MOVE"] = "1"
                    result = subprocess.run(
                        ["bash", script, "reef-support-plan", "tofu/customers"],
                        input=reviewed_archive, capture_output=True, env=failure,
                    )
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(result.stdout, b"")
                    self.assertEqual(result.stderr.decode(), f"Reef plan: {reason}\n")
            reviewed = base / "reviewed"
            reviewed.mkdir()
            with tarfile.open(fileobj=io.BytesIO(reviewed_archive)) as archive:
                archive.extractall(reviewed, filter="data")
            guard = runpy.run_path(str(guard_script))
            fixture_digest = guard["source_digest"](reviewed)
            guard_script.write_text(guard_script.read_text().replace(guard["REEF_SOURCE_DIGEST"], fixture_digest))
            commands.write_text("")
            result = subprocess.run(
                ["bash", script, "reef-support-state", "tofu/customers"],
                input=reviewed_archive, capture_output=True, env=env,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.decode().strip(), guard["state_fingerprint"](state)[1])
            self.assertEqual([json.loads(line)[0] for line in commands.read_text().splitlines()],
                             ["init", "state"])
            commands.write_text("")
            result = subprocess.run(
                ["bash", script, "reef-support-state", "tofu/customers"],
                input=altered_archive, capture_output=True, env=env,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, b"")
            self.assertIn(b"not the exact reviewed source", result.stderr)
            self.assertEqual(commands.read_text(), "")
            result = subprocess.run(
                ["bash", script, "reef-support-plan", "tofu/customers"],
                input=reviewed_archive, capture_output=True, env=dict(env, FAIL_STAGE="show"),
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(json.loads(result.stdout)["apply_ready"])
            self.assertEqual(result.stderr, b"")
            for scenario in ("unchanged", "drift", "reread-failed"):
                with self.subTest(scenario=scenario):
                    commands.write_text("")
                    result = subprocess.run(
                        ["bash", script, "reef-support-save", "tofu/customers"],
                        input=reviewed_archive, capture_output=True,
                        env=dict(env, DRIFT="1" if scenario == "drift" else "",
                                 PULL_ERROR="1" if scenario == "reread-failed" else ""),
                    )
                    calls = [json.loads(line)[0] for line in commands.read_text().splitlines()]
                    if scenario == "drift":
                        self.assertEqual(result.returncode, 1)
                        self.assertEqual(result.stdout, b"")
                        self.assertIn(b"shared state changed", result.stderr)
                        self.assertEqual(calls, ["init", "state", "plan", "state", "show"])
                    elif scenario == "reread-failed":
                        self.assertEqual(result.returncode, 1)
                        self.assertEqual(result.stdout, b"")
                        self.assertIn(b"could not reread the shared state", result.stderr)
                        self.assertEqual(calls, ["init", "state", "plan", "state"])
                    else:
                        self.assertEqual(result.returncode, 0, result.stderr)
                        receipt, _, ciphertext = result.stdout.partition(b"\n")
                        self.assertEqual(len(json.loads(receipt)["create"]), 4)
                        self.assertEqual(ciphertext, encrypted.read_bytes())
                        self.assertEqual(calls, ["init", "state", "plan", "state", "show"])


class KeycloakTargetPreview(unittest.TestCase):
    def test_sandbox_only_previews_the_fixed_targets(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            credentials = base / "credentials"
            credentials.mkdir()
            (credentials / "provider").write_text("")
            (credentials / "state-passphrase").write_text("not-a-secret")
            script = base / "sandbox"
            script.write_text((FILES / "platform-tofu-sandbox").read_text().replace(
                "export PATH=/opt/platform-tools/bin:/usr/bin:/bin", f'export PATH="{base}:/usr/bin:/bin"',
            ))
            tofu = base / "tofu"
            tofu.write_text('#!/bin/bash\nprintf "%s\\n" "$*"\n')
            tofu.chmod(0o755)
            archive = io.BytesIO()
            with tarfile.open(fileobj=archive, mode="w") as writer:
                contents = b"# reviewed test source\n"
                file = tarfile.TarInfo("tofu/keycloak-host/main.tf")
                file.size = len(contents)
                writer.addfile(file, io.BytesIO(contents))
            env = dict(os.environ, CREDENTIALS_DIRECTORY=str(credentials))
            for mode, target in (("keycloak-tunnel-plan", "cloudflare_zero_trust_tunnel_cloudflared.keycloak"),
                                 ("keycloak-peer-plan", 'linode_instance.peer["prod-keycloak-2"]')):
                with self.subTest(mode=mode):
                    tool = ["bash", script, mode]
                    expected = ["init -input=false -lockfile=readonly -no-color",
                                f"plan -input=false -lock=false -no-color -target={target}"]
                    result = subprocess.run(tool + ["tofu/keycloak-host"], input=archive.getvalue(), capture_output=True, env=env)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout.decode().splitlines(), expected)
                    for bad in (["tofu/customers"], ["tofu/keycloak-host", "drill"]):
                        refused = subprocess.run(tool + bad, input=archive.getvalue(), capture_output=True, env=env)
                        self.assertNotEqual(refused.returncode, 0)
                        self.assertEqual(refused.stdout, b"")


if __name__ == "__main__":
    unittest.main()
