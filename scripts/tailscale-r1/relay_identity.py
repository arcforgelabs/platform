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


def relay_membership_fingerprint(pol: dict | None) -> Any:
    """Hosts/ipset membership of primary relay nets + relay tagOwners.

    Alone this is **not** enough to silence (Ark (a)): a new src → existing
    broad alias that already covers the relay leaves membership unchanged but
    changes the reach set. Pair with ``relay_reach_fingerprint``.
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


def _is_port_spec(spec: str) -> bool:
    s = spec.strip()
    if not s:
        return False
    if s == "*":
        return True
    for part in s.split(","):
        part = part.strip()
        if not part:
            return False
        if part == "*":
            continue
        if part.isdigit():
            continue
        if "-" in part:
            a, _, b = part.partition("-")
            if a.isdigit() and b.isdigit():
                continue
        return False
    return True


def _expand_port_spec(spec: str) -> tuple[int, ...] | None:
    """Expand a port list; ``None`` means wildcard / all ports."""
    out: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if part == "*":
            return None
        if part.isdigit():
            out.add(int(part))
        elif "-" in part:
            a, _, b = part.partition("-")
            if a.isdigit() and b.isdigit():
                lo, hi = int(a), int(b)
                # Cap expansion for fingerprint size; huge ranges → wildcard key.
                if hi - lo + 1 > 4096:
                    return None
                out.update(range(lo, hi + 1))
    return tuple(sorted(out)) if out else None


def _dst_hostpart(dst: str, *, kind: str = "acl") -> str:
    raw = dst.strip()
    if kind != "acl":
        return raw
    if raw.startswith("ipset:"):
        return raw
    if raw.startswith("[") and "]" in raw:
        return raw[1 : raw.index("]")]
    if raw.startswith("tag:") or raw.startswith("autogroup:"):
        if raw.count(":") >= 2:
            left, right = raw.rsplit(":", 1)
            if _is_port_spec(right):
                return left
        return raw
    if ":" not in raw:
        return raw
    left, right = raw.rsplit(":", 1)
    if not _is_port_spec(right):
        return raw
    got = as_network(left)
    if got is not None:
        return left
    if left and ":" not in left and " " not in left:
        return left
    return raw


def _acl_ports_key(dst: str) -> tuple[int, ...] | str:
    raw = dst.strip()
    if raw in {"*", "*:*"} or raw.endswith(":*"):
        return "*"
    if raw.startswith("[") and "]:" in raw:
        after = raw.rsplit("]:", 1)[-1]
        if after == "*":
            return "*"
        if _is_port_spec(after):
            got = _expand_port_spec(after)
            return "*" if got is None else got
        return "*"
    if ":" not in raw:
        return "*"
    _, right = raw.rsplit(":", 1)
    if right == "*":
        return "*"
    if _is_port_spec(right):
        got = _expand_port_spec(right)
        return "*" if got is None else got
    return "*"


def _grant_ports_key(ip_list: list) -> tuple[int, ...] | str:
    """Port fingerprint for a grant ``ip`` list — expands ranges; non-tcp → *."""
    if not ip_list:
        return "*"
    out: set[int] = set()
    for spec in ip_list:
        s = str(spec).strip().lower()
        if s in {"*", "tcp:*"}:
            return "*"
        if ":" in s:
            proto, _, rest = s.partition(":")
            if proto != "tcp":
                return "*"
            if rest == "*":
                return "*"
            expanded = _expand_port_spec(rest)
            if expanded is None:
                return "*"
            out.update(expanded)
            continue
        # Bare port / range = all protocols — not tcp-exact (Rig r18).
        if s.isdigit() or ("-" in s and _is_port_spec(s)):
            return "*"
        return "*"
    return tuple(sorted(out)) if out else "*"


def _group_members_closure(
    group_name: str, groups: dict, *, _seen: set[str] | None = None
) -> set[str]:
    """All members of ``group_name``, expanding nested ``group:`` refs (r17 #2)."""
    if _seen is None:
        _seen = set()
    if group_name in _seen:
        return set()
    _seen.add(group_name)
    out: set[str] = set()
    for m in groups.get(group_name) or []:
        ms = str(m).strip()
        if not ms:
            continue
        out.add(ms)
        if ms.startswith("group:") and ms in groups:
            out |= _group_members_closure(ms, groups, _seen=_seen)
    return out


def _expand_src_tokens(srcs: list, pol: dict) -> tuple[str, ...]:
    """Expand srcs through hosts, nested groups, and tagOwners (Rig r16 #4 / r17 #2).

    Fingerprint uses resolved identities so a hosts re-point, group membership
    change (including nested groups and groups that own tags), or tagOwners
    widen changes reach even when the raw src string is unchanged.
    """
    hosts = hosts_map(pol)
    groups = pol.get("groups") or {}
    if not isinstance(groups, dict):
        groups = {}
    tag_owners = pol.get("tagOwners") or {}
    if not isinstance(tag_owners, dict):
        tag_owners = {}
    resolved: set[str] = set()
    for raw in srcs:
        s = str(raw).strip()
        resolved.add(s)
        if s in hosts:
            resolved.add(f"host:{s}={hosts[s]}")
            got = as_network(hosts[s])
            nets = got if isinstance(got, list) else ([got] if got else [])
            for n in nets:
                if n is not None:
                    resolved.add(f"net:{n}")
        if s.startswith("group:") and s in groups:
            members = tuple(sorted(_group_members_closure(s, groups)))
            resolved.add(f"group-members:{s}={members}")
        if s.startswith("tag:") and s in tag_owners:
            owner_set = _expand_tag_owners(s, tag_owners, groups)
            resolved.add(f"tag-owners:{s}={tuple(sorted(owner_set))}")
            # Stable per-group member fingerprints under this tag's ownership
            # chain (r13 / x03).
            for o in sorted(owner_set):
                if o.startswith("group:") and o in groups:
                    nested = tuple(sorted(_group_members_closure(o, groups)))
                    resolved.add(f"tag-owner-group:{s}:{o}={nested}")
    return tuple(sorted(resolved))


def _expand_tag_owners(
    tag: str,
    tag_owners: dict,
    groups: dict,
    *,
    _seen: set[str] | None = None,
) -> set[str]:
    """Owners of ``tag``, expanding nested tags and groups (Rig r18 x03)."""
    if _seen is None:
        _seen = set()
    if tag in _seen:
        return set()
    _seen.add(tag)
    out: set[str] = set()
    for o in tag_owners.get(tag) or []:
        os_ = str(o).strip()
        if not os_:
            continue
        out.add(os_)
        if os_.startswith("group:") and os_ in groups:
            out |= _group_members_closure(os_, groups)
        elif os_.startswith("tag:") and os_ in tag_owners:
            out |= _expand_tag_owners(os_, tag_owners, groups, _seen=_seen)
    return out


def _canonical_posture_def(defn: Any) -> Any:
    """Stable fingerprint for a ``postures[name]`` body."""
    if defn is None:
        return None
    if isinstance(defn, (list, tuple)):
        return tuple(sorted(str(x) for x in defn))
    if isinstance(defn, dict):
        return tuple(
            sorted((str(k), _canonical_posture_def(v)) for k, v in defn.items())
        )
    return str(defn)


def _posture_name_list(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, (list, tuple)):
        return [str(x).strip() for x in raw if str(x).strip()]
    s = str(raw).strip()
    return [s] if s else []


def _lookup_posture_def(name: str, postures: dict) -> Any:
    if name in postures:
        return postures[name]
    if name.startswith("posture:"):
        alt = name[len("posture:") :]
        if alt in postures:
            return postures[alt]
    prefixed = f"posture:{name}"
    if prefixed in postures:
        return postures[prefixed]
    return None


def _resolved_posture_key(obj: dict, pol: dict) -> tuple:
    """Posture names + resolved ``postures`` defs (Rig r18 B1).

    Explicit ``srcPosture`` (including empty) wins. When the key is absent,
    fall back to ``defaultSrcPosture``. Fingerprint includes each referenced
    name's definition body so emptied/widened postures never silence.
    """
    postures = pol.get("postures") or {}
    if not isinstance(postures, dict):
        postures = {}
    if "srcPosture" in obj:
        source = "src"
        names = _posture_name_list(obj.get("srcPosture"))
    else:
        source = "default"
        names = _posture_name_list(pol.get("defaultSrcPosture"))
    resolved = tuple(
        (n, _canonical_posture_def(_lookup_posture_def(n, postures)))
        for n in sorted(names)
    )
    return (source, resolved)


def _posture_key(obj: dict) -> tuple[str, ...]:
    """Legacy name-only helper — prefer ``_resolved_posture_key``."""
    raw = obj.get("srcPosture")
    if raw is None:
        return ()
    if isinstance(raw, (list, tuple)):
        return tuple(sorted(str(x) for x in raw))
    return (str(raw),)


def _via_key(obj: dict) -> tuple[str, ...]:
    """Fingerprint ``via`` so via-route edits are never silenceable (r17)."""
    raw = obj.get("via")
    if raw is None:
        return ()
    if isinstance(raw, (list, tuple)):
        return tuple(sorted(str(x) for x in raw))
    return (str(raw),)


def _acl_proto_key(obj: dict) -> str:
    """Fingerprint ACL ``proto`` (empty = all-protos)."""
    proto = obj.get("proto")
    if proto is None or proto == "":
        return ""
    if isinstance(proto, (list, tuple)):
        return ",".join(sorted(str(p).strip().lower() for p in proto))
    return str(proto).strip().lower()


def _dst_hits_relay(
    dst: str, names: set[str], nets: list, policy: dict, *, kind: str = "acl"
) -> bool:
    """True when destination covers any relay name/net (policy-derived)."""
    raw = dst.strip()
    if raw in {"*", "*:*", "autogroup:tagged"} or raw.startswith("*:"):
        return True
    if raw.startswith("autogroup:tagged:"):
        return True
    hosts = hosts_map(policy)
    ipsets = ipsets_map(policy)
    if raw.startswith("ipset:"):
        set_name = strip_ipset_dest(raw)
        if set_name in names or f"ipset:{set_name}" in names:
            return True
        member_nets = expand_ipset_members(set_name, ipsets, hosts)
        return any(addr_in_nets(mn, nets) for mn in member_nets)
    hostpart = _dst_hostpart(raw, kind=kind)
    if hostpart.startswith("[") and "]" in hostpart:
        hostpart = hostpart[1 : hostpart.index("]")]
    if hostpart in names or raw in names:
        return True
    if hostpart in hosts and addr_in_nets(hosts[hostpart], nets):
        return True
    if is_relay_alias(hostpart) or hostpart == RELAY_TAG:
        return True
    for n in names:
        if raw == n or raw.startswith(str(n) + ":"):
            return True
    if addr_in_nets(hostpart, nets):
        return True
    # Unwrap IPv4-mapped destinations (Rig r16 #4 r10).
    try:
        addr = ipaddress.ip_address(hostpart.split("/")[0])
        mapped = getattr(addr, "ipv4_mapped", None)
        if mapped is not None and addr_in_nets(ipaddress.ip_network(mapped), nets):
            return True
    except ValueError:
        pass
    low = hostpart.lower()
    if low.startswith("::ffff:") or low.startswith("0:0:0:0:0:ffff:"):
        rest = hostpart.split("ffff:")[-1].lstrip(":")
        if "." in rest:
            emb = as_network(rest.split("/")[0])
            if emb is not None:
                emb_list = emb if isinstance(emb, list) else [emb]
                if any(addr_in_nets(e, nets) for e in emb_list):
                    return True
        return True  # mapped form present — treat as relay-hitting fail-closed
    return False


def relay_reach_fingerprint(pol: dict | None) -> Any:
    """Computed reach set into the relay: srcs×ports + ssh + nodeAttrs.

    Ark (a): never silence a change to this set (old vs new). A receipt may
    silence a broad-alias edit only when membership **and** reach are both
    unchanged. Srcs are expanded through hosts/groups/tagOwners (Rig r16 #4).
    """
    if not pol or not isinstance(pol, dict):
        return None
    nets = relay_address_set(pol)
    names = relay_names(pol)
    entries: list[tuple] = []

    for g in pol.get("grants") or []:
        if not isinstance(g, dict):
            continue
        srcs = _expand_src_tokens(list(g.get("src") or []), pol)
        ports = _grant_ports_key(list(g.get("ip") or []))
        posture = _resolved_posture_key(g, pol)
        via = _via_key(g)
        for d in g.get("dst") or []:
            ds = str(d)
            if _dst_hits_relay(ds, names, nets, pol, kind="grant"):
                # Canonicalise mapped dst so ::ffff:x and x share a key when
                # both hit; keep raw too so presence of mapped form is visible.
                # Resolved postures + via are part of the key (Rig r17/r18).
                entries.append(("grant", srcs, ports, ds, posture, via))

    for a in pol.get("acls") or []:
        if not isinstance(a, dict):
            continue
        if str(a.get("action", "accept")).lower() == "deny":
            continue
        srcs = _expand_src_tokens(list(a.get("src") or []), pol)
        posture = _resolved_posture_key(a, pol)
        via = _via_key(a)
        proto = _acl_proto_key(a)
        for d in a.get("dst") or []:
            ds = str(d)
            if _dst_hits_relay(ds, names, nets, pol, kind="acl"):
                entries.append(
                    ("acl", srcs, _acl_ports_key(ds), ds, posture, via, proto)
                )

    for s in pol.get("ssh") or []:
        if not isinstance(s, dict):
            continue
        srcs = _expand_src_tokens(list(s.get("src") or []), pol)
        users = tuple(sorted(str(x) for x in (s.get("users") or [])))
        action = str(s.get("action") or "")
        posture = _resolved_posture_key(s, pol)
        for d in s.get("dst") or []:
            ds = str(d)
            if _dst_hits_relay(ds, names, nets, pol, kind="grant"):
                entries.append(("ssh", srcs, users, action, ds, posture))

    for na in pol.get("nodeAttrs") or []:
        if not isinstance(na, dict):
            continue
        attrs = tuple(sorted(str(x) for x in (na.get("attr") or [])))
        targets: list[str] = []
        for t in na.get("target") or []:
            ts = str(t)
            if _dst_hits_relay(ts, names, nets, pol, kind="grant") or ts in names:
                targets.append(ts)
        if targets:
            entries.append(("nodeAttrs", tuple(sorted(targets)), attrs))

    return tuple(sorted(entries))


def relay_identity_fingerprint(pol: dict | None) -> Any:
    """Relay control surface for scanner diff — never allow-listable / silenceable.

    Ark (a) replaces Rig's membership-only rule: fingerprint is
    ``(membership, reach)``. Membership alone must not silence. A receipt may
    silence a broad-alias change only when **both** are unchanged.

    Membership: hosts aliases / ipsets → which primary relay nets they cover;
    ``tagOwners`` for the relay tag.
    Reach: grants/ACLs srcs×ports into the relay, plus ssh rules and nodeAttrs
    targeting the relay.
    """
    if not pol or not isinstance(pol, dict):
        return None
    return (relay_membership_fingerprint(pol), relay_reach_fingerprint(pol))


def policy_obj(val: Any) -> dict | None:
    if val is None:
        return None
    if isinstance(val, str):
        try:
            val = json.loads(val)
        except json.JSONDecodeError:
            return None
    return val if isinstance(val, dict) else None
