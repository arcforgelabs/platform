"""Prepare the named Ubuntu recipient or run the Robo Forge storage drill."""

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


JOURNAL = "roboforge-drill-a7d43421"
NAMESPACE = "archive-df32a702-6ac7-4f10-b2e8-1dfdc4e7968d"
POINT = "20261213T110540Z-a7d43421.tar.gz"


def openssl(*args, data=None):
    return subprocess.run(
        ["/usr/bin/openssl", *args], input=data, capture_output=True, check=True, timeout=30,
    ).stdout


def prepare(work):
    work.mkdir(mode=0o700)
    openssl("req", "-x509", "-newkey", "rsa:3072", "-noenc", "-days", "1",
            "-subj", "/CN=Robo Forge one-time restore", "-keyout", str(work / "recipient.key"),
            "-out", str(work / "recipient.pem"))
    public(work)


def public(work):
    der = openssl("x509", "-in", str(work / "recipient.pem"), "-outform", "DER")
    print(json.dumps({"recipient_sha256": hashlib.sha256(der).hexdigest(),
                      "recipient_certificate": base64.b64encode(der).decode("ascii")}))


def verify(work, checker, cli):
    receipt = json.load(sys.stdin)
    if receipt["journal"] != JOURNAL:
        raise ValueError("the recovery input names another job")
    config = openssl("cms", "-decrypt", "-inform", "DER", "-binary",
                     "-recip", str(work / "recipient.pem"), "-inkey", str(work / "recipient.key"),
                     data=base64.b64decode(receipt["sealed_config"], validate=True))
    storage_config = json.loads(config)
    offsite = storage_config["storage"]["locations"]["offsite"]
    settings = offsite["settings"]
    if (offsite["provider"], settings["accountId"], settings["bucket"], settings["prefix"]) != (
            "r2", "fdc03af65091401927c0557d895df743", "c235hc-gw-backups", "openclaw"):
        raise ValueError("the recovery input names another storage location")
    with tempfile.TemporaryDirectory(prefix="roboforge-config-", dir="/dev/shm") as secret, (
            tempfile.TemporaryDirectory(prefix="inspection-", dir=work)) as scratch:
        path = Path(secret) / "config.json"
        keys_path = Path(secret) / "keys.json"
        keys = {key: settings.pop(key) for key in ("accessKeyId", "secretAccessKey", "sessionToken")}
        keys_path.write_text(json.dumps(keys), encoding="utf-8")
        storage_config["secrets"] = {"providers": {"recovery": {"source": "file", "mode": "json",
                                                               "path": str(keys_path)}}}
        for key in keys:
            settings[key] = {"source": "file", "provider": "recovery", "id": f"/{key}"}
        path.write_text(json.dumps(storage_config), encoding="utf-8")
        env = {**os.environ, "HOME": scratch, "TMPDIR": scratch,
               "OPENCLAW_STATE_DIR": str(Path(scratch) / "cli"), "OPENCLAW_CONFIG_PATH": str(path)}
        return subprocess.run(
            ["/usr/bin/python3", checker, "--inspect-only", "--inspect-worktrees",
             "--namespace", NAMESPACE, "--point", POINT, "--cli-json", json.dumps(cli)],
            env=env, check=False, timeout=10800,
        ).returncode


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("work", type=Path)
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("prepare")
    subcommands.add_parser("public")
    verify_args = subcommands.add_parser("verify")
    verify_args.add_argument("checker")
    verify_args.add_argument("cli", nargs="+")
    args = parser.parse_args()
    os.umask(0o077)
    if args.command == "prepare":
        prepare(args.work)
        return 0
    if args.command == "public":
        public(args.work)
        return 0
    return verify(args.work, args.checker, args.cli)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError):
        sys.exit("Robo Forge recovery could not finish")
