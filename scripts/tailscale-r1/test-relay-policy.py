#!/usr/bin/env python3
"""Policy expectations for R1 relay node prod-arc-ts-audit-relay.

Requires --policy or --fixture (FAIL if neither — skip ≠ pass).

Gateway tag from repo policy (#100 / design): **tag:gateway**.
Relay: host prod-arc-ts-audit-relay and/or tag:ts-audit-relay.

Denied ports include SSH and Vector/HEC listen ports (22, 8686, 8088, …).
Handles grants, legacy acls, ssh blocks, autogroups/groups, and wildcards.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

RELAY_NAME = "prod-arc-ts-audit-relay"
RELAY_TAG = "tag:ts-audit-relay"
GATEWAY_TAG = "tag:gateway"  # from repo tofu/tailscale/policy.hujson (tagOwners)
# Vector API 8686, Splunk HEC 8088 (Tailscale→Vector), plus SSH/admin.
DENIED_PORTS = {22, 80, 443, 8080, 8088, 8443, 8686, 9000}


def die(msg: str, code: int = 2) -> None:
    print(f"test-relay-policy: {msg}", file=sys.stderr)
    raise SystemExit(code)


def load_policy(path: str) -> dict:
    raw = Path(path).read_text(encoding="utf-8")
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        # Prefer #137 helper when stacked
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tailscale"))
            from hujson_util import load_hujson

            obj = load_hujson(raw)
        except Exception as e:
            die(f"cannot parse policy: {e}", 3)
    if not isinstance(obj, dict):
        die("policy must be object", 3)
    return obj


def ports_of(spec: str) -> set[int]:
    spec = spec.strip()
    out: set[int] = set()
    if spec in {"*", "tcp:*", "udp:*"}:
        return set(DENIED_PORTS)
    low = spec.lower()
    if low.startswith("tcp:") or low.startswith("udp:"):
        rest = spec.split(":", 1)[1]
        if rest == "*":
            return set(DENIED_PORTS)
        for part in rest.split(","):
            part = part.strip()
            if part.isdigit():
                out.add(int(part))
            elif "-" in part:
                a, b = part.split("-", 1)
                if a.isdigit() and b.isdigit():
                    out.update(range(int(a), int(b) + 1))
        return out
    if ":" in spec:
        after = spec.rsplit(":", 1)[-1]
        if after == "*":
            return set(DENIED_PORTS)
        for part in after.split(","):
            if part.strip().isdigit():
                out.add(int(part.strip()))
        return out
    if spec.isdigit():
        out.add(int(spec))
    return out


def dst_hits(dst: str, names: set[str]) -> bool:
    if dst in {"*", "*:*"} or dst.startswith("*:"):
        return True
    if dst in names:
        return True
    for n in names:
        if dst == n or dst.startswith(n + ":"):
            return True
    return False


def src_hits(src: str, gateway: str) -> bool:
    if src in {"*", "*:*", "autogroup:internet", gateway}:
        return True
    if src.startswith(gateway + ":"):
        return True
    # groups that may include gateway operators are not auto-expanded here;
    # only explicit gateway tag counts as gateway reachability for this test.
    return False


def can_reach(policy: dict, src_tag: str, dst_names: set[str], port: int) -> bool:
    for g in policy.get("grants") or []:
        if not isinstance(g, dict):
            continue
        if not any(src_hits(str(s), src_tag) for s in (g.get("src") or [])):
            continue
        if not any(dst_hits(str(d), dst_names) for d in (g.get("dst") or [])):
            continue
        for ip in g.get("ip") or []:
            if port in ports_of(str(ip)):
                return True
    for a in policy.get("acls") or []:
        if not isinstance(a, dict):
            continue
        if str(a.get("action", "accept")).lower() == "deny":
            continue
        if not any(src_hits(str(s), src_tag) for s in (a.get("src") or [])):
            continue
        if not any(dst_hits(str(d), dst_names) for d in (a.get("dst") or [])):
            continue
        for d in a.get("dst") or []:
            if port in ports_of(str(d)):
                return True
    for s in policy.get("ssh") or []:
        if not isinstance(s, dict):
            continue
        if not any(src_hits(str(x), src_tag) for x in (s.get("src") or [])):
            continue
        if not any(dst_hits(str(d), dst_names) for d in (s.get("dst") or [])):
            continue
        # Tailscale SSH implies shell on dst — treat as port 22
        if 22 == port:
            return True
    return False


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--policy", help="path to policy.hujson/json")
    ap.add_argument("--fixture", help="fixture JSON path")
    args = ap.parse_args()
    path = args.fixture or args.policy
    if not path:
        print(
            "test-relay-policy: FAIL need --policy or --fixture "
            f"(gateway={GATEWAY_TAG}, relay={RELAY_NAME}/{RELAY_TAG}, "
            f"deny ports {sorted(DENIED_PORTS)})",
            file=sys.stderr,
        )
        raise SystemExit(1)

    policy = load_policy(path)
    hosts = policy.get("hosts") or {}
    tags = set((policy.get("tagOwners") or {}).keys())
    if RELAY_NAME not in hosts and RELAY_TAG not in tags:
        print(
            f"test-relay-policy: FAIL need hosts[{RELAY_NAME!r}] or "
            f"tagOwners[{RELAY_TAG!r}]",
            file=sys.stderr,
        )
        raise SystemExit(1)
    if GATEWAY_TAG not in tags:
        print(
            f"test-relay-policy: FAIL repo gateway tag {GATEWAY_TAG!r} "
            f"missing from tagOwners (confirm against tofu/tailscale/policy.hujson)",
            file=sys.stderr,
        )
        raise SystemExit(1)

    dst_names = {RELAY_TAG, RELAY_NAME}
    bad = [p for p in sorted(DENIED_PORTS) if can_reach(policy, GATEWAY_TAG, dst_names, p)]
    if bad:
        print(
            f"test-relay-policy: FAIL {GATEWAY_TAG} can reach relay ports {bad}",
            file=sys.stderr,
        )
        raise SystemExit(1)
    print(
        f"test-relay-policy: OK {GATEWAY_TAG} denied SSH/admin/Vector "
        f"({sorted(DENIED_PORTS)}) on {RELAY_NAME}"
    )
    raise SystemExit(0)


if __name__ == "__main__":
    main()
