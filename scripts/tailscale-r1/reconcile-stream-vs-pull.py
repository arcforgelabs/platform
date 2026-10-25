#!/usr/bin/env python3
"""Reconcile streamed audit events against a pull from the config-audit API.

Ark control: alert on any event the API returned that the stream did not
deliver. Keys prefer ``event.id`` / stable ids; otherwise normalise
``eventTime`` to UTC seconds so formatting differences do not false-gap.

Exit 0 if every pull event appears in the stream set; 1 on gaps (with
``--emit-alert-line`` JSONL on stdout). Unexpected crashes exit **2**
(never 1 — so the poll does not treat a crash as a silent gap).

``--stream`` may be repeated (dated Vector files) or a single file.
A final NDJSON line with no trailing newline is ignored (Vector mid-write).
"""
from __future__ import annotations

import argparse
import json
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path


def die(msg: str, code: int = 2) -> None:
    print(f"reconcile-stream-vs-pull: {msg}", file=sys.stderr)
    raise SystemExit(code)


def _as_event(obj: object, idx: str) -> dict:
    if not isinstance(obj, dict):
        die(f"event[{idx}] must be object, got {type(obj).__name__}", 3)
    # Vector/HEC may wrap the audit row under "event" or "message".
    if "action" not in obj and "eventTime" not in obj and "target" not in obj:
        inner = obj.get("event")
        if isinstance(inner, dict):
            return _as_event(inner, idx)
        msg = obj.get("message")
        if isinstance(msg, str) and msg.strip():
            try:
                parsed = json.loads(msg)
            except json.JSONDecodeError:
                return obj
            if isinstance(parsed, dict):
                return _as_event(parsed, idx)
        if isinstance(msg, dict):
            return _as_event(msg, idx)
    return obj


def load_logs(path: str) -> list[dict]:
    """Load pull/stream dump: JSON array, ``{logs:[...]}``, or Vector NDJSON.

    Vector's file sink (``encoding.codec: json``) appends one JSON object per
    line — that is the production format. A final line with no trailing
    newline is treated as an in-progress Vector write and **ignored** (not
    exit 2). Invalid UTF-8 → exit 2.
    """
    try:
        data = Path(path).read_bytes()
    except OSError as e:
        die(f"cannot read {path}: {e}", 2)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as e:
        die(f"not valid UTF-8 ({path}): {e}", 2)
    if not text.strip():
        return []
    # Prefer whole-document JSON when it parses cleanly.
    try:
        raw = json.loads(text)
    except json.JSONDecodeError:
        raw = None
    if raw is not None:
        if isinstance(raw, dict) and "logs" in raw:
            raw = raw["logs"]
        if isinstance(raw, list):
            out = []
            for i, e in enumerate(raw):
                out.append(_as_event(e, str(i)))
            return out
        if isinstance(raw, dict):
            return [_as_event(raw, "0")]
        die("want array, {logs:[...]}, one object, or NDJSON lines")
    # NDJSON / JSON Lines (Vector file sink).
    incomplete_tail = bool(text) and not text.endswith("\n")
    lines = text.splitlines()
    out: list[dict] = []
    for i, line in enumerate(lines):
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as e:
            # Last line without trailing newline → Vector mid-write; skip.
            if incomplete_tail and i == len(lines) - 1:
                continue
            die(f"NDJSON line {i + 1} in {path}: {e}", 2)
        out.append(_as_event(obj, str(i)))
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
    ap.add_argument(
        "--stream",
        action="append",
        default=[],
        help="Stream dump file (repeat for dated Vector files overlapping the window)",
    )
    ap.add_argument(
        "--emit-alert-line",
        action="store_true",
        help="on gap, print one Loki-ready JSON ALERT line per missing event",
    )
    args = ap.parse_args()
    if not args.stream:
        die("need at least one --stream path", 2)

    pull = load_logs(args.pull)
    stream_events: list[dict] = []
    for sp in args.stream:
        stream_events.extend(load_logs(sp))
    stream = {event_key(e) for e in stream_events}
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
        f"reconcile-stream-vs-pull: OK {len(pull)} pull events present in stream "
        f"({len(args.stream)} dump file(s))",
        file=sys.stderr,
    )
    raise SystemExit(0)


def _entrypoint() -> None:
    """Real ``__main__`` wrapper — tests call this (not a copied try/except)."""
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc(file=sys.stderr)
        print(
            "reconcile-stream-vs-pull: FAIL uncaught exception (not a gap)",
            file=sys.stderr,
        )
        raise SystemExit(2)


if __name__ == "__main__":
    _entrypoint()
