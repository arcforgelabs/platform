"""Private #814 plan inspection only. No gateway command or apply capability."""
from pathlib import Path
import re
import runpy
from uuid import UUID

route = runpy.run_path(str(Path(__file__).with_name("console_route.py")))
policy = route["POLICY"]
canonical, require, Refused = (route[k] for k in ("canonical", "require", "Refused"))
STORE = "cloudflare_d1_database.dev_credit[0]"
OUTPUT = "dev_credit_store_id"


def compare(plan, phase, *, baseline, artifacts, order, buyer, box, database=None):
    """Pin an independently read, disconnected baseline for all three phases."""
    try:
        require(phase in ("store", "connect", "disconnect") and (database is None) == (phase == "store"),
                "invalid phase")
        ids = [buyer, order] + ([] if database is None else [database])
        require(all(str(UUID(s)) == s and UUID(s).int for s in ids)
                and UUID(order).version == 4 and len(set(ids)) == len(ids)
                and re.fullmatch("b[0-9a-hjkmnp-tv-z]{5}", box), "invalid scope")
        require(plan["applyable"] is True and not plan.get("resource_drift") and plan["checks"]
                and all(c["status"] == "pass" for c in plan["checks"]), "incomplete plan")
        (inventory, _, listing, _, _), _ = policy["console_listing_plan"](plan)
        require(all(r["name"] != box or (phase == "disconnect" and r.get("account") == "chqdyg")
                    for r in inventory), "box already listed")
        rows = {r["address"]: r for r in plan["resource_changes"]}
        worker, db, kv = (route[k] for k in ("WORKER", "DB", "KV"))
        target = STORE if phase == "store" else worker
        require(all(rows[k]["mode"] == "managed" for k in (worker, db, kv, STORE))
                and all(route["unchanged"](r["change"]) for k, r in rows.items() if k != target)
                and not rows[target]["change"].get("replace_paths"), "unexpected effect")
        store = rows[STORE]["change"]
        s = store["after"]
        require(s["account_id"] == route["ACCOUNT"] and s["name"] == "dev-credit-" + order
                and s["primary_location_hint"] == "oc" and s["read_replication"] == {"mode": "disabled"},
                "store mismatch")
        outputs = plan["output_changes"]
        require(all(route["unchanged"](v) for k, v in outputs.items() if k != OUTPUT), "output change")
        if phase == "store":
            out = outputs[OUTPUT]
            require(store["actions"] == ["create"] and store["before"] is None
                    and store["after_unknown"]["id"] is True and s.get("id") is None
                    and all(not policy["profile_unknown"](v) for k, v in store["after_unknown"].items()
                            if k not in ("id", "uuid", "created_at", "version", "num_tables", "file_size", "region"))
                    and all(v is None for k, v in s.items() if k not in
                            ("account_id", "name", "primary_location_hint", "read_replication"))
                    and out["actions"] == ["create"] and out.get("before") is None
                    and out.get("after") is None and out["after_unknown"] is True, "unexpected store creation")
        else:
            require(s["id"] == database and route["unchanged"](outputs[OUTPUT])
                    and outputs[OUTPUT]["after"] == database, "store receipt mismatch")
        bindings = {b["name"]: b for b in baseline}
        if phase != "disconnect":
            require(bindings.get("CONSOLE_WRITE_FREEZE", {}).get("text") != "true", "writes frozen")
        checkout = rows[db]["change"]["after"]
        require(len(bindings) == len(baseline) and not any(k.startswith(
                ("CONSOLE_PG", "DEV_CREDIT", "PAYG_", "TARGET2", "SANDBOX_", "BILLING_", "CREDIT", "METRONOME_"))
                for k in bindings) and checkout["account_id"] == route["ACCOUNT"]
                and checkout["name"] == "arcforge-console-orders" and checkout["id"]
                and bindings["CHECKOUT_DB"]["type"] == "d1" and bindings["CHECKOUT_DB"]["id"] == checkout["id"]
                and bindings["CLAWS"]["type"] == "kv_namespace"
                and bindings["CLAWS"]["namespace_id"] == listing["namespace_id"]
                and (database is None or all(b.get("id") != database for b in baseline)), "baseline mismatch")
        body = rows[worker]["change"]
        for side in ("before", "after"):
            value = body[side]
            require(value["account_id"] == route["ACCOUNT"] and value["script_name"] == "arcforge-console"
                    and value["content_file"] == "bundle/dist-worker/index.js"
                    and value["content_sha256"] == artifacts.worker and value["assets"]["directory"] == "bundle/dist"
                    and value["assets"]["asset_manifest_sha256"] == artifacts.ui, "release mismatch")
        if phase == "store":
            require(canonical(body["before"]["bindings"]) == canonical(baseline), "baseline mismatch")
            return
        require(body["actions"] == ["update"], "unexpected action")
        off, on = ("before", "after") if phase == "connect" else ("after", "before")
        require(canonical(body[off]["bindings"]) == canonical(baseline), "disconnected mismatch")
        expected = {
            "DEV_CREDIT_DB": dict(type="d1", id=database),
            "DEV_CREDIT_SETTINGS": dict(type="plain_text", text=canonical(dict(
                account_id="chqdyg", buyer_uid=buyer, order_id=order, box_id=box,
                backup_hourly_e8=None)).decode()),
        }
        remaining = []
        for b in body[on]["bindings"]:
            name = b["name"]
            if name in expected:
                require({k: v for k, v in b.items() if k != "name" and v is not None} == expected.pop(name),
                        "binding mismatch")
            else:
                remaining.append(b)
        require(not expected and canonical(remaining) == canonical(baseline), "unexpected bindings")
        # Check every other Worker field and the original unknown mask.
        projected = dict(body, **{on: dict(body[on], bindings=remaining)})
        policy["console_artifact_fields"](projected, plan["configuration"], expected_hash=artifacts.worker)
        require(not any(policy["profile_unknown"](body.get("after_unknown", {}).get(k, False))
                        for k in ("assets", "content_sha256", "bindings")), "unknown values")
    except (policy["Refused"], ValueError, KeyError, IndexError, TypeError, AttributeError, RecursionError):
        raise Refused("dev wallet plan refused") from None
