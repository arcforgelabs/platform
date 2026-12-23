import json
import secrets
import sys
from pathlib import Path

port = int(sys.argv[1])
names = {18951: {"main": "Scout"}, 18952: {"main": "Luna", "bnv789": "Nova"}}[port]
file = Path(".openclaw/openclaw.json")
file.parent.mkdir(exist_ok=True, mode=0o700)
if not file.exists():
    with file.open("x") as output:
        json.dump(dict(
            gateway=dict(mode="local", bind="loopback", port=port,
                         auth=dict(mode="token", token=secrets.token_hex(32)),
                         controlUi=dict(allowedOrigins=[f"http://127.0.0.1:{port}"])),
            agents=dict(defaults=dict(systemAgent=dict(agentId="main"), skipBootstrap=True),
                        ownership="explicit", entries={
                            key: dict(name=name, identity=dict(name=name)) for key, name in names.items()
                        }),
            plugins=dict(slots=dict(memory="none")), tools=dict(deny=["*"]),
            browser=dict(enabled=False), discovery=dict(mdns=dict(mode="off")),
        ), output)

# One persistent Ed25519 identity per isolated gateway. Never put its private
# key in the OpenClaw configuration or in the Windows checkout.
import base64
import subprocess

private = Path("inventory.pem")
if not private.exists():
    with private.open("xb") as output:
        subprocess.run(["openssl", "genpkey", "-algorithm", "Ed25519"], stdout=output, check=True)
public = subprocess.check_output(["openssl", "pkey", "-in", str(private), "-pubout", "-outform", "DER"])
if len(public) != 44 or not public.startswith(bytes.fromhex("302a300506032b6570032100")):
    raise ValueError("Expected an Ed25519 lab key")
key = base64.urlsafe_b64encode(public[-32:]).decode().rstrip("=")
pin = Path("inventory.pub")
if pin.exists() and pin.read_text().strip() != key:
    raise ValueError("Unexpected lab identity rotation")
if not pin.exists():
    pin.write_text(key + "\n")

config = json.loads(file.read_text())
plugin = "arcforgelabs-connector"
plugins = config["plugins"]
plugins["allow"] = [plugin]
plugins["load"] = {"paths": [sys.argv[2]]}
entry = plugins.setdefault("entries", {}).setdefault(plugin, {})
entry["enabled"] = True
entry.setdefault("config", {}).setdefault("profileCursor", secrets.token_hex(32))
pending = file.with_suffix(".pending")
with pending.open("x") as output:
    json.dump(config, output)
pending.replace(file)
