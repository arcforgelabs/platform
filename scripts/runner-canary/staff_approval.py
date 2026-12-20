"""Obtain and retain native Staff approval for one exact canary write."""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import socket
import sys
import tempfile
import time
from uuid import UUID

from first_install import APPROVER_POLICY
from writer import Approval, Refused, runner_bindings


CONFIG = Path("/etc/arcforge/runner-canary")
REQUESTER = Path("/run/openbao-runner-canary/token")
NATIVE = Path("/opt/arcforge/runner-canary/platform-reef-native-approval")
OPERATION = "runner-canary-create"
SCOPE_FIELDS = (
    "grant", "account", "slot", "plan_sha256", "effect", "monthly_quote_cents",
    "monthly_cap_cents", "state_endpoint", "state_lineage", "expires_at",
    "linode_label", "linode_region", "linode_size", "writer", "source", "deploy", "resource_changes_sha256",
    "backend_sha256", "configuration_sha256", "creates", "runners",
)


def checked_scope(manifest, entity, *, hostname, now):
    request = {field: manifest[field] for field in SCOPE_FIELDS}
    deadline = request["expires_at"]
    Approval(
        UUID(request["grant"]), request["account"], request["slot"], request["plan_sha256"],
        UUID(request["effect"]), request["monthly_quote_cents"], request["state_endpoint"],
        request["monthly_cap_cents"], deadline, "0" * 64,
    )
    UUID(entity)
    UUID(request["state_lineage"])
    runner_bindings(request["runners"])
    creates = request["creates"]
    if (request["writer"] != hostname or not now < deadline <= now + 240
            or not re.fullmatch(r"[0-9a-f]{40}", request["source"])
            or not re.fullmatch(r"[0-9a-f]{64}", request["resource_changes_sha256"])
            or not re.fullmatch(r"[0-9a-f]{64}", request["backend_sha256"])
            or not re.fullmatch(r"[0-9a-f]{64}", request["configuration_sha256"])
            or not isinstance(creates, list) or not creates or creates != sorted(set(creates))
            or any(not item.startswith(f'module.gateway["{request["slot"]}"].') for item in creates)
            or type(request["deploy"]) is not int or request["deploy"] < 1
            or any(not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", request[field])
                   for field in ("linode_label", "linode_region", "linode_size"))):
        raise Refused("unqualified writer approval scope")
    request.update(operation=OPERATION, staff_entity_id=entity)
    return request


def request_for(manifest, entity, *, hostname, now, nonce):
    request = checked_scope(manifest, entity, hostname=hostname, now=now)
    canonical = json.dumps(request | {"nonce": nonce}, sort_keys=True, separators=(",", ":")).encode()
    return request | {"request_sha256": hashlib.sha256(canonical).hexdigest()}


def verify_plan_receipt(plan_receipt, request):
    if any(plan_receipt[field] != request[field] for field in (
        "grant", "account", "slot", "plan_sha256", "state_endpoint", "backend_sha256", "configuration_sha256",
        "resource_changes_sha256", "creates", "state_lineage", "linode_label", "linode_region", "linode_size",
    )):
        raise Refused("the trusted plan receipt differs from the requested approval")


def retain(path, payload):
    # An existing proof belongs to its original run. Publish a complete file
    # atomically and refuse to overwrite it.
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".staff-approval-") as pending:
        pending.write(payload)
        pending.flush()
        os.fsync(pending.fileno())
        os.link(pending.name, path)
        directory = os.open(path.parent, os.O_DIRECTORY | os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)


def main():
    try:
        if os.geteuid() != 0 or not sys.stdin.isatty() or not sys.stdout.isatty():
            raise Refused("verification requires a private attended operator terminal")
        native = runpy.run_path(str(NATIVE))
        private_read, encode = native["private_read"], native["encode"]
        settings = json.loads(private_read(CONFIG / "staff-approval-settings.json"),
                              object_pairs_hook=native["exact_json"])
        manifest = json.loads(private_read(CONFIG / "approval.json"), object_pairs_hook=native["exact_json"])
        entity = settings["staff_entity_id"]
        address = settings["openbao_address"]
        requester = private_read(REQUESTER).decode("ascii").rstrip("\n")
        if not native["ACCESSOR"].fullmatch(requester) or (CONFIG / "staff-approval.json").exists():
            raise Refused("requester unavailable or prior approval retained")
        request = request_for(manifest, entity, hostname=socket.gethostname(), now=int(time.time()),
                              nonce=secrets.token_hex(32))
        plan_receipt = json.loads(private_read(CONFIG / "plan-receipt.json"), object_pairs_hook=native["exact_json"])
        verify_plan_receipt(plan_receipt, request)
        with Path(manifest["plan"]).open("rb") as saved:
            if hashlib.file_digest(saved, "sha256").hexdigest() != request["plan_sha256"]:
                raise Refused("saved plan bytes differ from the requested approval")

        scope = native["ApprovalScope"](
            "openbao-runner-canary", "auth/oidc-runner-canary/oidc",
            "runner-canary-approver", APPROVER_POLICY,
        )
        api = native["make_api"](address, scope=scope)

        def deliver(terms, link):
            print(json.dumps(terms, indent=2))
            print("Open the private Staff link and verify the request before touching the key.", flush=True)
            print(link, flush=True)

        def authorize(terms, accessor):
            native["authorize_staff"](
                api, address, entity, terms, accessor, deliver, now=time.time, sleep=time.sleep, scope=scope,
            )

        proof = native["wait_for_approval"](
            api, requester, entity, request, authorize, path_prefix=f'runner-canary/data/jobs/{request["grant"]}',
        )
        retain(CONFIG / "staff-approval.json", encode(proof))
        print("Canary approval receipt retained. The canary has not applied.")
        return 0
    except (OSError, ValueError, Refused, KeyError, TypeError):
        print("Canary approval stopped. Check the exact request and private receipt before retrying.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
