"""Fetch one approved plan into a private workspace using a GitHub job identity."""

from datetime import datetime, timezone
import hashlib
import hmac
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.error import URLError
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit
from urllib.request import ProxyHandler, Request, build_opener

from recovery import NoRedirect


BAO = "https://prod-forge-openbao.tail652898.ts.net:8200"
AUTH_MOUNT = "jwt-runner-canary-github"
AUDIENCE = "arcforge-runner-canary-plan"
R2_HOST = "fdc03af65091401927c0557d895df743.r2.cloudflarestorage.com"
R2_BUCKET = "arcforge-platform-tfstate-runner-canary"
MAX_PLAN_BYTES = 32 * 1024 * 1024
MAX_METADATA_BYTES = 64 * 1024
SHA256 = re.compile(r"[0-9a-f]{64}")
GRANT_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
RUN_ID = re.compile(r"[1-9][0-9]{0,19}")


class Refused(ValueError):
    """A request failed without exposing its credentials in the diagnostic."""


def fetch(opener, url, stage, *, headers=None, payload=None, limit=MAX_METADATA_BYTES):
    try:
        with opener.open(Request(url, data=payload, headers=headers or {}), timeout=20) as response:
            result = response.read(limit + 1)
    except (URLError, OSError, ValueError, HTTPException) as error:
        raise Refused(f"{stage} request failed") from error
    if len(result) > limit:
        raise Refused(f"{stage} response exceeded its size limit")
    return result


def metadata(opener, url, stage, **kwargs):
    try:
        return json.loads(fetch(opener, url, stage, **kwargs))
    except (UnicodeError, json.JSONDecodeError) as error:
        raise Refused(f"{stage} returned invalid metadata") from error


def oidc_url(raw, audience=AUDIENCE):
    parsed = urlsplit(raw)
    host = parsed.hostname or ""
    if (
        parsed.scheme != "https" or parsed.netloc != host
        or not host.endswith(".actions.githubusercontent.com") or parsed.fragment
        or "audience" in parse_qs(parsed.query, keep_blank_values=True)
    ):
        raise Refused("GitHub identity endpoint refused")
    query = "&".join(filter(None, (parsed.query, urlencode({"audience": audience}))))
    return urlunsplit(parsed._replace(query=query))


def check_pointer(pointer, grant, digest):
    expires = pointer["expires_at"]
    if pointer["grant_id"] != grant or pointer["plan_sha256"] != digest or type(expires) is not int:
        raise Refused("private pointer does not match this grant and plan")
    now = time.time()
    if not now < expires <= now + 600:
        raise Refused("private pointer has expired or exceeds ten minutes")
    url = pointer["download_url"]
    parsed = urlsplit(url)
    if (parsed.scheme, parsed.netloc, parsed.path, parsed.fragment) != (
        "https", R2_HOST, f"/{R2_BUCKET}/plans/{grant}/{digest}.tfplan", "",
    ) or not parsed.query:
        raise Refused("private pointer does not name the exact R2 object")
    try:
        query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
        algorithms = query["X-Amz-Algorithm"]
        signed_at, = query["X-Amz-Date"]
        lifetime, = query["X-Amz-Expires"]
        signature, = query["X-Amz-Signature"]
        if algorithms != ["AWS4-HMAC-SHA256"] or not SHA256.fullmatch(signature):
            raise ValueError("wrong signature format")
        if re.fullmatch(r"[0-9]{8}T[0-9]{6}Z", signed_at) is None or re.fullmatch(r"[1-9][0-9]{0,2}", lifetime) is None:
            raise ValueError("invalid signing time")
        issued = datetime.strptime(signed_at, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).timestamp()
    except (KeyError, ValueError) as error:
        raise Refused("private pointer has an invalid R2 signature or lifetime") from error
    if int(lifetime) > 600 or not issued <= now < issued + int(lifetime) <= expires:
        raise Refused("R2 signature is outside the private pointer's lifetime")
    return url


def download_plan(grant, digest, destination, *, environment=os.environ, opener=None):
    if not GRANT_ID.fullmatch(grant) or not SHA256.fullmatch(digest):
        raise Refused("an exact grant ID and saved-plan digest are required")
    run = environment["GITHUB_RUN_ID"]
    if not RUN_ID.fullmatch(run) or environment["GITHUB_RUN_ATTEMPT"] != "1":
        raise Refused("this GitHub job attempt is ineligible")
    if destination.parent.stat().st_mode & 0o077:
        raise Refused("saved-plan directory must be private to the job")
    if opener is None:
        opener = build_opener(ProxyHandler({}), NoRedirect())
    identity = metadata(
        opener, oidc_url(environment["ACTIONS_ID_TOKEN_REQUEST_URL"]), "GitHub identity",
        headers={"Authorization": f"Bearer {environment['ACTIONS_ID_TOKEN_REQUEST_TOKEN']}"},
    )["value"]
    login = metadata(
        opener, f"{BAO}/v1/auth/{AUTH_MOUNT}/login", "OpenBao job login",
        headers={"Content-Type": "application/json"},
        payload=json.dumps({"role": f"plan-{run}", "jwt": identity}).encode(),
    )
    pointer = metadata(
        opener, f"{BAO}/v1/runner-canary/data/github-plans/{run}", "OpenBao plan pointer",
        headers={"X-Vault-Token": login["auth"]["client_token"]},
    )["data"]["data"]
    url = check_pointer(pointer, grant, digest)
    plan = fetch(opener, url, "R2 saved plan", limit=MAX_PLAN_BYTES)
    if not hmac.compare_digest(hashlib.sha256(plan).hexdigest(), digest):
        raise Refused("saved plan digest mismatch")
    if time.time() >= pointer["expires_at"]:
        raise Refused("private pointer expired during download")
    with os.fdopen(os.open(destination, os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600), "wb") as output:
        output.write(plan)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("Usage: github_plan.py <grant-id> <plan-sha256> <private-destination>")
    try:
        download_plan(sys.argv[1], sys.argv[2], Path(sys.argv[3]))
    except Refused as error:
        sys.exit(str(error))
    except (OSError, TypeError, ValueError, KeyError):
        sys.exit("GitHub plan access failed due to missing or invalid configuration")
    print(f"Verified saved plan SHA-256 {sys.argv[2]}")
