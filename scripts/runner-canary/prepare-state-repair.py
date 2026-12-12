"""Prepare a private state correction for review. This command never pushes state."""
import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
from uuid import UUID

from recovery import match
from writer import Refused


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def single(rows, reason):
    if len(rows) != 1:
        raise Refused(reason)
    return rows[0]


def prepare(state, plan, lookup, firewalls, dropped, *, slot, effect, lineage, serial, changes_sha256):
    if not re.fullmatch(r"b[0-9a-hjkmnp-tv-z]{5}", slot):
        raise Refused("invalid admitted box slot")
    if state["serial"] != serial or state["version"] != 4 or UUID(state["lineage"]) != lineage:
        raise Refused("state serial or lineage differs from the reviewed snapshot")
    if hashlib.sha256(encoded(plan["resource_changes"])).hexdigest() != changes_sha256:
        raise Refused("the resource changes differ from the approved plan")
    module = f'module.gateway["{slot}"].module.host'
    instance_address = module + ".linode_instance.gateway"
    firewall_address = module + ".linode_firewall.gateway"
    planned = single(
        [row for row in plan["resource_changes"]
         if row["address"] == instance_address and row["change"]["actions"] == ["create"]],
        "the approved plan does not create exactly the admitted Linode",
    )["change"]["after"]
    firewall = single(
        [row for row in plan["resource_changes"]
         if row["address"] == firewall_address and row["change"]["actions"] == ["create"]],
        "the approved plan does not create exactly the admitted firewall",
    )["change"]["after"]
    expected = {key: planned[key] for key in ("label", "region", "type")}
    observation = match(lookup, state, expected=expected, slot=slot, lineage=lineage)
    if observation is None or dropped != {"effect": str(effect), "provider_id": observation.provider_id}:
        raise Refused("provider, state and the reply-drop receipt do not identify the same box")

    candidate = deepcopy(state)

    def attributes(kind):
        resource = single(
            [row for row in candidate["resources"] if row.get("module") == module and row["mode"] == "managed"
             and row["type"] == kind and row["name"] == "gateway"], f"ambiguous {kind} in state",
        )
        instance = single(resource["instances"], f"ambiguous {kind} instances in state")
        if instance.get("index_key") is not None or instance.get("status") or instance.get("deposed"):
            raise Refused(f"state entry for {kind} is not healthy")
        return instance["attributes"]

    saved_firewall = attributes("linode_firewall")
    if firewalls["page"] != 1 or firewalls["pages"] != 1 or firewalls["results"] != 1:
        raise Refused("the original Linode must have exactly one attached firewall")
    attached = single(firewalls["data"], "the attached firewall result is incomplete")
    if (type(attached["id"]) is not int or attached["id"] <= 0
            or str(attached["id"]) != str(saved_firewall["id"])
            or attached.get("label") != saved_firewall.get("label")
            or attached.get("label") != firewall["label"]):
        raise Refused("the attached firewall differs from the approved firewall")

    values = attributes("linode_instance")
    corrected = {"firewall_id": attached["id"]}
    for option, kind in (("migration_type", str), ("resize_disk", bool)):
        if type(planned.get(option)) is not kind:
            raise Refused(f"approved plan does not specify {option}")
        corrected[option] = planned[option]
    changed = []
    for key, value in corrected.items():
        before = values.get(key)
        if before == value:
            continue
        if before is not None and (key, before) not in (("firewall_id", 0), ("migration_type", ""), ("resize_disk", False)):
            raise Refused(f"an existing {key} differs from the approved value")
        values[key] = value
        changed.append(key)
    if not changed:
        raise Refused("the snapshot does not need this correction")
    candidate["serial"] += 1
    return candidate, {
        "state_address": instance_address, "state_lineage": str(lineage), "previous_serial": serial,
        "candidate_serial": candidate["serial"], "provider_id": observation.provider_id,
        "firewall_id": attached["id"], "fields": sorted(changed),
        "candidate_sha256": hashlib.sha256(encoded(candidate)).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("state", "plan", "provider_lookup", "attached_firewalls", "drop_receipt", "candidate"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--slot", required=True)
    parser.add_argument("--effect", required=True, type=UUID)
    parser.add_argument("--lineage", required=True, type=UUID)
    parser.add_argument("--serial", required=True, type=int)
    parser.add_argument("--changes-sha256", required=True)
    args = parser.parse_args()
    try:
        inputs = [json.loads(path.read_bytes()) for path in (
            args.state, args.plan, args.provider_lookup, args.attached_firewalls, args.drop_receipt,
        )]
        candidate, receipt = prepare(*inputs, slot=args.slot, effect=args.effect, lineage=args.lineage,
                                     serial=args.serial, changes_sha256=args.changes_sha256)
        with os.fdopen(os.open(args.candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
            stream.write(encoded(candidate))
    except (OSError, ValueError, TypeError, KeyError, Refused):
        raise SystemExit("State correction refused. Check the approved inputs and private output path.") from None
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
