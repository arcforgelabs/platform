#!/usr/bin/env python3
"""Shared Tailscale relay identity for R1 policy test + unmatched scanner.

Any hosts alias that resolves to a relay address, and any top-level ipset that
contains a relay address (after add/remove/range expansion), counts as relay
identity. Changes are never allow-listable and never silenced by a receipt.

Ipset forms (Tailscale IP sets docs):
  - bare targets (add-only shorthand)
  - ``add <target>`` / ``remove <target>`` (honour remove, processed in order)
  - IP ranges ``a.b.c.d-a.b.c.e``
  - ``host:`` / nested ``ipset:``
  - destinations ``ipset:name``, ``ipset:name:*``, ``ipset:name:port``
"""
from __future__ import annotations

import ipaddress
import json
from typing import Any

RELAY_NAME = "prod-arc-ts-audit-relay"
RELAY_TAG = "tag:ts-audit-relay"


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
    if alias.startswith("prod-arc-ts-audit"):
        return True
    if al.endswith("-relay-v6") and "audit" in al:
        return True
    if al.endswith("-relay") and "audit" in al:
        return True
    return False


def parse_ip_range(text: str) -> list:
    """Parse ``a.b.c.d-a.b.c.e`` (or v6) into a list of /32 or /128 networks.

    Caps expansion at 4096 addresses; larger ranges become a covering CIDR when
    aligned, else the endpoints only (still enough for containment checks via
    ``range_contains`` helper stored as a 2-tuple marker).
    """
    if "-" not in text or text.count(":") > 1 and text.lstrip().startswith("["):
        # avoid splitting v6; only split on last '-' when both sides parse
        pass
    # Prefer splitting on the first '-' that yields two IP addresses.
    for i, ch in enumerate(text):
        if ch != "-":
            continue
        left, right = text[:i], text[i + 1 :]
        try:
            a = ipaddress.ip_address(left.strip())
            b = ipaddress.ip_address(right.strip())
        except ValueError:
            continue
        if a.version != b.version:
            return []
        start, end = (a, b) if int(a) <= int(b) else (b, a)
        span = int(end) - int(start) + 1
        if span <= 4096:
            return [
                ipaddress.ip_network(ipaddress.ip_address(i))
                for i in range(int(start), int(end) + 1)
            ]
        # Large range: keep as inclusive integer span marker (version, start, end)
        return [("range", start.version, int(start), int(end))]
    return []


def as_network(obj):
    if obj is None:
        return None
    if isinstance(obj, (ipaddress.IPv4Network, ipaddress.IPv6Network)):
        return obj
    if isinstance(obj, (ipaddress.IPv4Address, ipaddress.IPv6Address)):
        return ipaddress.ip_network(obj)
    if isinstance(obj, tuple) and obj and obj[0] == "range":
        return obj

    def _one(text: str):
        text = text.strip()
        if text.startswith("[") and "]" in text:
            text = text[1 : text.index("]")]
        # IP range before CIDR/address (contains '-')
        if "-" in text:
            # Not a negative IPv6; try range
            rng = parse_ip_range(text)
            if rng:
                return rng if len(rng) != 1 else rng[0]
        try:
            if "/" in text:
                return ipaddress.ip_network(text, strict=False)
            addr = ipaddress.ip_address(text)
            return ipaddress.ip_network(addr)
        except ValueError:
            return None

    if isinstance(obj, str):
        parts = [p.strip() for p in obj.split(",") if p.strip()]
        nets = []
        for p in parts:
            n = _one(p)
            if n is None:
                continue
            if isinstance(n, list):
                nets.extend(n)
            else:
                nets.append(n)
        if len(nets) == 1:
            return nets[0]
        return nets if nets else None
    return None


def net_contains(hay, needle) -> bool:
    try:
        if isinstance(hay, tuple) and hay and hay[0] == "range":
            _, ver, lo, hi = hay
            if isinstance(needle, tuple) and needle and needle[0] == "range":
                return ver == needle[1] and not (needle[3] < lo or needle[2] > hi)
            if getattr(needle, "version", None) != ver:
                return False
            # network fully inside range?
            nlo = int(needle.network_address)
            nhi = int(needle.broadcast_address)
            return lo <= nlo and nhi <= hi
        if isinstance(needle, tuple) and needle and needle[0] == "range":
            _, ver, lo, hi = needle
            if getattr(hay, "version", None) != ver:
                return False
            return int(hay.network_address) <= lo and hi <= int(hay.broadcast_address)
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
                if (
                    not isinstance(c, tuple)
                    and not isinstance(n, tuple)
                    and c.prefixlen in (32, 128)
                    and c.network_address in n
                ):
                    return True
            except Exception:
                pass
    return False


def ipsets_map(policy: dict) -> dict[str, list[str]]:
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


def strip_ipset_dest(raw: str) -> str:
    """``ipset:name``, ``ipset:name:*``, ``ipset:name:port`` → set name."""
    s = raw.strip()
    if not s.startswith("ipset:"):
        return s
    rest = s[len("ipset:") :]
    # name may itself contain nothing with port/wildcard after last ':' if numeric or *
    if ":" in rest:
        name, after = rest.rsplit(":", 1)
        if after.isdigit() or after == "*":
            return name
    return rest


def _member_op(raw: str) -> tuple[str, str]:
    """Return (op, target) where op is add|remove.

    Accepts space- or TAB-separated forms (``add 1.2.3.4/8``, ``add\\tcidr``).
    """
    m = raw.strip()
    low = m.lower()
    if low.startswith("add ") or low.startswith("add\t"):
        return "add", m[3:].lstrip(" \t")
    if low.startswith("remove ") or low.startswith("remove\t"):
        return "remove", m[6:].lstrip(" \t")
    # Bare ``add<TAB>target`` / ``remove<TAB>target`` without other whitespace
    if "\t" in m:
        op, _, rest = m.partition("\t")
        op_l = op.strip().lower()
        if op_l in ("add", "remove"):
            return op_l, rest.strip()
    return "add", m


def _target_to_nets(
    target: str,
    ipsets: dict[str, list[str]],
    hosts: dict[str, str],
    depth: int,
) -> list:
    t = target.strip()
    if t.startswith("host:"):
        alias = t[len("host:") :]
        if alias not in hosts:
            return []
        got = as_network(hosts[alias])
        if got is None:
            return []
        return got if isinstance(got, list) else [got]
    if t.startswith("ipset:"):
        return expand_ipset_members(strip_ipset_dest(t), ipsets, hosts, depth + 1)
    got = as_network(t)
    if got is None:
        return []
    return got if isinstance(got, list) else [got]


def expand_ipset_members(
    name: str, ipsets: dict[str, list[str]], hosts: dict[str, str], depth: int = 0
) -> list:
    """Resolve ipset members honouring add/remove order and IP ranges."""
    if depth > 8 or name not in ipsets:
        return []
    # Use string keys for set ops; keep object map
    by_key: dict[str, Any] = {}
    for raw in ipsets[name]:
        op, target = _member_op(str(raw))
        for n in _target_to_nets(target, ipsets, hosts, depth):
            k = repr(n) if isinstance(n, tuple) else str(n)
            if op == "add":
                by_key[k] = n
            elif op == "remove":
                by_key.pop(k, None)
                # Drop members fully inside the remove target — not supersets.
                # (remove 100.64.0.50 must not erase add 100.64.0.0/16.)
                if not isinstance(n, tuple):
                    drop = []
                    for kk, vv in by_key.items():
                        if isinstance(vv, tuple):
                            continue
                        try:
                            if vv == n or vv.subnet_of(n):
                                drop.append(kk)
                        except Exception:
                            continue
                    for kk in drop:
                        by_key.pop(kk, None)
    return list(by_key.values())


def primary_relay_nets(policy: dict) -> list:
    """Nets from explicitly named relay aliases (before same-IP expansion)."""
    hosts = hosts_map(policy)
    nets: list = []
    for alias, ip in hosts.items():
        if is_relay_alias(alias):
            got = as_network(ip)
            if isinstance(got, list):
                nets.extend(got)
            elif got is not None:
                nets.append(got)
    return _uniq_nets(nets)


def relay_address_set(policy: dict) -> list:
    """All networks that identify the relay (aliases, same-IP, ipsets)."""
    hosts = hosts_map(policy)
    ipsets = ipsets_map(policy)
    nets = list(primary_relay_nets(policy))
    primary = _uniq_nets(nets)

    # Any hosts alias resolving to a relay address
    for alias, ip in hosts.items():
        got = as_network(ip)
        if got is None:
            continue
        cands = got if isinstance(got, list) else [got]
        if any(addr_in_nets(c, primary) for c in cands):
            nets.extend(cands)

    # Any ipset containing a relay address (or named like the relay)
    for name in ipsets:
        member_nets = expand_ipset_members(name, ipsets, hosts)
        if is_relay_alias(name) or "ts-audit-relay" in name:
            nets.extend(member_nets)
            continue
        if any(addr_in_nets(m, primary) or addr_in_nets(m, nets) for m in member_nets):
            nets.extend(member_nets)
    return _uniq_nets(nets)


def _uniq_nets(nets: list) -> list:
    uniq = []
    seen = set()
    for n in nets:
        k = repr(n) if isinstance(n, tuple) else str(n)
        if k not in seen:
            seen.add(k)
            uniq.append(n)
    return uniq


def relay_names(policy: dict) -> set[str]:
    names: set[str] = {RELAY_TAG, RELAY_NAME}
    hosts = hosts_map(policy)
    ipsets = ipsets_map(policy)
    nets = relay_address_set(policy)
    for alias, ip in hosts.items():
        if is_relay_alias(alias):
            names.add(alias)
            names.add(ip)
        got = as_network(ip)
        if got is not None and addr_in_nets(got, nets):
            names.add(alias)
            names.add(ip)
    for name in ipsets:
        member_nets = expand_ipset_members(name, ipsets, hosts)
        if (
            is_relay_alias(name)
            or "ts-audit-relay" in name
            or any(addr_in_nets(m, nets) for m in member_nets)
        ):
            names.add(name)
            names.add(f"ipset:{name}")
    for n in nets:
        if isinstance(n, tuple):
            names.add(repr(n))
        else:
            names.add(str(n))
            names.add(str(n.network_address))
    return names


def _relay_membership_keys(cands: list, primary: list) -> tuple[str, ...]:
    """Which primary relay nets are members of ``cands`` (sorted keys)."""
    keys: list[str] = []
    for p in primary:
        if addr_in_nets(p, cands):
            keys.append(repr(p) if isinstance(p, tuple) else str(p))
    return tuple(sorted(set(keys)))


def relay_identity_fingerprint(pol: dict | None) -> Any:
    """Canonical fingerprint of relay identity for scanner diff (never allow-listable).

    Rig round-10: an alias/ipset change is relay-identity only when it changes
    **whether any relay address is a member**. Broad-alias edits that leave
    relay membership unchanged are ordinary ACL changes (receipt-silenceable).
    Policy tests still deny every gateway path to the relay regardless.

    Tracks: hosts aliases → which primary relay nets they cover; tagOwners
    for the relay tag; ipsets → which primary relay nets they contain.
    """
    if not pol or not isinstance(pol, dict):
        return None
    hosts = hosts_map(pol)
    tags = pol.get("tagOwners") or {}
    tag_val = tags.get(RELAY_TAG) if isinstance(tags, dict) else None
    primary = primary_relay_nets(pol)
    host_items: list[tuple[str, tuple[str, ...]]] = []
    for alias, ip in sorted(hosts.items()):
        got = as_network(ip)
        if got is None:
            continue
        cands = got if isinstance(got, list) else [got]
        members = _relay_membership_keys(cands, primary)
        if is_relay_alias(alias) or members:
            host_items.append((alias, members))
    ipsets = ipsets_map(pol)
    ipset_items: list[tuple[str, tuple[str, ...]]] = []
    for name in sorted(ipsets):
        member_nets = expand_ipset_members(name, ipsets, hosts)
        members = _relay_membership_keys(member_nets, primary)
        if is_relay_alias(name) or "ts-audit-relay" in name or members:
            ipset_items.append((name, members))
    return (tuple(host_items), tag_val, tuple(ipset_items))


def policy_obj(val: Any) -> dict | None:
    if val is None:
        return None
    if isinstance(val, str):
        try:
            val = json.loads(val)
        except json.JSONDecodeError:
            return None
    return val if isinstance(val, dict) else None
