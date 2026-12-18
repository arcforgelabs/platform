"""Gateway entry point for the attended personal Sure handoff."""
import json
import re
import subprocess
import sys
from pathlib import Path


def bundle(state):
    root = Path(__file__).resolve().parent
    auth = state["sure_personal_activation"]["value"]
    business = state["sure_finance_activation"]["value"]
    for field, pattern in {
        "client_secret": r"[A-Za-z0-9._-]{16,256}",
        "owner_subject": r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}",
        "owner_email": r"[a-z0-9][a-z0-9._+-]*@[a-z0-9-]+(?:[.][a-z0-9-]+)+",
    }.items():
        if not re.fullmatch(pattern, auth[field]):
            raise ValueError()
        if (auth[field] == business[field]) != (field != "client_secret"):
            raise ValueError()
    files = {name: (root / name).read_text() for name in (
        "compose.yaml", "sure-personal.service", "sure.env.tftpl", "redbark_boundary.rb")}
    files["bind-owner.rb"] = (root.parent / "bind-owner.rb").read_text()
    # The only executable content is the reviewed installer. Credentials travel
    # as data over the pinned connection, never as shell arguments.
    return (root / "install.py").read_text() + "\ninstall(" + repr(files) + ", " + repr({
        k: auth[k] for k in ("owner_email", "owner_subject", "client_secret")
    }) + ")\n"


if __name__ == "__main__":
    try:
        payload = bundle(json.load(sys.stdin))
        subprocess.run(["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
                        "-o", "HostKeyAlias=sure-1", "-o", "ConnectTimeout=10",
                        "-o", "ForwardAgent=no", "-o", "ClearAllForwardings=yes",
                        "root@sure-1", "/usr/bin/python3 -IB -"], input=payload, text=True,
                       check=True, timeout=720, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError):
        sys.exit("Personal Sure activation incomplete. Check the personal service before retrying.")
    print("Personal Sure healthy on loopback")
