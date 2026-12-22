"""One separately approved saved-plan operation. No dispatch or release by default.

The trusted caller owns an isolated workspace, the exclusive lock, fresh
provider credentials, authenticated approval, durable once-only reservation
and independent provider readback. No job receives the install owner's keys.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from uuid import UUID

from plan_guard import PROVIDER_SECRETS
from recovery import managed_addresses, match
from staff_approval import verify_plan_receipt
from service import LINODE_INPUT, TAILSCALE_INPUT, PROVIDER_ENV
from writer import PLAN_INPUTS, Refused, backend_fingerprint, configuration_fingerprint, require_pilot_access


def require(ok):
    if not ok:
        raise Refused("Pilot removal held. Reconcile before proceeding.")


def digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def identity(value):
    require((type(value) is int and value > 0) or (type(value) is str and value.strip() == value
            and value not in ("", "0") and len(value) < 512))
    return str(value)


def footprint(created, observed, state, plan):
    """All inputs are private. Only return the digest of the identity manifest."""
    grant, account, slot = (created[k] for k in ("grant", "account", "slot"))
    require_pilot_access(plan["variables"]["runner_canary_access"]["value"], account, slot, grant)
    for key in PROVIDER_SECRETS:
        require(key not in plan["variables"] and
                plan["configuration"]["root_module"]["variables"][key]["ephemeral"] is True)
    require(plan["variables"].get("vultr_api_key", {}).get("value") in (None, "unset"))
    root = f'module.gateway["{slot}"].'
    box = root + "module.host.linode_instance.gateway"
    token = root + "cloudflare_zero_trust_access_service_token.runner_canary[0]"
    verify_plan_receipt(created, observed["staff_request"])
    addresses = set(created["creates"])
    require(created["creates"] == sorted(addresses) and {box, token} <= addresses
            and all(a.startswith(root) for a in addresses))
    row = observed["admission"]
    require(row["grant_id"] == grant and row["account_id"] == account and row["slot"] == slot
            and row["plan_sha256"] == created["plan_sha256"]
            and row["effect_id"] == observed["staff_request"]["effect"] == observed["effect"] and UUID(row["effect_id"]).int
            and str(UUID(row["effect_id"])) == row["effect_id"]
            and row["create_exited"] is True and type(row["intent_generation"]) is int
            and type(row["completion_generation"]) is int and row["holder"] == row["runner_b"]
            and 0 < row["intent_generation"] < row["completion_generation"] == row["generation"]
            and type(row["provider_receipt_id"]) is int and type(row["provider_id"]) is int
            and row["provider_receipt_id"] == row["provider_id"] == observed["provider_id"]
            and row["expected_state_lineage"] == row["state_lineage"] == created["state_lineage"])
    require(observed["create_receipt"] == digest(created) and observed["status"] == "completed"
            and observed["retired"] is True and observed["grant"] == grant
            and type(observed["provider_id"]) is int and observed["provider_id"] > 0
            and observed["state_lineage"] == created["state_lineage"] == state["lineage"]
            and UUID(state["lineage"]).int and state["version"] == 4
            and type(state["serial"]) is int and state["serial"] > 0
            and observed["serial"] == state["serial"] and observed["state_digest"] == digest(state)
            and managed_addresses(state) == addresses)
    ids = {a: identity(v) for a,v in observed["ids"].items()}
    require(set(ids) == addresses and ids[box] == str(observed["provider_id"]))
    expected = {"label": created["linode_label"], "region": created["linode_region"], "type": created["linode_size"]}
    found = match(observed["lookup"], state, expected=expected, slot=slot, lineage=UUID(state["lineage"]))
    require(found and found.provider_id == observed["provider_id"])

    def check_token(attrs):
        require(attrs["name"] == f"Arc Forge runner canary {slot}" and attrs["duration"] == "24h")

    for resource in state["resources"]:
        if resource["mode"] == "data":
            continue
        require(resource["mode"] == "managed")
        for item in resource["instances"]:
            address = ".".join([resource["module"], resource["type"], resource["name"]])
            if item.get("index_key") is not None:
                address += "[" + json.dumps(item["index_key"], ensure_ascii=False) + "]"
            require(ids[address] == identity(item["attributes"]["id"]))
            if address == token:
                check_token(item["attributes"])
    require(plan.get("errored") is not True and plan.get("complete", True) is True
            and plan.get("applyable", True) is True and not plan.get("deferred_changes")
            and not plan.get("resource_drift") and not plan.get("action_invocations"))
    seen = set()
    for row in plan["resource_changes"]:
        address, change = row["address"], row["change"]
        require("previous_address" not in row and "deposed" not in row
                and change.get("importing") is None and not change.get("generated_config"))
        if row["mode"] == "data" and change["actions"] in (["read"], ["no-op"]):
            continue
        require(row["mode"] == "managed" and address in addresses and address not in seen
                and row["type"] != "cloudflare_r2_bucket"
                and (row["type"] == "linode_instance") == (address == box)
                and change["actions"] == ["delete"] and change.get("after") is None
                and identity(change["before"]["id"]) == ids[address])
        if address == box:
            require(all(change["before"][k] == v for k, v in expected.items()))
        if address == token:
            require(row["type"] == "cloudflare_zero_trust_access_service_token")
            check_token(change["before"])
        seen.add(address)
    require(seen == addresses)
    return digest([created, observed, plan["resource_changes"]])


def run(created, observed, removal, *, workspace, tofu, saved, read_env, write_env,
        authorize, reserve, observe, retired, confirm_absent):
    """No plan generation. Each callback is supplied by the trusted owner, never the workflow."""
    reserved = False
    try:
        require(workspace.is_absolute() and (tofu == Path("/usr/bin/tofu") or (
            tofu == saved.parent / "tofu" and workspace == saved.parent / "checkout/tofu/customers"
            and tofu.is_file() and not tofu.is_symlink() and saved.parent.resolve() == saved.parent
            and saved.parent.stat().st_uid == os.geteuid() and not saved.parent.stat().st_mode & 0o077)))
        approval = digest(removal)
        deadline = removal["expires"]
        once = digest(["remove", created["grant"], observed["effect"]])
        inputs = digest([created, observed, removal, read_env, write_env])
        retirement = digest([observed["effect"], observed["run"], observed["delegation"],
                             observed["admission"], observed["state_digest"]])
        require(removal["operation"] == "remove" and removal["grant"] == created["grant"]
                and removal["observed"] == digest(observed)
                and type(removal["expires"]) is int and time.time() < removal["expires"] <= time.time()+300
                and re.fullmatch("[1-9][0-9]{0,19}", removal["run"]) and
                re.fullmatch("[1-9][0-9]{0,19}", observed["run"]) and removal["run"] != observed["run"]
                and removal["delegation"] == observed["delegation"]
                and re.fullmatch("[0-9a-f]{64}", removal["delegation"])
                and authorize(approval) is True)
        credentials = PROVIDER_ENV | {LINODE_INPUT, TAILSCALE_INPUT}
        require(all(read_env[k] and write_env[k] and read_env[k] != write_env[k] for k in credentials))
        common = {"PATH", "HOME", "TF_WORKSPACE", "AWS_EC2_METADATA_DISABLED", "TF_IN_AUTOMATION"}
        require({k:v for k,v in read_env.items() if k not in credentials}
                == {k:v for k,v in write_env.items() if k not in credentials})
        for env in (read_env, write_env):
            require(set(env) <= credentials | common | (PLAN_INPUTS - {"TF_VAR_customers_dir"})
                    and env["HOME"] == str(workspace) and env["TF_IN_AUTOMATION"] == "1"
                    and env["PATH"] == "/usr/bin:/bin" and env["AWS_EC2_METADATA_DISABLED"] == "true")
            require_pilot_access(json.loads(env["TF_VAR_runner_canary_access"]),
                                 created["account"], created["slot"], created["grant"])
            require(env["TF_WORKSPACE"] == "box-" + created["slot"]
                    and backend_fingerprint(workspace, created["state_endpoint"], created["slot"], env)
                    == created["backend_sha256"]
                    and configuration_fingerprint(workspace, env) == created["configuration_sha256"])
        payload = saved.read_bytes()
        require(sha256(payload).hexdigest() == removal["plan_sha256"] != created["plan_sha256"])
        with tempfile.TemporaryDirectory() as directory:
            checked = Path(directory) / "reviewed.tfplan"
            checked.write_bytes(payload)
            os.chmod(checked, 0o400)
            result = subprocess.run([tofu,"show","-json",str(checked)], cwd=workspace, env=read_env,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, check=True, timeout=60)
            plan = json.loads(result.stdout)

            def validate():
                live, state = observe()
                require(digest(live) == digest(observed)
                        and footprint(created, live, state, plan) == removal["footprint"]
                        and retired(retirement) is True and authorize(approval) is True)
                require(digest([created, observed, removal, read_env, write_env]) == inputs
                        and backend_fingerprint(workspace, created["state_endpoint"], created["slot"], write_env)
                        == created["backend_sha256"]
                        and configuration_fingerprint(workspace, write_env) == created["configuration_sha256"]
                        and checked.read_bytes() == payload and time.time() < deadline)

            validate()
            reserved = True
            require(reserve(once, approval) is True)
            validate()
            subprocess.run([tofu,"apply","-input=false","-no-color",str(checked)], cwd=workspace,
                           env=write_env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, check=True, timeout=600)
            require(confirm_absent(approval) is True)
        return "removed"
    except Exception:
        return "reconcile" if reserved else "hold"
