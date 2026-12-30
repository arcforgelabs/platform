"""Isolated plan fixtures. Never read a real Worker or plan."""
from copy import deepcopy
from pathlib import Path
import json
import runpy
import unittest

import dev_wallet_plan as gate

fixture = runpy.run_path(str(Path(__file__).with_name("test-console-route.py")))


class WalletPlanTests(unittest.TestCase):
    def setUp(self):
        case = fixture["ConsoleTests"]()
        case.setUp()
        self.plan = case.plan
        self.worker = self.plan["resource_changes"][0]["change"]
        self.worker["after"] = deepcopy(self.worker["before"])
        self.order = "11111111-1111-4111-8111-111111111111"
        self.db = "22222222-2222-4222-8222-222222222222"
        self.pin = dict(order=self.order, buyer="33333333-3333-4333-8333-333333333333",
                        box="b12345", artifacts=case.order.prior,
                        baseline=deepcopy(self.worker["before"]["bindings"]))
        store = dict(account_id=gate.route["ACCOUNT"], name="dev-credit-" + self.order,
                     primary_location_hint="oc", read_replication=dict(mode="disabled"), id=self.db)
        self.store = fixture["resource"](gate.STORE, store)
        self.plan["resource_changes"].append(self.store)
        self.plan.update(applyable=True, output_changes={gate.OUTPUT: dict(
            actions=["no-op"], before=self.db, after=self.db)})
        self.worker["after"]["bindings"].extend([
            dict(name="DEV_CREDIT_DB", type="d1", id=self.db),
            dict(name="DEV_CREDIT_SETTINGS", type="plain_text", text=gate.canonical(dict(
                account_id="chqdyg", buyer_uid=self.pin["buyer"], order_id=self.order,
                box_id=self.pin["box"], backup_hourly_e8=None)).decode())])

    def test_create_only_store(self):
        self.worker.update(actions=["no-op"], after=deepcopy(self.worker["before"]))
        self.store["change"].update(actions=["create"], before=None, after_unknown=dict(id=True))
        self.store["change"]["after"].pop("id")
        self.plan["output_changes"][gate.OUTPUT] = dict(actions=["create"], after_unknown=True)
        gate.compare(self.plan, "store", **self.pin)
        self.store["change"]["after_unknown"]["account_id"] = True
        with self.assertRaises(gate.Refused):
            gate.compare(self.plan, "store", **self.pin)
        self.store["change"]["after_unknown"].pop("account_id")
        self.store["change"]["after"]["name"] += "-other"
        with self.assertRaises(gate.Refused):
            gate.compare(self.plan, "store", **self.pin)

    def test_only_pair_and_inverse(self):
        original = deepcopy(self.plan)
        gate.compare(self.plan, "connect", database=self.db, **self.pin)
        self.assertEqual(self.plan, original)
        listing = self.plan["resource_changes"][2]["change"]
        for side in ("before", "after"):
            listing[side]["value"] = json.dumps([dict(name=self.pin["box"], account="chqdyg")])
        with self.assertRaises(gate.Refused):
            gate.compare(self.plan, "connect", database=self.db, **self.pin)
        self.worker["before"], self.worker["after"] = self.worker["after"], self.worker["before"]
        gate.compare(self.plan, "disconnect", database=self.db, **self.pin)
        self.store["change"]["actions"] = ["delete"]
        with self.assertRaises(gate.Refused):
            gate.compare(self.plan, "disconnect", database=self.db, **self.pin)

    def test_freeze_allows_only_rollback(self):
        for bindings in (self.pin["baseline"], self.worker["before"]["bindings"], self.worker["after"]["bindings"]):
            bindings.append(dict(name="CONSOLE_WRITE_FREEZE", type="plain_text", text="true"))
        with self.assertRaises(gate.Refused):
            gate.compare(self.plan, "connect", database=self.db, **self.pin)
        self.worker["before"], self.worker["after"] = self.worker["after"], self.worker["before"]
        gate.compare(self.plan, "disconnect", database=self.db, **self.pin)

    def test_reject_conflicting_backend(self):
        for bindings in (self.pin["baseline"], self.worker["before"]["bindings"], self.worker["after"]["bindings"]):
            bindings.append(dict(name="CONSOLE_PG", type="hyperdrive"))
        with self.assertRaises(gate.Refused):
            gate.compare(self.plan, "connect", database=self.db, **self.pin)

    def test_reject_scope_and_collateral_changes(self):
        for mutate in (
            lambda w: w["after"]["bindings"][-2].update(id="db"),
            lambda w: w["after"]["bindings"][-1].update(text="private-fixture"),
            lambda w: w["after"]["bindings"].append(w["after"]["bindings"][-1]),
            lambda w: w["after"]["bindings"][0].update(id="other"),
            lambda w: w["after"].update(content_sha256="a"*64),
            lambda w: w["after"].update(logpush=True),
            lambda w: w.update(after_unknown={"bindings": True}),
        ):
            plan = deepcopy(self.plan)
            mutate(plan["resource_changes"][0]["change"])
            with self.assertRaisesRegex(gate.Refused, "^dev wallet plan refused$"):
                gate.compare(plan, "connect", database=self.db, **self.pin)


if __name__ == "__main__":
    unittest.main()
