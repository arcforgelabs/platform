#!/usr/bin/env python3
"""Validate the proposed policy without changing the tailnet (external data)."""
import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.tailscale.com/api/v2"


def validate(policy):
    credentials = urllib.parse.urlencode({
        "client_id": os.environ["TAILSCALE_OAUTH_CLIENT_ID"],
        "client_secret": os.environ["TAILSCALE_OAUTH_CLIENT_SECRET"],
        "grant_type": "client_credentials",
    }).encode()
    # Do not request scopes. Use only the existing client's permissions.
    request = urllib.request.Request(API + "/oauth/token", data=credentials)
    with urllib.request.urlopen(request, timeout=30) as response:
        token = json.load(response)["access_token"]
    request = urllib.request.Request(
        API + "/tailnet/-/acl/validate",
        data=policy,
        headers={"Authorization": "Bearer " + token,
                 "Content-Type": "application/hujson"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        if response.status != 200:
            raise ValueError("unexpected validation status")
        # Tailscale reports failed tests with HTTP 200 and a nonempty object.
        # Empty bodies and {} mean success. Fail closed on any other result.
        body = response.read()
        if body.strip() and json.loads(body) != {}:
            raise ValueError("policy tests or validation did not pass")
    return {"validated_sha256": hashlib.sha256(policy).hexdigest()}


def main():
    try:
        policy = json.load(sys.stdin)["policy"].encode()
        result = validate(policy)
    except urllib.error.HTTPError as error:
        # A response can contain policy details. Never log it or credentials.
        print(f"Tailscale policy validation failed (HTTP {error.code}). "
              "Check policy tests and plan-client access; no policy was applied.",
              file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError):
        print("Tailscale policy validation failed. Check input, credentials, "
              "and API access; no policy was applied.", file=sys.stderr)
        return 1
    json.dump(result, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
