"""Synthetic inventory and transition checks. No provider access."""
import copy
import json
import runpy
import unittest
from pathlib import Path

browser = runpy.run_path(str(Path(__file__).with_name("stage_browser.py")))
fixture = runpy.run_path(str(Path(__file__).resolve().parents[2] /
                             "ansible/roles/gateway-runner/tests/test-stage-restore.py"))["fixture"]


def example(reverse=False):
    state, rows = fixture()
    inventory = dict(browser["stage"]["binding"](state), account_id="account", tunnel_id="test",
                     hostname="brtnrg.arcforge.space", audience="a"*64, oidc_id="oidc", app_id="app")
    config = rows[browser["CONFIG"]]
    config["account_id"] = "account"
    for r in state["values"]["root_module"]["resources"]:
        r["address"] = r["type"]+".staff_stage["+json.dumps(r["index"])+"]"
    base = copy.deepcopy(state)
    prior = copy.deepcopy(config)
    config["config"]["ingress"].insert(1, dict(
        hostname=inventory["hostname"], service="unix:/run/stage-2835-web.sock",
        origin_request=dict(access=dict(required=True, team_name="arcforgelabs",
                                        aud_tag=[inventory["audience"]]))))
    inventory["access_readback"] = dict(
        app_id="app", account_id="account", type="self_hosted", allowed_idps=["oidc"],
        domain=inventory["hostname"], aud=inventory["audience"])
    inventory["pinned_app"] = copy.deepcopy(inventory["access_readback"])
    if reverse:
        del inventory["access_readback"]
        base, state = state, base
        config, prior = prior, config
    change = dict(actions=["update"], before=prior, after=config, after_unknown={})
    unchanged = [dict(address=r["address"], mode="managed", change=dict(
        actions=["no-op"], before=r["values"], after=r["values"], after_unknown={}))
        for r in state["values"]["root_module"]["resources"] if r["address"] != browser["ADDRESS"]]
    return dict(checks=[dict(status="pass")], prior_state=base, planned_values=state["values"], output_changes={}, errored=False,
                applyable=True, resource_changes=[dict(mode="managed", address=browser["ADDRESS"],
                                                     change=change)]+unchanged), inventory


class Browser(unittest.TestCase):
    def test_forward_and_reverse(self):
        for reverse in (True, False):
            plan, inventory = example(reverse)
            saved = copy.deepcopy(plan)
            browser["review"](plan, inventory, rollback=reverse)
            self.assertEqual(plan, saved)
            with self.assertRaises(ValueError):
                browser["review"](plan, inventory, rollback=not reverse)

    def test_unassigned_domain_even_if_inventories_agree(self):
        for other in ("example.arcforge.au", "other.arcforge.space", browser["stage"]["BUILD"]):
            plan, inventory = example()
            inventory["hostname"] = inventory["access_readback"]["domain"] = other
            plan["resource_changes"][0]["change"]["after"]["config"]["ingress"][1]["hostname"] = other
            with self.assertRaises(ValueError):
                browser["review"](plan, inventory)

    def test_reject_partial_or_unreviewed_plan(self):
        for case in ("move", "import", "checks", "partial", "missing", "data", "deferred"):
            plan, inventory = example()
            rows = plan["resource_changes"]
            if case == "move":
                rows[1]["previous_address"] = "other"
            elif case == "import":
                rows[0]["change"]["importing"] = {"id": "other"}
            elif case == "checks":
                plan["checks"][0]["status"] = "unknown"
            elif case == "partial":
                plan["complete"] = False
            elif case == "missing":
                rows.pop()
            elif case == "data":
                rows[2]["mode"] = "data"
            else:
                plan["deferred_changes"] = [{}]
            with self.subTest(case=case), self.assertRaises(ValueError):
                browser["review"](plan, inventory)

    def test_reject_extra_authority(self):
        for case in ("path", "service", "jwt", "aud", "idp", "ssh", "unknown", "extra", "account", "volume"):
            plan, inventory = example()
            change = plan["resource_changes"][0]["change"]
            ingress = change["after"]["config"]["ingress"]
            if case == "path":
                ingress[1]["path"] = ".*"
            elif case == "service":
                ingress[1]["service"] = "ssh://localhost:2222"
            elif case == "jwt":
                ingress[1]["origin_request"]["access"]["required"] = False
            elif case == "aud":
                ingress[1]["origin_request"]["access"]["aud_tag"].append("other")
            elif case == "idp":
                inventory["oidc_id"] = "other"
            elif case == "ssh":
                ingress[0]["hostname"] = "other"
            elif case == "unknown":
                change["after_unknown"] = {"config": True}
            elif case == "extra":
                plan["resource_changes"].append(copy.deepcopy(plan["resource_changes"][0]))
            elif case == "account":
                inventory["account_id"] = "other"
            else:
                inventory["volume"] = "other"
            with self.subTest(case=case), self.assertRaises(ValueError):
                browser["review"](plan, inventory)


if __name__ == "__main__":
    unittest.main()
