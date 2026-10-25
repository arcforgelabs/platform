#!/usr/bin/env python3
"""Match one apply receipt to one config-audit policy-update event.

Offline / fixture mode only in this PR. Exit codes:
  0  exact one-to-one match, no extras in token window
  1  mismatch / extras / missing event
  2  usage / bad input
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from typing import Any


def die(msg: str, code: int = 2) -> None:
    print(f"match-receipt-to-audit: {msg}", file=sys.stderr)
    raise SystemExit(code)


def parse_ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def load_json(path: str) -> Any:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--receipt", required=True, help="receipt JSON path")
    ap.add_argument("--audit", required=True, help="audit events JSON array path")
    args = ap.parse_args()

    receipt = load_json(args.receipt)
    events = load_json(args.audit)
    if not isinstance(receipt, dict):
        die("receipt must be object")
    if not isinstance(events, list):
        die("audit must be a JSON array")

    plan_hash = receipt.get("plan_sha256")
    minted = parse_ts(str(receipt["token_minted_at"]))
    expires = parse_ts(str(receipt["token_expires_at"]))
    if not plan_hash:
        die("receipt missing plan_sha256")

    matched = []
    extras = []
    for ev in events:
        if not isinstance(ev, dict):
            continue
        ts = parse_ts(str(ev.get("time") or ev.get("timestamp") or ""))
        if ts < minted or ts > expires:
            continue
        kind = str(ev.get("event") or ev.get("type") or "").lower()
        # Policy / DNS / settings class — anything in the token hour beyond the
        # single matching policy update is an extra.
        is_policy = "policy" in kind or kind in {"update policy file", "policy_update"}
        is_dns = "dns" in kind
        is_settings = "setting" in kind
        if not (is_policy or is_dns or is_settings):
            continue
        ev_hash = ev.get("plan_sha256") or ev.get("content_hash") or ""
        if is_policy and ev_hash == plan_hash:
            matched.append(ev)
        else:
            extras.append(ev)

    if len(matched) != 1:
        print(
            f"match-receipt-to-audit: want exactly 1 policy match for "
            f"{plan_hash}; got {len(matched)}",
            file=sys.stderr,
        )
        raise SystemExit(1)
    if extras:
        print(
            f"match-receipt-to-audit: ALERT {len(extras)} extra "
            f"policy/DNS/settings event(s) in token window",
            file=sys.stderr,
        )
        raise SystemExit(1)
    print("match-receipt-to-audit: one receipt ↔ one audit event OK")
    raise SystemExit(0)


if __name__ == "__main__":
    main()
