import copy
import json
import unittest
from pathlib import Path
from runpy import run_path

guard = run_path(str(Path(__file__).resolve().parents[4] / "tofu/github/leak_guard_preflight.py"))
BASE, ENV, Refused, check, unique_keys = (
    guard[name] for name in ("BASE", "ENV", "Refused", "check", "unique_keys")
)

class Preflight(unittest.TestCase):
    def setUp(self):
        self.env = dict(name="leak-guard", can_admins_bypass=False, protection_rules=[],
                        deployment_branch_policy=dict(protected_branches=False, custom_branch_policies=True))
        self.paths = {ENV: self.env}
    def get(self, path):
        return copy.deepcopy(self.paths[path])
    def envs(self, names, page=1, total=None):
        self.paths[f"{BASE}?per_page=100&page={page}"] = dict(
            total_count=len(names) if total is None else total, environments=[dict(name=n) for n in names])
    def rules(self, rules):
        self.paths[ENV + "/deployment-branch-policies?per_page=100&page=1"] = dict(
            total_count=len(rules), branch_policies=[dict(type=t, name=n) for t, n in rules])
    def test_fresh(self):
        self.envs([])
        check(self.get, "fresh")
    def test_adopts_only_the_empty_workflow_default(self):
        self.envs([str(n) for n in range(100)], total=101)
        self.envs(["leak-guard"], page=2, total=101)
        self.paths[ENV] = dict(name="leak-guard", can_admins_bypass=True, protection_rules=[],
                               deployment_branch_policy=None, wait_timer=None, prevent_self_review=None)
        self.rules([])
        check(self.get, "fresh")
        self.paths[ENV]["protection_rules"] = [{"type": "branch_policy"}]
        with self.assertRaisesRegex(Refused, "empty workflow default"):
            check(self.get, "fresh")
    def test_missing_or_inconsistent_page(self):
        self.envs([str(n) for n in range(100)], total=101)
        self.envs([], page=2, total=100)
        with self.assertRaises(Refused):
            check(self.get, "fresh")
    def test_resume_and_verify(self):
        self.env["protection_rules"] = [{"type": "branch_policy"}]
        self.rules([])
        check(self.get, "resume")
        self.rules([("branch", "main")])
        check(self.get, "verify")
        with self.assertRaises(Refused):
            check(self.get, "resume")
    def test_tag_is_not_a_branch(self):
        self.rules([("branch", "main"), ("tag", "main")])
        with self.assertRaises(Refused):
            check(self.get, "verify")
    def test_admin_bypass_is_rejected(self):
        self.env["can_admins_bypass"] = True
        self.rules([])
        with self.assertRaises(Refused):
            check(self.get, "resume")
    def test_numeric_policy_flags_are_rejected(self):
        self.env["deployment_branch_policy"] = dict(protected_branches=0, custom_branch_policies=1)
        self.rules([])
        with self.assertRaises(Refused):
            check(self.get, "resume")

    def test_duplicate_json_keys_are_rejected(self):
        with self.assertRaises(Refused):
            json.loads('{"policy":{"name":"main","name":"other"}}', object_pairs_hook=unique_keys)

    def test_error_is_not_absence(self):
        def denied(_):
            raise PermissionError("synthetic 403")
        with self.assertRaises(PermissionError):
            check(denied, "fresh")

if __name__ == "__main__":
    unittest.main()
