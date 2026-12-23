"""Private restore plan verifier. Disabled until independently provisioned."""
from datetime import datetime, timezone
from hashlib import sha256
import json
import re
import time

# These pins and the isolated saved-plan reader are controlled by installation.
# No parameters from a ticket, checkout, CLI or workflow may select them.
SOURCE = DIGEST = READER = None
STACK = "tofu/writer-restore"
JOIN = "tailscale_tailnet_key.join"
FW = "linode_firewall.restore"
BOX = "linode_instance.restore"
KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAINn2tauGC4/Uxg7nPcSPV0wyREbEmwzV67xhJlGwxYUZ discarded"
FIXED = {
    JOIN: dict(reusable=False, ephemeral=False, preauthorized=True, expiry=3600,
               tags=["tag:writer-restore"], description="writer restore first boot", recreate_if_invalid="never"),
    FW: dict(label="prod-writer-restore-fw", inbound_policy="DROP", outbound_policy="ACCEPT"),
    BOX: dict(label="prod-writer-restore", region="ap-southeast", type="g6-nanode-1",
              image="linode/ubuntu26.04", tags=["platform", "prod", "writer-restore"],
              backups_enabled=False, swap_size=0, authorized_keys=[KEY]),
}
# Only explicitly reviewed provider output fields may remain unknown.
COMPUTED = {
    JOIN: {"id", "key", "created_at", "expires_at", "invalid"},
    FW: {"id", "status", "devices", "inbound_policy_hash", "outbound_policy_hash",
         "inbound_rules_version", "outbound_rules_version", "inbound_rules_hash", "outbound_rules_hash"},
    BOX: {"id", "status", "created", "updated", "host_uuid", "ipv4", "ipv6", "ip_address",
          "specs", "alerts", "backups", "disk", "config", "boot_config_label", "watchdog_enabled",
          "disk_encryption", "interface_generation", "maintenance_policy", "capabilities"},
}
DEFAULTS = {
    JOIN: {},
    FW: dict(inbound=[], outbound=[], linodes=[], nodebalancers=[], tags=[], disabled=False),
    BOX: dict(resize_disk=True, migration_type="warm", private_ip=False, authorized_users=[],
              interface=[], booted=True, placement_group_externally_managed=False),
}
EMPTY = {
    JOIN: set(),
    FW: set(),
    BOX: {"root_pass", "stackscript_id", "stackscript_data", "group", "placement_group", "placement_group_id",
          "backup_id", "ipv4_ranges", "firewall_id", "dedicated_cpu", "interface", "linode_interface"},
}
HOST = "fdc03af65091401927c0557d895df743.r2.cloudflarestorage.com"
PREFIX = "/arcforge-platform-tfstate-writer-restore/boot/"


def require(value):
    if not value:
        raise ValueError


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def unique(pairs):
    result = dict(pairs)
    require(len(pairs) == len(result))
    return result


def rows(items):
    require(type(items) is list and len(items) == 3)
    table = {item["address"]: item for item in items}
    require(set(table) == set(FIXED))
    for address, item in table.items():
        kind, name = address.split(".")
        require(item["type"] == kind and item["name"] == name and item["mode"] == "managed"
                and not set(item).intersection({"module_address", "index", "previous_address",
                                                "deposed", "action_reason", "provisioners"}))
    return table


def values(address, after, unknown, planned):
    fixed = FIXED[address]
    for key, expected in fixed.items():
        value = after[key]
        if key == "tags":
            require(type(value) is list)
            value = sorted(value)
        require(encode(value) == encode(expected))
    for key, value in after.items():
        if key in fixed:
            continue
        if key in DEFAULTS[address]:
            require(value is None or encode(value) == encode(DEFAULTS[address][key]))
        elif address == BOX and key == "metadata":
            require(value in ([{}], [{"user_data": None}]))
        else:
            require(key in COMPUTED[address] | EMPTY[address] and value is None)
    require(unknown["id"] is True)
    if address == BOX:
        require(unknown["firewall_id"] is True and unknown["metadata"] == [{"user_data": True}]
                and encode(unknown["metadata"]) == encode([{"user_data": True}])
                and "metadata" in after)
    if address == JOIN:
        require(unknown["key"] is True)
    for key, value in unknown.items():
        if key in COMPUTED[address]:
            require(value is True and after.get(key) is None)
        elif address == BOX and key in ("firewall_id", "metadata"):
            continue
        else:
            require(key in after and (value is False or value == [] or
                    (type(value) is list and all(item is False for item in value))))
    # OpenTofu omits unknowns from planned_values and retains nulls in after.
    require(encode({k:v for k,v in planned.items() if v is not None}) ==
            encode({k:v for k,v in after.items() if v is not None}))
    require(set(planned) <= set(after) | set(unknown))


def validate(doc, ticket):
    require(doc["terraform_version"] == "1.13.1" and doc["format_version"] in ("1.2", "1.3")
            and doc.get("complete", True) is True and doc.get("applyable", True) is True
            and doc.get("errored", False) is False)
    for key in ("resource_drift", "deferred_changes", "output_changes", "action_invocations", "imports"):
        require(not doc.get(key))
    prior = doc.get("prior_state", {}).get("values", {})
    require(not prior.get("root_module") and not prior.get("outputs"))
    require(set(doc["variables"]) == {"boot_ticket", "linode_token", "state_passphrase"}
            and encode(doc["variables"]["boot_ticket"]) == encode(dict(value=ticket)))
    for key, size in (("linode_token", 1), ("state_passphrase", 32)):
        value = doc["variables"][key]["value"]
        require(type(value) is str and len(value) >= size)
    root = doc["configuration"]["root_module"]
    planned = doc["planned_values"]
    require(not root.get("module_calls") and not root.get("outputs") and not planned.get("outputs")
            and not planned["root_module"].get("child_modules"))
    require(set(root["variables"]) == set(doc["variables"])
            and all(decl["sensitive"] is True for decl in root["variables"].values()))
    configs = doc["configuration"]["provider_config"]
    require(set(configs) == {"linode", "tailscale"})
    for vendor, config in configs.items():
        require(config["name"] == vendor and config["full_name"] == "registry.opentofu.org/" + vendor + "/" + vendor
                and not config.get("alias") and not config.get("module_address"))
    require(configs["tailscale"]["expressions"] == {"tailnet": {"constant_value": "-"}}
            and configs["linode"]["expressions"] == {"token": {"references": ["var.linode_token"]}})
    conf = rows(root["resources"])
    plans = rows(planned["root_module"]["resources"])
    changes = rows(doc["resource_changes"])
    for address, item in changes.items():
        vendor = "tailscale" if address == JOIN else "linode"
        provider = "registry.opentofu.org/" + vendor + "/" + vendor
        require(item["provider_name"] == plans[address]["provider_name"] == provider
                and conf[address]["provider_config_key"] == vendor)
        expressions = conf[address]["expressions"]
        require(set(expressions) == set(FIXED[address]) | ({"firewall_id", "metadata"} if address == BOX else set()))
        for key, expected in FIXED[address].items():
            if key == "tags" and address == BOX:
                expected = ["prod", "writer-restore", "platform"]
            require(encode(expressions[key]) == encode(dict(constant_value=expected)))
        change = item["change"]
        require(change["actions"] == ["create"] and change["before"] is None and
                set(change) <= {"actions", "before", "after", "after_unknown", "before_sensitive", "after_sensitive"})
        values(address, change["after"], change["after_unknown"], plans[address]["values"])
    expressions = conf[BOX]["expressions"]
    require(set(expressions["firewall_id"]) == {"references"})
    refs = set(expressions["firewall_id"]["references"])
    require(FW+".id" in refs and refs <= {FW, FW+".id"})
    metadata, = expressions["metadata"]
    require(set(metadata) == {"user_data"} and set(metadata["user_data"]) == {"references"} and
            set(metadata["user_data"]["references"]) == {"path.module", "local.recovery_inputs"})
    for check in doc.get("checks", []):
        require(check["status"] in ("pass", "unknown")
                and all(i["status"] in ("pass", "unknown") for i in check.get("instances", [])))


def _review(attempt, ticket, saved):
    source, bundle, reader = SOURCE, DIGEST, READER

    def installed():
        require(READER is reader and SOURCE == source and DIGEST == bundle)

    require(type(source) is str and type(bundle) is str)
    require(reader is not None and type(saved) is bytes and 0 < len(saved) <= 64*1024*1024
            and attempt.source == source and re.fullmatch("[a-f0-9]{40}", source)
            and attempt.digest == bundle == ticket["digest"] and re.fullmatch("[a-f0-9]{64}", bundle)
            and re.fullmatch("[a-f0-9]{64}", attempt.nonce) and attempt.host == HOST
            and attempt.path == PREFIX + bundle + ".json")
    require(set(ticket) == {"digest", "issued", "signature", "key_id", "session_token"}
            and re.fullmatch("[0-9a-f]{64}", ticket["signature"])
            and re.fullmatch("[A-Za-z0-9_-]{16,128}", ticket["key_id"])
            and re.fullmatch("[A-Za-z0-9._~+/=-]{16,2048}", ticket["session_token"]))
    issued = datetime.strptime(ticket["issued"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    require(0 <= time.time() - issued.timestamp() < 300)
    binding = sha256(encode(dict(source=source, bundle=bundle, nonce=attempt.nonce))).hexdigest()
    # Trusted private reader independently proves the encrypted saved bytes,
    # checkout, default backend, refresh and exclusive current staging attempt.
    digest = sha256(saved).hexdigest()
    require(reader.current(source, bundle, binding, digest) is True)
    installed()
    raw = reader.show(saved)
    installed()
    require(type(raw) is bytes and 0 < len(raw) <= 16*1024*1024)
    validate(json.loads(raw, object_pairs_hook=unique), ticket)
    installed()
    require(reader.current(source, bundle, binding, digest) is True
            and 0 <= time.time() - issued.timestamp() < 300)
    installed()
    receipt = dict(source=source, bundle=bundle, attempt=binding, saved_plan_sha256=digest,
                stack=STACK, workspace="default", creates=sorted(FIXED), updates=0, destroys=0,
                host=FIXED[BOX]["label"], region=FIXED[BOX]["region"], size=FIXED[BOX]["type"],
                image=FIXED[BOX]["image"], backups=False, ingress="DROP", join_tag="tag:writer-restore")
    installed()
    return receipt


def review(attempt, ticket, saved):
    """Return only a public receipt. This never approves, applies or returns True."""
    try:
        return _review(attempt, ticket, saved)
    except (Exception, SystemExit):
        pass
    raise RuntimeError("Private recovery plan refused")
