import json
import runpy
import unittest
from dataclasses import replace
from pathlib import Path

import private_review as p


class Review(unittest.TestCase):
    def setUp(self):
        sample = runpy.run_path(str(Path("scripts/release/test-console-route.py")))["ConsoleTests"]()
        sample.setUp()
        self.order = p.route.Order("synthetic", p.PRIOR, p.DESIRED, "1"*64, p.CONFIRMATION,
                                   53078342034, p.VERSION, "2"*64, "3"*64,
                                   "00000000-0000-0000-0000-000000000001", 1)
        self.plan = sample.plan
        self.plan["variables"] = {"state_passphrase": {"value": "dummy-never-export"}}
        self.worker, self.db, listing = self.plan["resource_changes"]
        for side, artifact in (("before", p.PRIOR), ("after", p.DESIRED)):
            w = self.worker["change"][side]
            w["content_sha256"] = artifact.worker
            w["assets"]["asset_manifest_sha256"] = artifact.ui
            w["bindings"].extend(dict(name=f"FIXTURE_{i}",type="plain_text",text="dummy")
                                 for i in range(41))
            row = listing["change"][side]
            row["value"] = json.dumps(json.loads(row["value"]) + [
                dict(name="b2345"+i, account="c2345"+i) for i in "678"])

    def test_summary_only(self):
        result = p.inspect_private(self.order, self.plan)
        self.assertEqual(json.loads(result), dict(scope=self.order.scope,run=53078342034,
            operation="worker-assets",creates=0,updates=1,destroys=0,bindings=45,listings=4))

    def test_change_held(self):
        self.assertIsNone(p.inspect_private(replace(self.order, run=1), self.plan))
        self.assertIsNone(p.inspect_private(self.order, {}))
        self.db["change"]["actions"] = ["update"]
        self.assertIsNone(p.inspect_private(self.order, self.plan))

    def test_legal_held(self):
        for side in ("before", "after"):
            self.worker["change"][side]["bindings"][-1]["name"] = "LEGAL_RELEASE"
        self.assertIsNone(p.inspect_private(self.order, self.plan))


if __name__ == "__main__":
    unittest.main()
