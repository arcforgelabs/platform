#!/usr/bin/env python3
"""Exercise the apply guard without sudo, provider credentials or network."""

import copy
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "files" / "platform-tofu"
FUNCTIONS = SCRIPT.read_text().split("# The GitHub stack also owns", 1)[1]
FUNCTIONS = FUNCTIONS[FUNCTIONS.index("check_clawhub_plan()") :].split("# One resource, by address", 1)[0]
ADDRESS = "github_actions_repository_permissions.platform"
SHA = "a" * 40
WORKFLOW = SCRIPT.parents[4] / ".github" / "workflows" / "plugin-clawhub-release.yml"
PIN = re.search(r"openclaw/clawhub/\.github/workflows/package-publish\.yml@[a-f0-9]{40}", WORKFLOW.read_text())[0]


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


ENV = "github_repository_environment.leak_guard"
BRANCH = "github_repository_environment_deployment_policy.leak_guard_main"


def leak_guard_plan():
    common = dict(repository="platform", environment="leak-guard")
    env = dict(common, can_admins_bypass=False, prevent_self_review=False, wait_timer=None, reviewers=[],
               deployment_branch_policy=[dict(protected_branches=False, custom_branch_policies=True)])
    branch = dict(common, branch_pattern="main", tag_pattern=None)
    return dict(resource_changes=[dict(address=address, change=dict(actions=["create"],
        before=None, after=after, after_unknown={"id": True, "repository_id": True}))
        for address, after in ((ENV, env), (BRANCH, branch))])


class GitHubPolicyCuts(unittest.TestCase):
    def run_apply(self, data, *args, answer="yes\n", fail_read=""):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "tofu" / "github").mkdir(parents=True)
            (root / "plan.json").write_text(json.dumps(data))
            return subprocess.run([
                "bash", "-c", '''set -euo pipefail
tmp=$PWD
die() { echo "$*" >&2; exit 1; }
usage() { exit 2; }
stack_name() { echo "${1#tofu/}"; }
main_commit() { [[ "$1" =~ ^[a-f0-9]{40}$ ]]; }
root_only() { :; }
lock() { :; }
main_source() { :; }
load_env() { echo "provider $*"; }
box_state() { :; }
applied_commit() { echo "floor $*"; }
python3() {
  if [[ "${2:-}" != */leak_guard_preflight.py ]]; then
    command python3 "$@"
    return
  fi
  echo "live $3"
  count=0
  if [ -f "$tmp/reads" ]; then read -r count <"$tmp/reads"; fi
  count=$((count + 1))
  echo "$count" >"$tmp/reads"
  [ "$count" != "$FAIL_READ" ]
}
tofu() {
  if [ "$1" = show ]; then cat "$tmp/plan.json"; else echo "tofu $*"; fi
}
src=''
workspace=''
''' + FUNCTIONS + '\napply "$@"\n', "test", *args,
            ], cwd=root, env={"PATH": "/usr/bin:/bin", "FAIL_READ": fail_read}, input=answer, text=True, capture_output=True, check=False)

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

    def test_refuses_extra_effects_before_the_write(self):
        for case in ("label", "flag", "pattern", "unknown", "import-id", "import-removal",
                     "not-applyable", "replacement", "drift", "outputs"):
            with self.subTest(case=case):
                data = plan()
                change = data["resource_changes"][0]["change"]
                if case == "label":
                    data["resource_changes"].append(dict(address="github_issue_label.platform", change=dict(actions=["create"])))
                elif case == "flag":
                    change["after"]["sha_pinning_required"] = True
                elif case == "pattern":
                    change["after"]["allowed_actions_config"][0]["patterns_allowed"].append("openclaw/*")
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
                self.assertIn("check_clawhub_plan refused", result.stderr)
                self.assertNotIn("floor", result.stdout)
                self.assertNotIn("tofu apply", result.stdout)

    def test_creates_only_the_protected_leak_guard_environment_and_main_rule(self):
        for partial in False, True:
            with self.subTest(partial=partial):
                data = leak_guard_plan()
                env = data["resource_changes"][0]["change"]
                if partial:
                    env.update(actions=["no-op"], before=copy.deepcopy(env["after"]), after_unknown={})
                result = self.run_apply(data, "tofu/github", SHA, "--leak-guard-only")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"-target={BRANCH}", result.stdout)
                self.assertIn(f"floor {SHA}", result.stdout)
                phase = "resume" if partial else "fresh"
                self.assertRegex(result.stdout, fr"live {phase}\nlive {phase}\nfloor .*\ntofu apply -input=false .*\nlive verify")

    def test_live_recheck_fails_before_the_state_floor_and_apply(self):
        for read in ("1", "2"):
            with self.subTest(read=read):
                result = self.run_apply(leak_guard_plan(), "tofu/github", SHA, "--leak-guard-only",
                                        fail_read=read)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("nothing applied", result.stderr)
                self.assertNotIn("floor", result.stdout)
                self.assertNotIn("tofu apply", result.stdout)

    def test_failed_readback_does_not_report_success(self):
        result = self.run_apply(leak_guard_plan(), "tofu/github", SHA, "--leak-guard-only",
                                fail_read="3")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("reconcile before retry", result.stderr)
        self.assertIn("live verify", result.stdout)

    def test_leak_guard_refuses_a_plan_before_confirmation(self):
        for case in ("allow bypass", "all branches", "all tags", "wrong repository", "missing branch",
                     "unrelated", "change existing", "import", "unknown", "no approval"):
            with self.subTest(case=case):
                data = leak_guard_plan()
                rows = data["resource_changes"]
                env, branch = [row["change"] for row in rows]
                if case == "allow bypass":
                    env["after"]["can_admins_bypass"] = True
                elif case == "all branches":
                    branch["after"]["branch_pattern"] = "*"
                elif case == "all tags":
                    branch["after"]["tag_pattern"] = "*"
                elif case == "wrong repository":
                    env["after"]["repository"] = "other"
                elif case == "missing branch":
                    rows.pop()
                elif case == "unrelated":
                    rows.append(dict(address=ADDRESS, change=dict(actions=["create"])))
                elif case == "change existing":
                    env["actions"] = ["update"]
                elif case == "import":
                    env["importing"] = {"id": "platform:leak-guard"}
                elif case == "unknown":
                    branch["after_unknown"]["branch_pattern"] = True
                result = self.run_apply(data, "tofu/github", SHA, "--leak-guard-only",
                                        answer="no\n" if case == "no approval" else "yes\n")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("not applied" if case == "no approval" else "check_leak_guard_plan refused", result.stderr)
                self.assertNotIn("floor", result.stdout)
                self.assertNotIn("tofu apply", result.stdout)

    def test_rejects_a_caller_selected_target_without_reading_credentials(self):
        for stack, flag in (("tofu/github", "-target=github_issue_label.platform"), ("tofu/console", "--clawhub-allowlist-only")):
            with self.subTest(stack=stack, flag=flag):
                result = self.run_apply(plan(), stack, SHA, flag)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
