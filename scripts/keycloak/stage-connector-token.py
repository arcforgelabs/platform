"""Prepare a private token file and a version-checked write for the fixed tunnel."""

import base64
import binascii
import json
import os
import re
import sys
from pathlib import Path


def claims(token):
    if not isinstance(token, str) or not 1 <= len(token) <= 4096:
        raise ValueError("token format")
    data = json.loads(base64.b64decode(token, validate=True))
    if not isinstance(data, dict) or any(not isinstance(data.get(key), str) for key in "ats"):
        raise ValueError("token claims")
    if not re.fullmatch(r"[a-f0-9]{32}", data["a"]) or not re.fullmatch(
        r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", data["t"]
    ):
        raise ValueError("tunnel identity")
    secret = base64.b64decode(data["s"], validate=True)
    if len(secret) < 32:
        raise ValueError("tunnel secret")
    return data["a"], data["t"], secret


def stage(directory):
    saved = json.loads((directory / "host.json").read_text())["tunnel_token"]
    current = json.loads((directory / "vault.json").read_text())["data"]
    token = current["data"]["token"]
    version = current["metadata"]["version"]
    desired, existing = claims(saved), claims(token)
    if desired[:2] != existing[:2] or type(version) is not int or version < 1:
        raise ValueError("tunnel identity or OpenBao version")
    if set(current["data"]) != {"token"}:
        raise ValueError("unexpected fields in the connector token slot")
    changed = desired[2] != existing[2]
    (directory / "tunnel-token").write_text(saved if changed else token)
    if changed:
        (directory / "update-version").write_text(str(version))


if __name__ == "__main__":
    os.umask(0o077)
    try:
        stage(Path(sys.argv[1]))
    except (IndexError, KeyError, OSError, TypeError, ValueError, binascii.Error):
        # Parser errors can include secret material. Emit only a fixed result.
        sys.exit(1)
