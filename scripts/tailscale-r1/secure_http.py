#!/usr/bin/env python3
"""Shared ProxyHandler({}) + system CA + no-redirect opener for R1 live POSTs/GETs.

Mirrors #137 export_fetch transport so HTTPS_PROXY / SSL_CERT_FILE / 30x
cannot redirect secrets.
"""
from __future__ import annotations

import os
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

SYSTEM_CA_CANDIDATES = (
    "/etc/ssl/certs/ca-certificates.crt",
    "/etc/pki/tls/certs/ca-bundle.crt",
    "/etc/ssl/cert.pem",
)


def die(prefix: str, msg: str, code: int = 1) -> None:
    print(f"{prefix}: {msg}", file=__import__("sys").stderr)
    raise SystemExit(code)


def system_ca_path() -> str:
    for path in SYSTEM_CA_CANDIDATES:
        if os.path.isfile(path) and os.access(path, os.R_OK):
            return path
    die(
        "secure_http",
        "no system CA bundle found; refuse create_default_context() fallback",
    )
    raise AssertionError("unreachable")


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        raise urllib.error.HTTPError(
            newurl, code, f"redirect refused to {newurl}", headers, fp
        )


def is_localhost_url(url: str) -> bool:
    try:
        p = urllib.parse.urlparse(url)
    except ValueError:
        return False
    host = (p.hostname or "").lower()
    return host in {"127.0.0.1", "localhost", "::1"}


def build_opener(*, insecure_http: bool = False) -> urllib.request.OpenerDirector:
    handlers: list[Any] = [
        urllib.request.ProxyHandler({}),
        NoRedirectHandler(),
    ]
    if not insecure_http:
        ctx = ssl.create_default_context(cafile=system_ca_path())
        handlers.append(urllib.request.HTTPSHandler(context=ctx))
    return urllib.request.build_opener(*handlers)


def check_loki_endpoint(endpoint: str, pinned_host: str, *, prefix: str) -> urllib.parse.ParseResult:
    """Require https + exact Loki host match (not *.grafana.net)."""
    p = urllib.parse.urlparse(endpoint)
    if p.scheme != "https":
        die(prefix, f"endpoint must be https:// (got {endpoint!r})")
    host = (p.hostname or "").lower()
    want = pinned_host.strip().lower()
    if not want:
        die(prefix, "pinned Loki host is empty (set ARCFORGE_R1_LOKI_HOST)")
    if host != want:
        die(
            prefix,
            f"endpoint host must exactly match ARCFORGE_R1_LOKI_HOST={want!r}; got {host!r}",
        )
    if "/loki/api/v1/push" not in (p.path or ""):
        die(prefix, "endpoint path must include /loki/api/v1/push")
    return p


def http_raw(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    opener: urllib.request.OpenerDirector,
    prefix: str = "secure_http",
) -> bytes:
    req = urllib.request.Request(url, data=body, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with opener.open(req, timeout=60) as resp:
            code = getattr(resp, "status", None) or resp.getcode()
            if 300 <= int(code) < 400:
                die(prefix, f"refusing HTTP {code} redirect for {url}")
            return resp.read() or b""
    except urllib.error.HTTPError as e:
        if 300 <= int(e.code) < 400:
            loc = e.headers.get("Location", "")
            die(prefix, f"refusing HTTP {e.code} redirect to {loc!r}")
        detail = e.read().decode("utf-8", errors="replace")[:500]
        die(prefix, f"{method} {url} HTTP {e.code}: {detail}")
    except urllib.error.URLError as e:
        die(prefix, f"{method} {url} failed: {e.reason}")
    raise AssertionError("unreachable")
