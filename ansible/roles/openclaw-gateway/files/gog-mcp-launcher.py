#!/usr/bin/python3 -I
"""Run under a dedicated service UID with a systemd-provided credential."""
import os
from pathlib import Path
import subprocess

def launch(binary, home, email, credential):
    try:
        password = credential.read_text()
    except OSError:
        raise SystemExit("Missing gog credential") from None
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(home),
           "GOG_KEYRING_BACKEND": "file", "GOG_KEYRING_PASSWORD": password}
    args = [binary, "--account", email, "--client", "internal", "--no-input", "--readonly"]
    # Offline keyring check. Never consume MCP stdin or emit account data.
    import json
    status = subprocess.check_output(args + ["--json", "auth", "list"], env=env,
                                     stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
    if not any(a.get("email") == email and a.get("client") == "internal" and "calendar" in (a.get("services") or [])
               for a in json.loads(status).get("accounts", [])):
        raise SystemExit("Expected gog keyring account unavailable")
    os.execve(binary, args + ["mcp"], env)

if __name__ == "__main__":
    launch("/usr/local/bin/gog", Path("/var/lib/roboforge-gog"), "arc@arcforge.au",
           Path(os.environ["CREDENTIALS_DIRECTORY"]) / "gog-keyring")
