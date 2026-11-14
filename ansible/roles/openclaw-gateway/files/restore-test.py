#!/usr/bin/python3 -I
"""Restore gate for one customer Gateway (platform#486, #747). Runs on the host as the OpenClaw user.

    restore-test.py --namespace <host> --port <throwaway port>

1. `openclaw backup create --verify --to offsite --namespace <host>`: a fresh, verified archive in R2.
2. `openclaw backup restore --from offsite --namespace <host> latest --target <fresh folder>`.
3. A throwaway Gateway on the same host, from the restored state only (upstream "Multiple
   gateways": own state dir, own config, own loopback port). Channels, automations, the Gmail
   watcher and the browser control server are off, so it sends nothing and runs no job.
   Its paths are moved from the live state folder to the restored one first (upstream
   "Restore a full archive": map the manifest's paths to their new place).
4. `gateway status --require-rpc` on its port must pass, and the restored agent ids must equal
   the live ones.
5. The throwaway Gateway stops and the folder is removed, also on a failure or a stop signal.
   A folder left by a killed run is removed at the start of the next run.

The restored data never leaves the customer's own host. It prints counts only, as one JSON
line; no file content, key or log line.
"""
import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HOME = os.path.expanduser("~")
LIVE = os.path.join(HOME, ".openclaw")
PREFIX = ".openclaw-restore-"
CLI = ["bash", "-lc", 'exec openclaw "$@"', "openclaw"]
# Upstream switches for a Gateway that only answers RPC (docs/gateway/embedding.md, heartbeat.md).
QUIET = {
    "OPENCLAW_SKIP_CHANNELS": "1",
    "OPENCLAW_SKIP_CRON": "1",
    "OPENCLAW_SKIP_GMAIL_WATCHER": "1",
    "OPENCLAW_SKIP_BROWSER_CONTROL_SERVER": "1",
    "OPENCLAW_SKIP_STARTUP_MODEL_PREWARM": "1",
    "OPENCLAW_ALLOW_MULTI_GATEWAY": "1",
}


class Failed(Exception):
    pass


def run(args, env=None, timeout=900, cli=None):
    cli = CLI if cli is None else cli
    out = subprocess.run(cli + args, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=timeout, check=False)
    if out.returncode:
        raise Failed(f"openclaw {' '.join(args[:2])} exited {out.returncode}")
    return out.stdout


def state_asset(target: str) -> tuple:
    manifests = [os.path.join(target, d, "manifest.json") for d in os.listdir(target)]
    manifests = [m for m in manifests if os.path.isfile(m)]
    if len(manifests) != 1:
        raise Failed(f"the restore has {len(manifests)} manifests, not 1")
    with open(manifests[0]) as f:
        assets = json.load(f).get("assets") or []
    states = [a for a in assets if a.get("kind") == "state"]
    if len(states) != 1:
        raise Failed(f"the manifest lists {len(states)} state assets, not 1")
    path = os.path.normpath(os.path.join(target, states[0]["archivePath"]))
    if not path.startswith(target + os.sep) or not os.path.isdir(path):
        raise Failed("the state asset is not a folder inside the restore")
    return path, len(assets)


def moved(value, state: str):
    """Every path into the live state folder now points into the restored one."""
    if isinstance(value, dict):
        return {k: moved(v, state) for k, v in value.items()}
    if isinstance(value, list):
        return [moved(v, state) for v in value]
    if isinstance(value, str):
        for live in (LIVE, "~/.openclaw"):
            if value == live or value.startswith(live + "/"):
                return state + value[len(live):]
    return value


def agent_ids(config_path: str) -> list:
    """Onboarding writes agents.entries.<id> (2026.10.9)."""
    with open(config_path) as f:
        return sorted(((json.load(f).get("agents") or {}).get("entries") or {}).keys())


def tree(path: str) -> tuple:
    files = size = 0
    for root, _, names in os.walk(path):
        for n in names:
            p = os.path.join(root, n)
            if not os.path.islink(p):
                files += 1
                size += os.path.getsize(p)
    return files, size


def wait_ready(env: dict, port: int, gateway: subprocess.Popen, tries: int = 24, cli=None) -> None:
    cli = CLI if cli is None else cli
    for _ in range(tries):
        if gateway.poll() is not None:
            raise Failed(f"the throwaway Gateway exited {gateway.returncode} before it answered")
        probe = subprocess.run(cli + ["gateway", "status", "--require-rpc", "--port", str(port)], env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, check=False)
        if probe.returncode == 0:
            return
        time.sleep(5)
    raise Failed(f"the throwaway Gateway did not answer RPC on port {port}")


def stop(gateway) -> None:
    if gateway is None:
        return
    # The whole group, also when the Gateway itself has exited: its children may not have.
    try:
        os.killpg(gateway.pid, signal.SIGTERM)
        try:
            gateway.wait(timeout=60)
        except subprocess.TimeoutExpired:
            os.killpg(gateway.pid, signal.SIGKILL)
            gateway.wait()
    except ProcessLookupError:  # it exited between poll() and killpg()
        pass


def on_signal(signum, frame):
    raise SystemExit(f"stopped by signal {signum}")


def main(argv: list) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--namespace", required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--cli-json", type=json.loads, default=CLI)
    a = p.parse_args(argv)
    cli = a.cli_json
    # A stopped run still cleans up (the finally below); a killed one is cleaned by the next run.
    for signum in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(signum, on_signal)
    for old in os.listdir(HOME):
        if old.startswith(PREFIX):
            shutil.rmtree(os.path.join(HOME, old), ignore_errors=True)
    target = tempfile.mkdtemp(prefix=PREFIX, dir=HOME)
    gateway = None
    try:
        run(["backup", "create", "--verify", "--to", "offsite", "--namespace", a.namespace], cli=cli)
        run(["backup", "restore", "--from", "offsite", "--namespace", a.namespace, "latest", "--target", target], cli=cli)
        state, assets = state_asset(target)
        config = os.path.join(state, "openclaw.json")
        if not os.path.isfile(config):
            raise Failed("the restored state has no openclaw.json")
        with open(config) as f:
            restored = moved(json.load(f), state)
        # The live sandboxPort is pinned to the tunnel's port. The throwaway
        # uses its own port plus one, so it never takes the live widget port.
        restored.get("mcp", {}).get("apps", {}).pop("sandboxPort", None)
        with open(config, "w") as f:
            json.dump(restored, f, indent=2)
        live_ids, restored_ids = agent_ids(os.path.join(LIVE, "openclaw.json")), agent_ids(config)
        if not live_ids:
            raise Failed("the live config lists no agent, so there is nothing to compare")
        if live_ids != restored_ids:
            raise Failed(f"restored agents ({len(restored_ids)}) differ from live agents ({len(live_ids)})")
        env = dict(os.environ, OPENCLAW_STATE_DIR=state, OPENCLAW_CONFIG_PATH=config, **QUIET)
        gateway = subprocess.Popen(cli + ["gateway", "--port", str(a.port)], env=env, start_new_session=True,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        wait_ready(env, a.port, gateway, cli=cli)
        files, size = tree(state)
        print(json.dumps({"result": "ok", "assets": assets, "state_files": files, "state_bytes": size,
                          "agents": len(restored_ids)}))
        return 0
    except (Failed, OSError, ValueError, KeyError, subprocess.TimeoutExpired) as e:
        print(json.dumps({"result": "failed", "reason": str(e)}))
        return 1
    finally:
        try:
            stop(gateway)
        finally:
            shutil.rmtree(target, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
