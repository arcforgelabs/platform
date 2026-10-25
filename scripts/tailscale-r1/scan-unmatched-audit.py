#!/usr/bin/env python3
"""Alert on every unmatched config-audit change at any time (default deny).

Allow-list (JSON array) may exempt known-noisy actions. Each rule **must**
include at least ``action`` and ``target_type`` (non-empty). Rejects ``[{}]``,
bare ``{action}``, or empty strings.

Do **not** exempt by ``eventGroupID`` alone — a token mint sharing a group
with a matched policy update must still alert.

Non-object ``target`` → exit 3 (not traceback).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def die(msg: str, code: int = 2) -> None:
    print(f"scan-unmatched-audit: {msg}", file=sys.stderr)
    raise SystemExit(code)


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


def validate_allow_list(rules: list) -> list[dict]:
    if not isinstance(rules, list):
        die("allow-list must be a JSON array", 3)
    validated: list[dict] = []
    for i, r in enumerate(rules):
        if not isinstance(r, dict):
            die(f"allow-list[{i}] must be object", 3)
        action = str(r.get("action") or "").strip()
        target_type = str(r.get("target_type") or "").strip()
        if not action or not target_type:
            die(
                f"allow-list[{i}] must set non-empty action and target_type "
                f"(got {r!r}); refuse catch-alls like {{}} or action-only",
                1,
            )
        prop = r.get("property")
        if prop is not None and not str(prop).strip():
            die(f"allow-list[{i}].property must be non-empty when present", 1)
        validated.append(
            {
                "action": action.upper(),
                "target_type": target_type.upper(),
                "property": str(prop).upper() if prop is not None else None,
            }
        )
    return validated


def allow_hit(ev: dict, rules: list[dict]) -> bool:
    action = str(ev.get("action") or "").upper()
    target = ev.get("target")
    if target is None:
        return False
    if not isinstance(target, dict):
        die(f"audit event target must be object, got {type(target).__name__}", 3)
    ttype = str(target.get("type") or "").upper()
    prop = str(target.get("property") or "").upper()
    for r in rules:
        if r["action"] != action:
            continue
        if r["target_type"] != ttype:
            continue
        if r["property"] is not None and r["property"] != prop:
            continue
        return True
    return False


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
        help="Exempt one specific matched policy-update by composite "
        "eventTime+action+target.name (not eventGroupID alone)",
    )
    args = ap.parse_args()

    rules: list[dict] = []
    if args.allow_list:
        raw_rules = json.loads(Path(args.allow_list).read_text(encoding="utf-8"))
        rules = validate_allow_list(raw_rules)

    alerts = []
    for ev in load_events(args.audit):
        target = ev.get("target")
        if target is not None and not isinstance(target, dict):
            die(f"audit event target must be object, got {type(target).__name__}", 3)
        if args.matched_event_id:
            # Composite id — never eventGroupID alone.
            tid = (
                f"{ev.get('eventTime')}|{ev.get('action')}|"
                f"{(target or {}).get('name')}|{(target or {}).get('type')}|"
                f"{(target or {}).get('property')}"
            )
            if tid == args.matched_event_id:
                continue
        if allow_hit(ev, rules):
            continue
        t = target or {}
        alerts.append(
            f"{ev.get('eventTime')} action={ev.get('action')} "
            f"target.type={t.get('type')} "
            f"target.property={t.get('property')} "
            f"target.name={t.get('name')}"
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
