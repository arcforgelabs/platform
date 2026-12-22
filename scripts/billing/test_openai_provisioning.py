"""Linux-only proof. All state and credentials are disposable substitutes."""
from contextlib import contextmanager
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import openai_provisioning as p


class Provisioning(unittest.TestCase):
    account = "c00001"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.enterContext(patch.multiple(p, STATE=root, PRIVATE=root))
        # Run without gateway privileges. Directory ancestors are out of scope.
        self.enterContext(patch.object(p, "directory"))
        self.enterContext(patch.object(os, "geteuid", return_value=0))
        self.enterContext(patch.object(p, "private_file", self.reader))
        (root / "openai-grants.lock").touch(mode=0o600)
        self.path = root / "openai-grants.json"
        p.save(self.path, {"schema": 1, "accounts": {self.account: {"mode": "legacy"}}})
        self.s = Mock(project="proj_fixture")
        self.s.first_paid.return_value = dict(
            account=self.account, project=self.s.project, customer="customer", contract="contract",
            purchase="purchase", grantId="grant", cents=500, session="cs_live_fixture",
            verified=True, environment="prod", paid=True, grantConfirmed=True,
            eligible=True, disputed=False, refunded=False, currency="AUD")
        for check in ("guard_installed", "exclusive_payer", "name_unused", "responses_only",
                      "identity_verified", "installed_exclusively", "revoked",
                      "unused_key_id", "frozen_and_drained"):
            getattr(self.s, check).return_value = True
        self.s.attested_revision.side_effect = lambda a, j: j["version"] if j else 0
        self.s.create_without_key.return_value = dict(id="svc", name="af-prod-" + self.account)
        self.s.issue_restricted.side_effect = [
            dict(id=f"key{i}", value="sk-" + "proj-" + str(i) * 24) for i in (1, 2)]

    @staticmethod
    @contextmanager
    def reader(path):
        with path.open("rb") as f:
            yield f.fileno()

    def test_rotate_and_replay(self):
        first = p.first_credit(self.s, self.account)
        second = p.first_credit(self.s, self.account, rotate_from=first["keyRef"])
        self.assertEqual(second["version"], 2)
        self.assertEqual(p.first_credit(self.s, self.account), second)
        self.assertRaises(p.Held, p.first_credit, self.s, self.account, rotate_from="key1")
        self.s.create_without_key.assert_called_once()
        self.s.retire_prior.assert_called_once_with(first, second)
        self.assertEqual(self.s.issue_restricted.call_count, 2)
        self.s.installed_exclusively.return_value = False
        self.assertRaises(p.Held, p.first_credit, self.s, self.account)
        self.assertEqual(self.s.replace_exclusively.call_count, 2)

    def test_lost_response(self):
        self.s.issue_restricted.side_effect = TimeoutError
        for _ in range(2):
            self.assertRaises(p.Held, p.first_credit, self.s, self.account)
        self.s.issue_restricted.assert_called_once()
        self.assertEqual(p.inventory()["accounts"][self.account]["state"], "pending")

    def test_changed_revision_cannot_resume(self):
        self.s.attested_revision.side_effect = [0, 0, 1, 2]
        self.assertRaises(p.Held, p.first_credit, self.s, self.account)
        self.assertEqual(p.inventory()["accounts"][self.account]["state"], "pending")
        receipt = p.read(p.PRIVATE / "c00001-v1.receipt")
        self.assertEqual((receipt["priorRevision"], receipt["installedRevision"]), (0, 1))

    def test_fence_and_revision(self):
        self.s.frozen_and_drained.return_value = False
        self.assertRaises(p.Held, p.first_credit, self.s, self.account)
        self.s.create_without_key.assert_not_called()
        self.s.frozen_and_drained.return_value = True
        self.s.attested_revision.side_effect = [0, 1]
        self.assertRaises(p.Held, p.first_credit, self.s, self.account)
        self.s.replace_exclusively.assert_not_called()

    def test_refund_during_issue(self):
        def refund(*args):
            self.s.first_paid.return_value["refunded"] = True
            return dict(id="key1", value="sk-" + "proj-" + "1" * 24)
        self.s.issue_restricted.side_effect = refund
        self.assertRaises(p.Held, p.first_credit, self.s, self.account)
        self.s.replace_exclusively.assert_not_called()
        self.assertFalse((p.PRIVATE / "c00001-v1.json").exists())

    def test_guard_and_inventory(self):
        self.s.guard_installed.return_value = False
        self.assertRaises(p.Held, p.first_credit, self.s, self.account)
        self.s.guard_installed.return_value = True
        self.path.write_text('{"schema":1,"accounts":{},"accounts":{"c00001":{"mode":"legacy"}}}')
        self.assertRaises(p.Held, p.first_credit, self.s, self.account)
        self.s.create_without_key.assert_not_called()


if __name__ == "__main__":
    unittest.main()
