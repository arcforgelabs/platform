#!/usr/bin/env python3
"""String-aware HuJSON helpers for Tailscale policy compare.

Exit semantics for callers:
  parse errors → raise ValueError (caller maps to exit 3)
"""
from __future__ import annotations

import json
import re
from typing import Any


def strip_hujson_comments(text: str) -> str:
    """Remove // and /* */ comments without touching string contents."""
    out: list[str] = []
    i = 0
    n = len(text)
    in_str = False
    escape = False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if escape:
                escape = False
            elif c == "\\":
                escape = True
            elif c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True
            out.append(c)
            i += 1
            continue
        if c == "/" and i + 1 < n:
            nxt = text[i + 1]
            if nxt == "/":
                i += 2
                while i < n and text[i] not in "\r\n":
                    i += 1
                continue
            if nxt == "*":
                i += 2
                while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                    i += 1
                i = min(i + 2, n)
                continue
        out.append(c)
        i += 1
    return "".join(out)


def strip_trailing_commas(text: str) -> str:
    """Remove trailing commas before } or ] outside strings."""
    out: list[str] = []
    i = 0
    n = len(text)
    in_str = False
    escape = False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if escape:
                escape = False
            elif c == "\\":
                escape = True
            elif c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True
            out.append(c)
            i += 1
            continue
        if c == ",":
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            if j < n and text[j] in "}]":
                i += 1
                continue
        out.append(c)
        i += 1
    return "".join(out)


def load_hujson(text: str) -> Any:
    cleaned = strip_trailing_commas(strip_hujson_comments(text))
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise ValueError(f"HuJSON parse failed: {e}") from e


def load_hujson_path(path: str) -> Any:
    with open(path, encoding="utf-8") as f:
        return load_hujson(f.read())


def normalize_policy(obj: Any) -> Any:
    """Order-independent shape for compare (grants/tests/ssh/ip lists)."""
    if isinstance(obj, dict):
        out = {k: normalize_policy(v) for k, v in obj.items()}
        for key in ("grants", "tests", "ssh", "acls"):
            if key in out and isinstance(out[key], list):
                out[key] = sorted(out[key], key=lambda x: json.dumps(x, sort_keys=True))
        for key in ("src", "dst", "ip", "accept", "deny"):
            if key in out and isinstance(out[key], list):
                out[key] = sorted(
                    out[key],
                    key=lambda x: json.dumps(x, sort_keys=True) if not isinstance(x, str) else x,
                )
        return out
    if isinstance(obj, list):
        return [normalize_policy(x) for x in obj]
    return obj


def canonical(obj: Any) -> str:
    return json.dumps(normalize_policy(obj), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


_PORT_RE = re.compile(
    r"^(?:tcp|udp):(?P<a>\d+)(?:-(?P<b>\d+))?$|^(?P<bare>\d+)$",
    re.I,
)


def ports_cover(spec: str, want: int) -> bool:
    """True if an ip/acl port spec includes want (handles ranges and bare ports)."""
    spec = spec.strip()
    # host:port,port legacy fragments — take last colon segment list
    if ":" in spec and not spec.lower().startswith(("tcp:", "udp:")):
        # e.g. tag:x:22,443 or *:22
        after = spec.rsplit(":", 1)[-1]
        for part in after.split(","):
            part = part.strip()
            if part.isdigit() and int(part) == want:
                return True
            m = _PORT_RE.match(f"tcp:{part}" if part.isdigit() or "-" in part else part)
            if m:
                a = int(m.group("a") or m.group("bare"))
                b = int(m.group("b") or a)
                if a <= want <= b:
                    return True
        return False
    m = _PORT_RE.match(spec)
    if not m:
        return False
    a = int(m.group("a") or m.group("bare"))
    b = int(m.group("b") or a)
    return a <= want <= b


def grant_covers_dst(grant: dict, tags: set[str]) -> bool:
    dst = grant.get("dst") or []
    for d in dst:
        if d in tags:
            return True
        # Autogroup / star — not Haven-specific
    return False
