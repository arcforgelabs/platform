"""Start the single-canary writer from a systemd credential directory."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from uuid import UUID

from bridge import SOCKET
from recovery import Recovery
from reply_drop import Relay, listen
from transport import WriterSocket
from writer import Approval, PLAN_INPUTS, PostgresPermit, Refused, Writer, runner_bindings
from staff_approval import OPERATION, SCOPE_FIELDS


STATE_ROOT = Path("/var/lib/arcforge-runner-canary")
PROVIDER_ENV = {"AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "CLOUDFLARE_API_TOKEN"}
PROVIDER_IDENTITIES = {"AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "CLOUDFLARE_API_TOKEN"}
TAILSCALE_INPUT = "TF_VAR_tailscale_oauth_client"
LINODE_INPUT = "TF_VAR_linode_token"


def tofu_inputs(path, allowed):
    values = json.loads(path.read_bytes())
    if not isinstance(values, dict) or any(
        not isinstance(value, str) or not allowed(key) for key, value in values.items()
    ):
        raise Refused("unexpected OpenTofu environment entries")
    return values


def configuration(credentials: Path, state_root=STATE_ROOT):
    manifest = json.loads((credentials / "approval.json").read_bytes())
    staff_proof = (credentials / "staff-approval.json").read_bytes()
    scope = json.loads(staff_proof)
    if (scope["operation"] != OPERATION or scope["writer"] != socket.gethostname()
            or any(scope[field] != manifest[field] for field in SCOPE_FIELDS)):
        raise Refused("Staff approval is for a different canary")
    approval = Approval(UUID(manifest["grant"]), manifest["account"], manifest["slot"],
                        manifest["plan_sha256"], UUID(manifest["effect"]), manifest["monthly_quote_cents"],
                        manifest["state_endpoint"], manifest["monthly_cap_cents"], manifest["expires_at"],
                        hashlib.sha256(staff_proof).hexdigest())
    workspace = Path(manifest["workspace"])
    plan = Path(manifest["plan"])
    if (not workspace.is_absolute() or not workspace.resolve().is_relative_to(state_root)
            or not plan.is_absolute() or not plan.resolve().is_relative_to(workspace.resolve())):
        raise Refused("the saved plan must be in the approved private workspace")

    runners = dict(runner_bindings(manifest["runners"]))
    if os.geteuid() in runners:
        raise Refused("the writer cannot share a runner UID")

    write_keys = PLAN_INPUTS | PROVIDER_ENV | {LINODE_INPUT, TAILSCALE_INPUT}
    inputs = tofu_inputs(credentials / "tofu-environment.json", write_keys.__contains__)
    read_keys = PROVIDER_ENV | {TAILSCALE_INPUT}
    read_inputs = tofu_inputs(credentials / "tofu-read-environment.json", read_keys.__contains__)
    read_token = (credentials / "linode-read-token").read_text().strip()
    if (not read_token or read_token == inputs[LINODE_INPUT]
            or any(not read_inputs.get(key) or not inputs.get(key) or read_inputs[key] == inputs[key]
                   for key in PROVIDER_IDENTITIES | {TAILSCALE_INPUT})):
        raise Refused("recovery requires distinct read-only provider credentials")
    common = {
        "HOME": str(workspace), "PATH": "/usr/bin:/bin", "TF_WORKSPACE": f"box-{approval.slot}",
        "AWS_EC2_METADATA_DISABLED": "true", "TF_IN_AUTOMATION": "1",
    }
    environment = common | inputs
    read_environment = (common | {key: value for key, value in inputs.items() if key in PLAN_INPUTS}
                        | read_inputs | {LINODE_INPUT: read_token})
    permit = PostgresPermit(Path("/usr/bin/psql"), {
        "PATH": "/usr/bin:/bin", "PGSERVICE": "canary_writer",
        "PGSERVICEFILE": str(credentials / "pg-service"), "PGPASSFILE": str(credentials / "pg-pass"),
    })
    tofu = Path("/usr/bin/tofu")
    recovery = Recovery(
        tofu=tofu, workspace=workspace, environment=read_environment, slot=approval.slot,
        lineage=UUID(manifest["state_lineage"]), label=manifest["linode_label"],
        region=manifest["linode_region"], size=manifest["linode_size"],
        read_token=read_token, creates=scope["creates"],
    )

    def reply_drop(runner, generation):
        def record(provider_id):
            if not permit.record_provider_receipt(approval, runner, generation, provider_id):
                raise Refused("provider receipt did not match the reserved create")

        return listen(Relay(environment[LINODE_INPUT], label=manifest["linode_label"],
                            region=manifest["linode_region"], size=manifest["linode_size"], record=record))

    return Writer(approval, permit, tofu, workspace, plan, environment, recovery,
                  reply_drop=reply_drop, approved_backend=scope["backend_sha256"],
                  approved_configuration=scope["configuration_sha256"]), runners


def main():
    try:
        writer, runners = configuration(Path(os.environ["CREDENTIALS_DIRECTORY"]))
        writer.verify_backend()
        with WriterSocket(SOCKET, writer, runners) as listener:
            listener.serve_forever()
    except (OSError, KeyError, ValueError, TypeError, subprocess.SubprocessError, Refused):
        # Input and diagnostic output may contain credentials.
        print("Canary writer setup refused", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
