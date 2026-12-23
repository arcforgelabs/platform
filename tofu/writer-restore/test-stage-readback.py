"""No network, no credentials."""
from hashlib import sha256
from importlib import import_module
import unittest
from stage_readback import Readback

fixture = import_module("test-stage-provider")


class Check(unittest.TestCase):
    request = fixture.Provider.request
    serve = fixture.Provider.serve
    observe = fixture.Provider.observe

    def setUp(self):
        fixture.Provider.setUp(self)
        local = self.local
        self.reader = Readback(local.window, local.attempt, local.mint, local.api)
        self.binding = sha256(local.broker.proposal()).hexdigest()
        self.assertIs(self.reader.matches(self.binding, "before", None), True)
        self.grants[self.parent] = dict(self.reader.body, id=self.parent, status="active")

    def test_full_cycle(self):
        self.assertIs(self.reader.matches(self.binding, "active", self.parent), True)
        self.grants.clear()
        self.assertIs(self.reader.matches(self.binding, "removed", self.parent), True)
        self.assertFalse(self.posts or self.deletes)

    def test_still_active(self):
        self.assertTrue(self.reader.matches(self.binding, "active", self.parent))
        self.assertFalse(self.reader.matches(self.binding, "removed", self.parent))
        self.grants.clear()
        self.assertFalse(self.reader.matches(self.binding, "removed", self.parent))

    def test_other_id(self):
        self.assertFalse(self.reader.matches(self.binding, "active", "d"*32))

    def test_wrong_policy(self):
        self.grants[self.parent]["policies"] = []
        self.assertFalse(self.reader.matches(self.binding, "active", self.parent))

    def test_other_account_change(self):
        self.grants["d"*32] = dict(id="d"*32, name="other")
        self.assertFalse(self.reader.matches(self.binding, "active", self.parent))


if __name__ == "__main__":
    unittest.main()
