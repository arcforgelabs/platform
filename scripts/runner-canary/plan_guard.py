"""Inspect the canary saved plan and print a receipt without provider credentials."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

from writer import Refused


PROVIDER_SECRETS = ("linode_token", "tailscale_oauth_client")


def check(plan, *, slot, label, region, size, support):
    if not re.fullmatch(r"b[0-9a-hjkmnp-tv-z]{5}", slot):
        raise Refused("invalid canary box slot")
    if (plan.get("errored") or plan.get("complete") is False or plan.get("deferred_changes")
            or plan.get("resource_drift")):
        raise Refused("incomplete plan, deferred changes or resource drift")
    declarations = plan["configuration"]["root_module"]["variables"]
    if any(name in plan.get("variables", {}) or declarations[name].get("ephemeral") is not True
           for name in PROVIDER_SECRETS):
        raise Refused("the saved plan does not use ephemeral provider inputs")

    box = f'module.gateway["{slot}"]'
    instance = f"{box}.module.host.linode_instance.gateway"
    if (len(set(support)) != len(support) or instance in support
            or any(not address.startswith(box + ".") for address in support)):
        raise Refused("support changes must be unique and inside the canary box")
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
            "label": label, "region": region, "type": size,
        }.items()):
            raise Refused("the planned Linode identity differs from the reviewed box")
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
    for option in ("slot", "label", "region", "size"):
        parser.add_argument(f"--{option}", required=True)
    parser.add_argument("--support", action="append", default=[])
    args = parser.parse_args()
    try:
        saved = args.plan.resolve(strict=True)
        original = digest(saved)
        result = subprocess.run(
            ["/usr/bin/tofu", "show", "-json", str(saved)], cwd=saved.parent,
            capture_output=True, timeout=60, check=True,
        )
        proof = check(json.loads(result.stdout), slot=args.slot, label=args.label, region=args.region,
                      size=args.size, support=args.support)
        if digest(saved) != original:
            raise Refused("the saved plan changed during inspection")
    except Refused as exc:
        raise SystemExit(f"Canary plan refused: {exc}") from None
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        raise SystemExit("Canary plan could not be verified") from None
    print(json.dumps(proof | {"plan_sha256": original}))


if __name__ == "__main__":
    main()
