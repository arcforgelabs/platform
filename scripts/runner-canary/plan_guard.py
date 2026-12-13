"""Inspect the canary saved plan and print a receipt without provider credentials."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from uuid import UUID

from writer import Refused, backend_fingerprint, configuration_fingerprint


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
    if plan["variables"].get("vultr_api_key", {}).get("value") not in (None, "unset"):
        raise Refused("a Standard canary cannot carry a Vultr credential")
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
        if row["mode"] == "managed" and row["type"] == "cloudflare_r2_bucket":
            raise Refused("the disposable box plan contains a backup bucket")
        if row["mode"] == "data" and actions in (["no-op"], ["read"]):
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


def read_state(workspace):
    return subprocess.run(
        ["/usr/bin/tofu", "state", "pull"], cwd=workspace,
        capture_output=True, timeout=60, check=True,
    ).stdout


def verify_reviewed_source(workspace, expected):
    """Bind a hosted planning receipt to its clean, pinned Platform checkout."""
    if not re.fullmatch(r"[0-9a-f]{40}", expected):
        raise Refused("a full reviewed planning commit is required")

    def git(*arguments):
        return subprocess.run(
            ["/usr/bin/git", *arguments], cwd=workspace, text=True, env={"PATH": "/usr/bin:/bin"},
            capture_output=True, timeout=15, check=True,
        ).stdout.strip()

    root = Path(git("rev-parse", "--show-toplevel")).resolve()
    if (workspace != root / "tofu/customers" or git("rev-parse", "HEAD") != expected
            or git("status", "--porcelain", "--untracked-files=no")):
        raise Refused("the planning checkout does not match the reviewed source")
    overrides = {
        "tofu/customers/runner-canary-credentials_override.tf":
            "tofu/customers/runner-canary-credentials.tfoverride",
        "tofu/modules/gateway-edge/runner-canary-r2_override.tf":
            "tofu/modules/gateway-edge/runner-canary-r2.tfoverride",
    }
    for target, source in overrides.items():
        copy = root / target
        original = root / source
        if copy.is_symlink() or original.is_symlink() or copy.read_bytes() != original.read_bytes():
            raise Refused("a pilot override differs from its reviewed source")
    unexpected = git(
        "-C", str(root), "status", "--porcelain=v1", "--ignored=matching", "--untracked-files=all", "-z",
        "--", "tofu/customers", "tofu/modules", "customers",
    ).split("\0")
    for entry in filter(None, unexpected):
        path = entry[3:]
        if entry[:3] not in {"?? ", "!! "} or (
            path not in overrides and not path.startswith("tofu/customers/.terraform/")
        ):
            raise Refused("the planning checkout contains an extra input")
    if "TF_VAR_customers_dir" in os.environ:
        raise Refused("the hosted plan must use the reviewed customer inventory")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    for option in ("account", "slot", "label", "region", "size"):
        parser.add_argument(f"--{option}", required=True)
    parser.add_argument("--public-key", required=True, type=Path)
    parser.add_argument("--state-endpoint", required=True)
    parser.add_argument("--reviewed-source", help="Full pinned planning checkout commit for a hosted receipt")
    parser.add_argument("--support", action="append", default=[])
    args = parser.parse_args()
    try:
        saved = args.plan.resolve()
        workspace = Path.cwd().resolve()
        if saved.exists():
            raise Refused("the approved plan output already exists")
        if args.reviewed_source:
            verify_reviewed_source(workspace, args.reviewed_source)
        backend = backend_fingerprint(workspace, args.state_endpoint, args.slot, os.environ)
        configuration = configuration_fingerprint(workspace, os.environ)
        state = read_state(workspace)
        snapshot = json.loads(state)
        if snapshot["version"] != 4 or snapshot["resources"]:
            raise Refused("canary planning requires initialized empty state")
        lineage = str(UUID(snapshot["lineage"]))
        with tempfile.TemporaryDirectory(prefix=".canary-plan-", dir=saved.parent) as pending:
            planned = Path(pending) / "candidate"
            subprocess.run(
                ["/usr/bin/tofu", "plan", "-input=false", "-no-color", "-lock=false", f"-out={planned}"],
                cwd=workspace, capture_output=True, timeout=240, check=True,
            )
            original = digest(planned)
            result = subprocess.run(
                ["/usr/bin/tofu", "show", "-json", str(planned)], cwd=workspace,
                capture_output=True, timeout=60, check=True,
            )
            proof = check(json.loads(result.stdout), account=args.account, slot=args.slot, label=args.label,
                          region=args.region, size=args.size, public_key=args.public_key.read_text().strip(),
                          support=args.support)
            if digest(planned) != original or backend_fingerprint(
                workspace, args.state_endpoint, args.slot, os.environ,
            ) != backend:
                raise Refused("the saved plan or initialized backend changed during inspection")
            if configuration_fingerprint(workspace, os.environ) != configuration:
                raise Refused("configuration changed during planning")
            if read_state(workspace) != state:
                raise Refused("the admitted state changed during planning")
            if args.reviewed_source:
                verify_reviewed_source(workspace, args.reviewed_source)
            os.chmod(planned, 0o600)
            os.link(planned, saved)
    except Refused as exc:
        raise SystemExit(f"Canary plan refused: {exc}") from None
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        raise SystemExit("Canary plan could not be verified") from None
    source = {"source": args.reviewed_source} if args.reviewed_source else {}
    print(json.dumps(proof | source | {"plan_sha256": original, "backend_sha256": backend,
                              "configuration_sha256": configuration, "account": args.account,
                              "state_endpoint": args.state_endpoint, "state_lineage": lineage,
                              "linode_label": args.label, "linode_region": args.region, "linode_size": args.size}))


if __name__ == "__main__":
    main()
