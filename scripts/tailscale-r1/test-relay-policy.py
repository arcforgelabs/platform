#!/usr/bin/env python3
"""Policy expectations for R1 relay ``prod-arc-ts-audit-relay``.

Requires ``--policy`` or ``--fixture`` (FAIL if neither — skip ≠ pass).

**Gateway tag citation:** ``tag:gateway`` comes from infrastructure
``configs/tailscale/policy.hujson`` (live mesh today), not from platform
``tofu/tailscale`` (not landed yet). This test expects that tag in
``tagOwners`` when checking denies.

Also expects a ``logstream@tailscale`` grant toward the relay (private
endpoint prerequisite) once R1 is wired in the reconcile policy.

Must catch reachability via:
  - ``autogroup:tagged`` as src (gateway is tagged) in grants and ssh
  - ``autogroup:tagged`` as dst covering the relay
  - the relay's IP from ``hosts``
  - any host alias that resolves to the same IP as the relay
  - ``tag:monitoring`` reaching Vector ports 8088 / 8686
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

RELAY_NAME = "prod-arc-ts-audit-relay"
RELAY_TAG = "tag:ts-audit-relay"
GATEWAY_TAG = "tag:gateway"  # infrastructure configs/tailscale/policy.hujson
MONITORING_TAG = "tag:monitoring"
LOGSTREAM_SRC = "logstream@tailscale"
# Vector API 8686, Splunk HEC 8088, SSH/admin.
DENIED_PORTS = {22, 80, 443, 8080, 8088, 8443, 8686, 9000}
VECTOR_PORTS = {8088, 8686}


def die(msg: str, code: int = 2) -> None:
    print(f"test-relay-policy: {msg}", file=sys.stderr)
    raise SystemExit(code)


def load_policy(path: str) -> dict:
    raw = Path(path).read_text(encoding="utf-8")
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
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


def relay_identifiers(policy: dict) -> set[str]:
    """Names/tags/IPs/aliases that identify the relay as a destination."""
    names: set[str] = {RELAY_TAG, RELAY_NAME}
    hosts = policy.get("hosts") or {}
    if not isinstance(hosts, dict):
        return names
    relay_ip = hosts.get(RELAY_NAME)
    if relay_ip:
        names.add(str(relay_ip))
        for alias, ip in hosts.items():
            if str(ip) == str(relay_ip):
                names.add(str(alias))
    return names


def src_is_gateway_capable(src: str, gateway: str) -> bool:
    """Sources that can act as the gateway (tagged device)."""
    if src in {"*", "*:*", "autogroup:internet", "autogroup:tagged", gateway}:
        return True
    if src.startswith(gateway + ":"):
        return True
    return False


def src_is_monitoring(src: str) -> bool:
    return src in {MONITORING_TAG, "autogroup:tagged", "*", "*:*"} or src.startswith(
        MONITORING_TAG + ":"
    )


def dst_hits(dst: str, names: set[str]) -> bool:
    if dst in {"*", "*:*", "autogroup:tagged"} or dst.startswith("*:"):
        return True
    if dst.startswith("autogroup:tagged:"):
        return True
    if dst in names:
        return True
    for n in names:
        if dst == n or dst.startswith(str(n) + ":"):
            return True
    return False


def grant_reaches(
    policy: dict,
    src_pred,
    dst_names: set[str],
    ports: set[int],
) -> list[int]:
    hit: set[int] = set()
    for g in policy.get("grants") or []:
        if not isinstance(g, dict):
            continue
        if not any(src_pred(str(s)) for s in (g.get("src") or [])):
            continue
        if not any(dst_hits(str(d), dst_names) for d in (g.get("dst") or [])):
            continue
        for ip in g.get("ip") or []:
            hit |= ports_of(str(ip)) & ports
    for a in policy.get("acls") or []:
        if not isinstance(a, dict):
            continue
        if str(a.get("action", "accept")).lower() == "deny":
            continue
        if not any(src_pred(str(s)) for s in (a.get("src") or [])):
            continue
        if not any(dst_hits(str(d), dst_names) for d in (a.get("dst") or [])):
            continue
        for d in a.get("dst") or []:
            hit |= ports_of(str(d)) & ports
    for s in policy.get("ssh") or []:
        if not isinstance(s, dict):
            continue
        if not any(src_pred(str(x)) for x in (s.get("src") or [])):
            continue
        if not any(dst_hits(str(d), dst_names) for d in (s.get("dst") or [])):
            continue
        if 22 in ports:
            hit.add(22)
    return sorted(hit)


def has_logstream_grant(policy: dict, dst_names: set[str]) -> bool:
    for g in policy.get("grants") or []:
        if not isinstance(g, dict):
            continue
        if LOGSTREAM_SRC not in [str(s) for s in (g.get("src") or [])]:
            continue
        if any(dst_hits(str(d), dst_names) for d in (g.get("dst") or [])):
            return True
    return False


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--policy", help="path to policy.hujson/json")
    ap.add_argument("--fixture", help="fixture JSON path")
    ap.add_argument(
        "--require-logstream",
        action="store_true",
        help="require logstream@tailscale → relay grant (reconcile prerequisite)",
    )
    args = ap.parse_args()
    path = args.fixture or args.policy
    if not path:
        print(
            "test-relay-policy: FAIL need --policy or --fixture "
            f"(gateway={GATEWAY_TAG} from infrastructure "
            f"configs/tailscale/policy.hujson; relay={RELAY_NAME}/{RELAY_TAG})",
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
            f"test-relay-policy: FAIL {GATEWAY_TAG!r} missing from tagOwners "
            f"(cite: infrastructure configs/tailscale/policy.hujson)",
            file=sys.stderr,
        )
        raise SystemExit(1)

    dst_names = relay_identifiers(policy)
    bad_gw = grant_reaches(
        policy,
        lambda s: src_is_gateway_capable(s, GATEWAY_TAG),
        dst_names,
        DENIED_PORTS,
    )
    if bad_gw:
        print(
            f"test-relay-policy: FAIL gateway-capable src "
            f"({GATEWAY_TAG}/autogroup:tagged/*) can reach relay ports {bad_gw}",
            file=sys.stderr,
        )
        raise SystemExit(1)

    bad_mon = grant_reaches(
        policy,
        src_is_monitoring,
        dst_names,
        VECTOR_PORTS,
    )
    if bad_mon:
        print(
            f"test-relay-policy: FAIL {MONITORING_TAG}/autogroup:tagged can "
            f"reach Vector ports {bad_mon} on relay",
            file=sys.stderr,
        )
        raise SystemExit(1)

    if args.require_logstream and not has_logstream_grant(policy, dst_names):
        print(
            f"test-relay-policy: FAIL missing {LOGSTREAM_SRC} → relay grant "
            f"(private endpoint prerequisite)",
            file=sys.stderr,
        )
        raise SystemExit(1)

    print(
        f"test-relay-policy: OK deny {GATEWAY_TAG}+autogroup:tagged and "
        f"{MONITORING_TAG}→Vector on {RELAY_NAME}; dsts={sorted(dst_names)}"
    )
    raise SystemExit(0)


if __name__ == "__main__":
    main()
