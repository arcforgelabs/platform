"""Box-local OpenClaw read. No public route or generic RPC command.

Only the admitted runner may install/invoke this helper as the service user
after claiming a live job. The caller must re-authorize before returning data.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def connection_state(reply):
    """Summarize enabled accounts without guessing from 'running' or 'linked'."""
    groups = reply.get("channelAccounts") if isinstance(reply, dict) else None
    if not isinstance(groups, dict):
        return "invalid_reply"
    states = set()
    missing = False
    for accounts in groups.values():
        if not isinstance(accounts, list):
            return "invalid_reply"
        for account in accounts:
            if not isinstance(account, dict):
                return "invalid_reply"
            if any(type(account.get(k, True)) is not bool for k in ("enabled", "configured")):
                return "invalid_reply"
            if account.get("enabled") is False or account.get("configured") is False:
                continue
            connected = account.get("connected")
            if connected is None:
                missing = True
            elif type(connected) is bool:
                states.add(connected)
            else:
                return "invalid_reply"
    if len(states) == 2:
        return "mixed"
    if missing:
        return "unreported"
    if not states:
        return "none_enabled"
    return "connected" if True in states else "disconnected"


def check(cli, home):
    # Both inputs come from the installed role, never from a job or URL.
    config = home / ".openclaw/openclaw.json"
    gateway = json.loads(config.read_bytes())["gateway"]
    port = gateway.get("port", 18789)
    if (gateway.get("mode") != "local" or gateway.get("bind") != "loopback"
            or type(port) is not int or not 1 <= port <= 65535):
        raise ValueError("expected a local gateway")
    password = json.loads((home / ".arcforge/secrets.json").read_bytes())["gateway"]["password"]
    if not isinstance(password, str) or not password.strip():
        raise ValueError("missing local credential")
    env = {
        "HOME": str(home), "PATH": os.defpath,
        "OPENCLAW_GATEWAY_PASSWORD": password, "OPENCLAW_GATEWAY_PORT": str(port),
        "OPENCLAW_STATE_DIR": str(config.parent), "OPENCLAW_CONFIG_PATH": str(config),
    }
    result = subprocess.run(
        [*cli, "gateway", "call", "channels.status", "--expect-url", f"ws://127.0.0.1:{port}",
         "--params", '{"probe":false}', "--json"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        env=env, cwd=home, timeout=15, check=False,
    )
    if result.returncode:
        return "call_failed"
    try:
        return connection_state(json.loads(result.stdout))
    except (ValueError, RecursionError):
        return "invalid_reply"


def main(argv):
    if argv:
        return 2
    try:
        cli = json.loads(os.environ["OPENCLAW_CLI_JSON"])
        if not isinstance(cli, list) or not cli or not all(isinstance(v, str) and v for v in cli):
            return 2
        state = check(cli, Path.home())
    except subprocess.TimeoutExpired:
        state = "call_timeout"
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        # Never echo CLI output, exception details or configuration.
        state = "setup_failed"
    print(json.dumps({"state": state, "checkedAt": time.time_ns() // 1_000_000}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
