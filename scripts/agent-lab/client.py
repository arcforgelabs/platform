"""Synthetic fixtures only. The installed connector handles signed inventory RPCs."""
from concurrent.futures import ThreadPoolExecutor
import json
import hashlib
import subprocess
import sys
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

AGENTS = {
    "bst234": ("bst234", 18953, "main"),
    "bbc123": ("bbc123", 18951, "main"),
    "bef456": ("bef456", 18952, "main"),
    "bnv789": ("bef456", 18952, "bnv789"),
}
RUNTIME = "/opt/arc-agent-lab"


def call(host, port, method, params, lease=None):
    unit = "arc-agent-lab-" + host
    socket = Path("/run/arc-agent-vms") / host
    vm = socket.is_socket()
    subprocess.run(["systemctl", "is-active", "--quiet", unit + ("-tunnel" if vm else "")], check=True, timeout=2)
    home = "/var/lib/" + unit
    props = ["DynamicUser=yes", "User=" + unit, "StateDirectory=" + unit, "StateDirectoryMode=0700",
             "WorkingDirectory=" + home, "PrivateTmp=yes", "ProtectHome=yes", "IPAddressDeny=any",
             "IPAddressAllow=localhost", "NoNewPrivileges=yes", "UMask=0077"]
    cmd = ["systemd-run", "--quiet", "--pipe", "--wait", "--collect",
           *["--property=" + p for p in props], "/usr/bin/env", "-i", "HOME=" + home,
           "OPENCLAW_NO_RESPAWN=1", "PATH=" + RUNTIME + ":/usr/bin:/bin", RUNTIME + "/current/node",
           RUNTIME + "/current/npm/node_modules/openclaw/openclaw.mjs"]
    if vm:
        import shlex
        # Fixed SSH master only. Never fall back to another identity or network connection.
        cmd = ["ssh", "-S", str(socket), "-o", "ProxyCommand=false", "lab@127.0.0.1",
               "cd / && sudo -u openclaw -H env HOME=" + home +
               " OPENCLAW_NO_RESPAWN=1 sh -c " + shlex.quote('cd "$HOME" && exec "$@"') + " sh",
               *cmd[-2:]]
    def invoke(command, **options):
        if vm:
            command = command[:6] + [command[6] + " " + shlex.join(command[7:])]
        return subprocess.run(command, **options)
    if lease:
        source = Path(__file__).with_name("rpc.mjs").read_text()
        cmd = cmd[:-2] + ["/usr/bin/flock", "inventory.lock", RUNTIME + "/current/node", "--input-type=module", "-e", source]
        result = invoke(cmd, input=json.dumps(lease).encode(), capture_output=True, timeout=16, check=True)
        return json.loads(result.stdout)
    if method == "dashboard":
        cmd += ["dashboard", "--json", "--no-open"]
    else:
        cmd += ["gateway", "call", method,
           "--port", str(port), "--expect-url", f"ws://127.0.0.1:{port}",
           "--json", "--timeout", "4000", "--params", json.dumps(params)]
    result = invoke(cmd, capture_output=True, timeout=7, check=True)
    return json.loads(result.stdout)


def read(agent, config=None):
    host, port, upstream = AGENTS[agent]
    config = config or call(host, port, "agents.list", {})
    entry, = [item for item in config["agents"] if item["id"] == upstream]
    name = entry["name"]
    avatar = entry.get("identity", {}).get("avatar", "")
    if not isinstance(avatar, str) or len(avatar) > 16000 or not re.fullmatch(r"data:image/(webp|jpeg|png);base64,[A-Za-z0-9+/]+={0,2}", avatar):
        avatar = None
    return dict(name=name, avatar=avatar, revision=hashlib.sha256(json.dumps([name, avatar]).encode()).hexdigest(), url=f"http://127.0.0.1:{port}/chat/{upstream}")


def request(data):
    if data == {}:
        with ThreadPoolExecutor(3) as pool:
            configs = {host: pool.submit(call, host, port, "agents.list", {})
                       for host, port, upstream in AGENTS.values() if upstream == "main"}
        return {agent: read(agent, configs[host].result()) for agent, (host, _, _) in AGENTS.items()}
    agent = data["agent"]
    if set(data) == {"agent", "launch"} and data["launch"] is True:
        host, port, upstream = AGENTS[agent]
        browser = urlsplit(call(host, port, "dashboard", {})["browserUrl"])
        fields = parse_qs(browser.fragment, strict_parsing=True)
        if (browser.geturl().split("#")[0] != f"http://127.0.0.1:{port}/"
                or set(fields) != {"bootstrapToken", "bootstrapProfile", "gatewayUrl"}
                or fields["gatewayUrl"] != [f"ws://127.0.0.1:{port}"]):
            raise ValueError("unexpected dashboard")
        return {"url": browser._replace(path="/chat", query=f"session=agent:{upstream}:main").geturl()}
    if set(data) == {"agent"}:
        return read(agent)
    host, port, upstream = AGENTS[agent]
    if data.get("pin") is True:
        return {"publicKey": Path(f"/var/lib/arc-agent-lab-{host}/inventory.pub").read_text().strip()}
    method = data["method"]
    query = data["query"]
    if method in ("arcforge.inventory.rename", "arcforge.inventory.picture"):
        op = data["approved"]
        if (op["target"]["agentId"] != agent or op["target"]["upstreamAgentId"] != upstream
                or op["operationId"] != query["operationId"]):
            raise ValueError()
    elif method != "arcforge.inventory.read" or "approved" in data:
        raise ValueError()
    return call(host, port, method, query, data)


if __name__ == "__main__":
    try:
        print(json.dumps(request(json.loads(sys.stdin.buffer.read(720000)))))
    except Exception:
        sys.exit("Agent Lab operation unavailable")
