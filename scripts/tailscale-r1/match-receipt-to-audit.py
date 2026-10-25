#!/usr/bin/env python3
"""Match one apply receipt to one Tailscale configuration audit policy update.

Real event shape (Tailscale configuration audit API / stream):
  action, eventTime, type, target{type,name,property,...}, old, new, actor, ...

There is **no plan hash** on the event. For a policy-file update, hash the
event's ``new`` policy (canonical JSON) and compare to the policy file at the
receipt's commit (``--policy-at-commit``).

Also verifies the receipt SSH signature when ``--allowed-signers`` is set
(``ssh-keygen -Y verify``).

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
from datetime import datetime
from pathlib import Path
from typing import Any

# Prefer sibling #137 hujson helpers when present on the stack.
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
    return datetime.fromisoformat(str(s).replace("Z", "+00:00"))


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


def is_policy_update(ev: dict) -> bool:
    """Heuristic for 'Update policy file' / ACL target events."""
    action = str(ev.get("action") or "").upper()
    target = ev.get("target") or {}
    if not isinstance(target, dict):
        return False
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
    # Streamed form sometimes nests under event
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
    # Sometimes new is { "acl": "<hujson string>" } or similar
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
    receipt_path: str,
    sig_path: str,
    allowed_signers: str,
    identity: str,
) -> None:
    """ssh-keygen -Y verify over canonical receipt fields (not signature_present)."""
    receipt = load_json(receipt_path)
    msg = (
        f"plan_sha256={receipt.get('plan_sha256')}\n"
        f"commit={receipt.get('commit')}\n"
        f"target={receipt.get('target', 'tofu/tailscale')}\n"
        f"policy_sha256={receipt.get('policy_sha256', '')}\n"
    )
    with tempfile.NamedTemporaryFile("w", delete=False) as mf:
        mf.write(msg)
        mpath = mf.name
    try:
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
    finally:
        os.unlink(mpath)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--receipt", required=True)
    ap.add_argument(
        "--audit",
        required=True,
        help="JSON array of events, or {logs:[...]} API envelope",
    )
    ap.add_argument(
        "--policy-at-commit",
        required=True,
        help="policy.hujson checked out at receipt.commit",
    )
    ap.add_argument("--signature", help="ssh signature file for the receipt message")
    ap.add_argument("--allowed-signers", help="allowed_signers file for ssh-keygen -Y")
    ap.add_argument("--signer-identity", default="samuel")
    args = ap.parse_args()

    receipt = load_json(args.receipt)
    if not isinstance(receipt, dict):
        die("receipt must be object")
    # Refuse boolean stub field as proof of signature
    if receipt.get("signature_present") and not args.signature:
        die(
            "signature_present is not verification; pass --signature and "
            "--allowed-signers (or omit the stub field)",
            1,
        )

    if args.signature or args.allowed_signers:
        if not (args.signature and args.allowed_signers):
            die("need both --signature and --allowed-signers")
        verify_receipt_signature(
            args.receipt, args.signature, args.allowed_signers, args.signer_identity
        )
        print("match-receipt-to-audit: signature OK", file=sys.stderr)

    audit_raw = load_json(args.audit)
    if isinstance(audit_raw, dict) and "logs" in audit_raw:
        events = audit_raw["logs"]
    elif isinstance(audit_raw, list):
        events = audit_raw
    else:
        die("audit must be a JSON array or {logs:[...]}")

    expect = policy_hash(load_policy_file(args.policy_at_commit))
    # Optional: receipt may carry policy_sha256 for belt-and-suspenders
    if receipt.get("policy_sha256") and receipt["policy_sha256"] != expect:
        die(
            f"receipt.policy_sha256 {receipt['policy_sha256']} != "
            f"policy-at-commit hash {expect}",
            1,
        )

    matched = []
    for ev in events:
        if not isinstance(ev, dict):
            continue
        if not is_policy_update(ev):
            continue
        new_pol = extract_new_policy(ev)
        if new_pol is None:
            print(
                "match-receipt-to-audit: policy-update event missing usable new; skip",
                file=sys.stderr,
            )
            continue
        h = policy_hash(new_pol)
        if h == expect:
            matched.append(ev)

    if len(matched) != 1:
        print(
            f"match-receipt-to-audit: want exactly 1 policy update whose new "
            f"hashes to {expect}; got {len(matched)}",
            file=sys.stderr,
        )
        raise SystemExit(1)
    print(
        f"match-receipt-to-audit: one receipt ↔ one audit policy update "
        f"(policy_sha256={expect})"
    )
    raise SystemExit(0)


if __name__ == "__main__":
    main()
