#!/usr/bin/env python3
"""List the Tailworm-relevant parts of a Tailscale policy (arcforgelabs/security#11).

Read only. It reads one policy file and calls no API:

    python3 -I scripts/tailscale/tailworm_policy_check.py --policy DIR/policy.live.json

Use the export that export-live writes on prod-forge-gateway, or a repo copy.

It reports:
  - every `ssh` rule: action, sources, destinations, users, check period
  - every `nodeAttrs` entry that turns on Funnel
  - every `nodeAttrs` entry that sets app connectors (`tailscale.com/app-connectors`)

Exit codes:
  0  no ssh rule, no Funnel and no app connector
  1  at least one of them is present (each needs a decision under security#11 P2)
  2  usage error or missing file
  3  parse error, or the policy is not a JSON object
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hujson_util import load_hujson  # noqa: E402

APP_CONNECTOR_CAP = "tailscale.com/app-connectors"


def load_policy(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        obj = load_hujson(raw)
    if not isinstance(obj, dict):
        raise ValueError(f"top-level policy must be a JSON object, got {type(obj).__name__}")
    return obj


def as_list(v) -> list:
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def report(policy: dict) -> dict:
    ssh_rules = []
    for i, rule in enumerate(as_list(policy.get("ssh"))):
        if not isinstance(rule, dict):
            raise ValueError(f"ssh[{i}] is not an object")
        ssh_rules.append({
            "index": i,
            "action": rule.get("action"),
            "src": as_list(rule.get("src")),
            "dst": as_list(rule.get("dst")),
            "users": as_list(rule.get("users")),
            "checkPeriod": rule.get("checkPeriod"),
        })

    funnel, app_connectors = [], []
    for i, attr in enumerate(as_list(policy.get("nodeAttrs"))):
        if not isinstance(attr, dict):
            raise ValueError(f"nodeAttrs[{i}] is not an object")
        targets = as_list(attr.get("target"))
        if "funnel" in as_list(attr.get("attr")):
            funnel.append({"index": i, "target": targets})
        app = attr.get("app")
        if isinstance(app, dict) and APP_CONNECTOR_CAP in app:
            app_connectors.append({"index": i, "target": targets})

    findings = []
    for r in ssh_rules:
        findings.append(
            f"ssh[{r['index']}] {r['action']} from {','.join(map(str, r['src']))} "
            f"to {','.join(map(str, r['dst']))} as {','.join(map(str, r['users']))}"
        )
    for f in funnel:
        findings.append(f"nodeAttrs[{f['index']}] turns on Funnel for {','.join(map(str, f['target']))}")
    for a in app_connectors:
        findings.append(f"nodeAttrs[{a['index']}] sets app connectors for {','.join(map(str, a['target']))}")

    return {
        "ssh_rules": ssh_rules,
        "funnel": funnel,
        "app_connectors": app_connectors,
        "findings": findings,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--policy", required=True, help="policy.live.json or a .hujson file")
    args = ap.parse_args()
    if not os.path.isfile(args.policy):
        print(f"tailworm_policy_check: missing {args.policy}", file=sys.stderr)
        return 2
    try:
        out = report(load_policy(args.policy))
    except ValueError as e:
        print(f"tailworm_policy_check: {e}", file=sys.stderr)
        return 3
    print(json.dumps(out, indent=2))
    return 1 if out["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
