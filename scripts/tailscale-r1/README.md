# Tailscale R1 detection / relay stubs

Relay node: **`prod-arc-ts-audit-relay`**

See [`docs/tailscale-r1-detection-relay.md`](../../docs/tailscale-r1-detection-relay.md).

| Path | Role |
|---|---|
| `match-receipt-to-audit.py` | One receipt ↔ one audit event; extras in token hour → fail |
| `push-receipt-grafana` | Workstation → Grafana Cloud write-only (dry-run stub) |
| `post-apply-drift-check` | Live vs receipt commit (wires to #137 diff later) |
| `test-relay-policy.py` | Gateway tag denied relay SSH/admin ports |
| `test-r1-offline.sh` | Offline tests |
| `first-real-run-checklist.md` | Verify Create OAuth access token in stream |

No live enablement from this tree.
