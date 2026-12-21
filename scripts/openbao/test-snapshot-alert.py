#!/usr/bin/env python3
"""Offline real PromQL: promtool on PATH; synthetic timestamps, no service.

    PATH=<promtool-directory>:$PATH python3 scripts/openbao/test-snapshot-alert.py

Read the deployed expression, not a second copy of it. Protect leader change,
whole-cluster staleness and independent unseal backups at the alert boundary.
"""
import json
from pathlib import Path
import re
import subprocess
import tempfile

source = Path(__file__).resolve().parents[2] / "tofu/grafana/security.tf"
match = re.search(r'"OpenBao snapshot old"\s*=\s*\[\s*local.prom,\s*("(?:\\.|[^"\\])*")', source.read_text())
expression = json.loads(match.group(1))
cases = [
    # Previous leader stale, current leader fresh: only unseal should be old.
    ({"prod-forge-openbao": 0, "prod-forge-openbao-2": 8000, "prod-forge-openbao-3": 0,
      "prod-forge-openbao-4": 0, "prod-forge-openbao-5": 0, "prod-forge-openbao-unseal": 0}, 0, 1),
    # Voter 5 leads and is fresh: the cluster is not old.
    ({"prod-forge-openbao": 0, "prod-forge-openbao-2": 0, "prod-forge-openbao-3": 0,
      "prod-forge-openbao-4": 0, "prod-forge-openbao-5": 10000, "prod-forge-openbao-unseal": 10000}, 0, 0),
    # A fresh unseal snapshot must not hide the production cluster's failure.
    ({"prod-forge-openbao": 0, "prod-forge-openbao-2": 0, "prod-forge-openbao-3": 0,
      "prod-forge-openbao-4": 0, "prod-forge-openbao-5": 0, "prod-forge-openbao-unseal": 10000}, 1, 0),
    # Each required stream must still produce an alarm if its series disappears.
    ({"prod-forge-openbao-unseal": 10000}, 1, 0),
    ({"prod-forge-openbao-5": 10000}, 0, 1),
    ({}, 1, 1),
    # A fresh drill has its own result and cannot stand in for production.
    ({"prod-forge-openbao-drill": 10000, "prod-forge-openbao-unseal": 10000}, 1, 0),
    # Exactly two hours is still within the freshness budget.
    ({"prod-forge-openbao": 3600, "prod-forge-openbao-unseal": 3599}, 0, 1),
]
tests = []
for timestamps, cluster_old, unseal_old in cases:
    expected = [
        {"labels": '{cluster="prod-forge-openbao"}', "value": cluster_old},
        {"labels": '{cluster="prod-forge-openbao-unseal"}', "value": unseal_old},
    ]
    if "prod-forge-openbao-drill" in timestamps:
        expected.append({"labels": '{cluster="prod-forge-openbao-drill"}', "value": 0})
    tests.append({"interval": "1m", "input_series": [
        {"series": f'openbao_snapshot_last_success_timestamp_seconds{{collector="alloy",host="{host}"}}',
         "values": f"{stamp}+0x180"} for host, stamp in timestamps.items()],
        "promql_expr_test": [{"expr": expression, "eval_time": "3h", "exp_samples": expected}]})
with tempfile.TemporaryDirectory() as tmp:
    fixture = Path(tmp) / "tests.json"
    fixture.write_text(json.dumps({"rule_files": [], "evaluation_interval": "1m", "tests": tests}))
    subprocess.run(["promtool", "test", "rules", str(fixture)], check=True)
