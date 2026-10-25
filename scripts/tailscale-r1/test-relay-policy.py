#!/usr/bin/env python3
"""Policy expectations for R1 relay ``prod-arc-ts-audit-relay``.

Requires ``--policy`` or ``--fixture`` (exit 1 if neither — skip ≠ pass).

**Gateway-capable sources (Ark confirms the list):**
  - ``tag:gateway`` — infrastructure mesh gateway (`prod-forge-gateway`).
    Cited from infrastructure ``configs/tailscale/policy.hujson`` (live mesh);
    a compromised gateway must not reach the audit relay on any port.
  - ``tag:openclaw-gateway`` — Haven/OpenClaw gateway-class tag. Same blast
    radius class as ``tag:gateway``: tagged gateway devices that must not
    admin or route into the relay.
  - ``autogroup:tagged`` — includes every tagged device (hence both tags
    above). A grant/ACL from this autogroup to the relay is a gateway path.
  - Host aliases / IPs / CIDRs that resolve to those gateways
    (``prod-forge-gateway*``, ``prod-monitoring`` is monitoring-class —
    checked separately for Vector ports; gateway aliases checked for any
    port).

Deny **every** gateway-capable → relay reachability (any port). Relay is a
set of v4+v6 addresses via separate hosts aliases (primary + ``*-v6`` /
``*-relay-v6``), CIDRs, and top-level ``ipsets`` (IPs and ``host:`` refs).
``--require-logstream`` accepts Tailscale ``[nodeAddressV6]:port`` grant shapes.

Policy violations print ``denied:`` (not ``FAIL``) so expected-negative
suite cases do not look like harness failures. Setup errors still say FAIL.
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


def denied(msg: str) -> None:
    print(f"test-relay-policy: denied: {msg}", file=sys.stderr)
    raise SystemExit(1)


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
        # Prefer single value; comma-joined is legacy — still parse for defense.
        parts = [p.strip() for p in obj.split(",") if p.strip()]
        nets = []
        for p in parts:
            n = _one(p)
            if n is not None:
                nets.append(n)
        if len(nets) == 1:
            return nets[0]
        return nets if nets else None
    return None


def hosts_map(policy: dict) -> dict[str, str]:
    hosts = policy.get("hosts") or {}
    if not isinstance(hosts, dict):
        return {}
    return {str(k): str(v) for k, v in hosts.items()}


def is_relay_alias(alias: str) -> bool:
    al = alias.lower()
    if alias == RELAY_NAME:
        return True
    if "ts-audit-relay" in al:
        return True
    if al.endswith("-relay") or al.endswith("-relay-v6") or al.endswith("-v6"):
        # Only count *-v6 when it names the audit relay family.
        if "ts-audit" in al or "audit-relay" in al or alias.startswith(RELAY_NAME):
            return True
        if alias.startswith("prod-arc-ts-audit"):
            return True
    return False


def ipsets_map(policy: dict) -> dict[str, list[str]]:
    """Top-level Tailscale ``ipsets`` section → {name: members}."""
    raw = policy.get("ipsets") or {}
    if not isinstance(raw, dict):
        return {}
    out: dict[str, list[str]] = {}
    for k, v in raw.items():
        name = str(k)
        if name.startswith("ipset:"):
            name = name[len("ipset:") :]
        members = v if isinstance(v, list) else [v]
        out[name] = [str(m) for m in members]
    return out


def expand_ipset_members(
    name: str, ipsets: dict[str, list[str]], hosts: dict[str, str], depth: int = 0
) -> list:
    """Resolve ipset members (IPs/CIDRs and ``host:`` refs) to networks."""
    if depth > 8 or name not in ipsets:
        return []
    nets: list = []
    for m in ipsets[name]:
        m = m.strip()
        if m.startswith("host:"):
            alias = m[len("host:") :]
            if alias in hosts:
                got = as_network(hosts[alias])
                if isinstance(got, list):
                    nets.extend(got)
                elif got is not None:
                    nets.append(got)
            continue
        if m.startswith("ipset:"):
            nets.extend(
                expand_ipset_members(m[len("ipset:") :], ipsets, hosts, depth + 1)
            )
            continue
        got = as_network(m)
        if isinstance(got, list):
            nets.extend(got)
        elif got is not None:
            nets.append(got)
    return nets


def relay_address_set(policy: dict) -> list:
    """All networks that identify the relay (separate v4/v6 aliases, CIDRs, ipsets)."""
    nets: list = []
    hosts = hosts_map(policy)
    ipsets = ipsets_map(policy)
    for alias, ip in hosts.items():
        if is_relay_alias(alias) or (
            RELAY_NAME in hosts and str(ip) == hosts[RELAY_NAME]
        ):
            got = as_network(ip)
            if isinstance(got, list):
                nets.extend(got)
            elif got is not None:
                nets.append(got)
    # ipsets whose members resolve into relay nets, or named like the relay
    for name in ipsets:
        if is_relay_alias(name) or "ts-audit-relay" in name:
            nets.extend(expand_ipset_members(name, ipsets, hosts))
        else:
            # include if any member host: points at a relay alias
            for m in ipsets[name]:
                if m.startswith("host:") and is_relay_alias(m[len("host:") :]):
                    nets.extend(expand_ipset_members(name, ipsets, hosts))
                    break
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
    for alias, ip in hosts.items():
        if is_relay_alias(alias):
            names.add(alias)
            names.add(ip)
        if RELAY_NAME in hosts and str(ip) == hosts[RELAY_NAME]:
            names.add(alias)
    for name in ipsets_map(policy):
        if is_relay_alias(name) or "ts-audit-relay" in name:
            names.add(name)
            names.add(f"ipset:{name}")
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
    # alias:* / host:* port wildcard (ACL form)
    if raw.endswith(":*") and raw.count(":") == 1:
        return raw[:-2]
    if raw.count(":") == 1:
        left, right = raw.split(":", 1)
        if right.isdigit() or right == "*":
            return left
    if raw.count(":") > 1 and not raw.startswith("tag:") and not raw.startswith(
        "autogroup:"
    ):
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
    hosts = hosts_map(policy)
    ipsets = ipsets_map(policy)
    if raw.startswith("ipset:"):
        set_name = raw[len("ipset:") :]
        if set_name in names or raw in names:
            return True
        member_nets = expand_ipset_members(set_name, ipsets, hosts)
        for mn in member_nets:
            if addr_in_nets(mn, nets):
                return True
        return False
    hostpart = dst_hostpart(raw)
    if hostpart in names or raw in names:
        return True
    # hosts alias used as dst (including alias:*)
    if hostpart in hosts and addr_in_nets(hosts[hostpart], nets):
        return True
    if is_relay_alias(hostpart):
        return True
    for n in names:
        if raw == n or raw.startswith(str(n) + ":"):
            return True
    if addr_in_nets(hostpart, nets):
        return True
    return False


def expand_gateway_srcs(policy: dict) -> set[str]:
    hosts = hosts_map(policy)
    ipsets = ipsets_map(policy)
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
    # hosts aliases that are CIDRs used as gateway sources stay in srcs via alias
    for name, members in ipsets.items():
        if "gateway" in name.lower():
            srcs.add(name)
            srcs.add(f"ipset:{name}")
            for n in expand_ipset_members(name, ipsets, hosts):
                srcs.add(str(n))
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
            got = as_network(ip)
            nets = got if isinstance(got, list) else ([got] if got else [])
            for n in nets:
                srcs.add(str(n))
    return srcs


def src_matches(src: str, allowed: set[str], policy: dict) -> bool:
    raw = src.strip()
    if raw in allowed:
        return True
    for a in allowed:
        if raw.startswith(str(a) + ":"):
            return True
    hosts = hosts_map(policy)
    ipsets = ipsets_map(policy)
    # hosts alias as source (including alias that resolves to a CIDR)
    if raw in hosts:
        sn = as_network(hosts[raw])
        if sn is not None:
            return src_matches_nets(
                sn if isinstance(sn, list) else [sn], allowed, policy
            )
    if raw.startswith("ipset:"):
        name = raw[len("ipset:") :]
        if name in allowed or raw in allowed:
            return True
        member_nets = expand_ipset_members(name, ipsets, hosts)
        return src_matches_nets(member_nets, allowed, policy)
    got = as_network(raw)
    if got is None:
        return False
    return src_matches_nets(got if isinstance(got, list) else [got], allowed, policy)


def src_matches_nets(candidates, allowed: set[str], policy: dict) -> bool:
    if candidates is None:
        return False
    if not isinstance(candidates, list):
        candidates = [candidates]
    for a in list(allowed):
        an = as_network(a)
        if an is None:
            # try hosts alias in allowed
            hosts = hosts_map(policy)
            if a in hosts:
                an = as_network(hosts[a])
        if an is None:
            continue
        ans = an if isinstance(an, list) else [an]
        for c in candidates:
            if c is None:
                continue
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
    """Accept dst shapes including ``[v6]:port`` and host/tag/CIDR/ipset."""
    for g in policy.get("grants") or []:
        if not isinstance(g, dict):
            continue
        if LOGSTREAM_SRC not in [str(s) for s in (g.get("src") or [])]:
            continue
        for d in g.get("dst") or []:
            ds = str(d)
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
        # also accept separate -v6 primary family
        if not any(is_relay_alias(a) for a in hosts):
            print(
                f"test-relay-policy: FAIL need hosts[{RELAY_NAME!r}] or "
                f"tagOwners[{RELAY_TAG!r}] (or relay *-v6 aliases)",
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
        denied(f"gateway-capable src can reach relay (any port): {bad_gw}")

    bad_mon = vector_port_hits(policy, mon, names, nets)
    if bad_mon:
        denied(f"monitoring-capable src can reach Vector ports {bad_mon}")
    narrow_mon = {s for s in mon if s not in {"autogroup:tagged", "*", "*:*"}}
    bad_mon_narrow = any_port_reach(policy, narrow_mon, names, nets)
    if bad_mon_narrow:
        denied(f"monitoring host/alias/IP can reach relay: {bad_mon_narrow}")

    if args.require_logstream and not has_logstream_grant(policy, names, nets):
        denied(
            f"missing {LOGSTREAM_SRC} → relay grant "
            f"(accident-guard; accepts [v6]:port)"
        )

    print(
        f"test-relay-policy: OK deny every gateway-capable→relay port on {RELAY_NAME}; "
        f"gateway_tags={sorted(GATEWAY_TAGS)}; dsts={sorted(names)}"
    )
    raise SystemExit(0)


if __name__ == "__main__":
    main()
