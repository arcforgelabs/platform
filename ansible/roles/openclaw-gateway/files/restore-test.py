#!/usr/bin/python3 -I
"""Restore gate and restore switch for one customer Gateway. Runs on the host as the OpenClaw user.

    restore-test.py --namespace <host> --port <throwaway port> [--point <backup key> --switch]
    restore-test.py --namespace <host> --port <throwaway port> --archive <file> --switch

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

With --switch (a restore the box's Owner or Admin asked for in the console, platform#1052):
step 1 is the safety backup of the box as it is now, step 2 restores --point (a listed key, not
latest), and after step 4 passes the restored state goes live, as upstream "Restore a full
archive" says: the throwaway stops, the restored config gets its own paths back, `gateway
stop`, the live folder moves to ~/.openclaw-before-restore, the restored state moves to
~/.openclaw, `doctor --fix --non-interactive`, `gateway start`, and `gateway status
--require-rpc` must pass. If any step after the stop fails, the old folder goes back and the
Gateway starts again. The switch refuses an archive with a part outside the state folder (a
custom agent root or workspace): V0 moves only the state folder. The box keys are in
~/.arcforge, outside the state folder, so they stay as they are.

With --archive (an import, docs/plans/agent-backup-import.md "V0 import"): the same switch,
but step 2 is `backup verify <file>` and `backup restore <file>` of a stock archive that the
box's Owner or Admin uploaded, made on another machine by stock `openclaw backup create`. The
archive must hold exactly one agent, and every part must be inside its state folder. Its paths
point to the other machine's state folder (the manifest's sourcePath): they move to this box's.
The box's own `gateway` settings and widget port replace the archive's, so the Gateway starts
on the box's port with the box's sign-in; the role's config run then writes the rest of our
settings on top. The result names the agent and lists the plugin and channel names in the
archive's config (names only), for the import report.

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
import re
import tempfile
import time

HOME = os.path.expanduser("~")
LIVE = os.path.join(HOME, ".openclaw")
PREFIX = ".openclaw-restore-"
# A stock offsite key: UTC time and eight hex characters (docs/cli/backup.md).
POINT = re.compile(r"\d{8}T\d{6}Z-[0-9a-f]{8}\.tar\.gz")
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


def state_asset(target: str, source: list | None = None) -> tuple:
    manifests = [os.path.join(target, d, "manifest.json") for d in os.listdir(target)]
    manifests = [m for m in manifests if os.path.isfile(m)]
    if len(manifests) != 1:
        raise Failed(f"the restore has {len(manifests)} manifests, not 1")
    with open(manifests[0]) as f:
        assets = json.load(f).get("assets") or []
    states = [a for a in assets if a.get("kind") == "state"]
    if len(states) != 1:
        raise Failed(f"the manifest lists {len(states)} state assets, not 1")
    if source is not None:
        source.append(states[0].get("sourcePath"))
    path = os.path.normpath(os.path.join(target, states[0]["archivePath"]))
    if not path.startswith(target + os.sep) or not os.path.isdir(path):
        raise Failed("the state asset is not a folder inside the restore")
    outside = [a for a in assets
               if not (os.path.normpath(os.path.join(target, a.get("archivePath", ""))) + os.sep)
               .startswith(path + os.sep)]
    return path, len(assets), len(outside)


def moved(value, state: str, roots: tuple = ()):
    """Every path into the live state folder (or into roots) now points into state."""
    if isinstance(value, dict):
        return {k: moved(v, state, roots) for k, v in value.items()}
    if isinstance(value, list):
        return [moved(v, state, roots) for v in value]
    if isinstance(value, str):
        for live in (*roots, LIVE, "~/.openclaw"):
            if value == live or value.startswith(live + "/"):
                return state + value[len(live):]
    return value


def agent_ids(config_path: str) -> list:
    """Onboarding writes agents.entries.<id> (2026.10.9)."""
    with open(config_path) as f:
        return sorted(((json.load(f).get("agents") or {}).get("entries") or {}).keys())


def key_names(value) -> list:
    """The keys of a config section: names only, never a value."""
    return sorted(k for k in value if isinstance(k, str))[:100] if isinstance(value, dict) else []


# A stock agent id (docs/cli/agents.md); the role keeps it as the box's agent.
AGENT_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")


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


def switch(state: str, original: bytes, cli) -> None:
    """The restored state goes live; on any failure after the stop, the old folder comes back."""
    global LIVE_MOVED
    LIVE_MOVED = False
    before = LIVE + "-before-restore"
    with open(os.path.join(state, "openclaw.json"), "wb") as f:
        f.write(original)  # the paths of the live folder, not of the throwaway
    shutil.rmtree(before, ignore_errors=True)  # the last restore's copy; its safety backup is offsite
    run(["gateway", "stop"], cli=cli, timeout=120)
    try:
        os.rename(LIVE, before)
        LIVE_MOVED = True
        shutil.move(state, LIVE)
        run(["doctor", "--fix", "--non-interactive"], cli=cli)
        run(["gateway", "start"], cli=cli, timeout=120)
        probe_live(cli)
    except (Failed, OSError, subprocess.TimeoutExpired):
        roll_back(cli)
        raise


def probe_live(cli, tries: int = 24) -> None:
    for _ in range(tries):
        probe = subprocess.run(cli + ["gateway", "status", "--require-rpc"], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=60, check=False)
        if probe.returncode == 0:
            return
        time.sleep(5)
    raise Failed("the restored Gateway did not answer RPC")


LIVE_MOVED = False


def roll_back(cli) -> None:
    """Put the folder from before the restore back and start the Gateway again."""
    subprocess.run(cli + ["gateway", "stop"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=120, check=False)
    before = LIVE + "-before-restore"
    if LIVE_MOVED and os.path.isdir(before):
        failed = LIVE + ".failed-restore"
        shutil.rmtree(failed, ignore_errors=True)
        if os.path.exists(LIVE):
            os.rename(LIVE, failed)
        os.rename(before, LIVE)
        shutil.rmtree(failed, ignore_errors=True)
    subprocess.run(cli + ["gateway", "start"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=120, check=False)


def on_signal(signum, frame):
    raise SystemExit(f"stopped by signal {signum}")


def main(argv: list) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--namespace", required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--cli-json", type=json.loads, default=CLI)
    p.add_argument("--point", default="latest")
    p.add_argument("--switch", action="store_true")
    p.add_argument("--archive")
    a = p.parse_args(argv)
    cli = a.cli_json
    archive = a.archive
    if archive is not None and (not a.switch or not os.path.isabs(archive) or not archive.endswith(".tar.gz")
                                or not os.path.isfile(archive)):
        print(json.dumps({"result": "failed", "reason": "an import names one uploaded .tar.gz file and switches"}))
        return 1
    if a.switch and archive is None and not POINT.fullmatch(a.point):
        print(json.dumps({"result": "failed", "reason": "a restore names one listed backup key"}))
        return 1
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
        if archive is None:
            run(["backup", "restore", "--from", "offsite", "--namespace", a.namespace, a.point, "--target", target], cli=cli)
        else:
            run(["backup", "verify", archive], cli=cli)
            run(["backup", "restore", archive, "--target", target], cli=cli)
        source = []
        state, assets, outside = state_asset(target, source)
        if a.switch and outside:
            raise Failed(f"the archive has {outside} parts outside the state folder; V0 restores the state folder only")
        roots = ()
        if archive is not None:
            if not isinstance(source[0], str) or not os.path.isabs(source[0]) or source[0].rstrip("/") in ("", HOME):
                raise Failed("the manifest does not name the state folder it came from")
            roots = (source[0].rstrip("/"),)
        config = os.path.join(state, "openclaw.json")
        if not os.path.isfile(config):
            raise Failed("the restored state has no openclaw.json")
        with open(config, "rb") as f:
            original = f.read()
        with open(os.path.join(LIVE, "openclaw.json")) as f:
            live_config = json.load(f)
        names = {}
        if archive is not None:
            # An import: the other machine's paths move to this box, and the
            # box keeps its own Gateway settings and widget port.
            imported = moved(json.loads(original), LIVE, roots)
            if not isinstance(imported, dict):
                raise Failed("the archive's config is not a JSON object")
            plugins = imported.get("plugins")
            names = {"plugins": key_names(plugins.get("entries") if isinstance(plugins, dict) else None),
                     "channels": key_names(imported.get("channels"))}
            imported["gateway"] = live_config.get("gateway", {})
            port = (live_config.get("mcp") or {}).get("apps", {}).get("sandboxPort")
            if port is not None:
                imported.setdefault("mcp", {}).setdefault("apps", {})["sandboxPort"] = port
            original = json.dumps(imported, indent=2).encode()
        restored = moved(json.loads(original), state, roots)
        # The live sandboxPort is pinned to the tunnel's port. The throwaway
        # uses its own port plus one, so it never takes the live widget port.
        restored.get("mcp", {}).get("apps", {}).pop("sandboxPort", None)
        with open(config, "w") as f:
            json.dump(restored, f, indent=2)
        live_ids, restored_ids = agent_ids(os.path.join(LIVE, "openclaw.json")), agent_ids(config)
        if not live_ids:
            raise Failed("the live config lists no agent, so there is nothing to compare")
        if a.switch and not restored_ids:
            raise Failed("the restored config lists no agent")
        # One box is one agent (platform#199): an import brings exactly one.
        if archive is not None and len(restored_ids) != 1:
            raise Failed(f"the archive has {len(restored_ids)} agents; an import brings exactly 1")
        if archive is not None and not AGENT_ID.fullmatch(restored_ids[0]):
            raise Failed("the archive's agent id is not a stock agent id")
        # An older backup may hold other agents than today; only the gate compares them.
        if not a.switch and live_ids != restored_ids:
            raise Failed(f"restored agents ({len(restored_ids)}) differ from live agents ({len(live_ids)})")
        env = dict(os.environ, OPENCLAW_STATE_DIR=state, OPENCLAW_CONFIG_PATH=config, **QUIET)
        gateway = subprocess.Popen(cli + ["gateway", "--port", str(a.port)], env=env, start_new_session=True,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        wait_ready(env, a.port, gateway, cli=cli)
        files, size = tree(state)
        if a.switch:
            stop(gateway)
            gateway = None
            switch(state, original, cli)
        print(json.dumps({"result": "ok", "assets": assets, "state_files": files, "state_bytes": size,
                          "agents": len(restored_ids),
                          **({"switched": a.point} if a.switch and archive is None else {}),
                          **({"imported": restored_ids[0], **names} if archive is not None else {})}))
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
