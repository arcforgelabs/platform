"""Claim one approved canary job and send its generation to the fixed writer."""
import argparse
import json
from pathlib import Path
import re
import subprocess
from uuid import UUID


CLAIM = "SELECT runner_canary.claim(:'grant_id'::uuid);"
SSH_USERS = {"create": "runner-canary-a", "reconcile": "runner-canary-b"}
RESULTS = {"hold", "refused", "verify", "reconcile", "completed"}


def run(config, operation, *, psql="/usr/bin/psql", ssh="/usr/bin/ssh"):
    user = SSH_USERS[operation]
    grant_id = str(UUID(config["grant"]))
    host = config["writer_host"]
    if not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9.-]{0,251}[a-zA-Z0-9])?", host):
        raise ValueError("invalid reviewed writer host")
    paths = {name: Path(config[name]) for name in ("pg_service", "pg_pass", "known_hosts", "ssh_key")}
    if any(not path.is_absolute() or not path.is_file() for path in paths.values()):
        raise ValueError("missing private runner configuration files")
    pg_env = {"PATH": "/usr/bin:/bin", "PGSERVICE": "canary_runner",
              "PGSERVICEFILE": str(paths["pg_service"]), "PGPASSFILE": str(paths["pg_pass"])}
    claim = subprocess.run(
        [psql, "-XqAt", "-v", "ON_ERROR_STOP=1", "-v", f"grant_id={grant_id}"],
        input=CLAIM, text=True, capture_output=True, env=pg_env, timeout=15, check=True,
    ).stdout.strip()
    if not claim:
        return {"status": "waiting"}
    if not re.fullmatch(r"[1-9][0-9]{0,18}", claim) or int(claim) >= 2**63:
        raise ValueError("invalid claim response")

    request = {"generation": int(claim), "operation": operation}
    remote = subprocess.run(
        [ssh, "-F", "/dev/null", "-T", "-p", "2222", "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
         "-o", "IdentityAgent=none", "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=10",
         "-o", "ClearAllForwardings=yes", "-o", "GlobalKnownHostsFile=/dev/null",
         "-o", f"UserKnownHostsFile={paths['known_hosts']}", "-i", str(paths["ssh_key"]), f"{user}@{host}"],
        input=json.dumps(request) + "\n", text=True, capture_output=True, env={"PATH": "/usr/bin:/bin"},
        timeout=640, check=True,
    )
    reply = json.loads(remote.stdout)
    if not isinstance(reply, dict) or set(reply) != {"status"} or reply["status"] not in RESULTS:
        raise ValueError("invalid writer response")
    return request | reply


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=SSH_USERS)
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()
    try:
        config = json.loads(args.config.read_bytes())
        print(json.dumps(run(config, args.operation)))
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        # A lost response does not say whether the writer reached the provider.
        print('{"status":"unknown"}')
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
