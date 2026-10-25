#!/usr/bin/env python3
"""Mint a one-hour Tailscale access token with explicit minimal write scopes.

Used by ``mint-apply-token`` after YubiKey SOPS decrypt. Same transport as
#137 export_fetch: ProxyHandler({}), system CA, NoRedirectHandler.
Outside drill: pin ``https://api.tailscale.com`` (no TAILSCALE_BASE_URL).

Credentials: ``TAILSCALE_OAUTH_CLIENT_ID`` / ``TAILSCALE_OAUTH_CLIENT_SECRET``
in the environment (never on argv). Cleared from os.environ after read.

Default scopes (design §3.5 R2 — whole-stack apply refresh-safe):
  policy_file devices:core:read devices:posture_attributes dns:read feature_settings:read

Never request or accept ``all`` or ``log_streaming`` / ``log_streaming:read``.
``log_streaming`` is what grants modify log-streaming configs
(https://tailscale.com/docs/reference/trust-credentials). Without it, this
token cannot change Tailscale log-streaming settings.
"""
from __future__ import annotations

import argparse
import os
import sys
import urllib.parse

# Reuse #137 transport (same branch / stacked on frozen export tip).
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from export_fetch import (  # noqa: E402
    NoRedirectHandler,
    build_opener,
    http_json,
    is_localhost_url,
    system_ca_path,
)

PINNED_API = "https://api.tailscale.com"
# Explicit minimal list — never all / log_streaming.
APPLY_OAUTH_SCOPES = (
    "policy_file devices:core:read devices:posture_attributes "
    "dns:read feature_settings:read"
)
APPLY_SCOPE_SET = frozenset(APPLY_OAUTH_SCOPES.split())
FORBIDDEN_SCOPES = frozenset({"all", "log_streaming", "log_streaming:read"})


def die(msg: str, code: int = 1) -> None:
    print(f"mint-apply-token: {msg}", file=sys.stderr)
    raise SystemExit(code)


def scope_ok(granted: str | None) -> bool:
    """True only if scope present, non-empty, ⊆ APPLY_SCOPE_SET, no forbidden."""
    if granted is None or str(granted).strip() == "":
        return False
    parts = frozenset(str(granted).split())
    if parts & FORBIDDEN_SCOPES:
        return False
    return parts <= APPLY_SCOPE_SET


def read_creds() -> tuple[str, str]:
    cid = os.environ.pop("TAILSCALE_OAUTH_CLIENT_ID", "").strip()
    csec = os.environ.pop("TAILSCALE_OAUTH_CLIENT_SECRET", "").strip()
    if not cid or not csec:
        die("need TAILSCALE_OAUTH_CLIENT_ID and TAILSCALE_OAUTH_CLIENT_SECRET in env")
    return cid, csec


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--drill",
        action="store_true",
        help="allow localhost TAILSCALE_BASE_URL for tests only",
    )
    ap.add_argument(
        "--scopes",
        default=APPLY_OAUTH_SCOPES,
        help="override requested scopes (must be ⊆ default; no all/log_streaming)",
    )
    args = ap.parse_args()

    requested = args.scopes.strip()
    req_set = frozenset(requested.split())
    if not req_set or not (req_set <= APPLY_SCOPE_SET) or (req_set & FORBIDDEN_SCOPES):
        die(
            f"refusing requested scopes {requested!r}; "
            f"must be non-empty subset of {APPLY_OAUTH_SCOPES!r} "
            f"with no all/log_streaming"
        )

    client_id, client_secret = read_creds()

    if args.drill:
        api = os.environ.get("TAILSCALE_BASE_URL", "")
        if not api or not is_localhost_url(api):
            die(f"drill requires localhost TAILSCALE_BASE_URL (got {api!r})")
    else:
        redirected = os.environ.get("TAILSCALE_BASE_URL", "")
        if redirected and redirected.rstrip("/") != PINNED_API:
            die(
                f"refusing TAILSCALE_BASE_URL={redirected!r} outside drill; "
                f"pins {PINNED_API}"
            )
        api = PINNED_API

    opener = build_opener(insecure_http=is_localhost_url(api))
    if not is_localhost_url(api):
        _ = system_ca_path()  # refuse missing CA
        if not any(isinstance(h, NoRedirectHandler) for h in opener.handlers):
            die("internal: NoRedirectHandler missing from opener")

    body = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "client_secret": client_secret,
            "scope": requested,
        }
    ).encode()
    client_secret = ""  # noqa: F841 — drop local copy
    data = http_json(
        "POST",
        f"{api.rstrip('/')}/api/v2/oauth/token",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        body=body,
        opener=opener,
    )
    token = (data or {}).get("access_token")
    if not token:
        die("empty access token from OAuth")
    granted = (data or {}).get("scope")
    if not scope_ok(None if granted is None else str(granted)):
        die(
            f"refusing token scope missing/empty/broader/forbidden "
            f"(got {granted!r}; want ⊆ {requested!r}; never all/log_streaming)"
        )
    expires = (data or {}).get("expires_in", "?")
    print(
        f"mint-apply-token: expires_in={expires}s scopes={granted!r} "
        f"(no log_streaming) — pass to apply-guarded; do not store.",
        file=sys.stderr,
    )
    print(token)


if __name__ == "__main__":
    main()
