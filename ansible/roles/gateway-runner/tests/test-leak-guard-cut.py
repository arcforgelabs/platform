#!/usr/bin/env python3
"""Exercise the actual saved-plan guard; no provider, sudo or credentials."""
import copy
import json
from pathlib import Path
import subprocess
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "files/platform-tofu"
FUNCTIONS = SCRIPT.read_text().split("check_leak_guard_plan() {", 1)[1].split("leak_guard_preflight() {", 1)[0]
FUNCTIONS = "check_leak_guard_plan() {" + FUNCTIONS
ENV = "github_repository_environment.leak_guard"
BRANCH = "github_repository_environment_deployment_policy.leak_guard_main"


def plan(resume=False):
    common = dict(repository="platform", environment="leak-guard")
    env = dict(common, can_admins_bypass=False, prevent_self_review=False, wait_timer=None, reviewers=[],
               deployment_branch_policy=[dict(protected_branches=False, custom_branch_policies=True)])
    branch = dict(common, branch_pattern="main", tag_pattern=None)
    data = dict(resource_changes=[dict(address=address, change=dict(actions=["create"],
        before=None, after=after, after_unknown={"id": True, "repository_id": True}))
        for address, after in ((ENV, env), (BRANCH, branch))])
    if resume:
        data["resource_changes"][0]["change"].update(actions=["no-op"], before=copy.deepcopy(env))
    return data


class PlanGuard(unittest.TestCase):
    def check_plan(self, data):
        return subprocess.run(["bash", "-c", "set -euo pipefail\n" + FUNCTIONS + "\ncheck_leak_guard_plan"],
                              input=json.dumps(data), text=True, capture_output=True,
                              env={"PATH": "/usr/bin:/bin"}, check=False)

    def test_accepts_only_fresh_or_branch_only_resume(self):
        for resume in (False, True):
            with self.subTest(resume=resume):
                result = self.check_plan(plan(resume))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), "resume" if resume else "fresh")

    def test_rejects_other_changes_and_unknowns(self):
        for case in ("admin bypass", "numeric bypass", "numeric policy", "self review", "wait", "reviewers", "all branches",
                     "tags", "repository", "environment", "missing branch", "unrelated", "update", "delete",
                     "import", "move", "deposed", "generated", "unknown", "nested unknown", "extra field",
                     "duplicate", "no-op all", "before create", "errored", "not applyable", "drift",
                     "deferred", "outputs"):
            with self.subTest(case=case):
                data = plan()
                rows = data["resource_changes"]
                env, branch = [row["change"] for row in rows]
                if case in ("admin bypass", "numeric bypass"):
                    env["after"]["can_admins_bypass"] = True if case == "admin bypass" else 0
                elif case == "numeric policy":
                    env["after"]["deployment_branch_policy"][0]["custom_branch_policies"] = 1
                elif case == "self review":
                    env["after"]["prevent_self_review"] = True
                elif case == "wait":
                    env["after"]["wait_timer"] = 1
                elif case == "reviewers":
                    env["after"]["reviewers"] = [dict(users=[1])]
                elif case == "all branches":
                    branch["after"]["branch_pattern"] = "*"
                elif case == "tags":
                    branch["after"]["tag_pattern"] = "*"
                elif case in ("repository", "environment"):
                    env["after"][case] = "other"
                elif case == "missing branch":
                    rows.pop()
                elif case == "unrelated":
                    rows.append(dict(address="github_issue_label.platform", change=dict(actions=["create"])))
                elif case in ("update", "delete"):
                    env["actions"] = [case]
                elif case == "import":
                    env["importing"] = dict(id="platform:leak-guard")
                elif case == "move":
                    rows[0]["previous_address"] = "old"
                elif case == "deposed":
                    rows[0]["deposed"] = "old"
                elif case == "generated":
                    env["generated_config"] = "other"
                elif case == "unknown":
                    branch["after_unknown"]["branch_pattern"] = True
                elif case == "nested unknown":
                    env["after_unknown"]["deployment_branch_policy"] = [dict(custom_branch_policies=True)]
                elif case == "extra field":
                    env["after"]["extra"] = False
                elif case == "duplicate":
                    rows.append(copy.deepcopy(rows[0]))
                elif case == "no-op all":
                    for change in (env, branch):
                        change.update(actions=["no-op"], before=copy.deepcopy(change["after"]))
                elif case == "before create":
                    env["before"] = copy.deepcopy(env["after"])
                else:
                    key, value = {
                        "errored": ("errored", True), "not applyable": ("applyable", False),
                        "drift": ("resource_drift", [dict(address=ENV)]),
                        "deferred": ("deferred_changes", [dict(address=ENV)]),
                        "outputs": ("output_changes", dict(other=dict(actions=["create"]))),
                    }[case]
                    data[key] = value
                result = self.check_plan(data)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("nothing applied", result.stderr)


if __name__ == "__main__":
    unittest.main()
