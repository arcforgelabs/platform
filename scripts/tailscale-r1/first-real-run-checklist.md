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

## Tailworm on the relay (Ark 11)

7. [ ] Bring the node up **without** Tailscale SSH:
       `tailscale up …` (no `--ssh`), then `tailscale set --ssh=false`.
8. [ ] Set `ARCFORGE_R1_TAILSCALE_VERSION_PIN` to the installed package version
       (Samuel chooses the pin / bump).
9. [ ] `apt-mark hold` that Tailscale package so unattended upgrades cannot
       drift the pin.
10. [ ] Confirm `relay-heartbeat` payload shows `RunSSH=false` and
        `tailscale_version` equal to the pin; force `RunSSH=true` or a wrong
        version in drill and confirm the heartbeat exits non-zero / alerts.

## Receipt delivery (Ark 12)

11. [ ] Deliver apply receipts **workstation → relay over the OpenSSH admin
        path only** (the single named admin → `tcp:22` grant). Never via the
        gateway, never via Vector/HEC, never via a path the gateway controls.
12. [ ] Land receipts in `/var/lib/arcforge/r1/receipts/` (or the configured
        `--receipts-dir`) which Vector **cannot write** (separate from the
        setgid dump dir). Trust anchor `allowed_signers` stays root-owned
        outside that tree.
