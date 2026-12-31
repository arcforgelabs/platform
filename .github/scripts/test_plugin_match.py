"""Offline coverage of the per-plugin receipts, without any API or token."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("matcher", Path(__file__).with_name("plugin_match.py"))
matcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(matcher)


class PluginMatchTest(unittest.TestCase):
    def setUp(self):
        self.local = {}
        self.public = {}
        for group in matcher.GROUPS.values():
            for name, left, right in group:
                self.local[f"extensions/{name}"] = ("040000", left)
                self.public[f"extensions/{name}"] = ("040000", right)

    def check_group(self, name):
        return matcher.matches(self.local, self.public, f"Test and build ({name})")

    def test_only_reviewed_npm_work_for_specific_job(self):
        self.assertEqual(self.check_group("review and field work"), ["deputy", "field"])
        self.assertEqual(self.check_group("accounts and support"), ["flow"])
        self.assertEqual(self.check_group("desktop and tools"), [
            "bitwarden", "chatwoot", "coordinator", "local-browser", "maintenance", "model-instructions"])
        self.assertEqual(matcher.matches(self.local, self.public, "Autofill with a local test vault"), [])
        self.assertEqual(self.check_group("desktop"), [])

    def test_rejects_drift_on_either_side_and_keeps_siblings(self):
        for tree in (self.local, self.public):
            path = "extensions/deputy"
            old = tree[path]
            for candidate in (("040000", "f" * 40), ("100644", old[1]), ("160000", old[1])):
                tree[path] = candidate
                self.assertEqual(self.check_group("review and field work"), ["field"])
            del tree[path]
            self.assertEqual(self.check_group("review and field work"), ["field"])
            tree[path] = old

    def test_matching_unreviewed_trees_are_insufficient(self):
        self.local["extensions/flow"] = self.public["extensions/flow"]
        self.assertEqual(self.check_group("accounts and support"), [])
        self.assertEqual(matcher.matches({}, {}, "Test and build (desktop and tools)"), [])


if __name__ == "__main__":
    unittest.main()
