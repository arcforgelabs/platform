#!/usr/bin/env python3
"""Mint a one-hour Tailscale access token with explicit minimal write scopes.

Used by ``mint-apply-token`` after YubiKey SOPS decrypt. Same transport as
#137 export_fetch: ProxyHandler({}), system CA, NoRedirectHandler.
Outside drill: pin ``https://api.tailscale.com`` (no TAILSCALE_BASE_URL).

Credentials via env (``TAILSCALE_OAUTH_CLIENT_*``) or ``--creds-stdin`` JSON
(never a plaintext temp file). Cleared from os.environ after read.

Default scopes (design §3.5 R2 — whole-stack apply refresh-safe):
  policy_file devices:core:read devices:posture_attributes dns:read feature_settings:read

Never request or accept ``all`` or ``log_streaming`` / ``log_streaming:read``.
``log_streaming`` is what can modify Tailscale log-streaming *config*
(https://tailscale.com/docs/reference/trust-credentials). Without it, this
token cannot change log-streaming config. It **does** have ``policy_file``,
which can still edit the ``logstream@tailscale`` *grant* in the ACL — R1
detects that.

Returned ``scope`` in the token response is documented for OAuth clients
(https://tailscale.com/docs/features/oauth-clients) but treated as
**unverified** until observed live here — if ``scope`` is missing/empty/broader
than requested, minting fails closed. Broader-than-requested responses are a
known failure mode (tailscale/tailscale#15456) — we still refuse.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse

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
APPLY_OAUTH_SCOPES = (
    "policy_file devices:core:read devices:posture_attributes "
    "dns:read feature_settings:read"
)
APPLY_SCOPE_SET = frozenset(APPLY_OAUTH_SCOPES.split())
FORBIDDEN_SCOPES = frozenset({"all", "log_streaming", "log_streaming:read"})


def die(msg: str, code: int = 1) -> None:
    print(f"mint-apply-token: {msg}", file=sys.stderr)
    raise SystemExit(code)


def scope_ok(granted: str | None, requested: frozenset[str]) -> bool:
    """True only if scope present, non-empty, ⊆ *requested*, no forbidden.

    Compared to the scopes actually requested on this mint — not the default
    list. Missing/empty fails closed (token response ``scope`` unverified /
    absent → refuse).
    """
    if granted is None or str(granted).strip() == "":
        return False
    parts = frozenset(str(granted).split())
    if parts & FORBIDDEN_SCOPES:
        return False
    return parts <= requested


def read_creds(*, from_stdin: bool) -> tuple[str, str]:
    if from_stdin:
        try:
            data = json.load(sys.stdin)
        except json.JSONDecodeError as e:
            die(f"creds-stdin JSON invalid: {e}")
        if not isinstance(data, dict):
            die("creds-stdin must be a JSON object")
        cid = str(data.get("client_id") or "").strip()
        csec = str(data.get("client_secret") or "").strip()
        # Drop references to plaintext JSON as soon as extracted.
        data.clear()
    else:
        cid = os.environ.pop("TAILSCALE_OAUTH_CLIENT_ID", "").strip()
        csec = os.environ.pop("TAILSCALE_OAUTH_CLIENT_SECRET", "").strip()
    if not cid or not csec:
        die("need client_id and client_secret (env or --creds-stdin)")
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
    ap.add_argument(
        "--creds-stdin",
        action="store_true",
        help="read {client_id,client_secret} JSON from stdin (no plaintext temp file)",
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

    client_id, client_secret = read_creds(from_stdin=args.creds_stdin)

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
        _ = system_ca_path()
        if not any(isinstance(h, NoRedirectHandler) for h in opener.handlers):
            die("internal: NoRedirectHandler missing from opener")

    body = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "client_secret": client_secret,
            "scope": requested,
        }
    ).encode()
    client_secret = ""  # noqa: F841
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
    # scope field unverified until live — fail closed if missing/empty/broader.
    if not scope_ok(None if granted is None else str(granted), req_set):
        die(
            f"refusing token scope missing/empty/broader/forbidden "
            f"(got {granted!r}; want ⊆ requested {requested!r}; "
            f"never all/log_streaming; scope in response unverified — fail closed)"
        )
    expires = (data or {}).get("expires_in", "?")
    print(
        f"mint-apply-token: expires_in={expires}s scopes={granted!r} "
        f"(no log_streaming config; policy_file can still edit logstream grant — R1) "
        f"— pass to apply-guarded; do not store.",
        file=sys.stderr,
    )
    print(token)


if __name__ == "__main__":
    main()
