#!/usr/bin/env python3
"""Reconcile streamed audit events against a pull from the config-audit API.

Ark control: alert on any event the API returned that the stream did not
deliver. Offline: pass ``--pull`` and ``--stream`` JSON files.

Exit 0 if every pull event id appears in the stream set; 1 on gaps.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def die(msg: str, code: int = 2) -> None:
    print(f"reconcile-stream-vs-pull: {msg}", file=sys.stderr)
    raise SystemExit(code)


def load_logs(path: str) -> list[dict]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "logs" in raw:
        raw = raw["logs"]
    if not isinstance(raw, list):
        die("want array or {logs:[...]}")
    out = []
    for i, e in enumerate(raw):
        if not isinstance(e, dict):
            die(f"event[{i}] must be object", 3)
        out.append(e)
    return out


def event_key(ev: dict) -> str:
    t = ev.get("target") or {}
    if not isinstance(t, dict):
        die(f"target must be object, got {type(t).__name__}", 3)
    return (
        f"{ev.get('eventTime')}|{ev.get('action')}|"
        f"{t.get('type')}|{t.get('property')}|{t.get('name')}|"
        f"{ev.get('eventGroupID') or ''}"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pull", required=True, help="JSON from poll-config-audit")
    ap.add_argument("--stream", required=True, help="JSON events from the Vector/stream path")
    args = ap.parse_args()

    pull = load_logs(args.pull)
    stream = {event_key(e) for e in load_logs(args.stream)}
    missing = [event_key(e) for e in pull if event_key(e) not in stream]
    if missing:
        print(
            f"reconcile-stream-vs-pull: ALERT {len(missing)} pull event(s) "
            f"missing from stream",
            file=sys.stderr,
        )
        for m in missing:
            print(f"reconcile-stream-vs-pull: missing {m}", file=sys.stderr)
        raise SystemExit(1)
    print(f"reconcile-stream-vs-pull: OK {len(pull)} pull events present in stream")
    raise SystemExit(0)


if __name__ == "__main__":
    main()
