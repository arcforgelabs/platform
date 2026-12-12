"""Inspect the canary saved plan and print a receipt without provider credentials."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

from writer import Refused


PROVIDER_SECRETS = ("linode_token", "tailscale_oauth_client")


def check(plan, *, account, slot, label, region, size, public_key, support):
    if not re.fullmatch(r"b[0-9a-hjkmnp-tv-z]{5}", slot) or not re.fullmatch(r"c[0-9a-hjkmnp-tv-z]{5}", account):
        raise Refused("invalid canary box slot or account")
    if (plan.get("errored") or plan.get("complete") is False or plan.get("deferred_changes")
            or plan.get("resource_drift")):
        raise Refused("incomplete plan, deferred changes or resource drift")
    declarations = plan["configuration"]["root_module"]["variables"]
    if any(name in plan.get("variables", {}) or declarations[name].get("ephemeral") is not True
           for name in PROVIDER_SECRETS):
        raise Refused("the saved plan does not use ephemeral provider inputs")
    if plan["variables"]["runner_canary_access"]["value"] != {"account": account, "slot": slot}:
        raise Refused("the saved plan does not select the reviewed canary access scope")

    box = f'module.gateway["{slot}"]'
    instance = f"{box}.module.host.linode_instance.gateway"
    access_token = f"{box}.cloudflare_zero_trust_access_service_token.runner_canary[0]"
    if (len(set(support)) != len(support) or instance in support or access_token not in support
            or any(not address.startswith(box + ".") for address in support)):
        raise Refused("support changes need the dedicated token and must stay in the canary box")
    expected = set(support) | {instance}
    creates = set()
    changes = plan["resource_changes"]
    for row in changes:
        address, data = row["address"], row["change"]
        actions = data["actions"]
        if row.get("previous_address") or data.get("importing") is not None:
            raise Refused("state move or import in canary plan")
        if actions == ["no-op"] or (row["mode"] == "data" and actions == ["read"]):
            continue
        if (row["mode"] != "managed" or actions != ["create"] or address not in expected or address in creates
                or (row["type"] == "linode_instance") != (address == instance)):
            raise Refused("the plan includes an unapproved resource or action")
        if address == instance and any(data["after"].get(name) != value for name, value in {
            "label": label, "region": region, "type": size, "authorized_keys": [public_key],
        }.items()):
            raise Refused("the planned Linode or SSH key differs from the reviewed box")
        if address == access_token and (data["after"].get("name") != f"Arc Forge runner canary {slot}"
                                        or data["after"].get("duration") != "24h"):
            raise Refused("the canary Access token name or lifetime differs from the reviewed plan")
        creates.add(address)
    if creates != expected:
        raise Refused("the plan is missing an approved create")
    encoded = json.dumps(changes, sort_keys=True, separators=(",", ":")).encode()
    return {"slot": slot, "creates": sorted(creates), "resource_changes_sha256": hashlib.sha256(encoded).hexdigest()}


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    for option in ("account", "slot", "label", "region", "size"):
        parser.add_argument(f"--{option}", required=True)
    parser.add_argument("--public-key", required=True, type=Path)
    parser.add_argument("--support", action="append", default=[])
    args = parser.parse_args()
    try:
        saved = args.plan.resolve(strict=True)
        original = digest(saved)
        result = subprocess.run(
            ["/usr/bin/tofu", "show", "-json", str(saved)], cwd=saved.parent,
            capture_output=True, timeout=60, check=True,
        )
        proof = check(json.loads(result.stdout), account=args.account, slot=args.slot, label=args.label,
                      region=args.region, size=args.size, public_key=args.public_key.read_text().strip(),
                      support=args.support)
        if digest(saved) != original:
            raise Refused("the saved plan changed during inspection")
    except Refused as exc:
        raise SystemExit(f"Canary plan refused: {exc}") from None
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        raise SystemExit("Canary plan could not be verified") from None
    print(json.dumps(proof | {"plan_sha256": original}))


if __name__ == "__main__":
    main()
