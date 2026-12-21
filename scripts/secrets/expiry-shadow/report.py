"""Render only the isolated expiry gauges from one reviewed, read-only release."""

import hashlib
import json
from pathlib import Path
import re
import runpy
import sys
import time
import tomllib

ROOT = Path(__file__).resolve().parent
OUTPUT = Path("/var/lib/arcforge-expiry-shadow/register.prom")
PREFIX = "arcforge_expiry_shadow_"


def render(root, output):
    manifest = json.loads((root / "inputs.json").read_bytes())
    if not re.fullmatch("[0-9a-f]{40}", manifest["source"]):
        raise ValueError("invalid source")
    for name in ("report.py", "expiry-watch", "register.toml"):
        path = root / name
        if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != manifest[name]:
            raise ValueError("release mismatch")
    # This immutable release contains the same reader as the gateway.
    # Import its pure renderer without entering main or the issue workflow.
    watch = runpy.run_path(str(root / "expiry-watch"))
    register = tomllib.loads((root / "register.toml").read_text(encoding="utf-8"))
    if watch["validate"](register):
        raise ValueError("invalid input")
    now = int(time.time())
    data = watch["textfile"](register, now)
    lines = []
    count = 0
    for line in data.split("\n"):
        if not line:
            continue
        match = re.fullmatch(
            r"(# (?:HELP|TYPE) )?arcforge_secret_"
            r"(next_date_timestamp_seconds|register_rows|register_last_run_timestamp_seconds)"
            r"([ {].*)", line)
        if not match or "\r" in line:
            raise ValueError("unexpected metric")
        header, metric, rest = match.groups()
        lines.append((header or "") + PREFIX + metric + rest)
        count += int(not header and metric == "next_date_timestamp_seconds")
    if not count or count > 240:
        raise ValueError("unexpected series count")
    lines.append(f"{PREFIX}deadline_rows {count}")
    lines.append(f'{PREFIX}release_info{{source="{manifest["source"]}",'
                 f'register_sha256="{manifest["register.toml"]}",'
                 f'reader_sha256="{manifest["expiry-watch"]}"}} 1')
    receipt = json.dumps({"source": manifest["source"], "register_sha256": manifest["register.toml"],
                          "reader_sha256": manifest["expiry-watch"], "rows": len(register["secret"]),
                          "deadlines": count, "completed": now}, sort_keys=True)
    watch["write_atomic"](output, "\n".join(lines) + "\n")
    print(receipt)


if __name__ == "__main__":
    try:
        render(ROOT, OUTPUT)
    except Exception:
        # Never send exception details, register contents or label values to journald.
        sys.exit("Expiry report failed. Check release integrity, input and output permissions.")
