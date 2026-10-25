#!/usr/bin/env python3
"""Fetch live Tailscale policy + devices using a parsed creds file.

Secrets never go on argv. Creds are read from --creds (KEY=VALUE, no shell).
Writes auth via urllib; outputs policy JSON + devices TSV under --out.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

ALLOWED = {
    "TAILSCALE_API_KEY",
    "TAILSCALE_OAUTH_CLIENT_ID",
    "TAILSCALE_OAUTH_CLIENT_SECRET",
    "TAILSCALE_TAILNET",
    "TAILSCALE_BASE_URL",
}

OAUTH_SCOPES = (
    "policy_file:read devices:core:read devices:posture_attributes:read"
)


def die(msg: str, code: int = 1) -> None:
    print(f"export_fetch: {msg}", file=sys.stderr)
    raise SystemExit(code)


def parse_creds(path: str) -> dict[str, str]:
    out: dict[str, str] = {}
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            k = k.strip()
            if k not in ALLOWED:
                continue
            v = v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                v = v[1:-1]
            out[k] = v
    return out


def is_localhost_url(url: str) -> bool:
    try:
        p = urllib.parse.urlparse(url)
    except ValueError:
        return False
    host = (p.hostname or "").lower()
    return host in {"127.0.0.1", "localhost", "::1"}


def http_json(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
) -> Any:
    req = urllib.request.Request(url, data=body, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read()
            if not raw:
                return None
            return json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:500]
        die(f"{method} {url} HTTP {e.code}: {detail}")
    except urllib.error.URLError as e:
        die(f"{method} {url} failed: {e.reason}")


def mint_token(api: str, client_id: str, client_secret: str) -> str:
    body = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "client_secret": client_secret,
            "scope": OAUTH_SCOPES,
        }
    ).encode("utf-8")
    data = http_json(
        "POST",
        f"{api.rstrip('/')}/api/v2/oauth/token",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        body=body,
    )
    token = (data or {}).get("access_token")
    if not token:
        die("empty access token from OAuth")
    return str(token)


def write_devices_tsv(devices_payload: Any, dest: str) -> None:
    devices = devices_payload.get("devices", devices_payload if isinstance(devices_payload, list) else [])
    with open(dest, "w", encoding="utf-8") as out:
        out.write("# name\ttags\taddresses\n")
        for d in devices:
            if not isinstance(d, dict):
                continue
            name = d.get("name") or d.get("hostname") or "?"
            tags = ",".join(d.get("tags") or [])
            addrs = " ".join(d.get("addresses") or [])
            out.write(f"{name}\t{tags}\t{addrs}\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--creds", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument(
        "--read-ok",
        action="store_true",
        help="honour flag: operator confirms creds are the read client",
    )
    ap.add_argument(
        "--drill",
        action="store_true",
        help="drill mode: refuse any non-localhost API base URL",
    )
    ap.add_argument("--host-now", default="", help="hostname for MANIFEST only")
    args = ap.parse_args()

    creds = parse_creds(args.creds)
    pinned = "https://api.tailscale.com"
    # Outside drill: always pin production API (ignore creds/env redirect).
    # Drill only: allow localhost BASE_URL from creds/env for fake-API tests.
    if args.drill:
        api = creds.get("TAILSCALE_BASE_URL") or os.environ.get(
            "TAILSCALE_BASE_URL", ""
        )
        if not api or not is_localhost_url(api):
            die(
                f"drill mode requires localhost TAILSCALE_BASE_URL in creds "
                f"(got {api!r})"
            )
    else:
        redirected = creds.get("TAILSCALE_BASE_URL") or os.environ.get(
            "TAILSCALE_BASE_URL", ""
        )
        if redirected and redirected.rstrip("/") != pinned:
            die(
                f"refusing non-pinned API base {redirected!r}; "
                f"normal mode pins {pinned} (use drill + localhost for tests)"
            )
        api = pinned
    tailnet = creds.get("TAILSCALE_TAILNET") or os.environ.get("TAILSCALE_TAILNET", "-")

    token = creds.get("TAILSCALE_API_KEY", "")
    if not token:
        cid = creds.get("TAILSCALE_OAUTH_CLIENT_ID", "")
        csec = creds.get("TAILSCALE_OAUTH_CLIENT_SECRET", "")
        if not cid or not csec:
            die(
                f"{args.creds} must set TAILSCALE_API_KEY or "
                "OAuth client id+secret (read client)"
            )
        if not args.read_ok:
            die(
                "pass --read-ok (ARCFORGE_TAILSCALE_READ_OK=1) to confirm "
                f"{args.creds} is the *read* client (honour flag, not detection)"
            )
        token = mint_token(api, cid, csec)

    auth = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    # Drop secret material from local scope ASAP
    del token
    creds.pop("TAILSCALE_API_KEY", None)
    creds.pop("TAILSCALE_OAUTH_CLIENT_SECRET", None)

    base = f"{api.rstrip('/')}/api/v2/tailnet/{urllib.parse.quote(tailnet, safe='-._~')}"
    policy = http_json("GET", f"{base}/acl", headers=auth)
    devices = http_json("GET", f"{base}/devices", headers=auth)

    os.makedirs(args.out, mode=0o700, exist_ok=True)
    os.chmod(args.out, 0o700)
    policy_path = os.path.join(args.out, "policy.live.json")
    with open(policy_path, "w", encoding="utf-8") as f:
        json.dump(policy, f, indent=2, ensure_ascii=False)
        f.write("\n")
    # Alias name for callers that still look for .hujson
    with open(os.path.join(args.out, "policy.live.hujson"), "w", encoding="utf-8") as f:
        json.dump(policy, f, indent=2, ensure_ascii=False)
        f.write("\n")
    write_devices_tsv(devices, os.path.join(args.out, "devices.live.tsv"))

    manifest = os.path.join(args.out, "MANIFEST.txt")
    with open(manifest, "w", encoding="utf-8") as f:
        from datetime import datetime, timezone

        f.write(f"exported_at={datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}\n")
        f.write(f"tailnet={tailnet}\n")
        f.write(f"host={args.host_now}\n")
        f.write("files=policy.live.json policy.live.hujson devices.live.tsv\n")
        f.write("mode=read-only\n")
        f.write("accept=application/json\n")
        f.write(f"api={api}\n")
        if args.drill:
            f.write("drill=1\n")

    print(f"export_fetch: wrote {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
