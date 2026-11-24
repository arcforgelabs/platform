#!/usr/bin/python3 -I
"""One console device job on this box, through stock Gateway pairing RPC (tasks/device-jobs.yml).

    device-jobs.py list|approve|reject|remove [<request id>|<device id>] [--refused <device id>...]

Connect a computer (platform#1729). The OpenClaw service user runs it. It
uses the private loopback owner password, as provision-staff-roles.py does:
the password stays in the environment, never in argv or output.

1. Refuse each pending device request from a refused computer
   (`device.pair.reject`). A refused computer stays refused on this box.
2. The job: approve = `device.pair.approve`, then `node.pair.approve` of the
   same computer's first node request when it comes (the app reconnects
   within 30 seconds); reject = `device.pair.reject`; remove =
   `device.pair.remove`; list = nothing more.
3. Print one JSON line: pending node device requests and paired node
   devices, cut to ids, names, systems, roles and times (never a token),
   and the job's result.
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

REQUEST = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
DEVICE = re.compile(r"[0-9a-f]{32,128}")
JOBS = ("list", "approve", "reject", "remove")
# How long to wait for the app's node request after the device approval.
NODE_WAIT_S = 90


def parse(argv: list) -> tuple[str, str, list]:
    refused = []
    if "--refused" in argv:
        at = argv.index("--refused")
        argv, refused = argv[:at], argv[at + 1:]
    if not all(DEVICE.fullmatch(d) for d in refused):
        raise SystemExit("invalid refused device id")
    if len(argv) == 1 and argv[0] == "list":
        return "list", "", refused
    if len(argv) == 2 and argv[0] in ("approve", "reject") and REQUEST.fullmatch(argv[1]):
        return argv[0], argv[1], refused
    if len(argv) == 2 and argv[0] == "remove" and DEVICE.fullmatch(argv[1]):
        return argv[0], argv[1], refused
    raise SystemExit(__doc__.split("\n\n")[1])


def gateway_rpc(cli: list):
    home = Path.home()
    config = json.loads((home / ".openclaw/openclaw.json").read_text())
    password = json.loads((home / ".arcforge/secrets.json").read_text())["gateway"]["password"]
    port = config["gateway"].get("port", 18789)
    if not isinstance(port, int) or not 1024 <= port <= 65535:
        raise ValueError("invalid local Gateway port")
    env = dict(os.environ, OPENCLAW_GATEWAY_PASSWORD=password, OPENCLAW_GATEWAY_PORT=str(port),
               OPENCLAW_STATE_DIR=str(home / ".openclaw"), OPENCLAW_CONFIG_PATH=str(home / ".openclaw/openclaw.json"))
    for key in ("OPENCLAW_GATEWAY_TOKEN", "OPENCLAW_GATEWAY_URL", "OPENCLAW_AGENT_DIR"):
        env.pop(key, None)

    def rpc(method, params=None):
        command = cli + ["gateway", "call", method, "--expect-url", f"ws://127.0.0.1:{port}", "--json"]
        if params is not None:
            command += ["--params", json.dumps(params)]
        result = subprocess.run(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        if result.returncode != 0:
            raise ValueError(f"private Gateway RPC {method} failed; no credential or response body logged")
        return json.loads(result.stdout)
    return rpc


def text(value, size=80) -> str:
    return value[:size] if isinstance(value, str) else ""


def roles(item: dict) -> list:
    found = item.get("roles") if isinstance(item.get("roles"), list) else [item.get("role")]
    return [r[:32] for r in found if isinstance(r, str)][:8]


def is_node(item: dict) -> bool:
    return "node" in roles(item)


def last_used(device: dict):
    tokens = device.get("tokens")
    times = [t.get("lastUsedAtMs") for t in tokens if isinstance(t, dict)] if isinstance(tokens, list) else []
    times = [t for t in times if isinstance(t, int)]
    return max(times) if times else None


def view(devices: dict, nodes: dict) -> dict:
    """The console's list: node devices only, cut to safe fields."""
    online = {n.get("nodeId") for n in nodes.get("nodes", []) if isinstance(n, dict) and n.get("connected")}
    pending = [{"id": r["requestId"], "device_id": r["deviceId"], "name": text(r.get("displayName")),
                "platform": text(r.get("platform")), "roles": roles(r), "requested_at": r.get("ts", 0)}
               for r in devices.get("pending", []) if isinstance(r, dict) and is_node(r)
               and REQUEST.fullmatch(str(r.get("requestId"))) and DEVICE.fullmatch(str(r.get("deviceId")))]
    paired = [{"id": d["deviceId"], "name": text(d.get("operatorLabel") or d.get("displayName")),
               "platform": text(d.get("platform")), "roles": roles(d), "connected": d["deviceId"] in online,
               "last_seen": last_used(d)}
              for d in devices.get("paired", []) if isinstance(d, dict) and is_node(d)
              and DEVICE.fullmatch(str(d.get("deviceId")))]
    return {"requests": pending[:100], "devices": paired[:100]}


def run(job: str, target: str, refused: list, rpc, wait=time.sleep) -> dict:
    result = "ok"
    listed = rpc("device.pair.list")
    for r in listed.get("pending", []):
        if isinstance(r, dict) and r.get("deviceId") in refused and r.get("requestId"):
            rpc("device.pair.reject", {"requestId": r["requestId"]})
    if job == "approve":
        request = next((r for r in listed.get("pending", []) if isinstance(r, dict) and r.get("requestId") == target), None)
        if request is None:
            result = "gone"
        elif request.get("deviceId") in refused:
            result = "refused"
        else:
            device = request["deviceId"]
            rpc("device.pair.approve", {"requestId": target})
            result = "commands-waiting"
            for _ in range(NODE_WAIT_S // 5):
                surface = next((n for n in rpc("node.pair.list").get("pending", [])
                                if isinstance(n, dict) and n.get("nodeId") == device), None)
                if surface:
                    rpc("node.pair.approve", {"requestId": surface["requestId"]})
                    result = "ok"
                    break
                wait(5)
    elif job == "reject":
        if any(isinstance(r, dict) and r.get("requestId") == target for r in listed.get("pending", [])):
            rpc("device.pair.reject", {"requestId": target})
        else:
            result = "gone"
    elif job == "remove":
        rpc("device.pair.remove", {"deviceId": target})
    return {"result": result, **view(rpc("device.pair.list"), rpc("node.list", {}))}


def main(argv: list) -> int:
    job, target, refused = parse(argv)
    cli = json.loads(os.environ.get("OPENCLAW_CLI_JSON", '["openclaw"]'))
    print(json.dumps(run(job, target, refused, gateway_rpc(cli))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
