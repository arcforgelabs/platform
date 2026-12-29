"""Offline review of the one browser ingress addition or its exact inverse.

Pass the approved application from independent inventory, never from the plan.
No state writes. The original restore reader remains build-only.
"""
import copy
import json
import re
import runpy
from pathlib import Path

stage = runpy.run_path(str(Path(__file__).resolve().parents[2] /
                           "ansible/roles/gateway-runner/files/platform-stage-restore"))
CONFIG = "cloudflare_zero_trust_tunnel_cloudflared_config"
ADDRESS = CONFIG + '.staff_stage["brtnrg"]'


def check(ok):
    if not ok:
        raise ValueError("browser handoff mismatch")


def present(obj):
    if isinstance(obj, dict):
        return {k: present(v) for k, v in obj.items() if v is not None}
    if isinstance(obj, list):
        return [present(v) for v in obj]
    return obj


def verified_config(state, inventory, *, published, rollback):
    # Validate the complete host, disk, firewall and build identity with the
    # existing reader. Only remove a verified browser entry on a private copy.
    baseline = copy.deepcopy(state)
    resources = baseline["values"]["root_module"]["resources"]
    row, = [r for r in resources if r["mode"] == "managed" and r["type"] == CONFIG]
    original = copy.deepcopy(row["values"])
    check(original["tunnel_id"] == inventory["tunnel_id"])
    check(original["account_id"] == inventory["account_id"])
    ingress = row["values"]["config"]["ingress"]
    check(len(ingress) == (3 if published else 2))
    if published:
        # OpenTofu omits already-read data sources from planned_values.
        # Withdrawal uses the retained approval and exact original rule,
        # even if the Access application itself cannot be read any longer.
        app = inventory["pinned_app" if rollback else "access_readback"]
        check(app["app_id"] == inventory["app_id"] and app["type"] == "self_hosted")
        check(app["account_id"] == inventory["account_id"])
        check(app["allowed_idps"] == [inventory["oidc_id"]])
        check(app["domain"] == inventory["hostname"] and app["aud"] == inventory["audience"])
        check(re.fullmatch(r"[a-z0-9-]+[.]arcforge[.]au", app["domain"]))
        check(re.fullmatch(r"[0-9a-f]{64}", app["aud"]))
        browser = ingress.pop(1)
        check(present(browser) == {
            "hostname": app["domain"], "service": "http://127.0.0.1:19379",
            "origin_request": {"access": {"required": True, "team_name": "arcforgelabs",
                                          "aud_tag": [app["aud"]]}}})
        check(browser["origin_request"]["access"]["required"] is True)
    check(present(ingress) == [{"hostname": stage["BUILD"], "service": "ssh://localhost:2222"},
                               {"service": "http_status:404"}])
    identity = stage["binding"](baseline)
    check(identity["server"] == inventory["server"] and identity["volume"] == inventory["volume"])
    check(identity["token_id"] == inventory["token_id"])
    return original


def review(plan, inventory, *, rollback=False):
    check(not plan.get("resource_drift") and not plan.get("deferred_changes"))
    check(plan.get("errored") is False and plan.get("applyable", True) is True)
    check(all(v["actions"] == ["no-op"] for v in plan["output_changes"].values()))
    check(plan.get("complete", True) is True)
    check(plan["checks"] and all(c["status"] == "pass" and
          all(i["status"] == "pass" for i in c.get("instances", [])) for c in plan["checks"]))

    def managed(values):
        resources = values["root_module"]["resources"]
        check(len(resources) == 10)
        result = {}
        for entry in resources:
            address = entry["type"] + ".staff_stage[" + json.dumps(entry["index"]) + "]"
            check(entry["mode"] == "managed" and entry["address"] == address and address not in result)
            result[address] = entry["values"]
        return result

    old = managed(plan["prior_state"]["values"])
    new = managed(plan["planned_values"])
    check(old.keys() == new.keys() and len(plan["resource_changes"]) == len(old))
    seen = set()
    for item in plan["resource_changes"]:
        addr = item["address"]
        check(addr in old and addr not in seen and item["mode"] == "managed")
        seen.add(addr)
        check(all(k not in item for k in ("previous_address", "deposed")))
        delta = item["change"]
        check("importing" not in delta and "generated_config" not in delta)
        check(delta["before"] == old[addr] and delta["after"] == new[addr])
        if addr != ADDRESS:
            check(delta["actions"] == ["no-op"] and old[addr] == new[addr])
    row, = [r for r in plan["resource_changes"] if r["address"] == ADDRESS]
    change = row["change"]
    check(change["actions"] == ["update"] and not change.get("replace_paths"))
    before = verified_config(plan["prior_state"], inventory, published=rollback, rollback=rollback)
    after = verified_config({"values": plan["planned_values"]}, inventory, published=not rollback, rollback=rollback)
    check(before == change["before"] and after == change["after"])
    # Refuse unknown fields even when the provider might fill them harmlessly.
    def known(value):
        if isinstance(value, dict):
            return all(map(known, value.values()))
        if isinstance(value, list):
            return all(map(known, value))
        return value is False
    check(known(change["after_unknown"]))
    (before if rollback else after)["config"]["ingress"].pop(1)
    check(before == after)
