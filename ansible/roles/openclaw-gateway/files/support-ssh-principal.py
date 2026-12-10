#!/usr/bin/python3 -I
"""Print one OpenSSH principal only for an active box grant and staff member."""

from datetime import datetime, timezone
from http.client import HTTPException, HTTPSConnection
import json
from pathlib import Path
import re
import sys


CONFIG = Path("/etc/ssh/arcforge-principals/group-support.json")
SUPPORT_DOMAIN = "arcforge.au"
EMAIL = re.compile(r"([a-z0-9][a-z0-9._+-]{0,63})@" + re.escape(SUPPORT_DOMAIN), re.ASCII)
BOX = re.compile(r"[bc][0-9a-hjkmnp-tv-z]{5}", re.ASCII)
EXPIRY = re.compile(r"[0-9]{14}", re.ASCII)
TOKEN = re.compile(r"[a-f0-9]{64}", re.ASCII)


def allowed_principal(identity, config):
    email = EMAIL.fullmatch(identity)
    expiry = config["expiry"]
    box = config["box"]
    token = config["token"]
    if not (email and EXPIRY.fullmatch(expiry) and BOX.fullmatch(box) and TOKEN.fullmatch(token)):
        return ""
    until = datetime.strptime(expiry, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) >= until:
        return ""

    # OpenSSH first verifies the signing CA and passes the signed key ID.
    # Keep the lookup bounded, with no proxy, redirects, or positive cache.
    connection = HTTPSConnection("support-ssh-auth.arcforge.space", timeout=3)
    try:
        connection.request("POST", "/" + box, headers={
            "Authorization": "Bearer " + token,
            "X-Support-Identity": identity,
        })
        if connection.getresponse().status != 204:
            return ""
    finally:
        connection.close()

    # sshd checks the resulting principal and expiry again during auth.
    # Its acceptance log records the full certificate ID and serial.
    return f'restrict,pty,expiry-time="{expiry}Z" {email[1]}'


def main():
    if len(sys.argv) != 2:
        return
    try:
        result = allowed_principal(sys.argv[1], json.loads(CONFIG.read_text()))
    except (OSError, HTTPException, KeyError, ValueError, TypeError):
        # No fallback authorization and no credentials or remote response in logs.
        return
    if result:
        print(result)


if __name__ == "__main__":
    main()
