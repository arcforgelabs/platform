#!/usr/bin/env python3
"""Common Loki push helpers: exact host pin + secure opener + scope marker."""
from __future__ import annotations

import base64
import json
import os
import time
import urllib.request

from secure_http import build_opener, check_loki_endpoint, die, http_raw


def load_token_file(path: str, *, prefix: str) -> tuple[str, str]:
    allowed = {"GRAFANA_LOKI_USER", "GRAFANA_LOKI_TOKEN", "GRAFANA_LOKI_SCOPES"}
    vals: dict[str, str] = {}
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            k, v = k.strip(), v.strip().strip("\"'")
            if k in allowed:
                vals[k] = v
    user, token = vals.get("GRAFANA_LOKI_USER"), vals.get("GRAFANA_LOKI_TOKEN")
    if not user or not token:
        die(prefix, "token file must set GRAFANA_LOKI_USER and GRAFANA_LOKI_TOKEN")
    scopes = vals.get("GRAFANA_LOKI_SCOPES", "")
    # Operator-declared marker only — not a live Access Policy proof.
    scope_parts = {s.strip() for s in scopes.replace(",", " ").split() if s.strip()}
    if scope_parts != {"logs:write"}:
        die(
            prefix,
            "GRAFANA_LOKI_SCOPES must be exactly 'logs:write' "
            f"(operator-declared marker; not a live Access Policy check); got {scopes!r}",
        )
    return user, token


def pinned_host(*, prefix: str) -> str:
    host = os.environ.get("ARCFORGE_R1_LOKI_HOST", "").strip()
    if not host:
        die(
            prefix,
            "set ARCFORGE_R1_LOKI_HOST to the exact Grafana Cloud Loki hostname "
            "(e.g. logs-prod-us-central1.grafana.net)",
        )
    return host


def push_loki(
    *,
    prefix: str,
    endpoint: str,
    token_path: str,
    stream_labels: dict[str, str],
    line_obj: dict,
    live: bool,
) -> None:
    host = pinned_host(prefix=prefix)
    check_loki_endpoint(endpoint, host, prefix=prefix)
    user, token = load_token_file(token_path, prefix=prefix)
    line = json.dumps(line_obj, separators=(",", ":"))
    ns = int(time.time() * 1e9)
    body = {
        "streams": [
            {"stream": stream_labels, "values": [[str(ns), line]]},
        ]
    }
    print(f"{prefix}: POST {endpoint} (exact host {host}; operator-declared logs:write)", file=__import__("sys").stderr)
    if not live:
        print(f"{prefix}: dry-run OK")
        return
    opener = build_opener(insecure_http=False)
    auth = base64.b64encode(f"{user}:{token}".encode()).decode()
    try:
        raw = http_raw(
            "POST",
            endpoint,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Basic {auth}",
            },
            body=json.dumps(body).encode(),
            opener=opener,
            prefix=prefix,
        )
        print(f"{prefix}: live OK ({len(raw)} bytes)")
    except SystemExit:
        raise
    except Exception as e:
        die(prefix, f"LIVE FAIL {e}")
