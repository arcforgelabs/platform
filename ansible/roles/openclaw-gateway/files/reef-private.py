#!/usr/bin/python3
"""Reef #2779. Start one offline copy of the verified online point on 02."""
import json
import os
from pathlib import Path
import runpy
import shutil
import socket
import subprocess
import sys
import tempfile

HOME = Path("/home/openclaw")
ROOT = HOME / ".arcforge-reef-2779-private"
STATE = ROOT / "state"
TRIAL = "archive-da6ab1ff-055c-4697-942a-32566cda8bae"
PORT = 19379


def require(ok):
    if not ok:
        raise ValueError("private Reef precondition failed")


def stage(tool, storage):
    require(not os.path.lexists(ROOT) and not os.path.lexists(HOME / ".openclaw/.arcforge-unarchive.json"))
    saved = HOME / ".arcforge-reef-2779-before-restore"
    require(saved.is_dir() and not saved.is_symlink() and any(saved.iterdir()))
    ROOT.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(dir=ROOT) as scratch:
        env = dict(os.environ, OPENCLAW_CONFIG_PATH=storage, OPENCLAW_STATE_DIR=scratch + "/client")
        listing = json.loads(tool["run"](["backup", "list", "--from", "offsite",
                                          "--namespace", TRIAL, "--json"], env=env))
        require(listing["namespace"] == TRIAL)
        item, = listing["backups"]
        require(tool["POINT"].fullmatch(item["key"]) and 0 < item["storedBytes"] < shutil.disk_usage(ROOT).free)
        target = scratch + "/restore"
        tool["fetch_point"](TRIAL, item["key"], tool["CLI"], target, env=env)
        state, evidence = tool["inspect_archive"](target, portable=True)
        require(evidence["knowledge_stores"] > 0 and state.is_relative_to(Path(target)))
        config = tool["restored_path"](state, Path("openclaw.json"))
        require(tool["agent_ids"](str(config)))
        value = tool["moved"](json.loads(config.read_text()), str(STATE))
        value.get("mcp", {}).get("apps", {}).pop("sandboxPort", None)
        value["channels"] = {}
        value["cron"] = {"enabled": False}
        gateway = value.setdefault("gateway", {})
        gateway.update(bind="loopback", port=PORT, mode="local")
        gateway.pop("remote", None)
        gateway.pop("customBindHost", None)
        gateway["tailscale"] = {"mode": "off"}
        temp = Path(scratch) / "private.json"
        temp.write_text(json.dumps(value), encoding="utf-8")
        os.replace(temp, config)
        require(not os.path.lexists(STATE))
        state.rename(STATE)
        tool["sync_filesystem"](ROOT)


def serve(tool):
    require({name for _, name in socket.if_nameindex()} == {"lo"})
    notify = os.environ.pop("NOTIFY_SOCKET")
    env = dict(os.environ, OPENCLAW_STATE_DIR=str(STATE), OPENCLAW_CONFIG_PATH=str(STATE / "openclaw.json"),
               **tool["QUIET"])
    gateway = subprocess.Popen(tool["CLI"] + ["gateway", "--port", str(PORT)], env=env,
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    tool["wait_ready"](env, PORT, gateway)
    require(gateway.poll() is None)
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as channel:
        channel.sendto(b"READY=1", "\0" + notify[1:] if notify.startswith("@") else notify)
    gateway.wait()
    raise RuntimeError("private Gateway exited")


if __name__ == "__main__":
    require(os.getuid() != 0 and Path.home() == HOME and socket.gethostname() == "prod-gw-cw42km-02")
    os.umask(0o077)
    os.chdir(HOME)
    checker = runpy.run_path("/usr/local/bin/openclaw-restore-test")
    if sys.argv[1:] == ["serve"]:
        serve(checker)
    else:
        require(len(sys.argv) == 3 and sys.argv[1] == "stage")
        stage(checker, sys.argv[2])
