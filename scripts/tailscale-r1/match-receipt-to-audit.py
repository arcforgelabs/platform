#!/usr/bin/env python3
"""Match one apply receipt to one Tailscale configuration audit policy update.

Real event shape: action, eventTime, target, old, new (no plan hash on event).
Hash canonical ``new`` vs policy at ``receipt.commit``.

**Signatures are mandatory.** Missing ``--signature`` / ``--allowed-signers``
→ fail. Signed message binds plan/commit/target/policy hash **and** the token
window timestamps. Events outside ``token_minted_at``…``token_expires_at``
are rejected for matching (a September event cannot match an October receipt).

Token window (``expires_at - minted_at``) must be **≤ 1 hour** (Tailscale
OAuth access-token lifetime). A validly signed 5-month window is rejected.

Exit: 0 match+sig OK; 1 mismatch; 2 usage; 3 parse/sig tool error.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Tailscale OAuth access tokens expire after one hour (fixed).
MAX_TOKEN_WINDOW = timedelta(hours=1)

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


def die(msg: str, code: int = 2) -> None:
    print(f"match-receipt-to-audit: {msg}", file=sys.stderr)
    raise SystemExit(code)


def parse_ts(s: str) -> datetime:
    dt = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def load_json(path: str) -> Any:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_policy_file(path: str) -> Any:
    raw = Path(path).read_text(encoding="utf-8")
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        obj = load_hujson(raw)
    if not isinstance(obj, dict):
        die(f"policy at {path} must be object", 3)
    return obj


def policy_hash(obj: Any) -> str:
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


def receipt_signed_message(receipt: dict) -> str:
    """Canonical bytes covered by ssh-keygen -Y sign/verify.

    ``mint_actor`` is part of the signed message (Rig r17 #4) — never taken
    from unsigned ``operator`` / ``displayName``.
    """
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
        die(f"receipt missing required fields for signature: {missing}", 1)
    return (
        f"plan_sha256={receipt['plan_sha256']}\n"
        f"commit={receipt['commit']}\n"
        f"target={receipt.get('target', 'tofu/tailscale')}\n"
        f"policy_sha256={receipt['policy_sha256']}\n"
        f"token_minted_at={receipt['token_minted_at']}\n"
        f"token_expires_at={receipt['token_expires_at']}\n"
        f"mint_actor={receipt['mint_actor']}\n"
    )


def is_policy_update(ev: dict) -> bool:
    action = str(ev.get("action") or "").upper()
    target = ev.get("target")
    if target is None:
        return False
    if not isinstance(target, dict):
        die(f"audit event target must be object, got {type(target).__name__}", 3)
    ttype = str(target.get("type") or "").upper()
    tname = str(target.get("name") or "").lower()
    prop = str(target.get("property") or "").upper()
    if ttype in {"TAILNET", "ACL", "POLICY", "ACL_POLICY"} and action in {
        "UPDATE",
        "CREATE",
        "PATCH",
    }:
        if "policy" in tname or prop in {"", "ACL", "POLICY", "POLICY_FILE"} or ttype in {
            "ACL",
            "POLICY",
            "ACL_POLICY",
        }:
            return True
    details = str(ev.get("actionDetails") or "").lower()
    if "policy" in details and action == "UPDATE":
        return True
    return ttype == "TAILNET" and action == "UPDATE" and (
        prop in {"ACL", "POLICY", "POLICY_FILE"} or not prop
    )


def extract_new_policy(ev: dict) -> Any | None:
    new = ev.get("new")
    if new is None:
        return None
    if isinstance(new, str):
        try:
            new = json.loads(new)
        except json.JSONDecodeError:
            try:
                new = load_hujson(new)
            except Exception:
                return None
    if isinstance(new, dict) and any(
        k in new for k in ("grants", "acls", "tagOwners", "hosts", "ssh", "tests")
    ):
        return new
    if isinstance(new, dict):
        for key in ("acl", "policy", "policyFile", "huJSON", "hujson"):
            if key in new and isinstance(new[key], (str, dict)):
                val = new[key]
                if isinstance(val, str):
                    try:
                        return json.loads(val)
                    except json.JSONDecodeError:
                        return load_hujson(val)
                return val
    return None


def verify_receipt_signature(
    receipt: dict,
    sig_path: str,
    allowed_signers: str,
    identity: str,
) -> str:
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
        print(
            f"match-receipt-to-audit: SIGNATURE FAIL: {r.stderr.decode()}",
            file=sys.stderr,
        )
        raise SystemExit(1)
    return msg


def event_in_window(ev: dict, minted: datetime, expires: datetime) -> bool:
    raw = ev.get("eventTime") or ev.get("timestamp")
    if not raw:
        return False
    try:
        ts = parse_ts(str(raw))
    except ValueError:
        return False
    return minted <= ts <= expires


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--receipt", required=True)
    ap.add_argument("--audit", required=True)
    ap.add_argument("--policy-at-commit", required=True)
    ap.add_argument("--signature", required=True, help="mandatory ssh signature file")
    ap.add_argument(
        "--allowed-signers", required=True, help="mandatory allowed_signers file"
    )
    ap.add_argument("--signer-identity", default="samuel")
    args = ap.parse_args()

    receipt = load_json(args.receipt)
    if not isinstance(receipt, dict):
        die("receipt must be object")
    if receipt.get("signature_present") and not args.signature:
        die("signature_present is not verification", 1)

    if not args.signature or not args.allowed_signers:
        die("signature is mandatory: pass --signature and --allowed-signers", 1)
    if not Path(args.signature).is_file():
        die(f"missing signature file {args.signature}", 1)
    if not Path(args.allowed_signers).is_file():
        die(f"missing allowed_signers {args.allowed_signers}", 1)

    verify_receipt_signature(
        receipt, args.signature, args.allowed_signers, args.signer_identity
    )
    print("match-receipt-to-audit: signature OK", file=sys.stderr)

    minted = parse_ts(str(receipt["token_minted_at"]))
    expires = parse_ts(str(receipt["token_expires_at"]))
    if expires <= minted:
        die("token_expires_at must be after token_minted_at", 1)
    window = expires - minted
    if window > MAX_TOKEN_WINDOW:
        die(
            f"token window {window} exceeds OAuth 1h lifetime "
            f"(max {MAX_TOKEN_WINDOW}); refuse even if signature verifies",
            1,
        )

    audit_raw = load_json(args.audit)
    if isinstance(audit_raw, dict) and "logs" in audit_raw:
        events = audit_raw["logs"]
    elif isinstance(audit_raw, list):
        events = audit_raw
    else:
        die("audit must be a JSON array or {logs:[...]}")

    expect = policy_hash(load_policy_file(args.policy_at_commit))
    if receipt.get("policy_sha256") != expect:
        die(
            f"receipt.policy_sha256 {receipt.get('policy_sha256')} != "
            f"policy-at-commit hash {expect}",
            1,
        )

    matched = []
    for ev in events:
        if not isinstance(ev, dict):
            continue
        target = ev.get("target")
        if target is not None and not isinstance(target, dict):
            die(f"audit event target must be object, got {type(target).__name__}", 3)
        if not is_policy_update(ev):
            continue
        if not event_in_window(ev, minted, expires):
            # Outside window: never a match (even if policy hash collides).
            continue
        new_pol = extract_new_policy(ev)
        if new_pol is None:
            print(
                "match-receipt-to-audit: policy-update in window missing usable new; skip",
                file=sys.stderr,
            )
            continue
        if policy_hash(new_pol) == expect:
            matched.append(ev)

    if len(matched) != 1:
        print(
            f"match-receipt-to-audit: want exactly 1 in-window policy update "
            f"whose new hashes to {expect}; got {len(matched)}",
            file=sys.stderr,
        )
        raise SystemExit(1)
    print(
        f"match-receipt-to-audit: one receipt ↔ one in-window audit policy update "
        f"(policy_sha256={expect})"
    )
    raise SystemExit(0)


if __name__ == "__main__":
    main()
