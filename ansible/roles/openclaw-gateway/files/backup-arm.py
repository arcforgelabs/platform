#!/usr/bin/python3 -I
"""Start backups on a customer Gateway once the customer's passphrase is there.

    backup-arm.py --name <store entry> --marker <file> -- <backup enable args>

The customer holds the backup passphrase (Samuel, 11 Nov 2026). They put it in
the stock Control UI page Settings -> Secrets as a protected secret, which is
write-only: no command, chat or agent can read it back. The config points the
offsite location at it with a store SecretRef. This script only runs stock CLI
steps, in order, and stops at the first one that is not ready:

1. `openclaw secrets store list --json`: is the entry there, as kind "secret"?
   (Names only. Upstream never lists a secret value.) If not, "waiting".
2. `openclaw storage init offsite`: a new bucket folder gets its marker; an
   old one is checked against the passphrase. A different passphrase fails
   with "wrong-key", so a rebuilt host never starts a second chain.
3. `openclaw storage test offsite`: a write, read and delete cycle.
4. `openclaw backup enable <args>`, then the marker file, so it runs once.

The script never sees the passphrase. It prints one JSON line:
{"result": "on" | "waiting" | "failed", "reason": ...}. Exit 0 for on and
waiting, 1 for failed. A systemd timer runs it until the marker exists.
"""
import argparse
import json
import os
import subprocess
import sys

CLI = ["bash", "-lc", 'exec openclaw "$@"', "openclaw"]
WRONG_KEY = "wrong encryption passphrase"


def run(cli, args):
    return subprocess.run(cli + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, timeout=600, check=False)


def has_entry(cli, name):
    out = run(cli, ["secrets", "store", "list", "--json"])
    if out.returncode:
        raise RuntimeError("store-list")
    entries = json.loads(out.stdout or "[]")
    return any(e.get("name") == name and e.get("kind") == "secret" for e in entries)


def arm(cli, name, marker, enable_args):
    if os.path.exists(marker):
        return {"result": "on"}
    if not has_entry(cli, name):
        return {"result": "waiting", "reason": "no-passphrase"}
    init = run(cli, ["storage", "init", "offsite"])
    if init.returncode:
        text = (init.stdout + init.stderr).lower()
        return {"result": "failed", "reason": "wrong-key" if WRONG_KEY in text else "storage-init"}
    for step, args in (("storage-test", ["storage", "test", "offsite"]),
                       ("backup-enable", ["backup", "enable"] + enable_args)):
        if run(cli, args).returncode:
            return {"result": "failed", "reason": step}
    with open(marker, "w"):
        pass
    return {"result": "on", "changed": True}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--name", required=True)
    p.add_argument("--marker", required=True)
    p.add_argument("enable", nargs=argparse.REMAINDER)
    a = p.parse_args(argv)
    enable = a.enable[1:] if a.enable[:1] == ["--"] else a.enable
    try:
        result = arm(CLI, a.name, a.marker, enable)
    except (RuntimeError, ValueError, subprocess.TimeoutExpired) as e:
        result = {"result": "failed", "reason": str(e) if isinstance(e, RuntimeError) else type(e).__name__}
    print(json.dumps(result))
    return 1 if result["result"] == "failed" else 0


if __name__ == "__main__":
    sys.exit(main())
