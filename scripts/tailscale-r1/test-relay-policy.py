#!/usr/bin/env python3
"""Default-deny policy gate for R1 relay ``prod-arc-ts-audit-relay``.

Relay tailnet v4/v6 are pinned **outside** the policy under test
(``--relay-v4`` / ``--relay-v6``). Deleting hosts aliases cannot hide the
relay. Allow only:

  - ``logstream@tailscale`` → ``tcp:8088``
  - one named admin source (``--admin-src``) → OpenSSH ``tcp:22``

Deny everything else that reaches the pinned addresses (grants, ACLs, SSH
rules, funnel ``nodeAttrs``). Fail closed on non-canonical address tokens
(IPv4-mapped ``::ffff:``, leading zeros, zone ids).

Gateway-capable tags (Ark (b)): ``tag:gateway``, ``tag:openclaw-gateway``,
``tag:customer``, ``tag:openbao``, plus ``tagOwners`` closure — default-deny
makes the set less load-bearing; still used for docs/accident guards.

Shared reach-set fingerprint with ``scan-unmatched-audit`` (``relay_identity``).

Policy violations print ``denied:`` (not ``FAIL``). Setup errors still say FAIL.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import re
import sys
from pathlib import Path

from relay_identity import (
    RELAY_NAME,
    RELAY_TAG,
    addr_in_nets,
    as_network,
    expand_ipset_members,
    hosts_map,
    ipsets_map,
    is_relay_alias,
    net_contains,
    strip_ipset_dest,
)

# Ark (b) — gateway-capable tag set + tagOwners closure applied at runtime.
GATEWAY_TAGS = frozenset(
    {"tag:gateway", "tag:openclaw-gateway", "tag:customer", "tag:openbao"}
)
GATEWAY_TAG = "tag:gateway"
MONITORING_TAG = "tag:monitoring"
LOGSTREAM_SRC = "logstream@tailscale"
ADMIN_SSH_PORT = 22
LOGSTREAM_PORT = 8088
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


def _single_network(text: str):
    """Parse exactly one address/CIDR — never comma-split a destination."""
    text = (text or "").strip()
    if not text or "," in text:
        return None
    if text.startswith("[") and "]" in text:
        text = text[1 : text.index("]")]
    # Zone id → non-canonical.
    if "%" in text:
        return None
    try:
        if "/" in text:
            return ipaddress.ip_network(text, strict=False)
        return ipaddress.ip_network(ipaddress.ip_address(text))
    except ValueError:
        return None


def _norm_addr_key(text: str) -> str | None:
    got = _single_network(text)
    return str(got) if got is not None else None


def pinned_relay_nets(v4: str, v6: str) -> list:
    """Nets from externally pinned addresses only (not from policy hosts)."""
    nets: list = []
    for raw, label in ((v4, "relay-v4"), (v6, "relay-v6")):
        if not raw or not str(raw).strip():
            die(f"need non-empty --{label.replace('-', '-')} / pinned {label}")
        # Fail closed: pin itself must be canonical.
        bad = noncanonical_relay_token(str(raw).strip(), None)
        if bad:
            die(f"pinned {label} is non-canonical ({bad}): {raw!r}", 2)
        got = _single_network(str(raw).strip())
        if got is None:
            die(f"pinned {label} must be a single address/CIDR, got {raw!r}", 2)
        nets.append(got)
    return nets


def noncanonical_relay_token(token: str, pinned: list | None) -> str | None:
    """Return reason if token is a non-canonical form of a pinned relay addr.

    Detects IPv4-mapped v6 (``::ffff:a.b.c.d`` / ``::ffff:0:0/96`` family),
    leading-zero IPv4 octets, and zone ids. When ``pinned`` is set, only
    tokens that normalise to a pinned address are flagged; when ``pinned``
    is None (validating the pin itself), any non-canonical form fails.
    """
    raw = token.strip()
    if not raw:
        return None
    if raw.startswith("[") and "]" in raw:
        raw = raw[1 : raw.index("]")]
    if "%" in raw:
        return "zone-id"
    # Leading-zero IPv4 (Tailscale / Go reject; Python ip_address too).
    if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", raw):
        parts = raw.split(".")
        if any(len(p) > 1 and p.startswith("0") for p in parts):
            # Compare to pinned after stripping leading zeros.
            try:
                fixed = ".".join(str(int(p)) for p in parts)
                n = _single_network(fixed)
            except ValueError:
                return "leading-zeros"
            if pinned is None:
                return "leading-zeros"
            if n is not None and addr_in_nets(n, pinned):
                return "leading-zeros"
            return "leading-zeros"  # still fail closed on padded form
        return None
    # IPv4-mapped IPv6
    low = raw.lower()
    if low.startswith("::ffff:") or low.startswith("0:0:0:0:0:ffff:"):
        if pinned is None:
            return "ipv4-mapped"
        # Extract embedded v4 if dotted, else last 32 bits.
        rest = raw.split("ffff:")[-1] if "ffff:" in low else ""
        rest = rest.lstrip(":")
        try:
            if "." in rest:
                emb = _single_network(rest.split("/")[0])
            else:
                # ::ffff:c0a8:0001 style — let ip_address parse then .ipv4_mapped
                addr = ipaddress.ip_address(raw.split("/")[0])
                emb = (
                    ipaddress.ip_network(addr.ipv4_mapped)
                    if getattr(addr, "ipv4_mapped", None)
                    else None
                )
        except ValueError:
            emb = None
        if emb is not None and addr_in_nets(emb, pinned):
            return "ipv4-mapped"
        # Mapped form present targeting something — still fail closed if it
        # parses as mapped of our v4 pin via full address compare.
        try:
            addr = ipaddress.ip_address(raw.split("/")[0])
            if getattr(addr, "ipv4_mapped", None) is not None:
                emb = ipaddress.ip_network(addr.ipv4_mapped)
                if addr_in_nets(emb, pinned):
                    return "ipv4-mapped"
        except ValueError:
            pass
        return "ipv4-mapped"
    return None


def dst_hostpart(dst: str, *, kind: str = "acl") -> str:
    """Host/CIDR of a destination; ACL vs grant context (Ark round 14)."""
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
    if _single_network(left) is not None:
        return left
    if left and ":" not in left and " " not in left:
        return left
    return raw


def acl_ports(dst: str) -> set[int] | None:
    """Ports implied by an ACL destination, or None = all ports / unknown."""
    raw = dst.strip()
    if raw in {"*", "*:*"} or raw.endswith(":*"):
        return None
    if raw.startswith("[") and "]:" in raw:
        after = raw.rsplit("]:", 1)[-1]
        if after == "*":
            return None
        if _is_port_spec(after):
            return _expand_port_spec(after)
        return None
    if ":" not in raw:
        return None
    _, right = raw.rsplit(":", 1)
    if right == "*":
        return None
    if _is_port_spec(right):
        return _expand_port_spec(right)
    return None


def _expand_port_spec(spec: str) -> set[int]:
    out: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if part == "*":
            return set(range(1, 65536))
        if part.isdigit():
            out.add(int(part))
        elif "-" in part:
            a, _, b = part.partition("-")
            if a.isdigit() and b.isdigit():
                lo, hi = int(a), int(b)
                out.update(range(lo, hi + 1))
    return out


def grant_ports(ip_list: list) -> set[int] | None:
    """Ports from grant ``ip`` field; None = all / wildcard / non-tcp.

    Expands port ranges. Any proto other than ``tcp`` (udp/icmp/sctp/…) or a
    bare ``*`` yields ``None`` (wildcard) so the path cannot match an exact
    allowed port set (Rig r16 #3).
    """
    if not ip_list:
        return None
    out: set[int] = set()
    for spec in ip_list:
        s = str(spec).strip().lower()
        if s in {"*", "tcp:*"}:
            return None
        if ":" in s:
            proto, _, rest = s.partition(":")
            if proto != "tcp":
                # udp / icmp / sctp / anything else — not an exact tcp allow.
                return None
            if rest == "*":
                return None
            expanded = _expand_port_spec(rest)
            if not expanded:
                return None
            # Full 1–65535 (or any range covering every port) → wildcard.
            if expanded == set(range(1, 65536)) or (
                0 in expanded and len(expanded) >= 65536
            ):
                return None
            out |= expanded
            continue
        if s.isdigit():
            out.add(int(s))
            continue
        if "-" in s and _is_port_spec(s):
            expanded = _expand_port_spec(s)
            if not expanded or expanded == set(range(1, 65536)):
                return None
            out |= expanded
            continue
        # Unknown form — fail closed as wildcard.
        return None
    return out if out else None


def dst_hits_pinned(
    dst: str, names: set[str], nets: list, policy: dict, *, kind: str = "acl"
) -> bool:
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
        for mn in member_nets:
            if addr_in_nets(mn, nets):
                return True
        return False
    # Non-canonical token that equals a pinned relay → hit (then denied).
    host_probe = dst_hostpart(raw, kind=kind) if kind == "acl" else raw
    if host_probe.startswith("[") and "]" in host_probe:
        host_probe = host_probe[1 : host_probe.index("]")]
    reason = noncanonical_relay_token(host_probe, nets)
    if reason:
        return True
    # Also probe raw unstripped for mapped forms with ports.
    if kind == "acl" and noncanonical_relay_token(
        raw.rsplit(":", 1)[0] if ":" in raw and not raw.startswith("[") else raw,
        nets,
    ):
        # Only if left side looks mapped/padded
        left = raw.rsplit(":", 1)[0] if ":" in raw else raw
        if noncanonical_relay_token(left, nets):
            return True

    hostpart = dst_hostpart(raw, kind=kind)
    host_key = _norm_addr_key(hostpart)
    name_keys = {_norm_addr_key(n) for n in names}
    name_keys.discard(None)
    if hostpart in names or raw in names:
        return True
    if host_key is not None and host_key in name_keys:
        return True
    if hostpart in hosts and addr_in_nets(hosts[hostpart], nets):
        return True
    if is_relay_alias(hostpart) or hostpart == RELAY_TAG:
        return True
    for n in names:
        if raw == n or raw.startswith(str(n) + ":"):
            return True
        nk = _norm_addr_key(str(n))
        if nk and host_key and raw.startswith(nk + ":"):
            return True
    if addr_in_nets(hostpart, nets):
        return True
    # Mapped / padded full-string forms that Python accepts as different nets.
    got = _single_network(hostpart)
    if got is not None:
        # ipv4_mapped unwrap
        try:
            addr = got.network_address
            if getattr(addr, "ipv4_mapped", None) is not None:
                if addr_in_nets(ipaddress.ip_network(addr.ipv4_mapped), nets):
                    return True
        except Exception:
            pass
    return False


def names_for_pinned(policy: dict, nets: list) -> set[str]:
    """Alias/tag/ipset names that resolve to the pinned relay nets."""
    names: set[str] = {RELAY_TAG, RELAY_NAME}
    hosts = hosts_map(policy)
    ipsets = ipsets_map(policy)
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
        names.add(str(n))
        names.add(str(n.network_address))
    return names


def src_matches(src: str, allowed: set[str], policy: dict) -> bool:
    raw = src.strip()
    if raw in allowed:
        return True
    for a in allowed:
        if raw.startswith(str(a) + ":"):
            return True
    hosts = hosts_map(policy)
    ipsets = ipsets_map(policy)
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


def _strict_contains(hay, needle) -> bool:
    """True iff ``hay`` fully contains ``needle`` (no reverse, no mere overlap)."""
    try:
        if hay is None or needle is None:
            return False
        if getattr(hay, "version", None) != getattr(needle, "version", None):
            return False
        # Equal nets count as contained.
        if hay == needle:
            return True
        return bool(needle.subnet_of(hay))
    except Exception:
        return False


def src_matches_nets(candidates, allowed: set[str], policy: dict) -> bool:
    """Candidate src nets must be contained by the pinned admin net (Rig r16 #2).

    Never the reverse: a CGNAT ``/10`` must not match a ``/32`` admin just
    because the admin address lies inside the ``/10``.
    """
    if candidates is None:
        return False
    if not isinstance(candidates, list):
        candidates = [candidates]
    for a in list(allowed):
        an = as_network(a)
        if an is None:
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
                if _strict_contains(b, c):
                    return True
    return False


def tagowners_closure(policy: dict, seeds: frozenset[str]) -> set[str]:
    """Expand seed tags with every tagOwners key that grants those tags."""
    tags = set(seeds)
    owners = policy.get("tagOwners") or {}
    if not isinstance(owners, dict):
        return tags
    # Include any tag whose owners list mentions a seed tag (one-level closure).
    for tag, owners_list in owners.items():
        t = str(tag)
        if t in tags:
            continue
        for o in owners_list or []:
            if str(o) in tags:
                tags.add(t)
                break
    # Always include every seed present in tagOwners keys.
    for t in seeds:
        if t in owners:
            tags.add(t)
    return tags


def expand_gateway_srcs(policy: dict) -> set[str]:
    hosts = hosts_map(policy)
    ipsets = ipsets_map(policy)
    tags = tagowners_closure(policy, GATEWAY_TAGS)
    srcs: set[str] = set(tags) | {
        "autogroup:tagged",
        "*",
        "*:*",
        "autogroup:internet",
    }
    for alias, ip in hosts.items():
        al = alias.lower()
        if (
            "gateway" in al
            or alias.startswith("prod-forge-gateway")
            or "openbao" in al
            or "customer" in al
        ):
            srcs.add(alias)
            srcs.add(ip)
            got = as_network(ip)
            nets = got if isinstance(got, list) else ([got] if got else [])
            for n in nets:
                srcs.add(str(n))
                srcs.add(str(n.network_address))
    for name, members in ipsets.items():
        if any(k in name.lower() for k in ("gateway", "openbao", "customer")):
            srcs.add(name)
            srcs.add(f"ipset:{name}")
            for n in expand_ipset_members(name, ipsets, hosts):
                srcs.add(str(n))
    return srcs


def expand_monitoring_srcs(policy: dict) -> set[str]:
    """Monitoring sources from policy aliases/tags only — no hard-coded IP."""
    hosts = hosts_map(policy)
    srcs: set[str] = {MONITORING_TAG, "autogroup:tagged", "*", "*:*"} | set(
        MONITORING_ALIASES
    )
    for alias, ip in hosts.items():
        if alias in MONITORING_ALIASES or "monitoring" in alias.lower():
            srcs.add(alias)
            srcs.add(ip)
            got = as_network(ip)
            nets = got if isinstance(got, list) else ([got] if got else [])
            for n in nets:
                srcs.add(str(n))
    return srcs


def is_single_host_net(value: str):
    """Return an ``ip_network`` iff ``value`` is exactly one host (/32 or /128)."""
    got = as_network(value)
    if got is None:
        return None
    nets = got if isinstance(got, list) else [got]
    if len(nets) != 1:
        return None
    n = nets[0]
    if getattr(n, "num_addresses", None) != 1:
        return None
    return n


def acl_proto_is_tcp_only(proto) -> bool:
    """True only when ACL ``proto`` is explicitly TCP (not all-protos / udp)."""
    if proto is None or proto == "":
        return False  # Tailscale default = all protocols — not OpenSSH-exact
    if isinstance(proto, (list, tuple, set)):
        norms = {str(p).strip().lower() for p in proto if str(p).strip()}
        return norms == {"tcp"} or norms == {"6"}
    s = str(proto).strip().lower()
    return s in {"tcp", "6"}


def normalize_admin_src(admin_src: str, admin_src_pin: str):
    """Pin admin to a /32 or /128 **outside** the policy under test (Rig r17 #1).

    Returns ``(label, host_net)`` or ``(None, None)`` when unset.
    Literal ``--admin-src`` must already be a single host. An alias requires
    ``--admin-src-pin``. Rejects ``/10``, ``*``, ``allnodes``, autogroups.
    """
    raw = (admin_src or "").strip()
    if not raw:
        return None, None
    low = raw.lower()
    if low in {"*", "all", "allnodes"} or low.startswith("autogroup:"):
        die(
            f"--admin-src refuses broad token {raw!r} "
            f"(need literal /32 or /128, or alias + --admin-src-pin)",
            2,
        )
    host = is_single_host_net(raw)
    pin_raw = (admin_src_pin or "").strip()
    if host is not None:
        if pin_raw:
            pin = is_single_host_net(pin_raw)
            if pin is None:
                die(
                    f"--admin-src-pin must be a single-host /32 or /128 "
                    f"(got {pin_raw!r})",
                    2,
                )
            if pin != host:
                die("--admin-src-pin must equal --admin-src host address", 2)
        return raw, host
    # Alias / non-IP — pin is mandatory and never taken from the policy.
    if not pin_raw:
        die(
            f"--admin-src {raw!r} is not a /32 or /128; pass --admin-src-pin "
            f"with the pinned host address (outside the policy under test)",
            2,
        )
    pin = is_single_host_net(pin_raw)
    if pin is None:
        die(
            f"--admin-src-pin must be a single-host /32 or /128 (got {pin_raw!r})",
            2,
        )
    return raw, pin


def admin_src_matches(s0: str, admin_label: str, admin_net, policy: dict) -> bool:
    """True when src is exactly the pinned admin host (Rig r17 #1).

    Never resolves ``--admin-src`` from the policy under test. An alias src
    equal to ``admin_label`` is allowed only when ``hosts[alias]`` is exactly
    the pin (/32 or /128). Alias→/10 or alias→other host is denied.
    """
    s0 = str(s0).strip()
    sn = is_single_host_net(s0)
    if sn is not None:
        return sn == admin_net
    # Non-IP src (hosts alias / tag / group): only the named admin alias, and
    # only when the policy's current value equals the external pin.
    if s0 != admin_label:
        return False
    if is_single_host_net(admin_label) is not None:
        return False
    hosts = hosts_map(policy)
    if s0 not in hosts:
        return False
    resolved = is_single_host_net(hosts[s0])
    return resolved is not None and resolved == admin_net


def is_allowed_path(
    srcs: list,
    dst: str,
    ports: set[int] | None,
    policy: dict,
    admin_label: str | None,
    admin_net,
    *,
    kind: str,
    proto=None,
) -> bool:
    """True if this rule is exactly an allowed logstream or admin OpenSSH path."""
    src_set = {str(s) for s in srcs}
    # logstream → tcp:8088 only
    if src_set == {LOGSTREAM_SRC} or (
        LOGSTREAM_SRC in src_set and len(src_set) == 1
    ):
        if ports is not None and ports == {LOGSTREAM_PORT}:
            return True
        if ports is None and kind == "grant":
            # grant with ip missing is wildcard — not allowed
            return False
        return False
    # admin → OpenSSH only (tcp:22). ACL must set proto tcp explicitly.
    if admin_label and admin_net is not None and len(src_set) == 1:
        s0 = next(iter(src_set))
        if not admin_src_matches(s0, admin_label, admin_net, policy):
            return False
        if kind == "acl" and not acl_proto_is_tcp_only(proto):
            return False
        if ports is not None and ports == {ADMIN_SSH_PORT}:
            return True
        return False
    return False


def scan_default_deny(
    policy: dict,
    names: set[str],
    nets: list,
    admin_label: str | None,
    admin_net,
) -> list[str]:
    """Return human hits for any non-allowed reach into the pinned relay."""
    hits: list[str] = []

    # Fail closed: any non-canonical token appearing as a destination that
    # targets the relay (already covered by dst_hits_pinned) — also scan
    # raw tokens in ACL/grant dst lists for padded/mapped forms.
    def check_dst_tokens(dst: str, kind: str) -> str | None:
        host = dst_hostpart(dst, kind=kind) if kind == "acl" else dst.strip()
        if host.startswith("[") and "]" in host:
            host = host[1 : host.index("]")]
        reason = noncanonical_relay_token(host, nets)
        if reason:
            return reason
        # Unbracketed ACL: left of last port colon
        if kind == "acl" and ":" in dst and not dst.startswith("["):
            left, right = dst.rsplit(":", 1)
            if _is_port_spec(right):
                # Ambiguous forms like fd7a:…::0:50 (Rig r16 nit) — fail closed.
                if re.search(r"::0:\d+$", left.lower()) or re.search(
                    r"::0:\d+$", dst.lower()
                ):
                    return "ambiguous-v6-port"
                return noncanonical_relay_token(left, nets)
            # Also catch whole-string ambiguous ::0:<digits>
            if re.search(r"::0:\d+$", dst.lower()):
                return "ambiguous-v6-port"
        return None

    for g in policy.get("grants") or []:
        if not isinstance(g, dict):
            continue
        srcs = list(g.get("src") or [])
        ports = grant_ports(list(g.get("ip") or []))
        for d in g.get("dst") or []:
            ds = str(d)
            reason = check_dst_tokens(ds, "grant")
            if reason:
                hits.append(f"grant non-canonical({reason}) dst={ds}")
                continue
            if not dst_hits_pinned(ds, names, nets, policy, kind="grant"):
                continue
            if is_allowed_path(
                srcs, ds, ports, policy, admin_label, admin_net, kind="grant"
            ):
                continue
            hits.append(f"grant src={srcs} dst={ds} ip={g.get('ip') or ['*']}")

    for a in policy.get("acls") or []:
        if not isinstance(a, dict):
            continue
        if str(a.get("action", "accept")).lower() == "deny":
            continue
        srcs = list(a.get("src") or [])
        proto = a.get("proto")
        for d in a.get("dst") or []:
            ds = str(d)
            reason = check_dst_tokens(ds, "acl")
            if reason:
                hits.append(f"acl non-canonical({reason}) dst={ds}")
                continue
            if not dst_hits_pinned(ds, names, nets, policy, kind="acl"):
                continue
            ports = acl_ports(ds)
            if is_allowed_path(
                srcs,
                ds,
                ports,
                policy,
                admin_label,
                admin_net,
                kind="acl",
                proto=proto,
            ):
                continue
            hits.append(f"acl src={srcs} dst={ds} proto={proto!r}")

    # Any Tailscale SSH rule covering the relay — always denied.
    for s in policy.get("ssh") or []:
        if not isinstance(s, dict):
            continue
        for d in s.get("dst") or []:
            ds = str(d)
            if dst_hits_pinned(ds, names, nets, policy, kind="grant"):
                hits.append(f"ssh src={s.get('src')} dst={ds}")

    # Funnel / nodeAttrs targeting the relay.
    for na in policy.get("nodeAttrs") or []:
        if not isinstance(na, dict):
            continue
        attrs = [str(x).lower() for x in (na.get("attr") or [])]
        if not any("funnel" in a for a in attrs):
            continue
        for t in na.get("target") or []:
            ts = str(t)
            if dst_hits_pinned(ts, names, nets, policy, kind="grant") or ts in names:
                hits.append(f"nodeAttrs funnel target={ts}")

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
        return out

    for g in policy.get("grants") or []:
        if not isinstance(g, dict):
            continue
        if not any(src_matches(str(s), src_set, policy) for s in (g.get("src") or [])):
            continue
        if not any(
            dst_hits_pinned(str(d), names, nets, policy, kind="grant")
            for d in (g.get("dst") or [])
        ):
            continue
        for ip in g.get("ip") or []:
            hit |= ports_of(str(ip)) & VECTOR_PORTS
    return sorted(hit)


def has_logstream_grant(policy: dict, names: set[str], nets: list) -> bool:
    for g in policy.get("grants") or []:
        if not isinstance(g, dict):
            continue
        if LOGSTREAM_SRC not in [str(s) for s in (g.get("src") or [])]:
            continue
        ports = grant_ports(list(g.get("ip") or []))
        if ports is not None and LOGSTREAM_PORT not in ports:
            continue
        for d in g.get("dst") or []:
            ds = str(d)
            if ds.startswith("[") and "]:" in ds:
                host = ds[1 : ds.index("]")]
                if addr_in_nets(host, nets) or host in names:
                    return True
            if dst_hits_pinned(ds, names, nets, policy, kind="grant"):
                return True
    return False


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--policy")
    ap.add_argument("--fixture")
    ap.add_argument(
        "--relay-v4",
        default="",
        help="Pinned relay Tailscale IPv4 (outside policy under test). "
        "Production: the relay node's Tailscale IPv4 from "
        "`tailscale ip -4` on prod-arc-ts-audit-relay (never learned from "
        "the policy under test).",
    )
    ap.add_argument(
        "--relay-v6",
        default="",
        help="Pinned relay Tailscale IPv6 (outside policy under test). "
        "Production: `tailscale ip -6` on the relay.",
    )
    ap.add_argument(
        "--admin-src",
        default="",
        help="Single admin source allowed to OpenSSH (tcp:22) on the relay. "
        "Must be a literal /32 or /128, or a hosts alias with "
        "--admin-src-pin (pin is outside the policy under test). "
        "Rejects /10, *, allnodes, and autogroups (Rig r17 #1).",
    )
    ap.add_argument(
        "--admin-src-pin",
        default="",
        help="Pinned admin host /32 or /128 when --admin-src is a hosts "
        "alias. Never learned from the policy under test.",
    )
    ap.add_argument("--require-logstream", action="store_true")
    args = ap.parse_args()
    path = args.fixture or args.policy
    if not path:
        print(
            "test-relay-policy: FAIL need --policy or --fixture "
            f"(relay={RELAY_NAME}/{RELAY_TAG})",
            file=sys.stderr,
        )
        raise SystemExit(1)

    v4 = (args.relay_v4 or "").strip()
    v6 = (args.relay_v6 or "").strip()
    if not v4 or not v6:
        die(
            "need --relay-v4 and --relay-v6 (pinned outside the policy under test)",
            2,
        )
    admin_label, admin_net = normalize_admin_src(
        (args.admin_src or "").strip(), (args.admin_src_pin or "").strip()
    )

    policy = load_policy(path)
    nets = pinned_relay_nets(v4, v6)
    names = names_for_pinned(policy, nets)

    hits = scan_default_deny(policy, names, nets, admin_label, admin_net)
    if hits:
        denied(f"default-deny relay gate: {hits}")

    # Extra accident guard: monitoring must not hit Vector ports.
    mon = expand_monitoring_srcs(policy)
    bad_mon = vector_port_hits(policy, mon, names, nets)
    if bad_mon:
        denied(f"monitoring-capable src can reach Vector ports {bad_mon}")

    if args.require_logstream and not has_logstream_grant(policy, names, nets):
        denied(
            f"missing {LOGSTREAM_SRC} → relay tcp:{LOGSTREAM_PORT} grant "
            f"(accident-guard; accepts [v6]:port)"
        )

    admin_note = ""
    if admin_label and admin_net is not None:
        admin_note = f" + admin {admin_label}({admin_net}):tcp:{ADMIN_SSH_PORT}"
    print(
        f"test-relay-policy: OK default-deny on pinned {v4}/{v6}; "
        f"allow {LOGSTREAM_SRC}:tcp:{LOGSTREAM_PORT}"
        + admin_note
        + f"; gateway_tags={sorted(GATEWAY_TAGS)}"
    )
    raise SystemExit(0)


if __name__ == "__main__":
    main()
