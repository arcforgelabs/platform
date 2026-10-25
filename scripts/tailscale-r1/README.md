# Tailscale R1 detection / relay

Relay node name: **`prod-arc-ts-audit-relay`** (`tag:ts-audit-relay`)  
Gateway tag: **`tag:gateway`**

See [`docs/tailscale-r1-detection-relay.md`](../../docs/tailscale-r1-detection-relay.md)
for Ark status table and relay cost options (**recommend monitoring node;
do not provision here**).

| Path | Role | Done? |
|---|---|---|
| `match-receipt-to-audit.py` | Real audit shape; hash `new` vs policy-at-commit; SSH sig verify | yes (offline) |
| `scan-unmatched-audit.py` | Default-deny allow-list; alert anytime | yes (offline) |
| `post-apply-drift-check` | Runs real `diff-policy` | yes (needs #137) |
| `push-receipt-grafana` | Loki push; write-only token; refuse gateway-* | yes (dry-run default; live behind flag) |
| `test-relay-policy.py` | Deny gateway→relay ports incl. 8686/8088; **fails without policy** | yes (offline) |
| `drift-job-heartbeat` | Gateway drift timer stamp for Grafana stale alert | yes (stamp only) |
| Live stream enable / provision relay | — | **NOT DONE** (Samuel) |
| First-real-run OAuth event in stream | checklist only | **NOT DONE** until operator run |

```bash
bash scripts/tailscale-r1/test-r1-offline.sh
```
