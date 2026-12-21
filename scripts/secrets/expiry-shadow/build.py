"""Build a fresh directory from a specific local Git commit. Never install it."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
BASE = "scripts/secrets/expiry-shadow/"
FILES = {
    "report.py": BASE + "report.py",
    "expiry-watch": "scripts/secrets/expiry-watch",
    "register.toml": "docs/secrets/register.toml",
    "arcforge-expiry-shadow.service": BASE + "arcforge-expiry-shadow.service",
    "arcforge-expiry-shadow.timer": BASE + "arcforge-expiry-shadow.timer",
    "collector.alloy.example": BASE + "collector.alloy.example",
}


def build(commit, dest):
    if not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError("supply a full local commit ID")
    if subprocess.check_output(["git", "cat-file", "-t", commit], cwd=ROOT).strip() != b"commit":
        raise ValueError("expected a commit")
    dest.mkdir(mode=0o700)
    manifest = {"source": commit}
    for name, source in FILES.items():
        data = subprocess.check_output(["git", "cat-file", "blob", commit + ":" + source], cwd=ROOT)
        (dest / name).write_bytes(data)
        manifest[name] = hashlib.sha256(data).hexdigest()
    (dest / "inputs.json").write_text(json.dumps(manifest, sort_keys=True) + "\n", encoding="ascii")


if __name__ == "__main__":
    build(sys.argv[1], Path(sys.argv[2]))
