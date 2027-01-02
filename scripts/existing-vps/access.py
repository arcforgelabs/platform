"""Private OpenTofu adapter for an admitted job. No dispatch or credential minting."""

import hashlib
import importlib.util
import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

from inventory import DIRECT, backend, environment, project, require, tofu, uuid

RESOURCES = {
    "cloudflare_zero_trust_access_application",
    "cloudflare_zero_trust_access_infrastructure_target",
    "cloudflare_zero_trust_tunnel_cloudflared_route",
}


def prepare(folder, box):
    require(re.fullmatch(r"[bc][0-9a-hjkmnp-tv-z]{5}", box))
    # Only the direct Access root. No customers provider or host configuration.
    shutil.copyfile(DIRECT / "main.tf", folder / "main.tf")
    shutil.copyfile(DIRECT / ".terraform.lock.hcl", folder / ".terraform.lock.hcl")
    config = backend().replace('  required_version = "1.13.1"\n', "")
    config = config.replace('bucket = "arcforge-platform-tfstate-customers"',
                            'bucket = "arcforge-platform-tfstate-direct-admin"')
    require("tfstate-customers" not in config and "tfstate-direct-admin" in config)
    config = config.replace('key    = "terraform.tfstate"', f'key    = "boxes/{box}/terraform.tfstate"')
    require(f"boxes/{box}/terraform.tfstate" in config)
    (folder / "backend.tf").write_text(config)


def inspect(plan, variables):
    require(plan["terraform_version"] == "1.13.1" and not plan.get("resource_drift"))
    require(not plan.get("deferred_changes") and not plan.get("output_changes"))
    for key, value in variables.items():
        require(plan["variables"][key]["value"] == value)
    changes = plan["resource_changes"]
    require(len(changes) == len(RESOURCES))
    require({r["address"] for r in changes} == {name + ".admin" for name in RESOURCES})
    for row in changes:
        change = row["change"]
        require(row["mode"] == "managed" and change["actions"] == ["create"])
        require(not change.get("importing") and not row.get("previous_address"))
        require(change["after"]["account_id"] == variables["account_id"])
    return changes  # Private review only. Includes the named grant.


def digest(value):
    return hashlib.sha256(value).hexdigest()


def current(evidence):
    # PR 3259 owns selection and recovery checks. Missing dependency stops the job.
    spec = importlib.util.spec_from_file_location("resolve", DIRECT / "resolve.py")
    resolver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(resolver)

    data = evidence["sources"].copy()
    projection = project(data["ownership"], evidence["account_id"], evidence["disk_id"],
                         evidence["size_gb"])
    projection["readAt"] = min(data["readAt"], projection["readAt"])
    data.update(projection)
    target = resolver.resolve(data, link=evidence["link"])
    require(not target["targetPresent"])
    require(evidence["operator"] == evidence["grant_email"])
    variables = dict(target=target["target"], account_id=evidence["account_id"],
                     google_idp=uuid(evidence["google_idp"]), operator=evidence["operator"])
    return dict(selection=target, variables=variables, disk=data["workDisk"]), data["readAt"]


def run(read_evidence, revision, deploy, *, approved=None, saved=None):
    """Only a protected caller may supply an independently approved receipt and plan."""
    require(re.fullmatch("[0-9a-f]{40}", revision) and deploy)
    require((saved is None) == (approved is None))
    identity, _ = current(read_evidence())
    box = identity["selection"]["box"]
    variables = identity["variables"]
    env = environment("DIRECT")
    env["CLOUDFLARE_API_TOKEN"] = os.environ["CLOUDFLARE_WRITE" if approved is not None
                                            else "CLOUDFLARE_READ"]
    env.update({"TF_VAR_" + k: json.dumps(v) if isinstance(v, dict) else v
                for k, v in variables.items()})
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        prepare(folder, box)
        tofu(folder, env, "init", "-input=false", "-lockfile=readonly")
        path = folder / "private.plan"
        if saved is None:
            tofu(folder, env, "plan", "-input=false", "-lock-timeout=30s", "-out=private.plan",
                 "-detailed-exitcode", codes=(2,))
            saved = path.read_bytes()
        else:
            path.write_bytes(saved)
        receipt = dict(revision=revision, deploy=deploy, identity=identity, sha256=digest(saved))
        require(approved is None or approved == receipt)
        changes = inspect(json.loads(tofu(folder, env, "show", "-json", "private.plan")), variables)
        if approved is None:
            return receipt, changes, saved
        fresh, since = current(read_evidence())
        require(fresh == identity and 0 <= time.time() - since <= 60)
        require(digest(path.read_bytes()) == approved["sha256"])
        tofu(folder, env, "apply", "-input=false", "-lock-timeout=0s", "private.plan")
        # A nonempty refresh plan, error or timeout requires reconciliation, never a retry.
        tofu(folder, env, "plan", "-input=false", "-lock-timeout=30s", "-detailed-exitcode")
        return receipt
