#!/usr/bin/env python3
"""Fetch live Tailscale policy + devices using a parsed creds file.

Secrets never go on argv. Creds are read from --creds (KEY=VALUE, no shell).
Outside drill: OAuth client only (no personal API key). Minted token scope is
the control — see OAUTH_SCOPES. Writes via urllib with ProxyHandler({}), an
explicit system CA, and a no-redirect handler so HTTPS_PROXY / SSL_CERT_FILE /
30x cannot redirect the Bearer token. Outputs policy HuJSON (+ derived JSON)
+ devices TSV under --out.
"""
from __future__ import annotations

import argparse
import json
import os
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

# Local HuJSON parse (same dir) for deriving JSON from the HuJSON archive.
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)
from hujson_util import canonical, load_hujson  # noqa: E402

ALLOWED = {
    "TAILSCALE_OAUTH_CLIENT_ID",
    "TAILSCALE_OAUTH_CLIENT_SECRET",
    "TAILSCALE_TAILNET",
    "TAILSCALE_BASE_URL",
    "DRILL",
    # Parsed only so we can refuse it outside drill (full-permission key).
    "TAILSCALE_API_KEY",
}

# Scope is the read-only control. Documented in scripts/tailscale/README.md.
# devices:posture_attributes:read is kept because Tailscale documents it as
# required alongside policy_file:read (with devices:core:read):
# https://tailscale.com/docs/reference/trust-credentials
OAUTH_SCOPES = (
    "policy_file:read devices:core:read devices:posture_attributes:read"
)
OAUTH_SCOPE_SET = frozenset(OAUTH_SCOPES.split())

# Explicit system CA (ignore SSL_CERT_FILE / REQUESTS_CA_BUNDLE redirect).
SYSTEM_CA_CANDIDATES = (
    "/etc/ssl/certs/ca-certificates.crt",  # Debian/Ubuntu
    "/etc/pki/tls/certs/ca-bundle.crt",  # RHEL/CentOS
    "/etc/ssl/cert.pem",  # some distros / macOS python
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


def system_ca_path() -> str:
    for path in SYSTEM_CA_CANDIDATES:
        if os.path.isfile(path) and os.access(path, os.R_OK):
            return path
    die(
        "no system CA bundle found under "
        + ", ".join(SYSTEM_CA_CANDIDATES)
        + "; refuse create_default_context() fallback (would honour SSL_CERT_FILE)"
    )
    raise AssertionError("unreachable")


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse every 30x so the Bearer token never follows to another host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        die(
            f"refusing HTTP {code} redirect to {newurl!r} "
            "(Bearer must not follow redirects)"
        )


def build_opener(*, insecure_http: bool) -> urllib.request.OpenerDirector:
    """No proxy; pin system CA for HTTPS; never follow redirects.

    Passing ProxyHandler({}) to build_opener *replaces* the default handler
    that would call getproxies() (HTTPS_PROXY / HTTP_PROXY). An empty mapping
    registers no scheme openers, so traffic goes direct.
    """
    handlers: list[Any] = [
        urllib.request.ProxyHandler({}),
        NoRedirectHandler(),
    ]
    if not insecure_http:
        ca = system_ca_path()
        ctx = ssl.create_default_context(cafile=ca)
        handlers.append(urllib.request.HTTPSHandler(context=ctx))
    return urllib.request.build_opener(*handlers)


def http_raw(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    opener: urllib.request.OpenerDirector,
) -> bytes:
    req = urllib.request.Request(url, data=body, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with opener.open(req, timeout=60) as resp:
            # Belt-and-braces: never accept a final URL that drifted.
            final = getattr(resp, "geturl", lambda: url)()
            if final.rstrip("/") != url.rstrip("/"):
                die(
                    f"refusing response URL drift {final!r} != {url!r} "
                    "(Bearer must not follow redirects)"
                )
            code = getattr(resp, "status", None) or resp.getcode()
            if 300 <= int(code) < 400:
                die(f"refusing HTTP {code} redirect response for {url}")
            return resp.read() or b""
    except urllib.error.HTTPError as e:
        if 300 <= int(e.code) < 400:
            loc = e.headers.get("Location", "")
            die(
                f"refusing HTTP {e.code} redirect to {loc!r} "
                "(Bearer must not follow redirects)"
            )
        detail = e.read().decode("utf-8", errors="replace")[:500]
        die(f"{method} {url} HTTP {e.code}: {detail}")
    except urllib.error.URLError as e:
        die(f"{method} {url} failed: {e.reason}")


def http_json(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    opener: urllib.request.OpenerDirector,
) -> Any:
    raw = http_raw(method, url, headers=headers, body=body, opener=opener)
    if not raw:
        return None
    return json.loads(raw.decode("utf-8"))


def scope_ok(granted: str | None) -> bool:
    """True only if scope is present, non-empty, and ⊆ OAUTH_SCOPE_SET.

    Missing or empty scope fails closed (Ark merge-blocker).
    """
    if granted is None or str(granted).strip() == "":
        return False
    parts = frozenset(str(granted).split())
    return parts <= OAUTH_SCOPE_SET


def mint_token(
    api: str,
    client_id: str,
    client_secret: str,
    *,
    opener: urllib.request.OpenerDirector,
) -> str:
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
        opener=opener,
    )
    token = (data or {}).get("access_token")
    if not token:
        die("empty access token from OAuth")
    granted = (data or {}).get("scope")
    if not scope_ok(None if granted is None else str(granted)):
        die(
            f"refusing OAuth token with missing/empty/broader scope "
            f"(got {granted!r}; want non-empty subset of {OAUTH_SCOPES!r})"
        )
    return str(token)


def write_devices_tsv(devices_payload: Any, dest: str) -> None:
    devices = devices_payload.get(
        "devices", devices_payload if isinstance(devices_payload, list) else []
    )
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
        "--drill",
        action="store_true",
        help="drill mode: localhost API only; creds must set DRILL=1",
    )
    ap.add_argument("--host-now", default="", help="hostname for MANIFEST only")
    args = ap.parse_args()

    creds = parse_creds(args.creds)
    pinned = "https://api.tailscale.com"
    # Outside drill: always pin production API (ignore creds/env redirect).
    # Drill only: allow localhost BASE_URL from creds/env for fake-API tests.
    if args.drill:
        if creds.get("DRILL") != "1":
            die(
                f"drill mode requires DRILL=1 marker inside {args.creds} "
                "(refuse production / unmarked creds)"
            )
        api = creds.get("TAILSCALE_BASE_URL") or os.environ.get(
            "TAILSCALE_BASE_URL", ""
        )
        if not api or not is_localhost_url(api):
            die(
                f"drill mode requires localhost TAILSCALE_BASE_URL in creds "
                f"(got {api!r})"
            )
    else:
        if creds.get("DRILL") == "1":
            die(
                f"refusing DRILL=1 creds outside drill mode "
                f"({args.creds}); unset DRILL or pass --drill"
            )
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

    # Outside drill: personal API keys are full-permission — refuse them.
    api_key = creds.get("TAILSCALE_API_KEY", "")
    if api_key and not args.drill:
        die(
            "refusing TAILSCALE_API_KEY outside drill; use the read OAuth "
            f"client only (scopes: {OAUTH_SCOPES})"
        )
    if api_key and args.drill:
        # Drill may use a fake key against localhost only (no OAuth mint).
        token = api_key
        auth_mode = "drill-api-key"
    else:
        cid = creds.get("TAILSCALE_OAUTH_CLIENT_ID", "")
        csec = creds.get("TAILSCALE_OAUTH_CLIENT_SECRET", "")
        if not cid or not csec:
            die(
                f"{args.creds} must set TAILSCALE_OAUTH_CLIENT_ID and "
                "TAILSCALE_OAUTH_CLIENT_SECRET (read client; no API key outside drill)"
            )
        opener_mint = build_opener(insecure_http=is_localhost_url(api))
        token = mint_token(api, cid, csec, opener=opener_mint)
        auth_mode = "oauth"

    opener = build_opener(insecure_http=is_localhost_url(api))
    auth = {"Authorization": f"Bearer {token}"}
    # Drop secret material from local scope ASAP
    del token
    creds.pop("TAILSCALE_API_KEY", None)
    creds.pop("TAILSCALE_OAUTH_CLIENT_SECRET", None)

    base = f"{api.rstrip('/')}/api/v2/tailnet/{urllib.parse.quote(tailnet, safe='-._~')}"
    # Single HuJSON fetch; derive JSON so both files are the same policy version.
    hujson_raw = http_raw(
        "GET",
        f"{base}/acl",
        headers={**auth, "Accept": "application/hujson"},
        opener=opener,
    )
    try:
        policy = load_hujson(hujson_raw.decode("utf-8"))
    except ValueError as e:
        die(f"HuJSON ACL parse failed: {e}")
    if not isinstance(policy, dict):
        die("ACL policy must be a JSON object")
    devices = http_json(
        "GET",
        f"{base}/devices",
        headers={**auth, "Accept": "application/json"},
        opener=opener,
    )

    os.makedirs(args.out, mode=0o700, exist_ok=True)
    os.chmod(args.out, 0o700)
    hujson_path = os.path.join(args.out, "policy.live.hujson")
    with open(hujson_path, "wb") as f:
        f.write(hujson_raw)
        if hujson_raw and not hujson_raw.endswith(b"\n"):
            f.write(b"\n")
    policy_path = os.path.join(args.out, "policy.live.json")
    with open(policy_path, "w", encoding="utf-8") as f:
        # Pretty JSON derived from the same HuJSON bytes (canonical equality).
        json.dump(policy, f, indent=2, ensure_ascii=False)
        f.write("\n")
    # Self-check: re-parse HuJSON file equals dumped JSON object.
    with open(hujson_path, encoding="utf-8") as f:
        again = load_hujson(f.read())
    if canonical(again) != canonical(policy):
        die("HuJSON/JSON policy version mismatch after derive")
    write_devices_tsv(devices, os.path.join(args.out, "devices.live.tsv"))

    manifest = os.path.join(args.out, "MANIFEST.txt")
    with open(manifest, "w", encoding="utf-8") as f:
        from datetime import datetime, timezone

        f.write(f"exported_at={datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}\n")
        f.write(f"tailnet={tailnet}\n")
        f.write(f"host={args.host_now}\n")
        f.write("files=policy.live.json policy.live.hujson devices.live.tsv\n")
        f.write("mode=read-only\n")
        f.write(f"auth={auth_mode}\n")
        f.write(f"oauth_scopes={OAUTH_SCOPES}\n")
        f.write("policy_source=hujson-derive-json\n")
        f.write("accept_hujson=application/hujson\n")
        f.write("redirects=refused\n")
        f.write("proxy=disabled\n")
        f.write(f"ca={system_ca_path()}\n")
        f.write(f"api={api}\n")
        if args.drill:
            f.write("drill=1\n")

    print(f"export_fetch: wrote {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
