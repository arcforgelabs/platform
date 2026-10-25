# First real run — R1 stream verification

Operator-only (not a cloud agent). After enabling config-audit streaming to
**`prod-arc-ts-audit-relay`** → Grafana Cloud:

1. [ ] Mint an OAuth access token (controlled).
2. [ ] Confirm the audit stream shows **Create OAuth access token** (or current
       Tailscale label for that event).
3. [ ] If missing → **gap**: record in `docs/tracking.md` / runbook; R1 is not
       complete for token-mint visibility.
4. [ ] Push a dry-run receipt from the workstation (`push-receipt-grafana`).
5. [ ] Confirm relay heartbeat is visible; silence the heartbeat and confirm
       Samuel’s alert fires (then restore).
6. [ ] Confirm `tag:gateway` still fails SSH/admin to the relay (policy test).
