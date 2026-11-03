#!/usr/bin/env python3
"""Check the mock plan stream, not source text or provider calls."""
import json
import sys

events = [json.loads(line) for line in sys.stdin]
if not any(event.get("test_summary", {}).get("status") == "pass" for event in events):
    sys.exit("Expected a complete passing OpenTofu test run.")
plans = [event["test_plan"] for event in events if event.get("type") == "test_plan"]
if len(plans) != 1:
    sys.exit("Expected one complete mock plan.")
plan = plans[0]
managed = [resource for resource in plan.get("resource_changes", [])
           if resource["mode"] == "managed"]
if len(managed) != 1 or managed[0]["type"] != "cloudflare_r2_bucket":
    sys.exit("The backup stack must manage one bucket only, never a token.")
outputs = plan["planned_values"].get("outputs", {})
if set(outputs) != {"bucket_name", "restic_repository"} or any(
        value["sensitive"] for value in outputs.values()):
    sys.exit("The backup stack must expose only its bucket and repository address.")
print("PASS: one bucket, no managed token, no backup-key outputs.")
