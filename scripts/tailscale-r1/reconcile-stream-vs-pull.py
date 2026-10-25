#!/usr/bin/env python3
"""Reconcile streamed audit events against a pull from the config-audit API.

Ark control: alert on any event the API returned that the stream did not
deliver. Keys prefer ``event.id`` / stable ids; otherwise normalise
``eventTime`` to UTC seconds so formatting differences do not false-gap.

Exit 0 if every pull event appears in the stream set; 1 on gaps.
When ``--emit-alert-line`` is set, print a Loki-ready ALERT JSON object on
stdout for the caller to POST (job=arcforge_tailscale_stream_vs_pull).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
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


def norm_ts(raw: object) -> str:
    if raw is None:
        return ""
    s = str(raw).replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        # Truncate nanoseconds if present beyond fromisoformat comfort
        if "." in s:
            head, rest = s.split(".", 1)
            frac = ""
            tz = ""
            for i, ch in enumerate(rest):
                if ch.isdigit():
                    frac += ch
                else:
                    tz = rest[i:]
                    break
            frac = (frac + "000000")[:6]
            try:
                dt = datetime.fromisoformat(f"{head}.{frac}{tz}")
            except ValueError:
                return str(raw)
        else:
            return str(raw)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def event_key(ev: dict) -> str:
    """Stable key: prefer event id; else normalised time + action + target + group."""
    for k in ("id", "eventID", "eventId"):
        if ev.get(k):
            return f"id:{ev[k]}"
    t = ev.get("target") or {}
    if not isinstance(t, dict):
        die(f"target must be object, got {type(t).__name__}", 3)
    return (
        f"{norm_ts(ev.get('eventTime') or ev.get('timestamp'))}|"
        f"{ev.get('action')}|{t.get('type')}|{t.get('property')}|{t.get('name')}|"
        f"{ev.get('eventGroupID') or ''}"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pull", required=True)
    ap.add_argument("--stream", required=True)
    ap.add_argument(
        "--emit-alert-line",
        action="store_true",
        help="on gap, print one Loki-ready JSON ALERT line per missing event",
    )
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
        if args.emit_alert_line:
            # One line per gap — caller must push every line, not just the first.
            for m in missing:
                print(
                    json.dumps(
                        {
                            "schema": "arcforge.tailscale.stream_vs_pull/v1",
                            "level": "ALERT",
                            "missing": m,
                        },
                        separators=(",", ":"),
                    )
                )
        raise SystemExit(1)
    # OK stays on stderr so --emit-alert-line stdout is JSONL-only.
    print(
        f"reconcile-stream-vs-pull: OK {len(pull)} pull events present in stream",
        file=sys.stderr,
    )
    raise SystemExit(0)


if __name__ == "__main__":
    main()
