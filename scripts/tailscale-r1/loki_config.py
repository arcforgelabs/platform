#!/usr/bin/env python3
"""Committed Grafana Cloud Loki pin for R1 (not an operator env override).

The host/port/path below are the intended Arc Forge receipt endpoint.
**Unverified until checked live** against Samuel's Grafana Cloud Loki —
do not treat this constant as proven production inventory until that check.
Change only by PR. Scripts refuse any other host/port/path and refuse
userinfo in the URL.
"""
from __future__ import annotations

# Exact host + port + path — not a wildcard, not an env override.
LOKI_HOST = "logs-prod-us-central1.grafana.net"
LOKI_PORT = 443
LOKI_PUSH_PATH = "/loki/api/v1/push"
LOKI_PUSH_URL = f"https://{LOKI_HOST}:{LOKI_PORT}{LOKI_PUSH_PATH}"
