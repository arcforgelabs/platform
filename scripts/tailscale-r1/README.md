# R1 Tailscale audit detection (offline)

Design docs: [`docs/tailscale-r1-detection-relay.md`](../../docs/tailscale-r1-detection-relay.md).

| Script | Role |
|---|---|
| `match-receipt-to-audit.py` | One receipt ↔ one in-window policy update; ≤1h window; mandatory SSH sig |
| `scan-unmatched-audit.py` | Default-deny; property required; ACL/logstream never allow-listed; verified receipts only |
| `test-relay-policy.py` | Deny **every** gateway→relay port; CIDR/IPv6/alias; logstream accident-guard |
| `push-receipt-grafana` / `*-heartbeat` | Exact `ARCFORGE_R1_LOKI_HOST`; operator-declared `logs:write` marker; secure opener |
| `poll-config-audit.py` | Ark pull: `logs:configuration:read` → `/logging/configuration` |
| `reconcile-stream-vs-pull.py` | Alert when stream missed API events |
| `alerts/*.yaml` | Absence / gap alert sketches — **unprovisioned** |
| `test-r1-offline.sh` | Offline suite |

**Loki pin:** committed `loki_config.LOKI_HOST` (`logs-prod-us-central1.grafana.net`).  
**Premium fact (receipt 8 Oct 2026):** Samuel's tailnet plan is Premium - Self Serve.

Live enable / provision: **NOT DONE**.
