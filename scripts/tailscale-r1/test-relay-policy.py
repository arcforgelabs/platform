#!/usr/bin/env python3
"""Policy expectations for R1 relay ``prod-arc-ts-audit-relay``.

Requires ``--policy`` or ``--fixture`` (FAIL if neither — skip ≠ pass).

**Gateway-capable sources (Ark confirms):**
  - ``tag:gateway`` — infrastructure mesh gateway (`prod-forge-gateway`), from
    infrastructure ``configs/tailscale/policy.hujson``.
  - ``tag:openclaw-gateway`` — Haven/OpenClaw gateway tag; also a tagged
    gateway-class device that must not admin the relay.
  - ``autogroup:tagged`` — includes every tagged device (hence both above).
  - Host aliases / IPs that resolve to those gateways (``prod-forge-gateway*``,
    ``prod-monitoring``, CIDRs covering gateway addresses).

Deny **every** gateway-capable → relay reachability (any port). Relay is a set
of v4+v6 addresses (hosts aliases, CIDRs, ``ipset:``). ``--require-logstream``
accepts Tailscale ``[nodeAddressV6]:port`` grant shapes.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import sys
from pathlib import Path

RELAY_NAME = "prod-arc-ts-audit-relay"
RELAY_TAG = "tag:ts-audit-relay"
# Gateway-capable tags — listed for Ark confirmation (see module docstring).
GATEWAY_TAGS = frozenset({"tag:gateway", "tag:openclaw-gateway"})
GATEWAY_TAG = "tag:gateway"  # primary cite from infrastructure policy
MONITORING_TAG = "tag:monitoring"
LOGSTREAM_SRC = "logstream@tailscale"
VECTOR_PORTS = {8088, 8686}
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


def as_network(obj):
    if obj is None:
        return None
    if isinstance(obj, (ipaddress.IPv4Network, ipaddress.IPv6Network)):
        return obj
    if isinstance(obj, (ipaddress.IPv4Address, ipaddress.IPv6Address)):
        return ipaddress.ip_network(obj)

    def _one(text: str):
        text = text.strip()
        if text.startswith("[") and "]" in text:
            text = text[1 : text.index("]")]
        try:
            if "/" in text:
                return ipaddress.ip_network(text, strict=False)
            addr = ipaddress.ip_address(text)
            return ipaddress.ip_network(addr)
        except ValueError:
            return None

    if isinstance(obj, str):
        # hosts may list "v4,v6"
        parts = [p.strip() for p in obj.split(",") if p.strip()]
        nets = []
        for p in parts:
            n = _one(p)
            if n is not None:
                nets.append(n)
        return nets
    return None


def hosts_map(policy: dict) -> dict[str, str]:
    hosts = policy.get("hosts") or {}
    if not isinstance(hosts, dict):
        return {}
    return {str(k): str(v) for k, v in hosts.items()}


def relay_address_set(policy: dict) -> list:
    """All networks that identify the relay (v4+v6, aliases, CIDRs)."""
    nets: list = []
    hosts = hosts_map(policy)
    values = []
    if RELAY_NAME in hosts:
        values.append(hosts[RELAY_NAME])
    for alias, ip in hosts.items():
        if alias == RELAY_NAME or (RELAY_NAME in hosts and str(ip) == hosts[RELAY_NAME]):
            values.append(str(ip))
        if "ts-audit-relay" in alias or alias.endswith("-relay"):
            values.append(str(ip))
    for v in values:
        got = as_network(v)
        if isinstance(got, list):
            nets.extend(got)
        elif got is not None:
            nets.append(got)
    # Dedup by string
    uniq = []
    seen = set()
    for n in nets:
        k = str(n)
        if k not in seen:
            seen.add(k)
            uniq.append(n)
    return uniq


def relay_names(policy: dict) -> set[str]:
    names: set[str] = {RELAY_TAG, RELAY_NAME}
    hosts = hosts_map(policy)
    if RELAY_NAME in hosts:
        names.add(hosts[RELAY_NAME])
        for alias, ip in hosts.items():
            if str(ip) == hosts[RELAY_NAME]:
                names.add(alias)
    for n in relay_address_set(policy):
        names.add(str(n))
        names.add(str(n.network_address))
    return names


def dst_hostpart(dst: str) -> str:
    raw = dst.strip()
    if raw.startswith("ipset:"):
        return raw
    if raw.startswith("[") and "]" in raw:
        return raw[1 : raw.index("]")]
    # v4 host:port — only strip if last segment is digits or *
    if raw.count(":") == 1:
        left, right = raw.split(":", 1)
        if right.isdigit() or right == "*":
            return left
    if raw.count(":") > 1 and not raw.startswith("tag:") and not raw.startswith("autogroup:"):
        # likely bare v6
        return raw
    return raw


def net_contains(hay, needle) -> bool:
    try:
        if hay.version != needle.version:
            return False
        return needle.subnet_of(hay) or hay.subnet_of(needle) or hay.overlaps(needle)
    except Exception:
        return False


def addr_in_nets(addr_or_net, nets: list) -> bool:
    got = as_network(addr_or_net)
    if got is None:
        return False
    candidates = got if isinstance(got, list) else [got]
    for c in candidates:
        for n in nets:
            if net_contains(n, c) or net_contains(c, n):
                return True
            # single address in network
            try:
                if c.prefixlen in (32, 128) and c.network_address in n:
                    return True
            except Exception:
                pass
    return False


def dst_hits_relay(dst: str, names: set[str], nets: list, policy: dict) -> bool:
    raw = dst.strip()
    if raw in {"*", "*:*", "autogroup:tagged"} or raw.startswith("*:"):
        return True
    if raw.startswith("autogroup:tagged:"):
        return True
    if raw.startswith("ipset:"):
        # Treat named ipsets that include relay alias as hits when named in hosts
        set_name = raw[len("ipset:") :]
        hosts = hosts_map(policy)
        if set_name in hosts and addr_in_nets(hosts[set_name], nets):
            return True
        if set_name in names:
            return True
        return False
    hostpart = dst_hostpart(raw)
    if hostpart in names or raw in names:
        return True
    for n in names:
        if raw == n or raw.startswith(str(n) + ":"):
            return True
    if addr_in_nets(hostpart, nets):
        return True
    return False


def expand_gateway_srcs(policy: dict) -> set[str]:
    hosts = hosts_map(policy)
    srcs: set[str] = set(GATEWAY_TAGS) | {
        "autogroup:tagged",
        "*",
        "*:*",
        "autogroup:internet",
    }
    for alias, ip in hosts.items():
        al = alias.lower()
        if "gateway" in al or alias.startswith("prod-forge-gateway"):
            srcs.add(alias)
            srcs.add(ip)
            got = as_network(ip)
            nets = got if isinstance(got, list) else ([got] if got else [])
            for n in nets:
                srcs.add(str(n))
                srcs.add(str(n.network_address))
    return srcs


def expand_monitoring_srcs(policy: dict) -> set[str]:
    hosts = hosts_map(policy)
    srcs: set[str] = {MONITORING_TAG, "autogroup:tagged", "*", "*:*"} | set(
        MONITORING_ALIASES
    )
    srcs.add("100.106.211.104")
    for alias, ip in hosts.items():
        if alias in MONITORING_ALIASES or "monitoring" in alias.lower():
            srcs.add(alias)
            srcs.add(ip)
    return srcs


def src_matches(src: str, allowed: set[str], policy: dict) -> bool:
    if src in allowed:
        return True
    for a in allowed:
        if src.startswith(str(a) + ":"):
            return True
    # CIDR containment: src is an IP/CIDR that covers a gateway address
    sn = as_network(src)
    if sn is None:
        return False
    candidates = sn if isinstance(sn, list) else [sn]
    for a in list(allowed):
        an = as_network(a)
        if an is None:
            continue
        ans = an if isinstance(an, list) else [an]
        for c in candidates:
            for b in ans:
                if net_contains(c, b) or net_contains(b, c):
                    return True
    return False


def any_port_reach(policy: dict, src_set: set[str], names: set[str], nets: list) -> list[str]:
    hits: list[str] = []
    for g in policy.get("grants") or []:
        if not isinstance(g, dict):
            continue
        if not any(src_matches(str(s), src_set, policy) for s in (g.get("src") or [])):
            continue
        if not any(dst_hits_relay(str(d), names, nets, policy) for d in (g.get("dst") or [])):
            continue
        hits.append(f"grant src→dst ip={g.get('ip') or ['*']}")
    for a in policy.get("acls") or []:
        if not isinstance(a, dict):
            continue
        if str(a.get("action", "accept")).lower() == "deny":
            continue
        if not any(src_matches(str(s), src_set, policy) for s in (a.get("src") or [])):
            continue
        if not any(dst_hits_relay(str(d), names, nets, policy) for d in (a.get("dst") or [])):
            continue
        hits.append(f"acl dst={a.get('dst')}")
    for s in policy.get("ssh") or []:
        if not isinstance(s, dict):
            continue
        if not any(src_matches(str(x), src_set, policy) for x in (s.get("src") or [])):
            continue
        if not any(dst_hits_relay(str(d), names, nets, policy) for d in (s.get("dst") or [])):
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
                if part.strip().isdigit():
                    out.add(int(part.strip()))
            return out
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
        if not any(src_matches(str(s), src_set, policy) for s in (g.get("src") or [])):
            continue
        if not any(dst_hits_relay(str(d), names, nets, policy) for d in (g.get("dst") or [])):
            continue
        for ip in g.get("ip") or []:
            hit |= ports_of(str(ip)) & VECTOR_PORTS
    return sorted(hit)


def has_logstream_grant(policy: dict, names: set[str], nets: list) -> bool:
    """Accept dst shapes including ``[v6]:port`` and host/tag/CIDR."""
    for g in policy.get("grants") or []:
        if not isinstance(g, dict):
            continue
        if LOGSTREAM_SRC not in [str(s) for s in (g.get("src") or [])]:
            continue
        for d in g.get("dst") or []:
            ds = str(d)
            # Tailscale private endpoint often uses [nodeAddressV6]:port as dst
            if ds.startswith("[") and "]:" in ds:
                host = ds[1 : ds.index("]")]
                if addr_in_nets(host, nets) or host in names:
                    return True
            if dst_hits_relay(ds, names, nets, policy):
                return True
    return False


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--policy")
    ap.add_argument("--fixture")
    ap.add_argument("--require-logstream", action="store_true")
    ap.add_argument(
        "--quiet-ok",
        action="store_true",
        help="on success print one OK line only (expected-negative cases use separate runs)",
    )
    args = ap.parse_args()
    path = args.fixture or args.policy
    if not path:
        print(
            "test-relay-policy: FAIL need --policy or --fixture "
            f"(gateway tags={sorted(GATEWAY_TAGS)}; relay={RELAY_NAME}/{RELAY_TAG})",
            file=sys.stderr,
        )
        raise SystemExit(1)

    policy = load_policy(path)
    hosts = hosts_map(policy)
    tags = set((policy.get("tagOwners") or {}).keys())
    if RELAY_NAME not in hosts and RELAY_TAG not in tags:
        print(
            f"test-relay-policy: FAIL need hosts[{RELAY_NAME!r}] or tagOwners[{RELAY_TAG!r}]",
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

    names = relay_names(policy)
    nets = relay_address_set(policy)
    gw = expand_gateway_srcs(policy)
    mon = expand_monitoring_srcs(policy)

    bad_gw = any_port_reach(policy, gw, names, nets)
    if bad_gw:
        print(
            f"test-relay-policy: FAIL gateway-capable src can reach relay (any port): {bad_gw}",
            file=sys.stderr,
        )
        raise SystemExit(1)

    bad_mon = vector_port_hits(policy, mon, names, nets)
    if bad_mon:
        print(
            f"test-relay-policy: FAIL monitoring-capable src can reach Vector ports {bad_mon}",
            file=sys.stderr,
        )
        raise SystemExit(1)
    narrow_mon = {s for s in mon if s not in {"autogroup:tagged", "*", "*:*"}}
    bad_mon_narrow = any_port_reach(policy, narrow_mon, names, nets)
    if bad_mon_narrow:
        print(
            f"test-relay-policy: FAIL monitoring host/alias/IP can reach relay: {bad_mon_narrow}",
            file=sys.stderr,
        )
        raise SystemExit(1)

    if args.require_logstream and not has_logstream_grant(policy, names, nets):
        print(
            f"test-relay-policy: FAIL missing {LOGSTREAM_SRC} → relay grant "
            f"(accident-guard; accepts [v6]:port)",
            file=sys.stderr,
        )
        raise SystemExit(1)

    print(
        f"test-relay-policy: OK deny every gateway-capable→relay port on {RELAY_NAME}; "
        f"gateway_tags={sorted(GATEWAY_TAGS)}; dsts={sorted(names)}"
    )
    raise SystemExit(0)


if __name__ == "__main__":
    main()
