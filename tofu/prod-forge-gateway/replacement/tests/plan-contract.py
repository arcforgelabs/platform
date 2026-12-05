#!/usr/bin/env python3
"""Check the real pinned OpenTofu mock plan with the production plan guard."""
import importlib.util
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location("replacement_guard", root / "scripts/gateway/replacement-plan-check.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
events = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
summaries = [e["test_summary"] for e in events if e.get("type") == "test_summary"]
if len(summaries) != 1 or summaries[0].get("status") != "pass":
    sys.exit("Refused: native mock tests did not pass.")
plans = [e["test_plan"] for e in events if e.get("type") == "test_plan" and e.get("@testrun") == "independent_build"]
if len(plans) != 1:
    sys.exit("Refused: expected exactly one independent build plan.")
guard.check(plans[0])
print("PASS: the production guard accepts the native replacement mock plan.")
