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


def ports_cover(spec: str, want: int, *, proto: str = "tcp") -> bool:
    """True if an ip/acl port spec includes want for the given proto (tcp|udp|any).

    proto='tcp' (default): tcp:N and bare N / host:N match; udp:N does not.
    proto='udp': only udp:N (and * / udp:*).
    proto='any': either protocol or bare/wildcard.
    """
    spec = spec.strip()
    proto = proto.lower()
    if spec == "*":
        return True
    low = spec.lower()
    if low == "tcp:*":
        return proto in {"tcp", "any"}
    if low == "udp:*":
        return proto in {"udp", "any"}
    if low.startswith("tcp:") or low.startswith("udp:"):
        spec_proto, rest = low.split(":", 1)
        if proto not in {"any", spec_proto}:
            return False
        if rest == "*":
            return True
        m = _PORT_RE.match(f"{spec_proto}:{rest}")
        if not m:
            # range form already in _PORT_RE
            m = _PORT_RE.match(spec)
        if not m:
            return False
        a = int(m.group("a") or m.group("bare"))
        b = int(m.group("b") or a)
        return a <= want <= b
    # host:port,port legacy fragments — take last colon segment list
    # e.g. tag:x:22,443 or *:22 or *:* or tag:x:*
    if ":" in spec:
        after = spec.rsplit(":", 1)[-1]
        if after == "*":
            return True
        for part in after.split(","):
            part = part.strip()
            if part == "*":
                return True
            if part.isdigit() and int(part) == want:
                return proto in {"tcp", "any"}  # bare ports in acl dst are TCP
            m = _PORT_RE.match(f"tcp:{part}" if part.isdigit() or "-" in part else part)
            if m:
                a = int(m.group("a") or m.group("bare"))
                b = int(m.group("b") or a)
                if a <= want <= b:
                    return proto in {"tcp", "any"}
        return False
    m = _PORT_RE.match(spec)
    if not m:
        return False
    a = int(m.group("a") or m.group("bare"))
    b = int(m.group("b") or a)
    return a <= want <= b and proto in {"tcp", "any"}


def dst_matches_tags(dst: str, tags: set[str]) -> bool:
    """True if a grant/acl dst entry covers any of the tags (incl. wildcards).

    Legacy acls `*`, `*:*`, `*:port` are treated as covering every tag
    (Haven-flagged when those ports match).
    """
    if dst in {"*", "autogroup:internet"}:
        return True
    if dst.startswith("*:") or dst == "*:*":
        return True
    if dst in tags:
        return True
    for t in tags:
        if dst == t or dst.startswith(t + ":"):
            return True
        # tag:x:* style
        if dst.endswith(":*") and dst[:-2] == t:
            return True
    return False


def grant_covers_dst(grant: dict, tags: set[str]) -> bool:
    if not isinstance(grant, dict):
        raise ValueError(f"grants entry must be object, got {type(grant).__name__}")
    for d in grant.get("dst") or []:
        if dst_matches_tags(str(d), tags):
            return True
    return False
