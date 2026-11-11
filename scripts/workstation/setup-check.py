#!/usr/bin/env python3
"""Compare workstation audits with the recommended setup (platform#201).

    python3 -I scripts/workstation/setup-check.py AUDIT.json [AUDIT.json ...]
    python3 -I scripts/workstation/setup-check.py --json AUDIT.json

Each audit comes from scripts/workstation/audit-linux or audit-windows.ps1.
The device is the audit's host name, or --device NAME for a single audit.
Controls are in workstations/recommended-setup.yaml; each device's allowed listeners and
dated exceptions are in workstations/devices.yaml, and its tailnet tags in
tofu/tailscale/devices.yaml (none for a device that is not there).

Result per control: PASS, FAIL, EXCEPTION (fails, but a dated exception in
workstations/devices.yaml covers it), UNKNOWN (the audit could not read the fact), or
N/A (not for this OS). Exits 1 if any "must" control is FAIL, so a nightly
run or the rebuild runbook can stop on it.
"""
import argparse
import datetime
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
STANDARD = ROOT / "workstations/recommended-setup.yaml"
WORKSTATIONS = ROOT / "workstations/devices.yaml"
TAILNET = ROOT / "tofu/tailscale/devices.yaml"


def load_devices():
    """Each workstation's recommended setup fields, with its tailnet tags added."""
    tailnet = yaml.safe_load(TAILNET.read_text())["devices"]
    out = {}
    for name, d in yaml.safe_load(WORKSTATIONS.read_text())["workstations"].items():
        out[name] = {**d, "tags": (tailnet.get(name) or {}).get("tags", [])}
    return out


def version(v):
    return tuple(int(p) for p in str(v).split(".") if p.isdigit())


def evaluate(expect, value, device, name):
    """True, False, or None (unknown)."""
    if value is None:
        return None
    (op, want), = expect.items()
    if op == "equals":
        return value == want
    if op == "empty":
        return (len(value) == 0) == bool(want)
    if op == "at_least":
        return version(value) >= version(want)
    if op == "includes":
        return set(want) <= set(value)
    if op == "excludes":
        return not set(want) & set(value)
    if op == "equals_device":
        target = name if want == "name" else device.get(want)
        if isinstance(target, list):
            return sorted(target) == sorted(value)
        return value == target
    if op == "within_device":
        return set(value) <= set(device.get(want) or [])
    raise ValueError(f"unknown expect: {op}")


def check(audit, device_name, standard, devices, today):
    device = devices.get(device_name)
    if device is None:
        raise SystemExit(f"{device_name}: not in workstations/devices.yaml")
    exceptions = {e["control"]: e for e in device.get("exceptions") or []}
    rows = []
    for c in standard["controls"]:
        if audit.get("os") not in c["os"]:
            rows.append({"control": c["id"], "level": c["level"], "result": "N/A", "value": None, "note": ""})
            continue
        value = audit.get(c["fact"])
        ok = evaluate(c["expect"], value, device, device_name)
        result, note = {True: "PASS", False: "FAIL", None: "UNKNOWN"}[ok], ""
        exc = exceptions.get(c["id"])
        if ok is not True and exc:
            if datetime.date.fromisoformat(str(exc["until"])) >= today:
                result, note = "EXCEPTION", f"until {exc['until']}: {exc['reason']}"
            else:
                result, note = "FAIL", f"exception expired {exc['until']}"
        rows.append({"control": c["id"], "level": c["level"], "result": result, "value": value, "note": note})
    return rows


def short(value):
    if value is None:
        return "-"
    if isinstance(value, list):
        if value and isinstance(value[0], dict):
            return ", ".join(v.get("path", "?") for v in value)
        return ", ".join(map(str, value)) or "(none)"
    return str(value)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("audits", nargs="+", type=Path)
    ap.add_argument("--device", help="device name in workstations/devices.yaml (one audit only)")
    ap.add_argument("--json", action="store_true", help="print the results as JSON")
    ap.add_argument("--today", default=datetime.date.today().isoformat(), help=argparse.SUPPRESS)
    args = ap.parse_args()

    standard = yaml.safe_load(STANDARD.read_text())
    devices = load_devices()
    today = datetime.date.fromisoformat(args.today)
    if args.device and len(args.audits) != 1:
        ap.error("--device takes one audit")

    report, failed = {}, False
    for path in args.audits:
        audit = json.loads(path.read_text(encoding="utf-8-sig"))
        name = args.device or audit["hostname"].lower()
        rows = check(audit, name, standard, devices, today)
        report[name] = rows
        failed |= any(r["result"] == "FAIL" and r["level"] == "must" for r in rows)

    if args.json:
        json.dump(report, sys.stdout, indent=2, default=str)
        print()
    else:
        for name, rows in report.items():
            print(f"## {name}")
            for r in rows:
                print(f"{r['result']:<9} {r['level']:<6} {r['control']:<20} {short(r['value'])}{'  # ' + r['note'] if r['note'] else ''}")
            print()
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
