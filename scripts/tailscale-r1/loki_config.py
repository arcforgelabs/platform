#!/usr/bin/env python3
"""Committed Grafana Cloud Loki pin for R1 (not an operator env override).

Samuel's Grafana Cloud Loki host for Arc Forge receipts/heartbeats. Change
only by PR — scripts refuse any other host and refuse userinfo in the URL.
"""
from __future__ import annotations

# Exact host — not a wildcard, not ARCFORGE_R1_LOKI_HOST.
LOKI_HOST = "logs-prod-us-central1.grafana.net"
LOKI_PUSH_PATH = "/loki/api/v1/push"
LOKI_PUSH_URL = f"https://{LOKI_HOST}{LOKI_PUSH_PATH}"
