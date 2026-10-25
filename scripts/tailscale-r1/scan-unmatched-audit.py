#!/usr/bin/env python3
"""Alert on every unmatched config-audit change at any time (default deny).

Allow-list (JSON array) may exempt known-noisy actions. Each rule **must**
include non-empty ``action``, ``target_type``, and ``property``. Rejects
``[{}]``, bare ``{action}``, or ``{action,target_type}`` without property.

Policy-file properties (ACL / POLICY / POLICY_FILE / empty ACL updates) can
**never** be allow-listed.

A policy update that **changes** ``logstream@tailscale`` grants or shared
**relay identity** (any hosts alias resolving to a relay address, any ipset
containing one, ``tagOwners`` for the relay tag — see ``relay_identity``) is
never allow-listed and is never silenced by a verified receipt. A normal
apply that keeps those unchanged may be silenced by a verified receipt.

Matched event IDs are derived from **verified receipts** (``--verified-receipt``
+ signature + policy-at-commit). Caller-passed ``--matched-event-id`` is
refused.

Non-object ``target`` → exit 3 (not traceback).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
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


def die(msg: str, code: int = 2) -> None:
    print(f"scan-unmatched-audit: {msg}", file=sys.stderr)
    raise SystemExit(code)


def parse_ts(s: str) -> datetime:
    dt = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def load_events(path: str) -> list[dict]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "logs" in raw:
        raw = raw["logs"]
    if not isinstance(raw, list):
        die("audit must be array or {logs:[...]}")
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
    """True when logstream grants or shared relay identity differ old→new.

    Relay identity includes same-IP aliases and ipsets containing relay
    addresses — never allow-listable, never silenced by a receipt.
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
        validated.append(
            {
                "action": action.upper(),
                "target_type": target_type.upper(),
                "property": prop.upper(),
            }
        )
    return validated


def allow_hit(ev: dict, rules: list[dict]) -> bool:
    if touches_logstream(ev):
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
    for r in rules:
        if r["action"] != action:
            continue
        if r["target_type"] != ttype:
            continue
        if r["property"] != prop:
            continue
        return True
    return False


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


def assert_trust_anchor(signers: Path, receipts_dir: Path | None) -> None:
    """Refuse signers under the receipts tree; require root uid + no g/o write.

    ``ARCFORGE_R1_TRUST_ANCHOR_RELAX_UID=1`` skips the uid==0 check **only**
    when ``ARCFORGE_R1_DRILL=1`` (set by ``run-audit-poll --drill``). Mode,
    parent-dir mode, and under-receipts checks always apply.
    """
    resolved = signers.resolve()
    if not resolved.is_file():
        die(f"allowed-signers not a file: {signers}", 2)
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
    st = resolved.stat()
    relax = os.environ.get("ARCFORGE_R1_TRUST_ANCHOR_RELAX_UID", "") == "1"
    drill = os.environ.get("ARCFORGE_R1_DRILL", "") == "1"
    if relax and not drill:
        die(
            "refusing ARCFORGE_R1_TRUST_ANCHOR_RELAX_UID outside drill "
            "(set ARCFORGE_R1_DRILL=1 via run-audit-poll --drill only)",
            2,
        )
    if st.st_uid != 0 and not (relax and drill):
        die(
            f"allowed-signers must be root-owned (uid 0), got uid {st.st_uid} "
            f"at {resolved}",
            2,
        )
    if st.st_mode & 0o022:
        die(
            f"allowed-signers must not be group/other-writable "
            f"(mode={oct(st.st_mode & 0o777)} at {resolved})",
            2,
        )
    parent = resolved.parent
    try:
        pst = parent.stat()
    except OSError as e:
        die(f"cannot stat allowed-signers parent {parent}: {e}", 2)
    if pst.st_mode & 0o022:
        die(
            f"allowed-signers parent must not be group/other-writable "
            f"(mode={oct(pst.st_mode & 0o777)} at {parent})",
            2,
        )


def receipt_signed_message(receipt: dict) -> str:
    required = (
        "plan_sha256",
        "commit",
        "policy_sha256",
        "token_minted_at",
        "token_expires_at",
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
    )


def verify_receipt(
    receipt_path: str,
    sig_path: str,
    allowed_signers: str,
    identity: str,
    policy_at_commit: str,
    events: list[dict],
) -> set[str]:
    """Verify receipt; return composite ids of matched in-window policy updates.

    Raises ``ReceiptVerifyError`` on signature/window/hash failures.
    logstream-touching matches are returned but the caller still alerts on them.
    """
    try:
        receipt = json.loads(Path(receipt_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise ReceiptVerifyError(f"receipt unreadable: {e}") from e
    if not isinstance(receipt, dict):
        raise ReceiptVerifyError("verified receipt must be object")
    msg = receipt_signed_message(receipt)
    r = subprocess.run(
        [
            "ssh-keygen",
            "-Y",
            "verify",
            "-f",
            allowed_signers,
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

    matched: set[str] = set()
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
        matched.add(event_composite_id(ev))
    return matched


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
        signers = Path(args.allowed_signers)
        assert_trust_anchor(signers, rdir)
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
                matched_ids |= verify_receipt(
                    str(receipt),
                    str(sig),
                    str(signers),
                    args.signer_identity,
                    str(pol),
                    events,
                )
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
        assert_trust_anchor(Path(args.allowed_signers), None)
        try:
            matched_ids = verify_receipt(
                args.verified_receipt,
                args.signature,
                args.allowed_signers,
                args.signer_identity,
                args.policy_at_commit,
                events,
            )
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
        if allow_hit(ev, rules):
            continue
        t = target or {}
        note = ""
        if touches_logstream(ev):
            note = " [logstream/relay-identity — never allow-listed]"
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
