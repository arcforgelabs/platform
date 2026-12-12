"""Commit the single canary row after separately verified native Staff approval."""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import socket
import subprocess
import sys
import time

from staff_approval import CONFIG, NATIVE, checked_scope
from writer import Refused, runner_bindings


INSERT = """
WITH admitted AS (
    INSERT INTO runner_canary.admission (
        grant_id, account_id, slot, plan_sha256, staff_approval_sha256, effect_id,
        monthly_cap_cents, monthly_quote_cents, expected_state_lineage,
        starts_at, expires_at, runner_a, runner_b, writer
    )
    SELECT :'grant'::uuid, :'account', :'slot', :'plan_sha256', :'proof_sha256', :'effect'::uuid,
           :'monthly_cap_cents'::integer, :'monthly_quote_cents'::integer, :'state_lineage'::uuid,
           clock_timestamp(), to_timestamp(:'expires_at'::bigint), :'runner_a', :'runner_b', :'db_writer'
    WHERE clock_timestamp() < to_timestamp(:'expires_at'::bigint)
    RETURNING 1
)
SELECT EXISTS (SELECT FROM admitted);
"""


def reviewed_inputs(manifest, proof_bytes, settings, *, hostname, now):
    proof = json.loads(proof_bytes)
    expected = checked_scope(manifest, settings["staff_entity_id"], hostname=hostname, now=now)
    if (not re.fullmatch(r"[0-9a-f]{64}", proof["request_sha256"])
            or any(proof[field] != value for field, value in expected.items())):
        raise Refused("retained Staff proof does not match the exact admission")
    (_, runner_a), (_, runner_b) = runner_bindings(manifest["runners"])
    db_writer = settings["db_writer"]
    names = {runner_a, runner_b, db_writer}
    if len(names) != 3 or any(not re.fullmatch(r"[a-z][a-z0-9_]{0,47}", name) for name in names):
        raise Refused("expected three distinct canary database logins")
    result = {field: expected[field] for field in (
        "grant", "account", "slot", "plan_sha256", "effect", "monthly_cap_cents",
        "monthly_quote_cents", "state_lineage", "expires_at",
    )}
    return result | {"proof_sha256": hashlib.sha256(proof_bytes).hexdigest(), "db_writer": db_writer,
                     "runner_a": runner_a, "runner_b": runner_b}


def admit(psql, environment, fields):
    args = [str(psql), "-XqAt", "-v", "ON_ERROR_STOP=1"]
    for name, value in fields.items():
        args.extend(("-v", f"{name}={value}"))
    result = subprocess.run(args, input=INSERT, text=True, capture_output=True,
                            env=environment, timeout=15, check=True)
    return result.stdout.strip() == "t"


def main():
    try:
        if os.geteuid() != 0 or not sys.stdin.isatty():
            raise Refused("admission requires the attended operator")
        native = runpy.run_path(str(NATIVE))
        private_read = native["private_read"]
        manifest = json.loads(private_read(CONFIG / "approval.json"), object_pairs_hook=native["exact_json"])
        settings = json.loads(private_read(CONFIG / "staff-approval-settings.json"),
                              object_pairs_hook=native["exact_json"])
        proof = private_read(CONFIG / "staff-approval.json")
        fields = reviewed_inputs(manifest, proof, settings, hostname=socket.gethostname(), now=int(time.time()))
        with Path(manifest["plan"]).open("rb") as saved:
            if hashlib.file_digest(saved, "sha256").hexdigest() != fields["plan_sha256"]:
                raise Refused("saved plan bytes differ from the retained Staff approval")
        environment = {
            "PATH": "/usr/bin:/bin", "PGSERVICE": "canary_admitter",
            "PGSERVICEFILE": str(CONFIG / "admitter-pg-service"),
            "PGPASSFILE": str(CONFIG / "admitter-pg-pass"),
        }
        if not admit(Path("/usr/bin/psql"), environment, fields):
            raise Refused("the canary admission was refused")
    except (OSError, ValueError, Refused, KeyError, TypeError, subprocess.SubprocessError):
        print("Canary admission stopped. Check the retained proof and database row before retrying.", file=sys.stderr)
        return 1
    print("Exact canary row admitted. No provider request was made.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
