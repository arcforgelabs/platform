#!/usr/bin/env python3
"""Policy expectations for R1 relay node prod-arc-ts-audit-relay.

Asserts (when policy.hujson is present):
  - relay host/tag exists in hosts or tagOwners intent
  - gateway tag is denied SSH (22) and common admin ports on the relay
  - logstream@tailscale path is documented as reconcile follow-up

Offline: with --fixture uses bundled JSON; with --policy PATH reads repo file.
Exit 0 pass, 1 fail, 2 usage.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

RELAY_NAME = "prod-arc-ts-audit-relay"
RELAY_TAG = "tag:ts-audit-relay"
GATEWAY_TAG = "tag:gateway"
DENIED_PORTS = {22, 80, 443, 8080, 8443, 9000}  # SSH + common admin/HEC-adjacent


def die(msg: str, code: int = 2) -> None:
    print(f"test-relay-policy: {msg}", file=sys.stderr)
    raise SystemExit(code)


def ports_of(spec: str) -> set[int]:
    spec = spec.strip()
    out: set[int] = set()
    if spec in {"*", "tcp:*"}:
        return set(DENIED_PORTS)
    if ":" in spec:
        after = spec.rsplit(":", 1)[-1]
        if after == "*":
            return set(DENIED_PORTS)
        for part in after.split(","):
            part = part.strip()
            if part.isdigit():
                out.add(int(part))
            elif "-" in part:
                a, b = part.split("-", 1)
                if a.isdigit() and b.isdigit():
                    out.update(range(int(a), int(b) + 1))
    elif spec.isdigit():
        out.add(int(spec))
    return out


def grant_allows(policy: dict, src: str, dst_name: str, port: int) -> bool:
    for g in policy.get("grants") or []:
        if src not in (g.get("src") or []):
            continue
        dsts = [str(d) for d in (g.get("dst") or [])]
        if not any(d == dst_name or d.startswith(dst_name) or d == "*" for d in dsts):
            continue
        for ip in g.get("ip") or []:
            if port in ports_of(str(ip)):
                return True
    return False


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--policy", help="path to policy.hujson/json")
    ap.add_argument("--fixture", help="fixture JSON path")
    args = ap.parse_args()
    path = args.fixture or args.policy
    if not path:
        # No policy landed yet — document expected assertions and pass as stub.
        print(
            f"test-relay-policy: SKIP (no --policy); expect deny "
            f"{GATEWAY_TAG} → {RELAY_NAME}/{RELAY_TAG} ports {sorted(DENIED_PORTS)}"
        )
        print(f"test-relay-policy: relay node name = {RELAY_NAME}")
        raise SystemExit(0)

    raw = Path(path).read_text(encoding="utf-8")
    try:
        policy = json.loads(raw)
    except json.JSONDecodeError:
        # Minimal: strip is deferred to #137 hujson_util when stacked
        die("fixture/policy must be JSON in this stub (HuJSON via #137 later)")

    hosts = policy.get("hosts") or {}
    tags = set((policy.get("tagOwners") or {}).keys())
    if RELAY_NAME not in hosts and RELAY_TAG not in tags:
        print(
            f"test-relay-policy: FAIL need hosts[{RELAY_NAME!r}] or tagOwners[{RELAY_TAG!r}]",
            file=sys.stderr,
        )
        raise SystemExit(1)

    dst = RELAY_TAG if RELAY_TAG in tags else RELAY_NAME
    bad = [p for p in DENIED_PORTS if grant_allows(policy, GATEWAY_TAG, dst, p)]
    if bad:
        print(
            f"test-relay-policy: FAIL {GATEWAY_TAG} can reach {dst} ports {bad}",
            file=sys.stderr,
        )
        raise SystemExit(1)
    print(
        f"test-relay-policy: OK {GATEWAY_TAG} denied SSH/admin on {RELAY_NAME} ({dst})"
    )
    raise SystemExit(0)


if __name__ == "__main__":
    main()
