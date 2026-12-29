"""Synthetic inventory and transition checks. No provider access."""
import copy
import runpy
import unittest
from pathlib import Path

browser = runpy.run_path(str(Path(__file__).with_name("stage_browser.py")))
fixture = runpy.run_path(str(Path(__file__).resolve().parents[2] /
                             "ansible/roles/gateway-runner/tests/test-stage-restore.py"))["fixture"]


def example(reverse=False):
    state, rows = fixture()
    inventory = dict(browser["stage"]["binding"](state), account_id="account", tunnel_id="test",
                     hostname="example.arcforge.au", audience="a"*64, oidc_id="oidc", app_id="app")
    config = rows[browser["CONFIG"]]
    config["account_id"] = "account"
    base = copy.deepcopy(state)
    prior = copy.deepcopy(config)
    config["config"]["ingress"].insert(1, dict(
        hostname=inventory["hostname"], service="http://127.0.0.1:19379",
        origin_request=dict(access=dict(required=True, team_name="arcforgelabs",
                                        aud_tag=[inventory["audience"]]))))
    inventory["access_readback"] = dict(
        app_id="app", account_id="account", type="self_hosted", allowed_idps=["oidc"],
        domain=inventory["hostname"], aud=inventory["audience"])
    if reverse:
        base, state = state, base
        config, prior = prior, config
    change = dict(actions=["update"], before=prior, after=config, after_unknown={})
    return dict(prior_state=base, planned_values=state["values"], output_changes={}, errored=False,
                applyable=True, resource_changes=[dict(mode="managed", address=browser["ADDRESS"],
                                                     change=change)]), inventory


class Browser(unittest.TestCase):
    def test_forward_and_reverse(self):
        for reverse in (True, False):
            plan, inventory = example(reverse)
            saved = copy.deepcopy(plan)
            browser["review"](plan, inventory, rollback=reverse)
            self.assertEqual(plan, saved)
            with self.assertRaises(ValueError):
                browser["review"](plan, inventory, rollback=not reverse)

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
