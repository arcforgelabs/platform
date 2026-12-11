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
REHEARSAL_BUCKET = 'cloudflare_r2_bucket.state["keycloak-rehearsal"]'
SHA = "a" * 40
WORKFLOW = SCRIPT.parents[4] / ".github" / "workflows" / "plugin-clawhub-release.yml"
PIN = "openclaw/clawhub/.github/workflows/package-publish.yml@*"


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


class AllowlistCut(unittest.TestCase):
    def run_apply(self, data, *args, answer="yes\n"):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / args[0]).mkdir(parents=True)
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
tofu() {
  if [ "$1" = show ]; then cat "$tmp/plan.json"; else echo "tofu $*"; fi
}
workspace=''
''' + FUNCTIONS + '\napply "$@"\n', "test", *args,
            ], cwd=root, input=answer, text=True, capture_output=True, check=False)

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

    def rehearsal_plan(self, action="create"):
        name = "arcforge-platform-tfstate-keycloak-rehearsal"
        settings = dict(name=name, account_id="fdc03af65091401927c0557d895df743",
                        location="oc", storage_class="Standard")
        return dict(resource_changes=[dict(
            address=REHEARSAL_BUCKET, change=dict(actions=[action],
                before=None if action == "create" else settings, after=settings, after_unknown={"id": True})
        )], output_changes={"state_buckets": dict(actions=["update"], before={"existing": "existing"},
             after={"existing": "existing", "keycloak-rehearsal": name}, after_unknown=False)
        } if action == "create" else {})

    def rehearsal_apply(self, data, **kwargs):
        return self.run_apply(data, "tofu/bootstrap", SHA, "--keycloak-rehearsal-bucket-only", **kwargs)

    def test_rehearsal_creates_only_its_bucket_and_can_verify_it_afterward(self):
        result = self.rehearsal_apply(self.rehearsal_plan())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"-target={REHEARSAL_BUCKET}", result.stdout)
        self.assertIn("tofu apply -input=false", result.stdout)
        result = self.rehearsal_apply(self.rehearsal_plan("no-op"), answer="")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("already matches the plan", result.stdout)
        self.assertNotIn("tofu apply", result.stdout)

    def test_rehearsal_refuses_other_changes_before_writing(self):
        for violation in ("extra-bucket", "replacement", "wrong-account", "unknown-name", "output-removal", "not-applyable", "import"):
            with self.subTest(violation=violation):
                data = self.rehearsal_plan()
                change = data["resource_changes"][0]["change"]
                if violation == "extra-bucket":
                    data["resource_changes"].append(dict(address="cloudflare_r2_bucket.box_exports", change=dict(actions=["create"])))
                elif violation == "replacement":
                    change["actions"] = ["delete", "create"]
                elif violation == "wrong-account":
                    change["after"]["account_id"] = "different"
                elif violation == "unknown-name":
                    change["after_unknown"]["name"] = True
                elif violation == "output-removal":
                    del data["output_changes"]["state_buckets"]["after"]["existing"]
                elif violation == "not-applyable":
                    data["applyable"] = False
                else:
                    change["importing"] = {"id": "existing"}
                result = self.rehearsal_apply(data)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("rehearsal bucket plan refused", result.stderr)
                self.assertNotIn("tofu apply", result.stdout)


if __name__ == "__main__":
    unittest.main()
