"""Exercise the Core npm matcher without a checkout of the public repository."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("matcher", Path(__file__).with_name("plugin_match.py"))
matcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(matcher)

GROUP = "Test and build (accounts and support)"
BLOB = ("100644", "a" * 40)
EDIT = ("100644", "b" * 40)
PREFIX = "extensions/flow/"


class PluginMatchTest(unittest.TestCase):
    def setUp(self):
        self.local = {}
        self.public = {}
        self.owned = set()
        pins = {}
        for name in matcher.PINS:
            root = f"extensions/{name}/"
            for path in ("test.mjs", "package.json", "package-lock.json"):
                shared = root + path
                self.owned.add(shared)
                self.local[shared] = self.public[shared] = BLOB
            left = {"README.md": EDIT}
            right = {"extra.sh": EDIT}
            self.local.update({root + p: entry for p, entry in left.items()})
            self.public.update({root + p: entry for p, entry in right.items()})
            pins[name] = matcher.fingerprint(left, right)
        override = patch.dict(matcher.PINS, pins)
        override.start()
        self.addCleanup(override.stop)

    def check(self, group=GROUP):
        return matcher.matches(self.local, self.public, self.owned, group)

    def test_only_approved_jobs_and_plugins(self):
        self.assertEqual(self.check(), ["flow"])
        self.assertEqual(self.check("Test and build (review and Fergus)"), [])
        self.assertEqual(self.check("Test and build (review and field work)"), [])
        self.assertTrue({"field", "deputy"}.isdisjoint(matcher.PINS))
        self.assertEqual(self.check("Test and build (desktop and tools)"), [
            "bitwarden", "chatwoot", "coordinator", "local-browser", "maintenance", "model-instructions"])
        self.assertEqual(self.check("Autofill with a local test vault"), [])
        self.public = None
        self.assertEqual(self.check(), [])

    def test_imported_owned_changes_keep_receipts(self):
        path = PREFIX + "test.mjs"
        self.local[path] = EDIT
        self.assertEqual(self.check(), [])
        self.public[path] = EDIT
        self.assertEqual(self.check(), ["flow"])
        self.owned.remove(path)
        self.assertEqual(self.check(), [])

    def test_missing_or_mismatched_or_unsafe_owned(self):
        path = PREFIX + "test.mjs"
        for tree in (self.local, self.public):
            del tree[path]
            self.assertEqual(self.check(), [])
            tree[path] = ("100755", BLOB[1])
            self.assertEqual(self.check(), [])
            tree[path] = BLOB
        for mode in ("120000", "160000", "040000"):
            self.local[path] = self.public[path] = (mode, BLOB[1])
            self.assertEqual(self.check(), [])

    def test_unowned_exceptions_cover_both_trees(self):
        for tree, path in ((self.local, "README.md"), (self.public, "extra.sh")):
            del tree[PREFIX + path]
            self.assertEqual(self.check(), [])
            tree[PREFIX + path] = EDIT
            tree[PREFIX + "new.test.js"] = EDIT
            self.assertEqual(self.check(), [])
            del tree[PREFIX + "new.test.js"]

    def test_dependency_files_require_shared_ownership_and_equal_contents(self):
        for name in ("package.json", "package-lock.json"):
            path = PREFIX + name
            self.local[path] = EDIT
            self.assertEqual(self.check(), [])
            self.public[path] = EDIT
            self.assertEqual(self.check(), ["flow"])
            self.owned.remove(path)
            self.assertEqual(self.check(), [])
            self.owned.add(path)


if __name__ == "__main__":
    unittest.main()
