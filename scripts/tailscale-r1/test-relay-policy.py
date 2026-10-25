#!/usr/bin/env python3
"""Policy expectations for R1 relay ``prod-arc-ts-audit-relay``.

Requires ``--policy`` or ``--fixture`` (FAIL if neither — skip ≠ pass).

**Gateway tag citation:** ``tag:gateway`` comes from infrastructure
``configs/tailscale/policy.hujson`` (live mesh today), not from platform
``tofu/tailscale`` (not landed yet).

Deny **every** gateway-capable → relay reachability (any port), not a fixed
DENIED_PORTS allow-list of "sensitive" ports. Catch:

  - ``autogroup:tagged`` as src/dst (grants + ssh)
  - relay IP, CIDR (``100.64.0.50/32``, ``100.64.0.0/10``), IPv6 ``[addr]:port``
  - host aliases that resolve to the relay IP
  - gateway/monitoring as source via host alias or IP (``prod-monitoring``,
    ``100.106.211.104``)
  - ``tag:monitoring`` → Vector ports 8088 / 8686 (accident guard)
  - ``logstream@tailscale`` grant toward relay when ``--require-logstream``
    (accident guard; Ark pull path is the real control)
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import sys
from pathlib import Path

RELAY_NAME = "prod-arc-ts-audit-relay"
RELAY_TAG = "tag:ts-audit-relay"
GATEWAY_TAG = "tag:gateway"
MONITORING_TAG = "tag:monitoring"
LOGSTREAM_SRC = "logstream@tailscale"
VECTOR_PORTS = {8088, 8686}
# Known monitoring host aliases/IPs that must not reach the relay.
MONITORING_ALIASES = {"prod-monitoring", "prod-arc-monitoring"}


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


def parse_ip_or_network(s: str):
    text = s.strip()
    # Strip Trailing port forms: host:22, [v6]:22, tcp already handled elsewhere.
    if text.startswith("[") and "]" in text:
        text = text[1 : text.index("]")]
    try:
        if "/" in text:
            return ipaddress.ip_network(text, strict=False)
        return ipaddress.ip_address(text)
    except ValueError:
        return None


def hosts_map(policy: dict) -> dict[str, str]:
    hosts = policy.get("hosts") or {}
    if not isinstance(hosts, dict):
        return {}
    return {str(k): str(v) for k, v in hosts.items()}


def relay_networks(policy: dict) -> list:
    """IP addresses/networks that identify the relay."""
    nets = []
    hosts = hosts_map(policy)
    relay_ip = hosts.get(RELAY_NAME)
    if relay_ip:
        n = parse_ip_or_network(relay_ip)
        if n is not None:
            nets.append(n if hasattr(n, "network_address") else ipaddress.ip_network(f"{n}/32" if n.version == 4 else f"{n}/128"))
        for alias, ip in hosts.items():
            if str(ip) == str(relay_ip) or alias == RELAY_NAME:
                n2 = parse_ip_or_network(str(ip))
                if n2 is not None and not hasattr(n2, "network_address"):
                    nets.append(
                        ipaddress.ip_network(
                            f"{n2}/32" if n2.version == 4 else f"{n2}/128"
                        )
                    )
                elif n2 is not None:
                    nets.append(n2)
    return nets


def relay_identifiers(policy: dict) -> set[str]:
    names: set[str] = {RELAY_TAG, RELAY_NAME}
    hosts = hosts_map(policy)
    relay_ip = hosts.get(RELAY_NAME)
    if relay_ip:
        names.add(relay_ip)
        for alias, ip in hosts.items():
            if str(ip) == str(relay_ip):
                names.add(str(alias))
    return names


def dst_hits_relay(dst: str, names: set[str], nets: list) -> bool:
    raw = dst.strip()
    if raw in {"*", "*:*", "autogroup:tagged"} or raw.startswith("*:"):
        return True
    if raw.startswith("autogroup:tagged:"):
        return True
    # IPv6 [addr]:port or [addr]
    hostpart = raw
    if raw.startswith("["):
        end = raw.find("]")
        if end > 0:
            hostpart = raw[1:end]
            # remainder may be :port
    elif ":" in raw and not raw.startswith("tag:") and not raw.startswith("autogroup:"):
        # Could be v4 host:port OR bare v6. Prefer last :digit as port for host:port.
        left, _, right = raw.rpartition(":")
        if right.isdigit() or right == "*":
            hostpart = left
    # Strip /cidr already in hostpart
    if hostpart in names or raw in names:
        return True
    for n in names:
        if raw == n or raw.startswith(str(n) + ":"):
            return True
    parsed = parse_ip_or_network(hostpart)
    if parsed is None:
        return False
    # Compare membership
    for net in nets:
        try:
            if hasattr(parsed, "network_address"):
                # dst is a network — overlap with relay?
                if parsed.version == net.version and (
                    parsed.subnet_of(net)
                    or net.subnet_of(parsed)
                    or parsed.supernet_of(net)
                    or net.overlaps(parsed)
                ):
                    return True
            else:
                if parsed in net:
                    return True
        except Exception:
            continue
    return False


def expand_src_aliases(policy: dict) -> dict[str, set[str]]:
    """Map logical roles → concrete src strings (tags, aliases, IPs)."""
    hosts = hosts_map(policy)
    gateway_srcs = {GATEWAY_TAG, "autogroup:tagged", "*", "*:*", "autogroup:internet"}
    monitoring_srcs = {MONITORING_TAG, "autogroup:tagged", "*", "*:*"}
    for alias, ip in hosts.items():
        al = alias.lower()
        if "gateway" in al or alias.startswith("prod-forge-gateway"):
            gateway_srcs.add(alias)
            gateway_srcs.add(ip)
        if alias in MONITORING_ALIASES or "monitoring" in al:
            monitoring_srcs.add(alias)
            monitoring_srcs.add(ip)
            monitoring_srcs.update(MONITORING_ALIASES)
    # Explicit known monitoring IP used in suite.
    monitoring_srcs.add("100.106.211.104")
    monitoring_srcs.add("prod-monitoring")
    return {"gateway": gateway_srcs, "monitoring": monitoring_srcs}


def src_matches(src: str, allowed: set[str]) -> bool:
    if src in allowed:
        return True
    for a in allowed:
        if src.startswith(str(a) + ":"):
            return True
    return False


def any_port_reach(
    policy: dict,
    src_set: set[str],
    names: set[str],
    nets: list,
) -> list[str]:
    """Return human descriptions of any gateway/monitoring → relay grant/acl/ssh."""
    hits: list[str] = []
    for g in policy.get("grants") or []:
        if not isinstance(g, dict):
            continue
        if not any(src_matches(str(s), src_set) for s in (g.get("src") or [])):
            continue
        if not any(dst_hits_relay(str(d), names, nets) for d in (g.get("dst") or [])):
            continue
        ips = g.get("ip") or ["*"]
        hits.append(f"grant src→dst ip={ips}")
    for a in policy.get("acls") or []:
        if not isinstance(a, dict):
            continue
        if str(a.get("action", "accept")).lower() == "deny":
            continue
        if not any(src_matches(str(s), src_set) for s in (a.get("src") or [])):
            continue
        if not any(dst_hits_relay(str(d), names, nets) for d in (a.get("dst") or [])):
            continue
        hits.append(f"acl dst={a.get('dst')}")
    for s in policy.get("ssh") or []:
        if not isinstance(s, dict):
            continue
        if not any(src_matches(str(x), src_set) for x in (s.get("src") or [])):
            continue
        if not any(dst_hits_relay(str(d), names, nets) for d in (s.get("dst") or [])):
            continue
        hits.append(f"ssh dst={s.get('dst')}")
    return hits


def vector_port_hits(policy: dict, src_set: set[str], names: set[str], nets: list) -> list[int]:
    hit: set[int] = set()

    def ports_of(spec: str) -> set[int]:
        spec = spec.strip()
        out: set[int] = set()
        if spec in {"*", "tcp:*", "udp:*"}:
            return set(VECTOR_PORTS)
        low = spec.lower()
        if low.startswith("tcp:") or low.startswith("udp:"):
            rest = spec.split(":", 1)[1]
            if rest == "*":
                return set(VECTOR_PORTS)
            for part in rest.split(","):
                part = part.strip()
                if part.isdigit():
                    out.add(int(part))
            return out
        # [v6]:port or host:port
        if spec.startswith("[") and "]:" in spec:
            after = spec.rsplit("]:", 1)[-1]
            if after.isdigit():
                out.add(int(after))
            return out
        if ":" in spec:
            after = spec.rsplit(":", 1)[-1]
            if after.isdigit():
                out.add(int(after))
            elif after == "*":
                return set(VECTOR_PORTS)
        if spec.isdigit():
            out.add(int(spec))
        return out

    for g in policy.get("grants") or []:
        if not isinstance(g, dict):
            continue
        if not any(src_matches(str(s), src_set) for s in (g.get("src") or [])):
            continue
        if not any(dst_hits_relay(str(d), names, nets) for d in (g.get("dst") or [])):
            continue
        for ip in g.get("ip") or []:
            hit |= ports_of(str(ip)) & VECTOR_PORTS
    for a in policy.get("acls") or []:
        if not isinstance(a, dict):
            continue
        if str(a.get("action", "accept")).lower() == "deny":
            continue
        if not any(src_matches(str(s), src_set) for s in (a.get("src") or [])):
            continue
        if not any(dst_hits_relay(str(d), names, nets) for d in (a.get("dst") or [])):
            continue
        for d in a.get("dst") or []:
            hit |= ports_of(str(d)) & VECTOR_PORTS
    return sorted(hit)


def has_logstream_grant(policy: dict, names: set[str], nets: list) -> bool:
    for g in policy.get("grants") or []:
        if not isinstance(g, dict):
            continue
        if LOGSTREAM_SRC not in [str(s) for s in (g.get("src") or [])]:
            continue
        if any(dst_hits_relay(str(d), names, nets) for d in (g.get("dst") or [])):
            return True
    return False


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--policy", help="path to policy.hujson/json")
    ap.add_argument("--fixture", help="fixture JSON path")
    ap.add_argument(
        "--require-logstream",
        action="store_true",
        help="accident-guard: require logstream@tailscale → relay grant",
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
    hosts = hosts_map(policy)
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

    names = relay_identifiers(policy)
    nets = relay_networks(policy)
    roles = expand_src_aliases(policy)

    bad_gw = any_port_reach(policy, roles["gateway"], names, nets)
    if bad_gw:
        print(
            f"test-relay-policy: FAIL gateway-capable src can reach relay "
            f"(any port): {bad_gw}",
            file=sys.stderr,
        )
        raise SystemExit(1)

    bad_mon_any = any_port_reach(policy, roles["monitoring"], names, nets)
    # Monitoring may share autogroup:tagged with gateway checks; Vector ports
    # are the hard accident-guard for monitoring specifically.
    bad_mon = vector_port_hits(policy, roles["monitoring"], names, nets)
    if bad_mon:
        print(
            f"test-relay-policy: FAIL monitoring-capable src can reach Vector "
            f"ports {bad_mon} on relay",
            file=sys.stderr,
        )
        raise SystemExit(1)
    # Also fail if monitoring alias/IP has any-port grant that isn't already
    # caught (narrower src without autogroup:tagged).
    narrow_mon = {
        s
        for s in roles["monitoring"]
        if s not in {"autogroup:tagged", "*", "*:*"}
    }
    bad_mon_narrow = any_port_reach(policy, narrow_mon, names, nets)
    if bad_mon_narrow:
        print(
            f"test-relay-policy: FAIL monitoring host/alias/IP can reach relay: "
            f"{bad_mon_narrow}",
            file=sys.stderr,
        )
        raise SystemExit(1)

    if args.require_logstream and not has_logstream_grant(policy, names, nets):
        print(
            f"test-relay-policy: FAIL missing {LOGSTREAM_SRC} → relay grant "
            f"(accident-guard; Ark pull path is the real control)",
            file=sys.stderr,
        )
        raise SystemExit(1)

    print(
        f"test-relay-policy: OK deny every {GATEWAY_TAG}/tagged/monitoring→relay "
        f"port on {RELAY_NAME}; dsts={sorted(names)}"
    )
    raise SystemExit(0)


if __name__ == "__main__":
    main()
