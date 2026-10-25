#!/usr/bin/env python3
"""Alert on every unmatched config-audit change at any time (default deny).

Allow-list file (JSON array of objects) may exempt known-noisy actions, e.g.:
  [{"action":"UPDATE","target_type":"NODE","property":"LAST_SEEN"}]

Anything not on the allow-list → ALERT (exit 1). Includes OAuth token creation,
node tag updates, Tailnet Lock changes, logstream endpoint create/delete, etc.

A matched apply (optional ``--matched-event-group-id``) is exempt for that one
policy-update event group only.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def die(msg: str, code: int = 2) -> None:
    print(f"scan-unmatched-audit: {msg}", file=sys.stderr)
    raise SystemExit(code)


def load_events(path: str) -> list[dict]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "logs" in raw:
        raw = raw["logs"]
    if not isinstance(raw, list):
        die("audit must be array or {logs:[...]}")
    return [e for e in raw if isinstance(e, dict)]


def allow_hit(ev: dict, rules: list[dict]) -> bool:
    action = str(ev.get("action") or "").upper()
    target = ev.get("target") or {}
    ttype = str(target.get("type") or "").upper()
    prop = str(target.get("property") or "").upper()
    for r in rules:
        if str(r.get("action", "")).upper() not in {"", action}:
            continue
        if str(r.get("target_type", "")).upper() not in {"", ttype}:
            continue
        if str(r.get("property", "")).upper() not in {"", prop}:
            continue
        return True
    return False


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--audit", required=True)
    ap.add_argument(
        "--allow-list",
        default="",
        help="JSON allow-list (default: empty = deny all unmatched)",
    )
    ap.add_argument(
        "--matched-event-group-id",
        default="",
        help="eventGroupID of the one receipt-matched policy update (exempt)",
    )
    args = ap.parse_args()

    rules: list[dict] = []
    if args.allow_list:
        rules = json.loads(Path(args.allow_list).read_text(encoding="utf-8"))
        if not isinstance(rules, list):
            die("allow-list must be a JSON array")

    alerts = []
    for ev in load_events(args.audit):
        gid = str(ev.get("eventGroupID") or "")
        if args.matched_event_group_id and gid == args.matched_event_group_id:
            continue
        if allow_hit(ev, rules):
            continue
        action = ev.get("action")
        target = ev.get("target") or {}
        alerts.append(
            f"{ev.get('eventTime')} action={action} "
            f"target.type={target.get('type')} "
            f"target.property={target.get('property')} "
            f"target.name={target.get('name')}"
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


if __name__ == "__main__":
    main()
