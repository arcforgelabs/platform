# Tailscale R1 detection / relay

Relay: **`prod-arc-ts-audit-relay`** / `tag:ts-audit-relay`  
Gateway tag: **`tag:gateway`** (infrastructure `configs/tailscale/policy.hujson`)

See [`docs/tailscale-r1-detection-relay.md`](../../docs/tailscale-r1-detection-relay.md).
**Rig+Ark pick:** separate-account Nanode (option i). Do not provision here.

| Path | Role |
|---|---|
| `match-receipt-to-audit.py` | Mandatory sig; window-bound; hash `new` vs policy-at-commit |
| `scan-unmatched-audit.py` | Default-deny; validated allow-list; no eventGroupID-only exempt |
| `post-apply-drift-check` | Real `diff-policy` |
| `push-receipt-grafana` | https Grafana pin; logs:write proof; signature in payload |
| `test-relay-policy.py` | Deny tagged/IP/alias/monitoring→Vector; optional logstream |
| `drift-job-heartbeat` | Gateway→Grafana (compromisable) |
| `relay-heartbeat` | Relay→Grafana (independent) |
| Live enable / provision | **NOT DONE** |

```bash
bash scripts/tailscale-r1/test-r1-offline.sh
```
