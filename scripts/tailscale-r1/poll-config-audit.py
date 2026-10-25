#!/usr/bin/env python3
"""Pull Tailscale configuration audit logs onto the relay (Ark control).

Scope (verified): ``logs:configuration:read``
  Cite: https://tailscale.com/docs/reference/trust-credentials
  Cite: https://tailscale.com/docs/features/logging/audit-logging

Endpoint (verified):
  ``GET /api/v2/tailnet/:tailnet/logging/configuration?start=&end=``
  (RFC3339 start/end required, inclusive)

Credential: OAuth client id+secret held **only on the relay** (not the
gateway). Uses #137-style transport: ProxyHandler({}), system CA, no redirects.
Outside drill: pin ``https://api.tailscale.com``.

Writes JSON ``{logs:[...]}`` to ``--out``. Emit a Grafana poll-heartbeat line
on stdout when ``--heartbeat-json`` is set (caller posts it).

Provision nothing — offline/dry-run by default.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
_TS = _HERE.parent / "tailscale"
if _TS.is_dir():
    sys.path.insert(0, str(_TS))

from secure_http import build_opener, die, http_raw, is_localhost_url  # noqa: E402

# Ark-cited scope — verified against Tailscale trust-credentials + audit-logging docs.
AUDIT_OAUTH_SCOPE = "logs:configuration:read"
PINNED_API = "https://api.tailscale.com"


def parse_creds(path: str) -> dict[str, str]:
    allowed = {
        "TAILSCALE_OAUTH_CLIENT_ID",
        "TAILSCALE_OAUTH_CLIENT_SECRET",
        "TAILSCALE_TAILNET",
        "TAILSCALE_BASE_URL",
        "DRILL",
    }
    out: dict[str, str] = {}
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        k, v = k.strip(), v.strip().strip("\"'")
        if k in allowed:
            out[k] = v
    return out


def mint_token(api: str, cid: str, csec: str, opener) -> str:
    body = urllib.parse.urlencode(
        {
            "client_id": cid,
            "client_secret": csec,
            "scope": AUDIT_OAUTH_SCOPE,
        }
    ).encode()
    raw = http_raw(
        "POST",
        f"{api.rstrip('/')}/api/v2/oauth/token",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        body=body,
        opener=opener,
        prefix="poll-config-audit",
    )
    data = json.loads(raw.decode("utf-8") or "{}")
    token = data.get("access_token")
    if not token:
        die("poll-config-audit", "empty access token")
    granted = data.get("scope")
    if granted is None or str(granted).strip() == "":
        die("poll-config-audit", f"missing/empty scope in token response (got {granted!r})")
    parts = frozenset(str(granted).split())
    if not parts <= {AUDIT_OAUTH_SCOPE}:
        die(
            "poll-config-audit",
            f"refusing broader scope {granted!r}; want {AUDIT_OAUTH_SCOPE!r}",
        )
    return str(token)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--creds", required=True, help="relay-only read creds")
    ap.add_argument("--out", required=True)
    ap.add_argument("--start", default="", help="RFC3339 (default: now-15m)")
    ap.add_argument("--end", default="", help="RFC3339 (default: now)")
    ap.add_argument("--drill", action="store_true")
    ap.add_argument(
        "--heartbeat-json",
        default="",
        help="write a poll-heartbeat JSON object here (caller posts to Loki)",
    )
    args = ap.parse_args()

    creds = parse_creds(args.creds)
    if args.drill:
        if creds.get("DRILL") != "1":
            die("poll-config-audit", "drill requires DRILL=1 in creds")
        api = creds.get("TAILSCALE_BASE_URL") or ""
        if not is_localhost_url(api):
            die("poll-config-audit", f"drill requires localhost BASE_URL (got {api!r})")
    else:
        api = PINNED_API
        if creds.get("TAILSCALE_BASE_URL") and creds["TAILSCALE_BASE_URL"].rstrip("/") != api:
            die("poll-config-audit", "refusing non-pinned API base outside drill")

    cid = creds.get("TAILSCALE_OAUTH_CLIENT_ID", "")
    csec = creds.get("TAILSCALE_OAUTH_CLIENT_SECRET", "")
    if not cid or not csec:
        die("poll-config-audit", "need OAuth client id+secret on the relay")
    tailnet = creds.get("TAILSCALE_TAILNET") or "-"

    now = datetime.now(timezone.utc)
    end = parse_rfc3339(args.end) if args.end else now
    start = parse_rfc3339(args.start) if args.start else (now - timedelta(minutes=15))

    opener = build_opener(insecure_http=is_localhost_url(api))
    token = mint_token(api, cid, csec, opener)
    q = urllib.parse.urlencode(
        {
            "start": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "end": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
    )
    url = (
        f"{api.rstrip('/')}/api/v2/tailnet/"
        f"{urllib.parse.quote(tailnet, safe='-._~')}/logging/configuration?{q}"
    )
    raw = http_raw(
        "GET",
        url,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        opener=opener,
        prefix="poll-config-audit",
    )
    del token
    # Fail closed on empty/non-JSON body and on missing/non-list logs
    # (Ark outcome 3). Never coerce bad body → 0 events via `or "{}"` / `or []`.
    text = raw.decode("utf-8")
    if not text.strip():
        die("poll-config-audit", "empty audit API response body")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        die("poll-config-audit", f"audit API response is not JSON: {e}")
    if not isinstance(data, dict):
        die("poll-config-audit", f"audit API response must be object, got {type(data).__name__}")
    if "logs" not in data:
        die("poll-config-audit", "audit API response missing required 'logs' field")
    logs = data["logs"]
    if not isinstance(logs, list):
        die(
            "poll-config-audit",
            f"audit API 'logs' must be a list, got {type(logs).__name__}",
        )
    for i, entry in enumerate(logs):
        if not isinstance(entry, dict):
            die(
                "poll-config-audit",
                f"audit API logs[{i}] must be object, got {type(entry).__name__}",
            )
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    n = len(logs)
    print(f"poll-config-audit: wrote {args.out} ({n} events)", file=sys.stderr)

    if args.heartbeat_json:
        hb = {
            "schema": "arcforge.tailscale.audit_poll_heartbeat/v1",
            "ts": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "events": n,
            "scope": AUDIT_OAUTH_SCOPE,
            "endpoint": "/api/v2/tailnet/:tailnet/logging/configuration",
        }
        Path(args.heartbeat_json).write_text(json.dumps(hb) + "\n", encoding="utf-8")


def parse_rfc3339(s: str) -> datetime:
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


if __name__ == "__main__":
    main()
