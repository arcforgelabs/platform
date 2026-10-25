#!/usr/bin/env python3
"""Alert on every unmatched config-audit change at any time (default deny).

Allow-list (JSON array) may exempt known-noisy actions. Each rule **must**
include non-empty ``action``, ``target_type``, and ``property``. Rejects
``[{}]``, bare ``{action}``, or ``{action,target_type}`` without property.

Policy-file properties (ACL / POLICY / POLICY_FILE / empty ACL updates) can
**never** be allow-listed.

A policy update that **changes** ``logstream@tailscale`` grants or shared
**relay identity** (membership of relay nets in hosts/ipsets/tagOwners **or**
the computed **reach set** — srcs×ports + ssh rules + nodeAttrs into the
relay; see ``relay_identity``) is never allow-listed and is never silenced by
a verified receipt. A receipt may silence a broad-alias change only when
**membership and reach are both unchanged** (Ark (a); membership alone is
not enough).

Matched event IDs are derived from **verified receipts** (``--verified-receipt``
+ signature + policy-at-commit). Caller-passed ``--matched-event-id`` is
refused. Each receipt must match **exactly one** in-window policy update
(same as ``match-receipt-to-audit.py``); 0 or >1 → alert (Ark outcome 5).
``plan_sha256`` → ``policy_sha256`` binding is a **#135** write-path
requirement (see ``receipt-schema.md``); the relay verifies ``policy_sha256``.

Token-mint allow-list entries require exact ``actor`` (named read-only clients
only: relay audit client, #137 read client). Write-client mint matches a
receipt ``token_minted_at``. Never allow-listable: logstream endpoints, OAuth
clients, auth/API keys, tailnet lock, webhooks, relay tag changes (Ark 6).

Trust anchor: whole path chain root-owned and not g/o-writable; refuse
symlinks (pass resolved path to ``ssh-keygen -f``) (Ark 7).

Non-object ``target`` → exit 3 (not traceback).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

_SCRIPT_DIR = Path(__file__).resolve().parent
_TS = _SCRIPT_DIR.parent / "tailscale"
if _TS.is_dir():
    sys.path.insert(0, str(_TS))

try:
    from hujson_util import canonical, load_hujson  # type: ignore
except ImportError:

    def load_hujson(text: str) -> Any:
        return json.loads(text)

    def canonical(obj: Any) -> str:
        return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

MAX_TOKEN_WINDOW = timedelta(hours=1)
# Policy-file properties — never allow-listable.
FORBIDDEN_ALLOW_PROPERTIES = frozenset(
    {"", "ACL", "POLICY", "POLICY_FILE", "ACLS", "HUJSON"}
)
# Allow-list of permitted allow-list *entries* (Rig r16 #6). Exact-string
# blocklists are easy to sidestep (TAILNET+TAILNET_LOCK, OAUTH+CLIENT, …).
# No comprehensive Tailscale audit-log type schema is cited in-repo; until
# Samuel adds types explicitly, only OAuth *access-token mint* entries are
# allow-listable, with property-level forbids below.
ALLOWLISTABLE_TARGET_TYPES = frozenset({"OAUTH"})
# Properties that may never appear on an allow-list entry (any type).
FORBIDDEN_ALLOW_PROPERTIES_EXTRA = frozenset(
    {
        "TAILNET_LOCK",
        "WEBHOOK",
        "WEBHOOKS",
        "CLIENT",
        "OAUTH_CLIENT",
        "AUTH_KEY",
        "API_KEY",
        "ENDPOINT",
        "STATE",
        "LOGSTREAM",
        "LOGSTREAM_ENDPOINT",
        "LOGGING_ENDPOINT",
        "LOG_STREAMING",
        "TKA",
        "KEY",
    }
)
OAUTH_MINT_ACTION = "CREATE OAUTH ACCESS TOKEN"
OAUTH_MINT_PROPERTIES = frozenset(
    {"", "OAUTH", "OAUTH_ACCESS_TOKEN", "ACCESS_TOKEN", "TOKEN"}
)
# Named read-only clients that may be actor-scoped allow-listed for mint canary.
DEFAULT_READONLY_MINT_ACTORS = frozenset(
    {
        "relay-audit-read",
        "arcforge-r1-audit",
        "tailscale-export-read",
        "arcforge-tailscale-read",
    }
)


def die(msg: str, code: int = 2) -> None:
    print(f"scan-unmatched-audit: {msg}", file=sys.stderr)
    raise SystemExit(code)


def parse_ts(s: str) -> datetime:
    dt = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def load_events(path: str) -> list[dict]:
    """Load audit JSON; missing/invalid path → clean die (no traceback)."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as e:
        die(f"audit unreadable: {e}", 2)
    except UnicodeError as e:
        # Non-UTF-8 bytes — fail closed without Traceback (Rig r19 cheap).
        die(f"audit unreadable: {e}", 2)
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as e:
        die(f"audit JSON invalid: {e}", 3)
    if isinstance(raw, dict) and "logs" in raw:
        raw = raw["logs"]
    if not isinstance(raw, list):
        die("audit must be array or {logs:[...]}", 3)
    out = []
    for i, e in enumerate(raw):
        if not isinstance(e, dict):
            die(f"audit[{i}] must be object", 3)
        out.append(e)
    return out


def event_composite_id(ev: dict) -> str:
    target = ev.get("target") or {}
    if not isinstance(target, dict):
        die(f"audit event target must be object, got {type(target).__name__}", 3)
    return (
        f"{ev.get('eventTime')}|{ev.get('action')}|"
        f"{target.get('name')}|{target.get('type')}|{target.get('property')}"
    )


from relay_identity import (  # noqa: E402
    RELAY_NAME,
    RELAY_TAG,
    relay_identity_fingerprint,
)

LOGSTREAM_SRC = "logstream@tailscale"


def _policy_obj(val: Any) -> dict | None:
    if val is None:
        return None
    if isinstance(val, str):
        try:
            val = json.loads(val)
        except json.JSONDecodeError:
            try:
                val = load_hujson(val)
            except Exception:
                return None
    return val if isinstance(val, dict) else None


def _logstream_grant_set(pol: dict | None) -> frozenset[str]:
    """Canonical set of grant lines involving logstream@tailscale."""
    if not pol:
        return frozenset()
    out: set[str] = set()
    for g in pol.get("grants") or []:
        if not isinstance(g, dict):
            continue
        srcs = [str(s) for s in (g.get("src") or [])]
        if LOGSTREAM_SRC not in srcs:
            continue
        out.add(canonical({"src": sorted(srcs), "dst": sorted(str(d) for d in (g.get("dst") or [])), "ip": sorted(str(i) for i in (g.get("ip") or []))}))
    return frozenset(out)


def _relay_identity(pol: dict | None) -> Any:
    """Shared fingerprint with test-relay-policy (aliases + ipsets + tag)."""
    return relay_identity_fingerprint(pol)


def logstream_control_changed(ev: dict) -> bool:
    """True when logstream grants or relay membership/reach differ old→new.

    Relay identity fingerprint is ``(membership, reach)`` — never
    allow-listable, never silenced by a receipt. A new src → existing broad
    alias that already covers the relay changes reach with membership
    unchanged and must still alert (Ark (a)).
    """
    old = _policy_obj(ev.get("old"))
    new = _policy_obj(ev.get("new"))
    if _logstream_grant_set(old) != _logstream_grant_set(new):
        return True
    if _relay_identity(old) != _relay_identity(new):
        return True
    return False


# Back-compat alias used in comments/tests.
def touches_logstream(ev: dict) -> bool:
    return logstream_control_changed(ev)


def is_policy_file_property(prop: str) -> bool:
    return prop.upper() in FORBIDDEN_ALLOW_PROPERTIES or prop.upper() in {
        "ACL",
        "POLICY",
        "POLICY_FILE",
    }


def event_actor(ev: dict) -> str:
    """Exact actor identity for allow-list / mint match (Rig r17 #4).

    Prefer stable identifiers only: ``loginName`` / ``login`` / ``id`` /
    ``name``. Never fall back to ``displayName`` (mutable display label).
    """
    actor = ev.get("actor")
    if isinstance(actor, dict):
        for k in ("loginName", "login", "id", "name"):
            v = actor.get(k)
            if v is not None and str(v).strip():
                return str(v).strip()
    if isinstance(actor, str) and actor.strip():
        return actor.strip()
    return ""


def is_oauth_mint(ev: dict) -> bool:
    action = str(ev.get("action") or "").strip().upper()
    if action == OAUTH_MINT_ACTION:
        return True
    target = ev.get("target") if isinstance(ev.get("target"), dict) else {}
    prop = str((target or {}).get("property") or "").upper()
    name = str((target or {}).get("name") or "").upper()
    if action == "CREATE" and (
        prop in OAUTH_MINT_PROPERTIES or "OAUTH ACCESS TOKEN" in name
    ):
        return True
    return False


def is_relay_tag_change(ev: dict) -> bool:
    """Relay tagOwners / tag:ts-audit-relay changes — never allow-listable."""
    target = ev.get("target") if isinstance(ev.get("target"), dict) else {}
    name = str((target or {}).get("name") or "").lower()
    prop = str((target or {}).get("property") or "").upper()
    if "ts-audit-relay" in name or name == RELAY_TAG.lower():
        return True
    if prop in {"TAGOWNERS", "TAG_OWNERS"} and "ts-audit-relay" in name:
        return True
    if touches_logstream(ev):
        # logstream_control_changed already covers relay identity reach
        return False
    return False


def is_allowlistable_mint_shape(action: str, ttype: str, prop: str) -> bool:
    """Only OAuth access-token mint shapes may be allow-listed."""
    a = action.upper()
    t = ttype.upper()
    p = prop.upper()
    if t not in ALLOWLISTABLE_TARGET_TYPES:
        return False
    if p in FORBIDDEN_ALLOW_PROPERTIES_EXTRA:
        return False
    if a == OAUTH_MINT_ACTION:
        return p in OAUTH_MINT_PROPERTIES or p == ""
    if a == "CREATE" and p in OAUTH_MINT_PROPERTIES:
        return True
    return False


def never_allow_listable(ev: dict) -> bool:
    """True unless this event is an allow-listable OAuth mint shape.

    Allow-list is permit-only (Rig r16 #6); everything else always alerts.
    """
    if is_relay_tag_change(ev):
        return True
    if touches_logstream(ev):
        return True
    action = str(ev.get("action") or "").strip().upper()
    target = ev.get("target") if isinstance(ev.get("target"), dict) else {}
    ttype = str((target or {}).get("type") or "").upper()
    prop = str((target or {}).get("property") or "").upper()
    if is_allowlistable_mint_shape(action, ttype, prop) and is_oauth_mint(ev):
        return False
    return True


def validate_allow_list(rules: list) -> list[dict]:
    if not isinstance(rules, list):
        die("allow-list must be a JSON array", 3)
    validated: list[dict] = []
    for i, r in enumerate(rules):
        if not isinstance(r, dict):
            die(f"allow-list[{i}] must be object", 3)
        action = str(r.get("action") or "").strip()
        target_type = str(r.get("target_type") or "").strip()
        prop_raw = r.get("property")
        if prop_raw is None or not str(prop_raw).strip():
            die(
                f"allow-list[{i}] must set non-empty action, target_type, and "
                f"property (got {r!r}); refuse {{action,target_type}} without "
                f"property and catch-alls like {{}} or action-only",
                1,
            )
        prop = str(prop_raw).strip()
        if not action or not target_type:
            die(
                f"allow-list[{i}] must set non-empty action and target_type "
                f"(got {r!r})",
                1,
            )
        if is_policy_file_property(prop):
            die(
                f"allow-list[{i}] refuses policy-file property {prop!r} "
                f"(ACL/POLICY/POLICY_FILE can never be allow-listed)",
                1,
            )
        ttype_u = target_type.upper()
        action_u = action.upper()
        prop_u = prop.upper()
        if prop_u in FORBIDDEN_ALLOW_PROPERTIES_EXTRA:
            die(
                f"allow-list[{i}] refuses forbidden property {prop!r}",
                1,
            )
        if ttype_u not in ALLOWLISTABLE_TARGET_TYPES:
            die(
                f"allow-list[{i}] refuses target_type {target_type!r} "
                f"(only {sorted(ALLOWLISTABLE_TARGET_TYPES)} are allow-listable; "
                f"no broader Tailscale audit type schema cited in-repo)",
                1,
            )
        if not is_allowlistable_mint_shape(action_u, ttype_u, prop_u):
            die(
                f"allow-list[{i}] refuses non-mint shape "
                f"{{{action_u},{ttype_u},{prop_u}}}",
                1,
            )
        actor = str(r.get("actor") or "").strip()
        if not actor:
            die(
                f"allow-list[{i}] OAuth mint rule requires non-empty actor "
                f"(named read-only client only; got {r!r})",
                1,
            )
        if actor not in DEFAULT_READONLY_MINT_ACTORS:
            die(
                f"allow-list[{i}] actor {actor!r} is not a named read-only "
                f"mint client (want one of {sorted(DEFAULT_READONLY_MINT_ACTORS)})",
                1,
            )
        validated.append(
            {
                "action": action_u,
                "target_type": ttype_u,
                "property": prop_u,
                "actor": actor,
            }
        )
    return validated


def allow_hit(ev: dict, rules: list[dict]) -> bool:
    if touches_logstream(ev):
        return False
    if never_allow_listable(ev):
        return False
    action = str(ev.get("action") or "").upper()
    target = ev.get("target")
    if target is None:
        return False
    if not isinstance(target, dict):
        die(f"audit event target must be object, got {type(target).__name__}", 3)
    ttype = str(target.get("type") or "").upper()
    prop = str(target.get("property") or "").upper()
    if is_policy_file_property(prop) and ttype in {
        "TAILNET",
        "ACL",
        "POLICY",
        "ACL_POLICY",
    }:
        # Policy-file updates are never allow-listed even if a bad rule slipped in.
        return False
    actor = event_actor(ev)
    for r in rules:
        if r["action"] != action:
            continue
        if r["target_type"] != ttype:
            continue
        if r["property"] != prop:
            continue
        # Actor-scoped rules (required for mint): exact match only.
        if "actor" in r:
            if actor != r["actor"]:
                continue
        elif is_oauth_mint(ev):
            # Mint without actor on the rule is rejected at validate time;
            # belt-and-braces: never silence mint via actor-less rule.
            continue
        return True
    return False


def mint_matches_receipt(
    ev: dict,
    receipt_mints: set[tuple[str, str]],
    events: list[dict],
) -> bool:
    """True when this mint matches a receipt (ts+actor) and is the only mint at ts.

    Rig r16 #5: must match actor too, and exactly one mint at that timestamp.
    ``receipt_mints`` holds ``(token_minted_at UTC, actor)`` from verified receipts.
    """
    if not is_oauth_mint(ev):
        return False
    raw = ev.get("eventTime") or ev.get("timestamp")
    if not raw:
        return False
    try:
        ts = parse_ts(str(raw)).strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return False
    actor = event_actor(ev)
    if not actor or (ts, actor) not in receipt_mints:
        return False
    same_ts = []
    for e in events:
        if not is_oauth_mint(e):
            continue
        raw_e = e.get("eventTime") or e.get("timestamp")
        if not raw_e:
            continue
        try:
            ets = parse_ts(str(raw_e)).strftime("%Y-%m-%dT%H:%M:%SZ")
        except (ValueError, TypeError):
            # Bad eventTime → skip for uniqueness; never traceback (Rig r17).
            continue
        if ets == ts:
            same_ts.append(e)
    return len(same_ts) == 1


def policy_hash(obj: Any) -> str:
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


def load_policy_file(path: str) -> Any:
    raw = Path(path).read_text(encoding="utf-8")
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        obj = load_hujson(raw)
    if not isinstance(obj, dict):
        die(f"policy at {path} must be object", 3)
    return obj


class ReceiptVerifyError(Exception):
    """One receipt failed verification (skip + alert on receipts-dir path)."""


def assert_trust_anchor(signers: Path, receipts_dir: Path | None) -> Path:
    """Refuse signers under receipts; whole path chain root-owned, not g/o-writable.

    Refuses any symlink in the path (TOCTOU: caller must pass the returned
    resolved path to ``ssh-keygen -f``). ``ARCFORGE_R1_TRUST_ANCHOR_RELAX_UID=1``
    skips the uid==0 check **only** when ``ARCFORGE_R1_DRILL=1``. Returns the
    resolved real path.
    """
    # Refuse symlinks on the given path and every ancestor before resolve.
    cur = signers
    # Walk lexical parents for symlink components on the original path.
    parts: list[Path] = []
    p = Path(signers)
    if not p.is_absolute():
        p = Path.cwd() / p
    for i in range(len(p.parts)):
        partial = Path(*p.parts[: i + 1])
        if partial.exists() and partial.is_symlink():
            die(
                f"refusing symlink in allowed-signers path: {partial} "
                f"(pass a real path; Ark outcome 7 TOCTOU)",
                2,
            )
        parts.append(partial)

    resolved = signers.resolve()
    if not resolved.is_file():
        die(f"allowed-signers not a file: {signers}", 2)
    if resolved.is_symlink():
        die(f"refusing symlink allowed-signers: {resolved}", 2)
    if receipts_dir is not None:
        rroot = receipts_dir.resolve()
        try:
            resolved.relative_to(rroot)
        except ValueError:
            pass
        else:
            die(
                "refusing --allowed-signers under receipts-dir "
                f"({resolved} is under {rroot}); use a separate root-owned path",
                2,
            )
    relax = os.environ.get("ARCFORGE_R1_TRUST_ANCHOR_RELAX_UID", "") == "1"
    drill = os.environ.get("ARCFORGE_R1_DRILL", "") == "1"
    if relax and not drill:
        die(
            "refusing ARCFORGE_R1_TRUST_ANCHOR_RELAX_UID outside drill "
            "(set ARCFORGE_R1_DRILL=1 via run-audit-poll --drill only)",
            2,
        )

    # Whole path chain from file up to root (production). Symlink refuse always.
    # Drill+relax (offline suite under /tmp): still refuse symlinks on the full
    # chain, but uid/mode only on the file + immediate parent ( /tmp is 1777 ).
    chain: list[Path] = []
    node: Path | None = resolved
    while node is not None:
        chain.append(node)
        if node == node.parent:
            break
        node = node.parent
    for link in chain:
        try:
            st = link.lstat()
        except OSError as e:
            die(f"cannot lstat trust-anchor path {link}: {e}", 2)
        if stat.S_ISLNK(st.st_mode):
            die(f"refusing symlink in trust-anchor chain: {link}", 2)

    check_nodes = (
        [resolved, resolved.parent] if (relax and drill) else chain
    )
    for link in check_nodes:
        try:
            st = link.lstat()
        except OSError as e:
            die(f"cannot lstat trust-anchor path {link}: {e}", 2)
        if st.st_uid != 0 and not (relax and drill):
            die(
                f"trust-anchor path must be root-owned (uid 0), got uid "
                f"{st.st_uid} at {link}",
                2,
            )
        if st.st_mode & 0o022:
            die(
                f"trust-anchor path must not be group/other-writable "
                f"(mode={oct(st.st_mode & 0o777)} at {link})",
                2,
            )
    return resolved


def receipt_signed_message(receipt: dict) -> str:
    required = (
        "plan_sha256",
        "commit",
        "policy_sha256",
        "token_minted_at",
        "token_expires_at",
        "mint_actor",
    )
    missing = [k for k in required if not receipt.get(k)]
    if missing:
        raise ReceiptVerifyError(
            f"receipt missing required fields for signature: {missing}"
        )
    return (
        f"plan_sha256={receipt['plan_sha256']}\n"
        f"commit={receipt['commit']}\n"
        f"target={receipt.get('target', 'tofu/tailscale')}\n"
        f"policy_sha256={receipt['policy_sha256']}\n"
        f"token_minted_at={receipt['token_minted_at']}\n"
        f"token_expires_at={receipt['token_expires_at']}\n"
        f"mint_actor={receipt['mint_actor']}\n"
    )


def verify_receipt(
    receipt_path: str,
    sig_path: str,
    allowed_signers: str,
    identity: str,
    policy_at_commit: str,
    events: list[dict],
) -> tuple[set[str], str, str]:
    """Verify receipt; return (exactly-one matched ids, token_minted_at, actor).

    Raises ``ReceiptVerifyError`` on signature/window/hash failures, or when
    the number of in-window policy-hash matches is not exactly 1 (Ark 5;
    same rule as ``match-receipt-to-audit.py``).
    logstream-touching matches are returned but the caller still alerts on them.
    ``allowed_signers`` must already be the resolved real path (no symlinks) —
    use it as-is for ``ssh-keygen -f`` (Rig r16 nit: do not re-resolve).
    Actor identity is signed ``mint_actor`` only — never ``operator`` or
    ``displayName`` fallback (Rig r17 #4).
    """
    try:
        receipt = json.loads(Path(receipt_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise ReceiptVerifyError(f"receipt unreadable: {e}") from e
    if not isinstance(receipt, dict):
        raise ReceiptVerifyError("verified receipt must be object")
    msg = receipt_signed_message(receipt)
    # Already checked by assert_trust_anchor — do not resolve again.
    signers_path = str(allowed_signers)
    r = subprocess.run(
        [
            "ssh-keygen",
            "-Y",
            "verify",
            "-f",
            signers_path,
            "-I",
            identity,
            "-n",
            "tailscale-acl-apply",
            "-s",
            sig_path,
        ],
        input=msg.encode(),
        capture_output=True,
    )
    if r.returncode != 0:
        raise ReceiptVerifyError(
            f"verified-receipt SIGNATURE FAIL: {r.stderr.decode()}"
        )
    try:
        minted = parse_ts(str(receipt["token_minted_at"]))
        expires = parse_ts(str(receipt["token_expires_at"]))
    except (ValueError, KeyError, TypeError) as e:
        raise ReceiptVerifyError(f"receipt token timestamps invalid: {e}") from e
    if expires - minted > MAX_TOKEN_WINDOW:
        raise ReceiptVerifyError("verified-receipt token window exceeds 1h")
    try:
        expect = policy_hash(load_policy_file(policy_at_commit))
    except SystemExit as e:
        raise ReceiptVerifyError(
            f"policy-at-commit unreadable for {receipt_path}: {e}"
        ) from e
    except (OSError, json.JSONDecodeError, ValueError) as e:
        raise ReceiptVerifyError(
            f"policy-at-commit unreadable for {receipt_path}: {e}"
        ) from e
    if receipt.get("policy_sha256") != expect:
        raise ReceiptVerifyError("verified-receipt policy_sha256 mismatch")
    # plan_sha256 binding to policy is a #135 write-path requirement — relay
    # cannot recompute plan bytes here; presence is already required by
    # receipt_signed_message.

    matched: list[str] = []
    for ev in events:
        target = ev.get("target")
        if target is not None and not isinstance(target, dict):
            die(f"audit event target must be object, got {type(target).__name__}", 3)
        # Policy-update heuristic (same family as match-receipt-to-audit).
        action = str(ev.get("action") or "").upper()
        if action not in {"UPDATE", "CREATE", "PATCH"}:
            continue
        ttype = str((target or {}).get("type") or "").upper()
        prop = str((target or {}).get("property") or "").upper()
        if ttype not in {"TAILNET", "ACL", "POLICY", "ACL_POLICY"}:
            continue
        if prop and prop not in {"ACL", "POLICY", "POLICY_FILE", ""}:
            # still consider empty/ACL-like
            if prop not in FORBIDDEN_ALLOW_PROPERTIES and ttype == "TAILNET":
                if prop not in {"ACL", "POLICY", "POLICY_FILE"}:
                    continue
        raw_ts = ev.get("eventTime") or ev.get("timestamp")
        if not raw_ts:
            continue
        try:
            ts = parse_ts(str(raw_ts))
        except ValueError:
            continue
        if not (minted <= ts <= expires):
            continue
        new = ev.get("new")
        if new is None:
            continue
        if isinstance(new, str):
            try:
                new = json.loads(new)
            except json.JSONDecodeError:
                try:
                    new = load_hujson(new)
                except Exception:
                    continue
        if not isinstance(new, dict):
            continue
        if policy_hash(new) != expect:
            continue
        matched.append(event_composite_id(ev))
    if len(matched) != 1:
        raise ReceiptVerifyError(
            f"want exactly 1 in-window policy update whose new hashes to "
            f"{expect}; got {len(matched)}"
        )
    minted_s = minted.strftime("%Y-%m-%dT%H:%M:%SZ")
    actor = str(receipt.get("mint_actor") or "").strip()
    if not actor:
        raise ReceiptVerifyError(
            "receipt missing mint_actor (needed for mint match; "
            "operator is not an identity fallback)"
        )
    return {matched[0]}, minted_s, actor


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--audit", required=True)
    ap.add_argument(
        "--allow-list",
        default="",
        help="JSON allow-list (default: empty = deny all)",
    )
    ap.add_argument(
        "--matched-event-id",
        default="",
        help="REFUSED — derive matches from --verified-receipt instead",
    )
    ap.add_argument("--verified-receipt", default="")
    ap.add_argument("--signature", default="")
    ap.add_argument(
        "--allowed-signers",
        default="",
        help="Root-owned allowed_signers path (trust anchor). Required with "
        "--receipts-dir or --verified-receipt. A file named allowed_signers "
        "inside the receipts dir is ignored.",
    )
    ap.add_argument("--signer-identity", default="samuel")
    ap.add_argument("--policy-at-commit", default="")
    ap.add_argument(
        "--receipts-dir",
        default="",
        help="Directory of verified apply receipts for the pull path. "
        "Each *.receipt.json needs sibling .sig and .policy.json. "
        "Pass --allowed-signers separately (root-owned); signers inside "
        "this dir are ignored. Without receipts, every legitimate ACL "
        "apply alerts on the pull path.",
    )
    args = ap.parse_args()

    if args.matched_event_id:
        die(
            "refusing --matched-event-id (caller-trusted); pass "
            "--verified-receipt + --signature + --allowed-signers + "
            "--policy-at-commit (or --receipts-dir + --allowed-signers) "
            "so matched ids are derived after verify",
            1,
        )

    rules: list[dict] = []
    if args.allow_list:
        raw_rules = json.loads(Path(args.allow_list).read_text(encoding="utf-8"))
        rules = validate_allow_list(raw_rules)

    events = load_events(args.audit)
    matched_ids: set[str] = set()
    receipt_mints: set[tuple[str, str]] = set()
    receipt_alerts: list[str] = []
    if args.receipts_dir and args.verified_receipt:
        die("pass either --receipts-dir or --verified-receipt, not both", 2)
    if args.receipts_dir:
        rdir = Path(args.receipts_dir)
        if not rdir.is_dir():
            die(f"receipts-dir not a directory: {rdir}", 2)
        if not args.allowed_signers:
            die(
                "--receipts-dir requires --allowed-signers (separate "
                "root-owned trust anchor; ignore any allowed_signers "
                "inside the receipts dir)",
                2,
            )
        signers_resolved = assert_trust_anchor(Path(args.allowed_signers), rdir)
        for receipt in sorted(rdir.glob("*.receipt.json")):
            sig = Path(str(receipt) + ".sig")
            pol = Path(str(receipt).removesuffix(".receipt.json") + ".policy.json")
            if not sig.is_file() or not pol.is_file():
                receipt_alerts.append(
                    f"receipt {receipt.name}: skip — needs sibling "
                    f"{sig.name} and {pol.name}"
                )
                continue
            try:
                ids, minted_s, mint_actor = verify_receipt(
                    str(receipt),
                    str(sig),
                    str(signers_resolved),
                    args.signer_identity,
                    str(pol),
                    events,
                )
                matched_ids |= ids
                receipt_mints.add((minted_s, mint_actor))
            except ReceiptVerifyError as e:
                receipt_alerts.append(f"receipt {receipt.name}: skip — {e}")
                continue
    elif args.verified_receipt:
        if not (args.signature and args.allowed_signers and args.policy_at_commit):
            die(
                "--verified-receipt requires --signature, --allowed-signers, "
                "and --policy-at-commit",
                2,
            )
        signers_resolved = assert_trust_anchor(Path(args.allowed_signers), None)
        try:
            matched_ids, minted_s, mint_actor = verify_receipt(
                args.verified_receipt,
                args.signature,
                str(signers_resolved),
                args.signer_identity,
                args.policy_at_commit,
                events,
            )
            receipt_mints.add((minted_s, mint_actor))
        except ReceiptVerifyError as e:
            die(str(e), 1)

    alerts = []
    for msg in receipt_alerts:
        alerts.append(msg)
    for ev in events:
        target = ev.get("target")
        if target is not None and not isinstance(target, dict):
            die(f"audit event target must be object, got {type(target).__name__}", 3)
        eid = event_composite_id(ev)
        # logstream-touching events always alert (never silenced by receipt).
        if eid in matched_ids and not touches_logstream(ev):
            continue
        # Write-client mint matched to receipt token_minted_at + actor (Ark 6).
        if mint_matches_receipt(ev, receipt_mints, events):
            continue
        if allow_hit(ev, rules):
            continue
        t = target or {}
        note = ""
        if touches_logstream(ev):
            note = " [logstream/relay-identity — never allow-listed]"
        elif never_allow_listable(ev):
            note = " [never-allow-listable]"
        elif is_oauth_mint(ev):
            note = " [oauth-mint — allow-list actor or receipt token_minted_at]"
        alerts.append(
            f"{ev.get('eventTime')} action={ev.get('action')} "
            f"target.type={t.get('type')} "
            f"target.property={t.get('property')} "
            f"target.name={t.get('name')}{note}"
        )

    if alerts:
        print(
            f"scan-unmatched-audit: ALERT {len(alerts)} unmatched change(s) "
            f"(default-deny allow-list)",
            file=sys.stderr,
        )
        for a in alerts:
            print(f"scan-unmatched-audit: {a}", file=sys.stderr)
        raise SystemExit(1)
    print("scan-unmatched-audit: no unmatched changes")
    raise SystemExit(0)


def _entrypoint() -> None:
    """Real ``__main__`` wrapper — tests call this (not a copied try/except)."""
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        # Uncaught traceback is a hard failure (exit 2), never an "alert" (1).
        traceback.print_exc(file=sys.stderr)
        print(
            "scan-unmatched-audit: FAIL uncaught exception (not an alert)",
            file=sys.stderr,
        )
        raise SystemExit(2)


if __name__ == "__main__":
    _entrypoint()
