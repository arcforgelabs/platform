#!/usr/bin/env python3
"""Exercise the apply guard without sudo, provider credentials or network."""

import copy
import os
import pty
import runpy
from unittest import mock
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

operator_hosts = runpy.run_path(str(Path(__file__).with_name("fixtures") / "operator-host.py"))
REHEARSAL_BOX = operator_hosts["rehearsal_box"]()

SCRIPT = Path(__file__).resolve().parents[1] / "files" / "platform-tofu"
FUNCTIONS = SCRIPT.read_text().split("# The GitHub stack also owns", 1)[1]
FUNCTIONS = FUNCTIONS[FUNCTIONS.index("check_clawhub_plan()") :].split("# One resource, by address", 1)[0]
ADDRESS = "github_actions_repository_permissions.platform"
SHA = "a" * 40
WORKFLOW = SCRIPT.parents[4] / ".github" / "workflows" / "plugin-clawhub-release.yml"
PIN = "openclaw/clawhub/.github/workflows/package-publish.yml@*"


def sure_plan(changes):
    return dict(resource_changes=changes, output_changes={
        "sure_finance_activation": dict(actions=["create"], after_sensitive=True),
    })


def plan():
    before = dict(id="platform", repository="platform", enabled=True, allowed_actions="selected",
                  sha_pinning_required=False, allowed_actions_config=[dict(
                      github_owned_allowed=True, verified_allowed=True, patterns_allowed=["actions/*", "pnpm/action-setup"]
                  )])
    after = copy.deepcopy(before)
    after["allowed_actions_config"][0]["patterns_allowed"].append(PIN)
    return dict(resource_changes=[dict(address=ADDRESS, change=dict(
        actions=["update"], importing=dict(id="platform"), before=before, after=after,
        after_unknown={"allowed_actions_config": [{}]},
    ))])


class FleetSnapshot(unittest.TestCase):
    def setUp(self):
        code = FUNCTIONS.split("fleet_snapshot() {", 1)[1].split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
        self.owner = m = {"__name__": "fixture"}
        exec(code, m)
        panels = [dict(id=i + 1) for i in range(9)]
        panels[-1]["targets"] = [dict(refId="A", expr="retained" + m["TERM"])]
        self.live = dict(uid=m["UID"], panels=panels, version=1, schemaVersion=39)
        m["BASE"] = m["digest"](self.live)
        m["PANELS"] = m["digest"](panels)
        m["ACCESS"] = m["digest"]([[["Admin", "", "Admin", False, False]]] * 2)
        self.live["id"] = 123
        self.expected = copy.deepcopy(self.live)
        self.expected["panels"][-1]["targets"][0]["expr"] = "retained"
        self.shared = False
        self.permission = "Admin"
        self.writes = []

        def request(path, body=None):
            if path.startswith("/api/access-control/"):
                return [dict(permission=self.permission, builtInRole="Admin")]
            if "public-dashboards" in path:
                return dict(totalCount=int(self.shared), publicDashboards=[dict(dashboardUid=m["UID"])] if self.shared else [])
            if body is None:
                self.assertEqual(path, m["PATH"])
                return dict(dashboard=self.live, meta=dict(folderUid=m["FOLDER"], version=self.live["version"], provisioned=False))
            self.writes.append(body)
            self.assertEqual(path, "/api/dashboards/db")
            self.assertEqual(json.loads(body), dict(dashboard=self.expected, folderUid=m["FOLDER"], overwrite=False))
            self.live = dict(self.expected, version=2)
            return dict(id=123, uid=m["UID"], version=2, status="success")

        m["request"] = request
        def resource(d):
            return dict(config_json=json.dumps(m["normalized"](d)), folder=m["FOLDER"],
                        overwrite=False, dashboard_id=123, uid=m["UID"], version=1)
        self.change = dict(actions=["update"], before=resource(self.live), after=resource(self.expected))
        self.row = dict(mode="managed", address="grafana_dashboard.fleet", change=self.change,
                        provider_name="registry.opentofu.org/grafana/grafana")
        self.plan = dict(resource_changes=[self.row])
        self.proof = [m["digest"]([self.plan, [[dict(permission="Admin", builtInRole="Admin")]] * 2,
                                   self.live, dict(dashboard=self.expected, folderUid=m["FOLDER"], overwrite=False)])]

    def test_attended_handoff(self):
        self.attended_handoff("tofu/grafana", "--fleet-retire-snapshot")

    def test_security_gate_handoff(self):
        self.attended_handoff("tofu/github", "--security-gate-only")

    def attended_handoff(self, stack, flag):
        main = runpy.run_path(str(SCRIPT.with_name("platform-ordinary-provider")))["main"]
        owner = main.__globals__
        command = ["apply", stack, SHA, flag]
        role, context = mock.Mock(PATH="/usr/bin:/bin", LIBEXEC="/fixture"), mock.MagicMock()
        job = context.start.return_value.__enter__.return_value
        job.run.return_value.returncode = 0
        admit = mock.Mock(return_value="samuel")
        with tempfile.TemporaryDirectory() as work, mock.patch.dict(owner, {
            "WORK": work, "native_admission": admit,
            "load": lambda name, path: role if name == "ordinary_role" else context,
        }), mock.patch.object(os, "geteuid", return_value=0), mock.patch.dict(os.environ, SUDO_USER="other"):
            self.assertEqual(main(command), 0)
            self.assertEqual(admit.call_count, 2)
            env = job.run.call_args.kwargs["env"]
            self.assertEqual(env, dict(PATH=role.PATH, HOME="/root", LANG="C.UTF-8", SUDO_USER="samuel"))
            self.assertEqual(job.run.call_args.args[0][1:], command)
            # Reach the actual apply dispatcher and stop before locks and credentials.
            shell = "set -eu; workspace=''; usage() { exit 7; }; stack_name() { echo grafana; }; main_commit() { exit 42; };\n"
            script = Path(work) / "functions.sh"
            script.write_text(FUNCTIONS)
            args = ["bash", "-c", shell + 'source "$0"' + '\napply "$@"', str(script), *command[1:]]
            master, slave = pty.openpty()
            try:
                self.assertEqual(subprocess.run(args, env=env, stdin=slave, stdout=slave, stderr=slave).returncode, 42)
                self.assertEqual(subprocess.run(args, env=env, stdin=subprocess.DEVNULL, stdout=slave).returncode, 7)
                clean = {k: v for k, v in env.items() if k != "SUDO_USER"}
                self.assertEqual(subprocess.run(args, env=clean, stdin=slave, stdout=slave).returncode, 7)
            finally:
                os.close(master)
                os.close(slave)
            for args in (command[:-1], command[:-1] + ["--fleet-dashboard-only"], ["apply", "tofu/console", SHA]):
                self.assertEqual(main(args), 0)
                self.assertNotIn("SUDO_USER", job.run.call_args.kwargs["env"])
            job.run.reset_mock()
            admit.side_effect = ["samuel", "other"]
            with mock.patch.dict(os.environ, SUDO_USER="samuel"), self.assertRaises(ValueError):
                main(command)
            job.run.assert_not_called()

    def test_snapshot_and_state(self):
        self.owner["run"](self.plan, self.proof)
        self.assertRaises(ValueError, self.owner["run"], self.plan, self.proof)
        self.assertEqual(len(self.writes), 1)
        drift = copy.deepcopy(self.row)
        drift["change"]["after"]["version"] = 2
        refresh = dict(resource_drift=[drift])
        self.owner["reconcile"](self.plan, refresh)
        for extra in (dict(resource_changes=[self.row]), dict(resource_drift=[drift, drift]),
                      dict(errored=True), dict(complete=False), dict(applyable=False)):
            self.assertRaises(ValueError, self.owner["reconcile"], self.plan, dict(refresh, **extra))
        drift["change"]["after"]["version"] = 3
        self.assertRaises(ValueError, self.owner["reconcile"], self.plan, refresh)

    def test_exact_folder_roster(self):
        m = self.owner
        folder = [["Admin", "", "Admin", False, False], ["Editor", "", "Edit", False, False],
                  ["Viewer", "", "View", False, False], ["", "fixture-service", "Admin", False, True]]
        dashboard = [folder[0]] + [[r, u, p, True, s] for r, u, p, _, s in folder[1:]]
        m["ACCESS"] = m["digest"]([sorted(folder), sorted(dashboard)])
        request = m["request"]

        def read(path, body=None):
            if not path.startswith("/api/access-control/"):
                return request(path, body)
            rows = current if "/folders/" in path else dashboard
            return [dict(builtInRole=r, userUid=u, permission=p, isInherited=i, isServiceAccount=s)
                    for r, u, p, i, s in rows]

        m["request"] = read
        current = folder
        self.assertEqual(m["read"]()[0], self.live)
        for current in (folder[:1], folder + [folder[0]], dashboard,
                        folder[:-1] + [["", "different-service", "Admin", False, True]]):
            with self.assertRaises(ValueError), mock.patch("sys.stderr"):
                m["run"](self.plan, [])
        self.assertFalse(self.writes)

    def test_access_summary_is_aggregate_only(self):
        rows = [["private-role", "", "private-level", False, False],
                ["", "private-user", "Admin", True, True],
                ["", "another-user", "Admin", True, True],
                ["", "", "View", False, False]]
        summary = self.owner["access_summary"]([[["Admin", "", "Admin", False, False]], rows])
        self.assertEqual(summary, "folder differs: 1 direct built-in Admin / dashboard differs: 1 direct built-in other, "
                                  "1 direct user View without UID, 2 inherited service Admin")
        self.permission = "private-level"
        with mock.patch("sys.argv", ["checker"]), mock.patch("sys.stderr") as err:
            self.assertRaises(ValueError, self.owner["run"], self.plan, [])
            self.assertIn("Access comparison", str(err.write.call_args_list))
            self.assertNotIn("private", str(err.write.call_args_list))
        with mock.patch("sys.argv", ["checker", "proof"]), mock.patch("sys.stderr") as err:
            self.assertRaises(ValueError, self.owner["run"], self.plan, self.proof)
            err.write.assert_not_called()
        self.assertFalse(self.writes)

    def test_fixed_preview_diagnostics(self):
        script = FUNCTIONS.split("fleet_snapshot() {", 1)[1].split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
        for plan, stage in ((dict(self.plan, resource_drift=["private"]), "state drift"),
                            (dict(resource_changes=[]), "resource actions"),
                            (self.plan, "Grafana authentication")):
            for args in ([], ["private"]):
                result = subprocess.run(["python3", "-I", "-c", script, *args],
                                        input=json.dumps(plan), text=True, capture_output=True, env={})
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(result.stdout)
                self.assertNotIn("private", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertIn("Fleet snapshot refused", result.stderr)
                self.assertEqual("Fleet preview stopped at " + stage + "." in result.stderr, not args)

    def test_refuse_viewer_migration(self):
        for side in ("before", "after"):
            for extra in ({"schemaVersion": 42}, {"links": []}):
                with self.subTest(side=side, extra=extra):
                    plan = copy.deepcopy(self.plan)
                    resource = plan["resource_changes"][0]["change"][side]
                    resource["config_json"] = json.dumps(dict(json.loads(resource["config_json"]), **extra))
                    self.assertRaises(ValueError, self.owner["run"], plan, [])
        self.assertFalse(self.writes)

    def test_snapshot_refusals(self):
        run = self.owner["run"]
        self.assertRaises(ValueError, run, self.plan, ["wrong"])
        for extra in (dict(resource_changes=[self.row, self.row]), dict(resource_drift=[self.row]),
                      dict(complete=False), dict(output_changes={"other": dict(actions=["update"])})):
            self.assertRaises(ValueError, run, dict(self.plan, **extra), [])
        for key, value in (("overwrite", True), ("config_json", "{}"), ("dashboard_id", 111)):
            changed = copy.deepcopy(self.plan)
            changed["resource_changes"][0]["change"]["after"][key] = value
            self.assertRaises(ValueError, run, changed, [])
        self.shared = True
        self.assertRaises(ValueError, run, self.plan, [])
        self.shared = False
        self.permission = "Edit"
        self.assertRaises(ValueError, run, self.plan, [])
        self.permission = "Admin"
        for key, value in (("schemaVersion", 42), ("version", 2)):
            old = self.live[key]
            self.live[key] = value
            self.assertRaises(ValueError, run, self.plan, [])
            self.live[key] = old
        self.live["links"] = ["other"]
        self.assertRaises(ValueError, run, self.plan, [])
        del self.live["links"]
        self.live["panels"][0]["id"] = 99
        self.assertRaises(ValueError, run, self.plan, [])
        self.assertFalse(self.writes)


class SecurityGate(unittest.TestCase):
    def setUp(self):
        condition = dict(ref_name=[dict(include=["~DEFAULT_BRANCH"], exclude=[])])
        status = dict(strict_required_status_checks_policy=False, do_not_enforce_on_create=False,
                      required_check=[dict(context="platform/ci-gate", integration_id=15368)])
        actors = [dict(actor_type="OrganizationAdmin", actor_id=0, bypass_mode="pull_request"),
                  dict(actor_type="RepositoryRole", actor_id=5, bypass_mode="pull_request")]
        before = dict(id="27005264", name="ci-gate", repository="platform", target="branch",
                      conditions=[condition], enforcement="active", bypass_actors=actors,
                      rules=[dict(required_status_checks=[status])])
        after = copy.deepcopy(before)
        self.status(after)["required_check"].append(dict(context="platform/security-gate", integration_id=15368))
        row = dict(mode="managed", address="github_repository_ruleset.ci_gate",
                   provider_name="registry.opentofu.org/integrations/github",
                   change=dict(actions=["update"], before=before, after=after, after_unknown={"rules": [{}]}))
        self.plan = dict(resource_changes=[row])

    @staticmethod
    def status(state):
        return state["rules"][0]["required_status_checks"][0]

    def check(self, plan, ok=False):
        code = FUNCTIONS[FUNCTIONS.index("check_security_gate_plan()"):FUNCTIONS.index("check_leak_guard_plan()")]
        result = subprocess.run(["bash", "-euc", code + "\ncheck_security_gate_plan"],
                                input=json.dumps(plan), text=True, capture_output=True)
        self.assertEqual(result.returncode == 0, ok, result.stderr)

    def test_exact_addition(self):
        self.check(self.plan, True)
        self.status(self.plan["resource_changes"][0]["change"]["after"])["required_check"].reverse()
        self.check(self.plan, True)

    def test_wrong_target_or_extra_effect(self):
        for mutate in (
            lambda p, r, c, s: r.update(address="github_repository_ruleset.main"),
            lambda p, r, c, s: r.update(previous_address=r["address"]),
            lambda p, r, c, s: r.update(provider_name="other"),
            lambda p, r, c, s: c.update(actions=["delete", "create"]),
            lambda p, r, c, s: c.update(importing={"id": "27005264"}),
            lambda p, r, c, s: c.update(after_unknown={"rules": [{"unknown": True}]}),
            lambda p, r, c, s: c["after"].update(bypass_actors=[]),
            lambda p, r, c, s: c["before"].update(repository="other"),
            lambda p, r, c, s: c["after"].update(enforcement="disabled"),
            lambda p, r, c, s: s.update(do_not_enforce_on_create=True),
            lambda p, r, c, s: s["required_check"].pop(0),
            lambda p, r, c, s: s["required_check"][1].update(integration_id=0),
            lambda p, r, c, s: s["required_check"][1].update(context="other"),
            lambda p, r, c, s: p["resource_changes"].append(r),
            lambda p, r, c, s: p.update(resource_drift=[r]),
            lambda p, r, c, s: p.update(output_changes={"x": {"actions": ["update"]}}),
        ):
            plan = copy.deepcopy(self.plan)
            row = plan["resource_changes"][0]
            change = row["change"]
            mutate(plan, row, change, self.status(change["after"]))
            self.check(plan)

    def test_attended_refresh(self):
        cut = TargetedCuts()
        changed = copy.deepcopy(self.plan)
        row = changed["resource_changes"][0]
        for key in ("before", "after"):
            row["change"][key]["node_id"] = "unexpected"
        for refresh, success in ((self.plan, True), (changed, False), ({}, False)):
            result = cut.run_apply(self.plan, "tofu/github", SHA, "--security-gate-only",
                                   attended=True, replanned=refresh)
            self.assertEqual(result.returncode == 0, success, result.stdout)
            self.assertEqual(result.stdout.count("tofu apply"), int(success))
            self.assertEqual("-detailed-exitcode" in result.stdout, success)
            self.assertIn("security-gate from Actions", result.stdout)

    def test_no_unattended_or_generic_write(self):
        cut = TargetedCuts()
        for args in ((), ("--security-gate-only",)):
            result = cut.run_apply(self.plan, "tofu/github", SHA, *args)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("tofu apply", result.stdout)
            if args:
                self.assertNotIn("provider apply", result.stdout)
            else:
                self.assertIn("ordinary GitHub plan refused", result.stderr)


class TargetedCuts(unittest.TestCase):
    def run_apply(self, data, *args, answer="yes\n", replanned=None, hosts=None, public=None, attended=False, floor_fail=False):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / args[0]).mkdir(parents=True)
            (root / "hosts.json").write_text(json.dumps({"old": "private"} if hosts is None else hosts))
            (root / "plan.json").write_text(json.dumps(data))
            (root / "replanned.json").write_text(json.dumps(replanned))
            (root / "functions.sh").write_text(FUNCTIONS)
            for key, value in (public or {}).items():
                (root / key).write_text(json.dumps(value))
            command = [
                "bash", "-c", '''set -euo pipefail
tmp=$PWD
die() { echo "$*" >&2; exit 1; }
usage() { exit 2; }
stack_name() { echo "${1#tofu/}"; }
main_commit() { [[ "$1" =~ ^[a-f0-9]{40}$ ]]; }
root_only() { :; }
lock() { :; }
main_source() { :; }
load_env() {
  echo "provider $*"
  export TF_VAR_sure_owner_email=owner@example.invalid
}
box_state() { :; }
applied_commit() { echo "floor $*"; }
tofu() {
  if [ "$*" = "output -json alloy_env" ]; then
    cat "$tmp/hosts.json"
  elif [ "$1" = plan ] && [[ "$*" = *grafana_cloud_access_policy_token* ]]; then
    [[ "$*" = *"-var-file=$tmp/hosts.tfvars.json"* ]] || return 1
    [[ "$(cat "$tmp/hosts.tfvars.json")" = '{"alloy_hosts": ["old"]}' ]] || return 1
    echo "tofu $*"
  elif [[ "$*" = "output -json saml_"* ]]; then
    cat "$tmp/$3"
  elif [ "$1" = show ]; then
    if [ -f "$tmp/reissued" ] || [[ "$*" = *gate-fresh ]]; then cat "$tmp/replanned.json"; else cat "$tmp/plan.json"; fi
  elif [ "$*" = 'output -json sure_finance_activation' ] || [ "$*" = 'output -json sure_personal_activation' ]; then
    printf '%s\n' '{"owner_email":"owner@example.invalid","client_secret":"synthetic","owner_subject":"subject"}'
  else
    [[ "$*" != *-replace=* ]] || touch "$tmp/reissued"
    echo "tofu $*"
  fi
}
workspace=''
source "$tmp/functions.sh"
apply "$@"
''', "test", *args,
            ]
            if len(args) == 3 and args[2].startswith("--gateway-history-") and attended:
                import shlex
                if floor_fail:
                    command[2] = command[2].replace('applied_commit() { echo "floor $*"; }',
                        'applied_commit() { false; }')
                (root / args[0] / "gateway-history.tf").write_bytes(
                    (SCRIPT.parents[4] / args[0] / "gateway-history.tf").read_bytes())
                command[2] = command[2].replace('  if [ "$*" = "output -json alloy_env" ]; then', """
  if [ "$1" = plan ]; then
    [[ "$*" == *-var=gateway_history_approval_enabled=* ]] || return 1
    [[ "$*" == *-out="$tmp/tfplan" ]] && touch "$tmp/tfplan"
    return 0
  elif [ "$1" = apply ]; then
    touch "$tmp/reissued"
  elif [ "$*" = "output -json alloy_env" ]; then""")
                command = ["script", "-qec", "SUDO_USER=samuel " + shlex.join(command), "/dev/null"]
            elif len(args) == 3 and args[2].startswith("--console-2059-") and attended:
                import shlex
                if floor_fail:
                    command[2] = command[2].replace('applied_commit() { echo "floor $*"; }',
                        'applied_commit() { false; }')
                (root / args[0] / "console-2059.tf").write_bytes(
                    (SCRIPT.parents[4] / args[0] / "console-2059.tf").read_bytes())
                command[2] = command[2].replace('  if [ "$*" = "output -json alloy_env" ]; then', """
  if [ "$1" = plan ]; then
    [[ "$*" == *-var=console_2059_approval_enabled=* ]] || return 1
    [[ "$*" == *-out="$tmp/tfplan" ]] && touch "$tmp/tfplan"
    return 0
  elif [ "$1" = apply ]; then
    touch "$tmp/reissued"
  elif [ "$*" = "output -json alloy_env" ]; then""")
                command = ["script", "-qec", "SUDO_USER=samuel " + shlex.join(command), "/dev/null"]
            elif attended:
                import shlex
                for file in (".github/scripts/stage-security-review.sh", ".github/workflows/security-review.yml"):
                    (root / file).parent.mkdir(parents=True, exist_ok=True)
                    (root / file).touch()
                # Isolate the admission path from future publisher revisions.
                pins = re.findall(r'"([a-f0-9]{64})  -"', FUNCTIONS.split("main_source \"$sha\" \"$stack\" strict-main")[-1])
                self.assertGreaterEqual(len(pins), 2)
                command[2] = command[2].replace("main_source() { :; }", """
main_source() { [[ "$3" = strict-main ]]; }
sha256sum() {
  case "$(readlink /proc/self/fd/0)" in
    */stage-security-review.sh) echo "%s  -" ;;
    */security-review.yml) echo "%s  -" ;;
    *) exit 1 ;;
  esac
}
""" % tuple(pins[:2]))
                command = ["script", "-qec", "SUDO_USER=samuel " + shlex.join(command), "/dev/null"]
            return subprocess.run(command, cwd=root, input=answer, text=True, capture_output=True, check=False, timeout=15)

    def test_ordinary_apply_cannot_update_fleet(self):
        row = dict(address="grafana_dashboard.fleet", change=dict(actions=["update"]))
        result = self.run_apply(dict(resource_changes=[row]), "tofu/grafana", SHA)
        self.assertIn("ordinary Grafana plan refused", result.stderr)
        self.assertNotIn("tofu apply", result.stdout)

    def test_staff_provider_only(self):
        args = ("tofu/keycloak", SHA, "--clawrouter-provider-only")
        address = "cloudflare_zero_trust_access_identity_provider.staff[0]"
        source = SCRIPT.parents[4] / "tofu/keycloak/clawrouter-staff.auto.tfvars.json"
        pem = json.loads(source.read_text())["staff_signing_certificate"]
        issuer = "https://prod-staff-keycloak.tail652898.ts.net:8443/realms/staff"
        config = dict(issuer_url=issuer, sso_target_url=issuer + "/protocol/saml",
                      force_authn=True, attributes=["staff_username"], idp_public_certs=[pem])
        after = dict(account_id="fdc03af65091401927c0557d895df743", name="ClawRouter private Staff",
                     type="saml", config=config)
        unknown = dict(id=True, saml_certificate_set=True, scim_config=True,
                       config=dict(attributes=[False], idp_public_certs=[False], enable_encryption=True,
                                   redirect_url=True, restrict_to_account_members=True))
        change = dict(actions=["create"], before=None, after=after, after_unknown=unknown)
        row = dict(address=address, mode="managed", provider_name="registry.opentofu.org/cloudflare/cloudflare",
                   change=change)
        out = dict(actions=["create"], before=None, after_unknown=True, after_sensitive=False)
        plan = dict(resource_changes=[row], output_changes=dict(clawrouter_staff_idp=out))
        created = self.run_apply(plan, *args)
        self.assertEqual(created.returncode, 0, created.stderr)
        self.assertEqual(created.stdout.count("-target="), 1)
        self.assertIn("-target=" + address, created.stdout)
        self.assertEqual(created.stdout.count("tofu apply -input=false"), 1)
        self.assertIn("floor " + SHA, created.stdout)
        self.assertNotIn("tofu apply", self.run_apply(plan, *args, answer="no\n").stdout)
        self.assertNotEqual(self.run_apply(plan, "tofu/staff-keycloak", *args[1:]).returncode, 0)
        self.assertNotEqual(self.run_apply(plan, *args, "extra").returncode, 0)

        def refuse(data):
            result = self.run_apply(data, *args)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("tofu apply", result.stdout)
            self.assertNotIn("floor ", result.stdout)
            self.assertNotIn("private-value", result.stderr + result.stdout)

        deletes = [dict(address="keycloak_organization" + suffix + ".golden_test[0]",
                        mode="managed", change=dict(actions=["delete"])) for suffix in ("", "_memberships")]
        refuse(dict(plan, resource_changes=[row, *deletes]))
        refuse(dict(plan, resource_drift=[row]))
        refuse(dict(plan, deferred_changes=[row]))
        refuse(dict(plan, output_changes={}))
        refuse(dict(plan, output_changes=dict(plan["output_changes"], unrelated=out)))
        refuse(dict(plan, output_changes=dict(clawrouter_staff_idp=dict(out, after_unknown=False))))
        for invalid in [dict(row, address="other"), dict(row, previous_address="other"),
                        dict(row, change=dict(change, actions=["update"])),
                        dict(row, change=dict(change, importing={})),
                        dict(row, change=dict(change, after_unknown=dict(unknown, type=True))),
                        dict(row, change=dict(change, after=dict(after, account_id="other")))]:
            refuse(dict(plan, resource_changes=[invalid]))
        for field in [dict(issuer_url="private-value"), dict(sso_target_url="private-value"),
                      dict(force_authn=False), dict(attributes=["email"]), dict(idp_public_certs=["private-value"]),
                      dict(idp_public_certs=[pem, pem]), dict(extra="private-value")]:
            bad = dict(after, config=dict(config, **field))
            refuse(dict(plan, resource_changes=[dict(row, change=dict(change, after=bad))]))
        uid = "12345678-1234-4321-abcd-1234567890ab"
        state = dict(after, id=uid)
        noop = dict(actions=["no-op"], before=state, after=state, after_unknown={})
        public = dict(actions=["no-op"], before=uid, after=uid, after_unknown=False, after_sensitive=False)
        done = dict(resource_changes=[dict(row, change=noop)], output_changes=dict(clawrouter_staff_idp=public))
        result = self.run_apply(done, *args, answer="")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(uid, result.stdout)
        self.assertNotIn("tofu apply", result.stdout)
        self.assertNotIn("floor ", result.stdout)
        refuse(dict(done, output_changes=dict(clawrouter_staff_idp=dict(public, after="other"))))
        refuse(dict(done, resource_drift=[row]))
        disabled = dict(enabled=False, identity_update_behavior=None, scim_base_url=None,
                        seat_deprovision=None, secret=None, user_deprovision=None)

        def readback(**fields):
            current = dict(state, **fields)
            return dict(done, resource_changes=[dict(row, change=dict(noop, before=current, after=current))])

        result = self.run_apply(readback(scim_config=disabled), *args, answer="")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Only disabled SCIM defaults", result.stderr)
        self.assertIn(uid, result.stdout)
        self.assertNotIn("tofu apply", result.stdout)
        self.assertNotIn("floor ", result.stdout)
        for field in disabled:
            refuse(readback(scim_config=dict(disabled, **{field: "private-value"})))
        for value in [dict(enabled=False), dict(disabled, enabled=True), dict(disabled, enabled=0),
                      dict(disabled, extra=None), {}]:
            refuse(readback(scim_config=value))
        for seat in (None, False):
            for user in (None, False):
                flags = dict(disabled, seat_deprovision=seat, user_deprovision=user)
                checked = self.run_apply(readback(scim_config=flags), *args, answer="")
                self.assertEqual(checked.returncode, 0, checked.stderr)
                self.assertIn(uid, checked.stdout)
                self.assertNotIn("tofu apply", checked.stdout)
                self.assertNotIn("floor ", checked.stdout)
                for field in ("seat_deprovision", "user_deprovision"):
                    self.assertIn(field + (" off" if flags[field] is False else " unset"), checked.stderr)
        for field in ("seat_deprovision", "user_deprovision"):
            for invalid in (0, True, "false", [], {}):
                refuse(readback(scim_config=dict(flags, **{field: invalid})))
            refuse(readback(scim_config={k: v for k, v in flags.items() if k != field}))
        refuse(dict(plan, resource_changes=[dict(row, change=dict(change, after=dict(after, scim_config=flags)))]))
        for fields in [dict(zone_id="private-value"), dict(read_only=True),
                       dict(saml_certificate_set_id="private-value")]:
            refuse(readback(**fields))
        refuse(dict(plan, resource_changes=[dict(row, change=dict(change, after=dict(after, scim_config=disabled)))]))
        for extra in [dict(redirect_url="private-value"), dict(enable_encryption=True),
                      dict(restrict_to_account_members=True)]:
            changed = dict(state, config=dict(config, **extra))
            refuse(dict(done, resource_changes=[dict(row, change=dict(noop, before=changed, after=changed))]))
        changed = dict(state, saml_certificate_set={"id": "private-value"})
        refuse(dict(done, resource_changes=[dict(row, change=dict(noop, before=changed, after=changed))]))
        refuse(dict(done, resource_changes=[dict(row, change=dict(noop, actions=["update"]))]))

    def test_staff_clawrouter_only(self):
        args = ("tofu/staff-keycloak", SHA, "--clawrouter-console-only")
        callback = "https://arcforgelabs.cloudflareaccess.com/cdn-cgi/access/callback"

        def row(address, action="create", **fields):
            after = dict(realm_id="staff", **fields)
            return dict(mode="managed", address=address,
                        change=dict(actions=[action], before=after if action == "no-op" else None,
                                    after=after, after_unknown={}))

        rows = [
            row("keycloak_saml_client.clawrouter_console[0]", enabled=True, client_id=callback,
                assertion_consumer_post_url=callback, valid_redirect_uris=[callback], full_scope_allowed=False,
                name_id_format="email", force_name_id_format=True, signature_algorithm="RSA_SHA256",
                sign_documents=True, sign_assertions=True, force_post_binding=True, include_authn_statement=True,
                authentication_flow_binding_overrides=[dict(browser_id="flow")]),
            row("keycloak_saml_client_default_scopes.clawrouter_console[0]", default_scopes=[]),
            row("keycloak_saml_user_property_protocol_mapper.clawrouter_staff[0]", user_property="username",
                saml_attribute_name="staff_username", saml_attribute_name_format="Basic"),
            row("keycloak_authentication_flow.staff_browser", "no-op", id="flow", alias="staff-browser"),
            row("keycloak_authentication_execution.staff_passkey", "no-op", parent_flow_alias="staff-browser",
                authenticator="webauthn-authenticator-passwordless", requirement="REQUIRED"),
        ]
        resources = []
        for item in rows[1:3]:
            item["change"]["after_unknown"]["client_id"] = True
            expr = dict(client_id=dict(references=["keycloak_saml_client.clawrouter_console", "count.index"]))
            resources.append(dict(address=item["address"][:-3], expressions=expr))
        resources[0]["expressions"]["default_scopes"] = dict(constant_value=[])
        data = dict(resource_changes=rows, configuration=dict(root_module=dict(resources=resources)))
        result = self.run_apply(data, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count("-target="), 3)
        for item in rows[:3]:
            self.assertIn("-target=" + item["address"], result.stdout)
        self.assertEqual(result.stdout.count("tofu apply -input=false"), 1)
        self.assertIn("floor " + SHA, result.stdout)
        self.assertNotIn("tofu apply", self.run_apply(data, *args, answer="no\n").stdout)
        self.assertNotEqual(self.run_apply(data, "tofu/keycloak", *args[1:]).returncode, 0)
        self.assertNotEqual(self.run_apply(data, *args, "extra").returncode, 0)
        done = copy.deepcopy(rows)
        for i, item in enumerate(done[:3]):
            change = item["change"]
            change["after"]["client_id" if i else "id"] = "internal"
            change.update(actions=["no-op"], before=change["after"], after_unknown={})
        result = self.run_apply(dict(data, resource_changes=done), *args, answer="")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("No apply required", result.stdout)
        self.assertNotIn("tofu apply", result.stdout)
        self.assertNotIn("floor ", result.stdout)

        def refuse(plan, reason=None):
            result = self.run_apply(plan, *args)
            self.assertNotEqual(result.returncode, 0)
            if reason:
                self.assertIn("ClawRouter Staff plan refused: " + reason, result.stderr)
            self.assertNotIn("private-value", result.stdout + result.stderr)
            self.assertNotIn("tofu apply", result.stdout)
            self.assertNotIn("floor ", result.stdout)

        # OpenTofu 1.13.1, real Keycloak 5.10.0 plugin with initial_login=false.
        empty = copy.deepcopy(data)
        empty["resource_changes"][1]["change"]["after"]["default_scopes"] = None
        created = self.run_apply(empty, *args)
        self.assertEqual(created.returncode, 0, created.stderr)
        self.assertEqual(created.stdout.count("tofu apply -input=false"), 1)
        for fixture in (empty, data):
            for unknown in [True, [True], None, 0]:
                bad = copy.deepcopy(fixture)
                bad["resource_changes"][1]["change"]["after_unknown"]["default_scopes"] = unknown
                refuse(bad, "unknown default scopes")
            bad = copy.deepcopy(fixture)
            del bad["resource_changes"][1]["change"]["after"]["default_scopes"]
            refuse(bad, "missing default scopes")
            for expr in [{}, {"constant_value": None}, {"constant_value": ["private-value"]}]:
                bad = copy.deepcopy(fixture)
                bad["configuration"]["root_module"]["resources"][0]["expressions"]["default_scopes"] = expr
                refuse(bad, "literal empty scopes")
        bad = copy.deepcopy(done)
        bad[1]["change"]["after"]["default_scopes"] = None
        refuse(dict(data, resource_changes=bad), "default scopes")
        refuse(dict(empty, resource_drift=[rows[1]]), "scope drift during creation")
        # Locked 5.10.0 with an isolated empty SAML scope endpoint saves
        # null on create and reports this one refresh on the next plan.
        uid = "12345678-1234-4321-abcd-1234567890ab"
        current = copy.deepcopy(done)
        for i, item in enumerate(current[:3]):
            item["change"]["after"]["client_id" if i else "id"] = uid
        state = current[1]["change"]["after"]
        state["id"] = "staff/" + uid
        refresh = dict(address=rows[1]["address"], mode="managed", index=0, name="clawrouter_console",
                       type="keycloak_saml_client_default_scopes",
                       provider_name="registry.opentofu.org/keycloak/keycloak",
                       change=dict(actions=["update"], before=dict(state, default_scopes=None),
                                   after=state.copy(), after_unknown={}))
        proof = dict(data, resource_changes=current, resource_drift=[refresh])
        result = self.run_apply(proof, *args, answer="")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("empty default scopes refreshed", result.stderr)
        self.assertIn("No apply required", result.stdout)
        self.assertNotIn("tofu apply", result.stdout)
        self.assertNotIn("floor ", result.stdout)
        self.assertIn("Hold provider setup", result.stderr)
        import base64
        import hashlib
        issuer = "https://prod-staff-keycloak.tail652898.ts.net:8443/realms/staff"
        cert = subprocess.check_output(
            ["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
             "-nodes", "-subj", "/CN=offline.invalid", "-keyout", os.devnull, "-outform", "DER"],
            stderr=subprocess.DEVNULL)
        entry = dict(certificate=base64.b64encode(cert).decode(), status="ACTIVE", priority=200)
        public = dict(saml_entity_id=issuer, saml_sso_url=issuer + "/protocol/saml",
                      saml_signing_certificates={"private-value": entry})
        result = self.run_apply(proof, *args, answer="", public=public)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("private-value", result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout.splitlines()[-1]), dict(
            public, saml_signing_certificates={hashlib.sha256(cert).hexdigest(): entry}))
        for invalid in [dict(public, saml_entity_id="private-value"),
                        dict(public, saml_signing_certificates={"x": dict(entry, certificate="private-value")}),
                        dict(public, saml_signing_certificates={"x": dict(entry, extra="private-value")})]:
            held = self.run_apply(proof, *args, answer="", public=invalid)
            self.assertIn("Hold provider setup", held.stderr)
            self.assertNotIn("private-value", held.stdout + held.stderr)
            self.assertNotIn(issuer, held.stdout)
        for plan in [data, dict(proof, resource_drift=[refresh, refresh])]:
            self.assertNotIn(issuer, self.run_apply(plan, *args, public=public).stdout)
        for other in [rows[0], rows[2], rows[3], dict(refresh, deposed="private-value"),
                      dict(refresh, previous_address="other"), dict(refresh, index=False),
                      dict(refresh, provider_name="private-value")]:
            refuse(dict(proof, resource_drift=[other]))
        refuse(dict(proof, resource_drift=[refresh, refresh]), "multiple or invalid drift rows")
        for fields in [dict(actions=["delete"]), dict(after_unknown={"id": True}), dict(importing={}),
                       dict(before=state), dict(before=dict(state, default_scopes=["private-value"])),
                       dict(after=dict(state, client_id="other")), dict(after=dict(state, extra=True)),
                       dict(after=dict(state, default_scopes=["admin"]))]:
            refuse(dict(proof, resource_drift=[dict(refresh, change=dict(refresh["change"], **fields))]))
        for index in range(3):
            bad = copy.deepcopy(proof)
            bad["resource_changes"][index]["change"]["after_unknown"] = {"id": True}
            refuse(bad, "unknown readback")
        bad = copy.deepcopy(proof)
        bad["resource_changes"][1]["change"]["after"]["id"] = "staff/other"
        refuse(bad, "scope drift refreshed state")

        clients = ["client", "client_default_scopes", "client_optional_scopes"]
        staging = clients + ["audience_protocol_mapper", "hardcoded_claim_protocol_mapper"]
        extras = [row(f"keycloak_openid_{kind}.clawrouter_staging[0]") for kind in staging]
        extras += [row(f"keycloak_openid_{kind}.support_ssh_approval[0]") for kind in clients]
        for bad in [rows + extras, rows + rows[:1], rows[1:], done[:1] + rows[1:],
                    [dict(rows[0], previous_address="other")] + rows[1:]]:
            refuse(dict(data, resource_changes=bad))
        for bad in [dict(errored=True), dict(resource_drift=[rows[0]]), dict(deferred_changes=[{}]),
                    dict(output_changes=dict(other=dict(actions=["update"]))), dict(configuration={})]:
            refuse(dict(data, **bad))
        for i, fields in [(0, dict(sign_documents=False)), (0, dict(valid_redirect_uris=["*"])),
                          (1, dict(default_scopes=["admin"])), (2, dict(user_property="email")),
                          (3, dict(id="other")), (4, dict(requirement="OPTIONAL"))]:
            altered = copy.deepcopy(rows)
            altered[i]["change"]["after"].update(fields)
            refuse(dict(data, resource_changes=altered))
        for fields in [dict(actions=["delete", "create"]), dict(actions=["update"]), dict(importing={})]:
            altered = copy.deepcopy(rows)
            altered[0]["change"].update(fields)
            refuse(dict(data, resource_changes=altered))
        done[2]["change"]["after"]["client_id"] = "other"
        refuse(dict(data, resource_changes=done))

    def test_gateway_history_staff(self):
        args = ("tofu/staff-keycloak", SHA, "--gateway-history-enable")
        name = "openbao-gateway-history"

        def item(kind, **fields):
            return dict(mode="managed", address=f'keycloak_{kind}.gateway_history[0]',
                        change=dict(actions=["create"], before=None, after=dict(realm_id="staff", **fields)))

        def existing(address, **fields):
            state = dict(realm_id="staff", **fields)
            return dict(mode="managed", address=address, change=dict(actions=["no-op"], before=state, after=state))

        claims = dict(add_to_access_token=True, add_to_id_token=False)

        rows = [
            item("openid_client", client_id=name, access_type="PUBLIC", enabled=True,
                 standard_flow_enabled=False, implicit_flow_enabled=False, direct_access_grants_enabled=False,
                 service_accounts_enabled=False, full_scope_allowed=False, oauth2_device_authorization_grant_enabled=True,
                 consent_required=True, use_refresh_tokens=False, oauth2_device_code_lifespan=300,
                 oauth2_device_polling_interval=5,
                 extra_config={"access.token.signed.response.alg": "ES256", "id.token.signed.response.alg": "ES256"}, access_token_lifespan="300",
                 authentication_flow_binding_overrides=[dict(browser_id="browser")]),
            item("openid_client_default_scopes", default_scopes=["basic"]),
            item("openid_client_optional_scopes", optional_scopes=[]),
            item("openid_audience_protocol_mapper", name="audience-" + name, included_custom_audience=name, **claims),
            existing('keycloak_user.staff["samuel"]', id="operator", enabled=True, username="samuel"),
            existing("keycloak_authentication_flow.openbao_browser", id="browser", alias="openbao-browser"),
            existing("keycloak_authentication_execution.openbao_passkey",
                     authenticator="webauthn-authenticator-passwordless", requirement="REQUIRED",
                     parent_flow_alias="openbao-browser"),
        ]
        for field, value in dict(holder="operator", action="prod-forge-gateway/history-reset-once").items():
            key = "gateway_history_" + field
            row = item("openid_hardcoded_claim_protocol_mapper", name=key, claim_name=key,
                       claim_value_type="String", claim_value=value, **claims)
            row["address"] = row["address"].replace("[0]", f'["{key}"]')
            rows.insert(4, row)
        lists = ("valid_redirect_uris", "valid_post_logout_redirect_uris", "web_origins")
        base = "keycloak_openid_client.gateway_history"
        config = {base: dict(address=base, expressions={k: dict(constant_value=[]) for k in lists})}
        rows[0]["change"]["after_unknown"] = dict.fromkeys(lists, True)
        for row in rows[1:6]:
            addr = row["address"].split("[")[0]
            config[addr] = dict(address=addr, expressions=dict(client_id=dict(
                references=[base, base + "[0]", base + "[0].id"])))
            row["change"]["after_unknown"] = dict(client_id=True)
        plan = dict(resource_changes=rows, variables=dict(gateway_history_approval_enabled=dict(value=True)),
                    configuration=dict(root_module=dict(resources=list(config.values()))))
        done = copy.deepcopy(plan)
        for i, row in enumerate(done["resource_changes"][:6]):
            state = dict(row["change"]["after"], id=f"id{i}")
            if not i:
                state.update(dict.fromkeys(lists, []))
            if i:
                state["client_id"] = "id0"
            row["change"] = dict(actions=["no-op"], before=state, after=state)
        remove = copy.deepcopy(done)
        remove["variables"]["gateway_history_approval_enabled"]["value"] = False
        for row in remove["resource_changes"][:6]:
            row["change"].update(actions=["delete"], after=None)
        absent = dict(remove, resource_changes=remove["resource_changes"][6:])
        off = (*args[:2], "--gateway-history-remove")
        check = (*args[:2], "--gateway-history-check")
        self.assertNotEqual(self.run_apply(done, *check).returncode, 0)
        drift = copy.deepcopy(done)
        drift["resource_changes"][0]["change"]["after"]["web_origins"] = ["private.invalid"]
        for data in (plan, done, remove, absent, drift):
            result = self.run_apply(data, *check, attended=True, floor_fail=True)
            self.assertEqual(result.returncode == 0, data is done, result.stdout)
            self.assertNotIn("Type yes", result.stdout)
            self.assertNotIn("private.invalid", result.stdout)
            self.assertNotIn("operator", result.stdout)
            if data is drift:
                self.assertIn("redirects and origins", result.stdout)
        changed = copy.deepcopy(done)
        changed["resource_drift"] = [
            dict(address=rows[0]["address"], change=dict(actions=["update"],
                 before=dict(web_origins=None), after=dict(web_origins=[]))),
            dict(address="private.invalid", change=dict(actions=["update"],
                 before={"private.invalid": "secret"}, after={}))]
        result = self.run_apply(changed, *check, attended=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("History drift client web_origins empty", result.stdout)
        self.assertIn("History drift other other changed", result.stdout)
        self.assertIn("drift after six no-ops", result.stdout)
        for label in ("private.invalid", "secret", "Type yes"):
            self.assertNotIn(label, result.stdout)
        refused = self.run_apply(changed, *args, attended=True)
        self.assertNotEqual(refused.returncode, 0)
        self.assertNotIn("History drift", refused.stdout)
        self.assertNotIn("Type yes", refused.stdout)
        changed["resource_changes"][0]["change"]["after"]["web_origins"] = ["private.invalid"]
        result = self.run_apply(changed, *check, attended=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("redirects and origins", result.stdout)
        self.assertNotIn("private.invalid", result.stdout)
        empty = copy.deepcopy(done)
        optional = empty["resource_changes"][2]
        state = optional["change"]["after"]
        empty["resource_drift"] = [dict(address=optional["address"], mode="managed",
            change=dict(actions=["update"], before=dict(state, optional_scopes=None), after=dict(state)))]
        result = self.run_apply(empty, *check, attended=True, floor_fail=True)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("History optional scopes verified null to empty", result.stdout)
        self.assertNotEqual(self.run_apply(empty, *args, attended=True).returncode, 0)
        for path, key, value in [(None, "deposed", "old"), (None, "mode", "data"),
                                 ("change", "after_unknown", {"id": True}), ("change", "importing", {}),
                                 ("before", "id", "other"), ("after", "client_id", "other"),
                                 ("before", "optional_scopes", ["private.invalid"])]:
            bad = copy.deepcopy(empty)
            entry = bad["resource_drift"][0]
            if path:
                entry = entry["change"] if path == "change" else entry["change"][path]
            entry[key] = value
            result = self.run_apply(bad, *check, attended=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("private.invalid", result.stdout)
        for inputs, before, after in [(args, plan, done), (off, remove, absent)]:
            result = self.run_apply(before, *inputs, attended=True, replanned=after)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertIn("Dedicated Staff verified", result.stdout)
            self.assertNotIn("operator", result.stdout)
            self.assertNotEqual(self.run_apply(before, *inputs).returncode, 0)
            self.assertNotEqual(self.run_apply(before, *inputs, attended=True, answer="no\n").returncode, 0)
            self.assertNotEqual(self.run_apply(before, *inputs, attended=True, replanned=before).returncode, 0)
            for other in ("--support-request-only", "--staging-client-only"):
                self.assertNotEqual(self.run_apply(before, *inputs, other).returncode, 0)
            failed = self.run_apply(before, *inputs, attended=True, replanned=after, floor_fail=True)
            self.assertIn("result uncertain", failed.stdout)
        for source, inputs, index, field in [(done, args, 0, "valid_redirect_uris"), (done, args, 0, "web_origins"),
                (done, args, 0, "valid_post_logout_redirect_uris"), (plan, args, 0, "service_accounts_enabled"),
                (plan, args, 3, "included_client_audience"), (done, args, 2, "optional_scopes"),
                (remove, off, 1, "client_id")]:
            changed = copy.deepcopy(source)
            changed["resource_changes"][index]["change"].setdefault("after_unknown", {})[field] = True
            result = self.run_apply(changed, *inputs, attended=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("Type yes", result.stdout)
        for raw in ("true", "false", True, False, 1, 0, "True"):
            changed = copy.deepcopy(plan)
            changed["variables"]["gateway_history_approval_enabled"]["value"] = raw
            result = self.run_apply(changed, *args, attended=True, replanned=done)
            self.assertEqual(result.returncode == 0, raw is True or raw == "true")
        for key in lists:
            changed = copy.deepcopy(plan)
            changed["configuration"]["root_module"]["resources"][0]["expressions"][key] = dict(constant_value=["*"])
            self.assertNotEqual(self.run_apply(changed, *args, attended=True, replanned=done).returncode, 0)
        changed = copy.deepcopy(plan)
        changed["configuration"]["root_module"]["resources"][1]["expressions"]["client_id"]["references"].append("other")
        self.assertNotEqual(self.run_apply(changed, *args, attended=True, replanned=done).returncode, 0)
        for before, inputs in [(plan, off), (remove, args), (dict(plan, resource_changes=rows[1:]), args),
                                (dict(plan, resource_drift=[{}]), args)]:
            self.assertNotEqual(self.run_apply(before, *inputs, attended=True).returncode, 0)
        for index, field, value in [(0, "valid_redirect_uris", ["*"]), (0, "standard_flow_enabled", True), (4, "claim_value", "other"),
                                    (2, "optional_scopes", ["offline_access"])]:
            changed = copy.deepcopy(plan)
            changed["resource_changes"][index]["change"]["after"][field] = value
            result = self.run_apply(changed, *args, attended=True, replanned=done)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("Type yes", result.stdout)

    def test_console_staff_2059(self):
        args = ("tofu/staff-keycloak", SHA, "--console-2059-enable")
        name = "openbao-console-2059"

        def item(kind, **fields):
            return dict(mode="managed", address=f'keycloak_{kind}.console_2059[0]',
                        change=dict(actions=["create"], before=None, after=dict(realm_id="staff", **fields)))

        def existing(address, **fields):
            state = dict(realm_id="staff", **fields)
            return dict(mode="managed", address=address, change=dict(actions=["no-op"], before=state, after=state))

        claims = dict(add_to_access_token=True, add_to_id_token=False)

        rows = [
            item("openid_client", client_id=name, access_type="PUBLIC", enabled=True,
                 standard_flow_enabled=False, implicit_flow_enabled=False, direct_access_grants_enabled=False,
                 service_accounts_enabled=False, full_scope_allowed=False, oauth2_device_authorization_grant_enabled=True,
                 consent_required=True, use_refresh_tokens=False, oauth2_device_code_lifespan=300,
                 oauth2_device_polling_interval=5,
                 extra_config={"access.token.signed.response.alg": "ES256", "id.token.signed.response.alg": "ES256"}, access_token_lifespan="300",
                 authentication_flow_binding_overrides=[dict(browser_id="browser")]),
            item("openid_client_default_scopes", default_scopes=["basic"]),
            item("openid_client_optional_scopes", optional_scopes=[]),
            item("openid_audience_protocol_mapper", name="audience-" + name, included_custom_audience=name, **claims),
            existing('keycloak_user.staff["samuel"]', id="operator", enabled=True, username="samuel"),
            existing("keycloak_authentication_flow.openbao_browser", id="browser", alias="openbao-browser"),
            existing("keycloak_authentication_execution.openbao_passkey",
                     authenticator="webauthn-authenticator-passwordless", requirement="REQUIRED",
                     parent_flow_alias="openbao-browser"),
        ]
        for field, value in dict(holder="operator", run="53078342034", action="console-production/artifacts-2059",
                release="cb9a7e723877c238e6d3acc125f623a875baffc5",
                confirmation="366fdc890dd13b07335d4af441449896d7999df1647fbb5df06ccd204be22e7e").items():
            key = "console_2059_" + field
            row = item("openid_hardcoded_claim_protocol_mapper", name=key, claim_name=key,
                       claim_value_type="String", claim_value=value, **claims)
            row["address"] = row["address"].replace("[0]", f'["{key}"]')
            rows.insert(4, row)
        lists = ("valid_redirect_uris", "valid_post_logout_redirect_uris", "web_origins")
        base = "keycloak_openid_client.console_2059"
        config = {base: dict(address=base, expressions={k: dict(constant_value=[]) for k in lists})}
        rows[0]["change"]["after_unknown"] = dict.fromkeys(lists, True)
        for row in rows[1:9]:
            addr = row["address"].split("[")[0]
            config[addr] = dict(address=addr, expressions=dict(client_id=dict(
                references=[base, base + "[0]", base + "[0].id"])))
            row["change"]["after_unknown"] = dict(client_id=True)
        plan = dict(resource_changes=rows, variables=dict(console_2059_approval_enabled=dict(value=True)),
                    configuration=dict(root_module=dict(resources=list(config.values()))))
        done = copy.deepcopy(plan)
        for i, row in enumerate(done["resource_changes"][:9]):
            state = dict(row["change"]["after"], id=f"id{i}")
            if not i:
                state.update(dict.fromkeys(lists, []))
            if i:
                state["client_id"] = "id0"
            row["change"] = dict(actions=["no-op"], before=state, after=state)
        remove = copy.deepcopy(done)
        remove["variables"]["console_2059_approval_enabled"]["value"] = False
        for row in remove["resource_changes"][:9]:
            row["change"].update(actions=["delete"], after=None)
        absent = dict(remove, resource_changes=remove["resource_changes"][9:])
        off = (*args[:2], "--console-2059-remove")
        for inputs, before, after in [(args, plan, done), (off, remove, absent)]:
            result = self.run_apply(before, *inputs, attended=True, replanned=after)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertIn("Dedicated Staff verified", result.stdout)
            self.assertNotIn("operator", result.stdout)
            self.assertNotEqual(self.run_apply(before, *inputs).returncode, 0)
            self.assertNotEqual(self.run_apply(before, *inputs, attended=True, answer="no\n").returncode, 0)
            self.assertNotEqual(self.run_apply(before, *inputs, attended=True, replanned=before).returncode, 0)
            for other in ("--support-request-only", "--staging-client-only"):
                self.assertNotEqual(self.run_apply(before, *inputs, other).returncode, 0)
            failed = self.run_apply(before, *inputs, attended=True, replanned=after, floor_fail=True)
            self.assertIn("result uncertain", failed.stdout)
        for source, inputs, index, field in [(done, args, 0, "valid_redirect_uris"), (done, args, 0, "web_origins"),
                (done, args, 0, "valid_post_logout_redirect_uris"), (plan, args, 0, "service_accounts_enabled"),
                (plan, args, 3, "included_client_audience"), (done, args, 2, "optional_scopes"),
                (remove, off, 1, "client_id")]:
            changed = copy.deepcopy(source)
            changed["resource_changes"][index]["change"].setdefault("after_unknown", {})[field] = True
            result = self.run_apply(changed, *inputs, attended=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("Type yes", result.stdout)
        for before, after, inputs, enabled in ((plan, done, args, True), (remove, absent, off, False)):
            expected = str(enabled).lower()
            for raw in (expected, str(not enabled).lower(), int(enabled), str(enabled)):
                changed, readback = copy.deepcopy(before), copy.deepcopy(after)
                changed["variables"]["console_2059_approval_enabled"]["value"] = raw
                readback["variables"]["console_2059_approval_enabled"]["value"] = expected
                result = self.run_apply(changed, *inputs, attended=True, replanned=readback)
                self.assertEqual(result.returncode == 0, raw == expected)
        for key in lists:
            changed = copy.deepcopy(plan)
            changed["configuration"]["root_module"]["resources"][0]["expressions"][key] = dict(constant_value=["*"])
            self.assertNotEqual(self.run_apply(changed, *args, attended=True, replanned=done).returncode, 0)
        changed = copy.deepcopy(plan)
        changed["configuration"]["root_module"]["resources"][1]["expressions"]["client_id"]["references"].append("other")
        self.assertNotEqual(self.run_apply(changed, *args, attended=True, replanned=done).returncode, 0)
        for before, inputs in [(plan, off), (remove, args), (dict(plan, resource_changes=rows[1:]), args),
                                (dict(plan, resource_drift=[{}]), args)]:
            self.assertNotEqual(self.run_apply(before, *inputs, attended=True).returncode, 0)
        for index, field, value in [(0, "valid_redirect_uris", ["*"]), (0, "standard_flow_enabled", True), (4, "claim_value", "other"),
                                    (2, "optional_scopes", ["offline_access"])]:
            changed = copy.deepcopy(plan)
            changed["resource_changes"][index]["change"]["after"][field] = value
            result = self.run_apply(changed, *args, attended=True, replanned=done)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("Type yes", result.stdout)

    def test_staging_client_only(self):
        args = ("tofu/staff-keycloak", SHA, "--staging-client-only")
        name = "clawrouter-staging"

        def item(kind, **fields):
            return dict(mode="managed", address=f'keycloak_{kind}.clawrouter_staging[0]',
                        change=dict(actions=["create"], before=None, after=dict(realm_id="staff", **fields)))

        def existing(address, **fields):
            state = dict(realm_id="staff", **fields)
            return dict(mode="managed", address=address, change=dict(actions=["no-op"], before=state, after=state))

        claims = dict(add_to_access_token=True, add_to_id_token=False)
        url = "https://clawrouter-staging.arcforge.au"
        rows = [
            item("openid_client", client_id=name, access_type="PUBLIC", enabled=True,
                 standard_flow_enabled=True, implicit_flow_enabled=False, direct_access_grants_enabled=False,
                 service_accounts_enabled=False, full_scope_allowed=False, oauth2_device_authorization_grant_enabled=False,
                 valid_redirect_uris=[url+"/dashboard"], web_origins=[url], pkce_code_challenge_method="S256",
                 extra_config={"access.token.signed.response.alg": "ES256"}, access_token_lifespan="300",
                 authentication_flow_binding_overrides=[dict(browser_id="browser")]),
            item("openid_client_default_scopes", default_scopes=["basic"]),
            item("openid_client_optional_scopes", optional_scopes=[]),
            item("openid_audience_protocol_mapper", name=name, included_custom_audience=name, **claims),
            item("openid_hardcoded_claim_protocol_mapper", name="stage_holder", claim_name="stage_holder",
                 claim_value_type="String", claim_value="operator", **claims),
            existing('keycloak_user.staff["samuel"]', id="operator", enabled=True, username="samuel"),
            existing("keycloak_authentication_flow.openbao_browser", id="browser", alias="openbao-browser"),
            existing("keycloak_authentication_execution.openbao_passkey",
                     authenticator="webauthn-authenticator-passwordless", requirement="REQUIRED",
                     parent_flow_alias="openbao-browser"),
        ]
        resources = []
        for index, row in enumerate(rows[1:5], 1):
            field = dict(references=["keycloak_openid_client.clawrouter_staging", "count.index"])
            expr = dict(client_id=field)
            if index == 2:
                expr["optional_scopes"] = dict(constant_value=[])
            row["change"]["after_unknown"] = dict(client_id=True)
            resources.append(dict(address=row["address"].split("[")[0], expressions=expr))
        plan = dict(resource_changes=rows, configuration=dict(root_module=dict(resources=resources)))
        result = self.run_apply(plan, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count("-target="), 5)
        self.assertEqual(result.stdout.count("tofu apply -input=false"), 1)
        self.assertNotIn("tofu apply", self.run_apply(plan, *args, answer="no\n").stdout)
        done = copy.deepcopy(rows)
        for index, row in enumerate(done[:5]):
            value = row["change"]["after"]
            value["client_id" if index else "id"] = "one"
            row["change"] = dict(actions=["no-op"], before=value, after=value)
        verified = self.run_apply(dict(plan, resource_changes=done), *args)
        self.assertEqual(verified.returncode, 0, verified.stderr)
        self.assertNotIn("tofu apply", verified.stdout)
        def refused(data):
            result = self.run_apply(data, *args)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("tofu apply", result.stdout)
        for bad in (rows[1:], done[:1]+rows[1:], rows+[item("extra")], rows+rows[:1]):
            refused(dict(plan, resource_changes=bad))
        for index, fields in [(0, dict(pkce_code_challenge_method="plain")), (0, dict(valid_redirect_uris=["*"])),
                              (1, dict(default_scopes=["admin"])), (2, dict(optional_scopes=["roles"])),
                              (3, dict(included_custom_audience="other")), (4, dict(claim_value="other")),
                              (-1, dict(requirement="OPTIONAL"))]:
            changed = copy.deepcopy(rows)
            changed[index]["change"]["after"].update(fields)
            refused(dict(plan, resource_changes=changed))
        refused(dict(plan, resource_drift=[rows[0]]))
        refused(dict(plan, configuration={}))

    def test_staff_request_only(self):
        args = ("tofu/staff-keycloak", SHA, "--support-request-only")
        name = "staff-support-deep-request"

        def item(kind, **fields):
            return dict(mode="managed", address=f'keycloak_{kind}.support_deep["request"]',
                        change=dict(actions=["create"], before=None, after=dict(realm_id="staff", **fields)))

        def existing(address, **fields):
            state = dict(realm_id="staff", **fields)
            return dict(mode="managed", address=address, change=dict(actions=["no-op"], before=state, after=state))

        claims = dict(add_to_access_token=True, add_to_id_token=False)
        rows = [
            item("openid_client", client_id=name, access_type="PUBLIC", enabled=True,
                 consent_required=True, oauth2_device_authorization_grant_enabled=True,
                 standard_flow_enabled=False, implicit_flow_enabled=False, direct_access_grants_enabled=False,
                 service_accounts_enabled=False, full_scope_allowed=False, use_refresh_tokens=False,
                 access_token_lifespan="300", oauth2_device_code_lifespan="300",
                 authentication_flow_binding_overrides=[dict(browser_id="browser")]),
            item("role", name="support-deep"),
            item("user_roles", user_id="operator", exhaustive=False),
            item("openid_client_default_scopes", default_scopes=["basic"]),
            item("openid_client_optional_scopes", optional_scopes=None),
            item("generic_role_mapper"),
            item("openid_user_client_role_protocol_mapper", client_id_for_role_mappings=name,
                 claim_name="support_roles", add_to_userinfo=False, multivalued=True, claim_value_type="String", **claims),
            item("openid_audience_protocol_mapper", included_custom_audience=name, **claims),
            existing('keycloak_user.staff["samuel"]', id="operator", enabled=True, username="samuel"),
            existing("keycloak_authentication_flow.openbao_browser", id="browser", alias="openbao-browser"),
            existing("keycloak_authentication_execution.openbao_passkey",
                     authenticator="webauthn-authenticator-passwordless", requirement="REQUIRED",
                     parent_flow_alias="openbao-browser"),
        ]
        resource = dict(address="keycloak_openid_client_optional_scopes.support_deep",
                        expressions=dict(optional_scopes=dict(constant_value=[])))
        resources = []
        for index, row in enumerate(rows[1:8], 1):
            field = "role_ids" if index == 2 else "client_id"
            parent = "role" if index == 2 else "openid_client"
            expr = {field: dict(references=["each.value.id", "each.value"])}
            unknown = {field: [True] if index == 2 else True}
            if index == 4:
                expr.update(resource["expressions"])
            if index == 5:
                unknown["role_id"] = True
                expr["role_id"] = dict(references=["keycloak_role.support_deep", "each.key"])
            row["change"]["after_unknown"] = unknown
            resources.append(dict(address=row["address"].split("[")[0], expressions=expr,
                                  for_each_expression=dict(references=[f"keycloak_{parent}.support_deep"])))
        plan = dict(resource_changes=rows, configuration=dict(root_module=dict(resources=resources)))
        result = self.run_apply(plan, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count("-target="), 8)
        for row in rows[:8]:
            self.assertIn("-target=" + row["address"], result.stdout)
        self.assertEqual(result.stdout.count("tofu apply -input=false"), 1)
        self.assertNotIn("tofu apply", self.run_apply(plan, *args, answer="no\n").stdout)

        def refused(data):
            result = self.run_apply(data, *args)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("tofu apply", result.stdout)
            self.assertNotIn("floor ", result.stdout)

        refused(dict(plan, resource_changes=rows[1:]))
        refused(dict(plan, resource_changes=rows + [rows[0]]))
        refused(dict(plan, resource_changes=rows + [item("unrelated")]))
        refused(dict(plan, output_changes=dict(other=dict(actions=["create"]))))
        refused(dict(plan, deferred_changes=[{}]))
        refused(dict(plan, resource_drift=[{}]))
        bad = copy.deepcopy(plan)
        bad["resource_changes"][4]["change"]["after_unknown"]["optional_scopes"] = True
        refused(bad)
        bad = copy.deepcopy(plan)
        bad["configuration"]["root_module"]["resources"][0]["expressions"]["client_id"] = dict(constant_value="other")
        refused(bad)
        for index, changes in [(0, dict(full_scope_allowed=True)), (1, dict(name="other")),
                               (1, dict(client_id="existing")), (2, dict(role_ids=[None, "existing"])),
                               (5, dict(role_id="existing")), (8, dict(username="someone")),
                               (10, dict(requirement="DISABLED")), (6, dict(multivalued=False)),
                               (2, dict(user_id="other")), (2, dict(exhaustive=True)),
                               (3, dict(default_scopes=["email"])), (4, dict(optional_scopes=["email"])),
                               (6, dict(claim_name="other")), (7, dict(included_custom_audience="other"))]:
            altered = copy.deepcopy(plan)
            altered["resource_changes"][index]["change"]["after"].update(changes)
            refused(altered)
        for change in (dict(actions=["delete", "create"]), dict(actions=["update"]), dict(importing={})):
            altered = copy.deepcopy(plan)
            altered["resource_changes"][0]["change"].update(change)
            refused(altered)
        saved = copy.deepcopy(plan)
        for i, row in enumerate(saved["resource_changes"][:8]):
            state = row["change"]["after"]
            state["id"] = "client" if i == 0 else "role" if i == 1 else "binding"
            if i not in (0, 2):
                state["client_id"] = "client"
            if i == 2:
                state["role_ids"] = ["role"]
            if i == 5:
                state["role_id"] = "role"
            row["change"] = dict(actions=["no-op"], before=state, after=state)
        verified = self.run_apply(saved, *args, answer="")
        self.assertEqual(verified.returncode, 0, verified.stderr)
        self.assertNotIn("tofu apply", verified.stdout)
        self.assertNotIn("floor ", verified.stdout)
        optional = saved["resource_changes"][4]
        after = optional["change"]["after"]
        after["optional_scopes"] = []
        saved["resource_drift"] = [dict(optional, change=dict(actions=["update"],
                                         before=dict(after, optional_scopes=None), after=after))]
        self.assertEqual(self.run_apply(saved, *args, answer="").returncode, 0)
        saved["resource_changes"][2]["change"]["after"]["role_ids"] = ["another"]
        refused(saved)

    def test_staff_runner_isolated_from_other_client_rollouts(self):
        args = ("tofu/staff-keycloak", SHA, "--runner-approval-only")
        def item(suffix, **fields):
            return dict(mode="managed", address=f"keycloak_openid_client{suffix}.runner_canary_approval[0]",
                        change=dict(actions=["create"], before=None, after=dict(realm_id="staff", **fields)))

        rows = [item("", client_id="openbao-runner-canary", access_type="CONFIDENTIAL"),
                item("_default_scopes", default_scopes=["basic"]), item("_optional_scopes", optional_scopes=[])]
        resource = dict(address=rows[2]["address"].removesuffix("[0]"),
                        expressions=dict(optional_scopes=dict(constant_value=[])))
        data = dict(resource_changes=rows, configuration=dict(root_module=dict(resources=[resource])))
        result = self.run_apply(data, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count("-target="), 3)
        for row in rows:
            self.assertIn("-target=" + row["address"], result.stdout)
        self.assertEqual(result.stdout.count("tofu apply -input=false"), 1)
        self.assertIn("floor " + SHA, result.stdout)
        self.assertNotIn("tofu apply", self.run_apply(data, *args, answer="no\n").stdout)
        existing = [dict(r, change=dict(r["change"], actions=["no-op"], before=r["change"]["after"])) for r in rows]
        result = self.run_apply(dict(data, resource_changes=existing), *args, answer="")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("tofu apply", result.stdout)
        self.assertNotIn("floor ", result.stdout)
        # OpenTofu 1.13.1 with Keycloak 5.10.0 stores null at creation, then
        # refreshes the same empty optional set as [] with a no-op plan.
        client = "12345678-1234-4321-abcd-1234567890ab"
        state = [
            dict(rows[0]["change"]["after"], id=client),
            dict(rows[1]["change"]["after"], client_id=client, id="staff/" + client),
            dict(rows[2]["change"]["after"], client_id=client, id="staff/" + client),
        ]
        noop = [dict(r, change=dict(actions=["no-op"], before=a, after=a, after_unknown={}))
                for r, a in zip(rows, state)]
        drift = dict(actions=["update"], before=dict(state[2], optional_scopes=None),
                     after=state[2], after_unknown={})
        refresh = dict(rows[2], change=drift)
        empty = dict(data, resource_changes=noop, resource_drift=[refresh])
        result = self.run_apply(empty, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("No apply required", result.stdout)
        self.assertNotIn("tofu apply", result.stdout)
        self.assertNotIn("floor ", result.stdout)

        def different(index, **fields):
            copy = noop.copy()
            changed = dict(state[index], **fields)
            copy[index] = dict(noop[index], change=dict(noop[index]["change"], before=changed, after=changed))
            return copy

        for bad in (
            dict(resource_changes=rows), dict(resource_changes=noop[:2]),
            dict(resource_changes=different(0, id="other")), dict(resource_changes=different(1, client_id="other")),
            dict(resource_changes=different(1, id="staff/99999999-1234-4321-abcd-1234567890ab")),
            dict(resource_changes=different(2, optional_scopes=None)),
            dict(resource_changes=different(2, optional_scopes=["email"])),
            dict(resource_drift=[refresh, refresh]), dict(resource_drift=[refresh, existing[1]]),
            dict(resource_drift=[dict(refresh, previous_address="other")]),
            dict(resource_drift=[dict(refresh, deposed="other")]),
            dict(configuration={}), dict(output_changes={"x": {"actions": ["create"]}}),
            *[dict(resource_drift=[dict(refresh, change=dict(drift, **fields))]) for fields in (
                dict(actions=["delete", "create"]), dict(importing={"id": "private-fixture"}),
                dict(after_unknown={"optional_scopes": True}), dict(before=state[2]),
                dict(before=dict(drift["before"], id="other")),
                dict(before=dict(drift["before"], optional_scopes=["private-fixture"])),
                dict(after=dict(state[2], optional_scopes=["private-fixture"])),
                dict(after=dict(state[2], realm_id="other")), dict(after=dict(state[2], extra=None)),
                dict(after=dict(state[2], optional_scopes=None)), dict(before=None),
            )],
        ):
            with self.subTest(fields=list(bad)):
                result = self.run_apply(dict(empty, **bad), *args)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("tofu apply", result.stdout)
                self.assertNotIn("floor ", result.stdout)
                self.assertNotIn("private-fixture", result.stdout + result.stderr)

        # A human-readable no-change result can still fail the saved-plan check.
        for extra, reason in (
            (dict(errored=True), "Staff plan errored"),
            (dict(deferred_changes=[{"reason": "private-fixture"}]), "Staff plan has deferred changes"),
            (dict(output_changes={"private-fixture": {"actions": ["update"]}}), "Staff output changed"),
            (dict(resource_drift=[{"address": "private-fixture"}]), "Staff drift: dependency"),
            (dict(resource_drift=[dict(existing[2], extra="private-fixture")]), "Staff drift: optional scopes"),
            (dict(resource_drift=[existing[0], existing[1]]), "Staff drift: client, default scopes"),
        ):
            with self.subTest(reason=reason):
                result = self.run_apply(dict(data, resource_changes=existing, **extra), *args)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(reason, result.stderr)
                self.assertNotIn("private-fixture", result.stderr + result.stdout)
                self.assertNotIn("tofu apply", result.stdout)
                self.assertNotIn("floor ", result.stdout)
        support = [dict(r, address=r["address"].replace("runner_canary", "support_ssh")) for r in rows]
        for bad in (rows + support, rows[:2], rows + rows[:1], existing[:1] + rows[1:],
                    rows[:2] + [item("_optional_scopes", optional_scopes=["email"])],
                    rows[:1] + [item("_default_scopes", default_scopes=["profile"])] + rows[2:],
                    [item("", client_id="other", access_type="CONFIDENTIAL")] + rows[1:],
                    [dict(rows[0], previous_address="moved")] + rows[1:],
                    *[[dict(rows[0], change=dict(rows[0]["change"], **delta))] + rows[1:] for delta in (
                        dict(actions=["delete", "create"]), dict(actions=["update"]), dict(importing={"id": "x"}))]):
            result = self.run_apply(dict(data, resource_changes=bad), *args)
            self.assertNotEqual(result.returncode, 0, bad)
            self.assertNotIn("tofu apply", result.stdout)
            self.assertNotIn("floor ", result.stdout)

        # Locked provider 5.10.0 emits null on create for optional_scopes = [].
        change = rows[2]["change"]
        change["after"]["optional_scopes"] = None
        change["after_unknown"] = dict(client_id=True, id=True)
        result = self.run_apply(data, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count("tofu apply -input=false"), 1)
        existing[2]["change"]["after"]["optional_scopes"] = None
        result = self.run_apply(dict(data, resource_changes=existing), *args, answer="")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("tofu apply", result.stdout)
        for expressions in ({}, dict(optional_scopes=dict(constant_value=["email"])),
                            dict(optional_scopes=dict(references=["var.scopes"]))):
            bad = dict(root_module=dict(resources=[dict(resource, expressions=expressions)]))
            result = self.run_apply(dict(data, configuration=bad), *args)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("tofu apply", result.stdout)
        for delta in (dict(after_unknown=dict(optional_scopes=True)), dict(after=dict(realm_id="staff"))):
            bad = rows[:2] + [dict(rows[2], change=dict(change, **delta))]
            result = self.run_apply(dict(data, resource_changes=bad), *args)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("tofu apply", result.stdout)

    def test_rehearsal_token_is_additive_only(self):
        args = ("tofu/grafana", SHA, "--rehearsal-token-only")
        host = f"prod-gw-{REHEARSAL_BOX}-01"
        address = f'grafana_cloud_access_policy_token.alloy["{host}"]'
        policy = dict(mode="managed", address="grafana_cloud_access_policy.alloy_push",
                      change=dict(actions=["no-op"], before=dict(name="alloy-push", region="au", policy_id="id",
                                  scopes=["logs:write", "metrics:write"])))
        token = dict(mode="managed", address=address, change=dict(actions=["create"], before=None,
                     after=dict(region="au", access_policy_id="id", name="alloy-" + host,
                                display_name="Alloy on " + host)))
        env = dict(actions=["update"], before={"old": "private"}, after={"old": "private"},
                   after_unknown={host: True}, before_sensitive=True, after_sensitive=True)
        def config(sensitive):
            return dict(root_module=dict(outputs=dict(alloy_env=dict(sensitive=sensitive))))

        plan = dict(resource_changes=[policy, token], output_changes=dict(alloy_env=env), configuration=config(True))
        result = self.run_apply(plan, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("-target=" + address, result.stdout)
        self.assertEqual(result.stdout.count("tofu apply -input=false"), 1)
        self.assertNotIn("floor ", result.stdout)
        self.assertNotIn("private", result.stdout + result.stderr)
        for hosts in ({}, [], {host: "private"}, {"bad/host": "private"}):
            result = self.run_apply(plan, *args, hosts=hosts)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("tofu plan", result.stdout)
            self.assertNotIn("private", result.stdout + result.stderr)
        for after, reason in (({}, "host set"), ({"old": "different"}, "value would change")):
            result = self.run_apply(dict(plan, output_changes=dict(alloy_env=dict(env, after=after))), *args)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(reason, result.stderr)
            self.assertNotIn("tofu apply", result.stdout)
            self.assertNotIn("private", result.stdout + result.stderr)
        for bad in (
            dict(plan, resource_drift=[token]), dict(plan, deferred_changes=[token]),
            dict(plan, resource_changes=[token]), dict(plan, resource_changes=[policy, token, token]),
            dict(plan, configuration=config(False)),
            dict(plan, resource_changes=[policy, dict(token, address="other")]),
            dict(plan, resource_changes=[policy, dict(token, previous_address="old")]),
            dict(plan, resource_changes=[policy, dict(token, change=dict(token["change"], actions=["delete", "create"]))]),
            dict(plan, resource_changes=[policy, dict(token, change=dict(token["change"], after=dict(token["change"]["after"], access_policy_id="other")))]),
            dict(plan, resource_changes=[policy, token, dict(token, address="grafana_dashboard.fleet")]),
            dict(plan, output_changes={}), dict(plan, output_changes=dict(alloy_env=env, other=env)),
            *(dict(plan, output_changes=dict(alloy_env=dict(env, **updates))) for updates in (
                dict(after={}), dict(after_unknown={"other": True}), dict(after_sensitive=False),
                dict(before={host: "private"}, after={host: "private"}))),
        ):
            result = self.run_apply(bad, *args)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("tofu apply", result.stdout)
            self.assertNotIn("private", result.stdout + result.stderr)
        self.assertNotIn("tofu apply", self.run_apply(plan, *args, answer="no\n").stdout)
        self.assertNotIn("tofu apply", self.run_apply(plan, *args, "extra").stdout)

    def test_fleet_dashboard_is_create_only_without_changing_the_stack_floor(self):
        args = ("tofu/grafana", SHA, "--fleet-dashboard-only")
        after = dict(folder="arcforge-box", overwrite=False,
                     config_json=json.dumps(dict(uid="managed-box-health")))
        dashboard = dict(mode="managed", address="grafana_dashboard.fleet",
                         change=dict(actions=["create"], before=None, after=after))
        data = dict(resource_changes=[dashboard])
        result = self.run_apply(data, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("-target=grafana_dashboard.fleet", result.stdout)
        self.assertEqual(result.stdout.count("tofu apply -input=false"), 1)
        self.assertNotIn("floor ", result.stdout)
        for bad in (
            dict(resource_changes=[]),
            dict(resource_changes=[dashboard, dict(dashboard, address="grafana_cloud_plugin_installation.sentry")]),
            dict(data, output_changes={"alloy_env": dict(actions=["update"])}),
            dict(data, resource_drift=[dashboard]),
            dict(resource_changes=[dict(dashboard, previous_address="grafana_dashboard.other")]),
            *[dict(resource_changes=[dict(dashboard, change=dict(dashboard["change"], **delta))])
              for delta in (dict(actions=["update"]), dict(actions=["delete", "create"]),
                            dict(importing={"id": "other"}), dict(after=dict(after, overwrite=True)),
                            dict(after=dict(after, folder="other")), dict(after=dict(after, config_json="{}")))],
        ):
            refused = self.run_apply(bad, *args)
            self.assertNotEqual(refused.returncode, 0)
            self.assertNotIn("tofu apply", refused.stdout)
        for stack, answer in (("tofu/grafana", "no\n"), ("tofu/github", "yes\n")):
            refused = self.run_apply(data, stack, *args[1:], answer=answer)
            self.assertNotEqual(refused.returncode, 0)
            self.assertNotIn("tofu apply", refused.stdout)

    def test_only_the_two_support_rules_in_the_private_fleet_group(self):
        args = ("tofu/grafana", SHA, "--fleet-alerts-only")
        address = 'grafana_rule_group.group["fleet"]'
        rules = [{"name": name, "labels": {"class": "fleet", "severity": level}, "for": "5m"}
                 for name, level in (("Box offline for a day", "high"), ("Box inventory stale", "warning"))]
        group = dict(name="fleet", folder_uid="arcforge-box", interval_seconds=60, rule=rules)
        row = dict(mode="managed", address=address, change=dict(actions=["create"], before=None, after=group))
        data = dict(resource_changes=[row])
        result = self.run_apply(data, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("-target=" + address, result.stdout)
        self.assertEqual(result.stdout.count("tofu apply -input=false"), 1)
        self.assertNotIn("floor ", result.stdout)
        for bad in (
            dict(resource_changes=[row, dict(row, address="grafana_dashboard.fleet")]),
            dict(resource_changes=[dict(row, address="grafana_dashboard.fleet")]),
            dict(resource_changes=[dict(row, change=dict(row["change"], actions=["update"]))]),
            *[dict(resource_changes=[dict(row, change=dict(row["change"], after=dict(group, **delta)))])
              for delta in (dict(folder_uid="other"), dict(name="health"), dict(rule=rules[:1]),
                            dict(rule=rules * 2), dict(rule=[rules[0], rules[0]]),
                            dict(rule=[rules[0], dict(rules[1], labels={"class": "fleet", "severity": "critical"})]),
                            dict(rule=[rules[0], dict(rules[1], notification_settings=[{}])]))],
        ):
            refused = self.run_apply(bad, *args)
            self.assertNotEqual(refused.returncode, 0)
            self.assertNotIn("tofu apply", refused.stdout)
        refused = self.run_apply(data, *args, answer="no\n")
        self.assertNotEqual(refused.returncode, 0)
        self.assertNotIn("tofu apply", refused.stdout)

    def targeted(self, data, **kwargs):
        return self.run_apply(data, "tofu/github", SHA, "--clawhub-allowlist-only", **kwargs)

    def test_add_and_reviewed_rollback_use_the_same_saved_plan(self):
        addition = plan()
        rollback = plan()
        change = rollback["resource_changes"][0]["change"]
        change["before"], change["after"] = change["after"], change["before"]
        del change["importing"]
        for data in (addition, rollback):
            with self.subTest(data=data):
                result = self.targeted(data)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"-target={ADDRESS}", result.stdout)
                self.assertIn(f"floor {SHA}", result.stdout)
                self.assertIn("tofu apply -input=false", result.stdout)
        result = self.targeted(addition, answer="no\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("floor", result.stdout)
        self.assertNotIn("tofu apply", result.stdout)

    def test_reviewed_pin_replacement_and_rollback(self):
        previous = "openclaw/clawhub/.github/workflows/package-publish.yml@9eff61d0da2252e143016651fe5846134e4e6149"
        data = plan()
        change = data["resource_changes"][0]["change"]
        del change["importing"]
        change["before"]["allowed_actions_config"][0]["patterns_allowed"].append(previous)
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                result = self.targeted(data)
                self.assertEqual(result.returncode, 0, result.stderr)
                change["before"], change["after"] = change["after"], change["before"]
        both = plan()
        both_change = both["resource_changes"][0]["change"]
        del both_change["importing"]
        both_change["after"]["allowed_actions_config"][0]["patterns_allowed"].append(previous)
        for _ in range(2):
            result = self.targeted(both)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("tofu apply", result.stdout)
            both_change["before"], both_change["after"] = both_change["after"], both_change["before"]
        change["before"]["allowed_actions_config"][0]["patterns_allowed"][-1] = previous[:-40] + "b" * 40
        result = self.targeted(data)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("tofu apply", result.stdout)

    def test_refuses_extra_effects_before_the_write(self):
        for case in ("label", "flag", "pattern", "unknown", "import-id", "import-removal",
                     "not-applyable", "replacement", "drift", "outputs", "duplicate", "other-workflow", "repository-wildcard", "allow-all"):
            with self.subTest(case=case):
                data = plan()
                change = data["resource_changes"][0]["change"]
                if case == "label":
                    data["resource_changes"].append(dict(address="github_issue_label.platform", change=dict(actions=["create"])))
                elif case == "flag":
                    change["after"]["sha_pinning_required"] = True
                elif case == "pattern":
                    change["after"]["allowed_actions_config"][0]["patterns_allowed"].append("openclaw/*")
                elif case in ("other-workflow", "repository-wildcard", "allow-all"):
                    change["after"]["allowed_actions_config"][0]["patterns_allowed"][-1] = {
                        "other-workflow": "openclaw/clawhub/.github/workflows/other.yml@*",
                        "repository-wildcard": "openclaw/clawhub/*", "allow-all": "*",
                    }[case]
                elif case == "duplicate":
                    change["after"]["allowed_actions_config"][0]["patterns_allowed"].append("actions/*")
                elif case == "unknown":
                    change["after_unknown"]["enabled"] = True
                elif case == "import-id":
                    change["importing"]["id"] = "other"
                elif case == "import-removal":
                    change["before"], change["after"] = change["after"], change["before"]
                elif case == "not-applyable":
                    data["applyable"] = False
                elif case == "replacement":
                    change["actions"] = ["delete", "create"]
                elif case == "drift":
                    data["resource_drift"] = [{"address": "github_issue_label.platform"}]
                else:
                    data["output_changes"] = {"unexpected": {"actions": ["create"]}}
                result = self.targeted(data)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("ClawHub plan refused", result.stderr)
                self.assertNotIn("floor", result.stdout)
                self.assertNotIn("tofu apply", result.stdout)

    def test_rejects_a_caller_selected_target_without_reading_credentials(self):
        for stack, flag in (("tofu/github", "-target=github_issue_label.platform"), ("tofu/console", "--clawhub-allowlist-only")):
            with self.subTest(stack=stack, flag=flag):
                result = self.run_apply(plan(), stack, SHA, flag)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")

    def test_personal_sure_only(self):
        data = sure_plan([dict(address="keycloak_openid_client.sure_personal",
                               mode="managed", change=dict(actions=["create"]))])
        outputs = data["output_changes"]
        outputs["sure_personal_activation"] = outputs.pop("sure_finance_activation")
        args = ("tofu/keycloak", SHA, "--sure-personal-only")
        result = self.run_apply(data, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("-target=keycloak_openid_client.sure_personal", result.stdout)
        self.assertNotIn("-target=keycloak_openid_client.sure_finance", result.stdout)
        data["resource_changes"][0]["address"] = "keycloak_openid_client.sure_finance"
        self.assertNotEqual(self.run_apply(data, *args).returncode, 0)
        self.assertNotEqual(self.run_apply(sure_plan([]), *args).returncode, 0)

    def test_sure_applies_only_its_client_and_scopes_after_confirmation(self):
        addresses = (
            "keycloak_openid_client.sure_finance",
            "keycloak_openid_client_default_scopes.sure_finance",
            "keycloak_openid_client_optional_scopes.sure_finance",
        )
        args = ("tofu/keycloak", SHA, "--sure-only")
        data = sure_plan([
            dict(address=address, mode="managed", change=dict(actions=["create"]))
            for address in addresses
        ])
        result = self.run_apply(data, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        for address in addresses:
            self.assertIn(f"-target={address}", result.stdout)
        self.assertIn("-target=data.keycloak_user.sure_owner", result.stdout)
        self.assertIn("tofu apply -input=false", result.stdout)
        self.assertIn("Sure owner activation data verified.", result.stdout)
        self.assertNotIn("tofu apply", self.run_apply(data, *args, answer="no\n").stdout)

        # A partial run can leave the client already present.
        data["resource_changes"][0]["change"]["actions"] = ["no-op"]
        retry = self.run_apply(data, *args)
        self.assertEqual(retry.returncode, 0, retry.stderr)

    def test_sure_refuses_org_deletion_or_client_mutation(self):
        client = "keycloak_openid_client.sure_finance"
        for row in (
            dict(address="keycloak_organization.golden_test[0]", change=dict(actions=["delete"])),
            dict(address=client, change=dict(actions=["update"])),
            dict(address=client, change=dict(actions=["delete", "create"])),
            dict(address=client, change=dict(actions=["no-op"], importing=dict(id="existing"))),
        ):
            with self.subTest(row=row):
                result = self.run_apply(sure_plan([dict(mode="managed", **row)]),
                                        "tofu/keycloak", SHA, "--sure-only")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Sure sign-in plan refused", result.stderr)
                self.assertNotIn("tofu apply", result.stdout)

    def test_sure_refuses_unrelated_drift_and_missing_or_unrelated_outputs(self):
        drift, missing, unrelated = (sure_plan([]) for _ in range(3))
        drift["resource_drift"] = [{"address": "keycloak_organization.golden_test[0]"}]
        missing["output_changes"].clear()
        unrelated["output_changes"]["organization"] = dict(actions=["delete"])
        for data in (drift, missing, unrelated):
            with self.subTest(data=data):
                result = self.run_apply(data, "tofu/keycloak", SHA, "--sure-only")
                self.assertIn("Sure sign-in plan refused", result.stderr)
                self.assertNotIn("tofu apply", result.stdout)

    def test_keycloak_peer_applies_only_the_saved_sydney_plan(self):
        host_address = 'linode_instance.peer["prod-keycloak-2"]'
        key_address = 'tailscale_tailnet_key.peer["prod-keycloak-2"]'
        args = ("tofu/keycloak-host", SHA, "--keycloak-production-peer-only")
        firewall = dict(address="linode_firewall.keycloak", change=dict(
            actions=["no-op"], after=dict(id="12345", disabled=False, inbound_policy="DROP", inbound=[], devices=[]),
        ))
        host = dict(address=host_address, change=dict(actions=["create"], before=None, after=dict(
            label="prod-keycloak-2", region="ap-southeast", type="g6-standard-2", image="linode/ubuntu26.04",
            firewall_id=12345, tags=["prod", "keycloak", "platform"], backups_enabled=False,
            authorized_keys=["ssh-ed25519 TEST"],
        )))
        key = dict(address=key_address, change=dict(actions=["create"], before=None, after=dict(
            tags=["tag:keycloak"], reusable=False, ephemeral=False, preauthorized=True,
            expiry=3600, recreate_if_invalid="never",
        )))
        data = dict(resource_changes=[firewall, host, key])
        good = self.run_apply(data, *args)
        self.assertEqual(good.returncode, 0, good.stderr)
        self.assertIn(f"-target={host_address}", good.stdout)
        self.assertIn("tofu apply -input=false", good.stdout)
        self.assertNotIn("tofu apply", self.run_apply(data, *args, answer="no\n").stdout)

        expiry = (datetime.now(timezone.utc) + timedelta(minutes=50)).isoformat()
        reused = copy.deepcopy(data)
        saved_key = dict(key["change"]["after"], invalid=False, expires_at=expiry, key="fake-key")
        reused["resource_changes"][2]["change"] = dict(actions=["no-op"], after=saved_key)
        retry = self.run_apply(reused, *args)
        self.assertEqual(retry.returncode, 0, retry.stderr)
        self.assertIn("tofu apply", retry.stdout)
        self.assertNotIn("-replace=", retry.stdout)

        expired = copy.deepcopy(reused)
        expired_key = expired["resource_changes"][2]["change"]["after"]
        expired_key["invalid"] = True
        expired["resource_drift"] = [dict(address=key_address, change=dict(
            actions=["update"], before=saved_key, after=expired_key,
        ))]
        replacement = copy.deepcopy(expired)
        replacement["resource_changes"][2]["change"] = dict(
            actions=["delete", "create"], before=expired_key, after=key["change"]["after"],
        )
        recovered = self.run_apply(expired, *args, replanned=replacement)
        self.assertEqual(recovered.returncode, 0, recovered.stderr)
        self.assertIn(f"-replace={key_address}", recovered.stdout)
        self.assertIn("tofu apply", recovered.stdout)

        done = copy.deepcopy(expired)
        done["resource_changes"][1]["change"]["actions"] = ["no-op"]
        done["resource_changes"][1]["change"]["after"]["id"] = "123"
        firewall_after = firewall["change"]["after"]
        attached = dict(firewall_after, devices=[{"type": "linode", "entity_id": 123}])
        done["resource_changes"][0]["change"]["after"] = attached
        done["resource_drift"].append(dict(address="linode_firewall.keycloak", change=dict(
            actions=["update"], before=firewall_after, after=attached,
        )))
        noop = self.run_apply(done, *args)
        self.assertEqual(noop.returncode, 0, noop.stderr)
        self.assertIn("already provisioned", noop.stdout)
        self.assertNotIn("tofu apply", noop.stdout)
        detached = copy.deepcopy(done)
        detached["resource_changes"][0]["change"]["after"]["devices"].clear()
        self.assertNotEqual(self.run_apply(detached, *args).returncode, 0)
        done["resource_drift"][1]["change"]["before"] = dict(firewall_after, inbound_policy="ACCEPT")
        self.assertNotEqual(self.run_apply(done, *args).returncode, 0)

        for defect in ("tunnel rotation", "different firewall", "open firewall", "reusable key", "host replacement", "key only"):
            with self.subTest(defect=defect):
                bad = copy.deepcopy(data)
                fw, vm, join = bad["resource_changes"]
                if defect == "tunnel rotation":
                    bad["resource_changes"].append(dict(address="cloudflare_zero_trust_tunnel_cloudflared.keycloak", change=dict(actions=["update"])))
                elif defect == "different firewall":
                    vm["change"]["after"]["firewall_id"] = 54321
                elif defect == "open firewall":
                    fw["change"]["after"]["inbound_policy"] = "ACCEPT"
                elif defect == "reusable key":
                    join["change"]["after"]["reusable"] = True
                elif defect == "host replacement":
                    vm["change"]["actions"] = ["delete", "create"]
                else:
                    bad["resource_changes"].remove(vm)
                result = self.run_apply(bad, *args)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("floor", result.stdout)
                self.assertNotIn("tofu apply", result.stdout)


if __name__ == "__main__":
    unittest.main()
