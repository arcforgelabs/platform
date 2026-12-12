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
from reply_drop import DropReceipt, Relay, listen
from transport import WriterSocket
from writer import Approval, PostgresPermit, Refused, Writer


STATE_ROOT = Path("/var/lib/arcforge-runner-canary")
PROVIDER_ENV = {"AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "CLOUDFLARE_API_TOKEN"}


def configuration(credentials: Path, state_root=STATE_ROOT):
    manifest = json.loads((credentials / "approval.json").read_bytes())
    staff_proof = (credentials / "staff-approval.json").read_bytes()
    scope = json.loads(staff_proof)
    fields = ("grant", "account", "slot", "plan_sha256", "effect", "monthly_quote_cents",
              "monthly_cap_cents", "state_endpoint", "state_lineage", "expires_at",
              "linode_label", "linode_region", "linode_size", "writer", "source")
    if (scope["operation"] != "runner-canary-create" or scope["writer"] != socket.gethostname()
            or any(scope[field] != manifest[field] for field in fields)):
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

    runners = {int(uid): name for uid, name in manifest["runners"].items()}
    if os.geteuid() in runners:
        raise Refused("the writer cannot share a runner UID")

    environment = json.loads((credentials / "tofu-environment.json").read_bytes())
    if not isinstance(environment, dict) or any(
        not isinstance(value, str) or not (key.startswith("TF_VAR_") or key in PROVIDER_ENV)
        for key, value in environment.items()
    ):
        raise Refused("unexpected OpenTofu environment entries")
    environment |= {
        "HOME": str(workspace), "PATH": "/usr/bin:/bin", "TF_WORKSPACE": f"box-{approval.slot}",
        "AWS_EC2_METADATA_DISABLED": "true", "TF_IN_AUTOMATION": "1",
    }
    permit = PostgresPermit(Path("/usr/bin/psql"), {
        "PATH": "/usr/bin:/bin", "PGSERVICE": "canary_writer",
        "PGSERVICEFILE": str(credentials / "pg-service"), "PGPASSFILE": str(credentials / "pg-pass"),
    })
    tofu = Path("/usr/bin/tofu")
    recovery = Recovery(
        tofu=tofu, workspace=workspace, environment=environment, slot=approval.slot,
        lineage=UUID(manifest["state_lineage"]), label=manifest["linode_label"],
        region=manifest["linode_region"], size=manifest["linode_size"],
        read_token=(credentials / "linode-read-token").read_text().strip(),
    )
    receipt = DropReceipt(workspace / "reply-drop.json", approval.effect)
    relay = Relay(environment["TF_VAR_linode_token"], label=manifest["linode_label"],
                  region=manifest["linode_region"], size=manifest["linode_size"], record=receipt.record)
    return Writer(approval, permit, tofu, workspace, plan, environment, recovery,
                  reply_drop=lambda: listen(relay), drop_receipt=receipt), runners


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
