#!/usr/bin/env python3
"""Place a decrypted Cato pilot bundle in the existing WSL pairing profile."""
import base64
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import sys
import tempfile


def connector_public_key(connector):
    result = subprocess.run(
        ["/usr/bin/openssl", "pkey", "-in", str(connector), "-pubout", "-outform", "DER"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
        timeout=5, check=False,
    )
    # SubjectPublicKeyInfo for Ed25519, followed by its raw 32-byte public key.
    prefix = bytes.fromhex("302a300506032b6570032100")
    if result.returncode or not result.stdout.startswith(prefix) or len(result.stdout) != len(prefix) + 32:
        raise ValueError("Cato's connector is not an Ed25519 key")
    return base64.urlsafe_b64encode(result.stdout[len(prefix):]).decode().rstrip("=")


def install(payload, account, pairing_id, expected_key):
    user = pwd.getpwuid(os.getuid())
    if user.pw_name != "arcforge-local-pilot":
        raise ValueError("run as the Cato service user")
    if (not re.fullmatch(r"c[0-9a-hjkmnp-tv-z]{5}", account) or
            not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", pairing_id) or
            not re.fullmatch(r"[A-Za-z0-9_-]{43}", expected_key)):
        raise ValueError("expected the verified account, pairing ID and public key")
    if (not isinstance(payload, dict) or set(payload) !=
            {"account", "id", "tunnel_token", "report_id", "report_secret"} or
            payload["account"] != account or payload["id"] != pairing_id or
            any(not isinstance(payload[key], str) or not re.fullmatch(r"[!-~]{12,2048}", payload[key])
                for key in ("tunnel_token", "report_id", "report_secret"))):
        raise ValueError("the bundle does not match the verified Cato pairing")

    profile = Path(user.pw_dir, ".arcforge-local")
    directory = profile.lstat()
    if not stat.S_ISDIR(directory.st_mode) or directory.st_uid != os.getuid() or directory.st_mode & 0o077:
        raise ValueError("Cato's pairing profile must be a private directory")
    connector = profile / "connector.pem"
    identity = connector.lstat()
    if not stat.S_ISREG(identity.st_mode) or identity.st_uid != os.getuid() or identity.st_mode & 0o077:
        raise ValueError("Cato's existing connector key must be private")
    if connector_public_key(connector) != expected_key:
        raise ValueError("Cato's connector key does not match the Arc Forge pairing")
    target = profile / "browser-pilot"
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix=".browser-pilot.", dir=profile) as temp:
        staged = Path(temp)
        (staged / "tunnel.token").write_text(payload["tunnel_token"] + "\n", encoding="utf-8")
        (staged / "report-token.json").write_text(
            json.dumps({key: payload[key] for key in ("report_id", "report_secret")}) + "\n",
            encoding="utf-8",
        )
        (staged / "pairing.env").write_text(
            f"CATO_PAIRED_ACCOUNT={account}\nCATO_ENROLLMENT_ID={pairing_id}\n", encoding="utf-8"
        )
        # The initial staging directory may exist, but must still be empty.
        # An active grant or a completed earlier delivery requires separate rotation.
        os.rename(staged, target)


def main():
    if len(sys.argv) != 4:
        raise SystemExit("usage: receive-browser-pilot.py ACCOUNT PAIRING_ID CONNECTOR_PUBLIC_KEY")
    payload = sys.stdin.buffer.read(8193)
    if len(payload) > 8192:
        raise SystemExit("the pilot bundle exceeds its size limit")
    try:
        data = json.loads(payload)
    except (UnicodeError, ValueError):
        raise SystemExit("the pilot bundle is not valid JSON") from None
    try:
        install(data, *sys.argv[1:])
    except ValueError as error:
        raise SystemExit(str(error)) from None
    except (OSError, subprocess.TimeoutExpired):
        raise SystemExit("could not place the pilot credentials in the private profile") from None
    print("Cato pilot credentials installed.")


if __name__ == "__main__":
    main()
