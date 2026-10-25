# R1 Tailscale audit detection (offline)

Design docs: [`docs/tailscale-r1-detection-relay.md`](../../docs/tailscale-r1-detection-relay.md).

| Script | Role |
|---|---|
| `match-receipt-to-audit.py` | One receipt ↔ one in-window policy update; ≤1h window; mandatory SSH sig |
| `scan-unmatched-audit.py` | Default-deny; verified receipts; per-receipt skip+alert; traceback→exit 2; drill-only uid relax |
| `test-relay-policy.py` | Deny every gateway→relay port incl. CIDR:port lists/ranges and unbracketed v6 |
| `push-receipt-grafana` / `*-heartbeat` | Committed Loki host:port + exact `/loki/api/v1/push` |
| `poll-config-audit.py` | Ark pull: `logs:configuration:read` |
| `collect-stream-dump` | **Drill-only** helper — not the production dump producer |
| `vector/r1-stream-dump.yaml` | Vector `splunk_hec` (tailnet bind) → dated NDJSON under `stream-events/` |
| `reconcile-stream-vs-pull.py` | Gap alert; multi-file NDJSON; crash→exit 2; ignore mid-write last line |
| `run-audit-poll` | E2E poll; dated dump dir; fail-closed on reconcile/scanner hard-fail; prune |
| `relay_identity.py` | Shared relay identity (membership fingerprint) |
| `alerts/*.yaml` | Absence / gap / scan / dump-missing / corrupt / reconcile_failed / scan_failed |
| `systemd/vector-r1.service` | After=`tailscaled` so HEC binds a real tailnet address |
| `test-r1-offline.sh` | Offline suite (also `.github/workflows/r1-offline.yml` + shellcheck) |

**Loki pin:** committed `loki_config` host + port `443` + path `/loki/api/v1/push`
(`logs-prod-us-central1.grafana.net`). Value is **unverified until checked live**.

**Stream dump:** Vector sole writer — date-templated UTC
`/var/lib/arcforge/r1/stream-events/%Y-%m-%d.json` (`timezone: UTC`). Poll
`--stream-dump` is that directory; reads day-before(window start)→today UTC so
late midnight delivery cannot false-gap. Quiet days (dir exists, no dated file)
are an empty stream — not `dump_missing`. Retention
(`ARCFORGE_R1_STREAM_RETENTION_DAYS`, default 7) must be an integer ≥ 2,
validated before any state change; prune by UTC date. Incomplete final NDJSON
lines ignored. Reconcile/scanner crashes exit 2; exit 1 with no/whitespace/
non-JSON gap lines is fail-closed.

**Pull path receipts:** `run-audit-poll --receipts-dir` plus a separate
root-owned `--allowed-signers` (uid 0, no group/other write on file **or
parent**; never under the receipts tree).
`ARCFORGE_R1_TRUST_ANCHOR_RELAX_UID` only with `ARCFORGE_R1_DRILL=1`
(`run-audit-poll --drill`). **Without receipts on the relay, every
legitimate ACL apply alerts on the pull path** (by design).

**`receipt_absent` cadence:** 24h lookback + `for: 24h` ≈ ~48h quiet (intentional).

**Premium fact (receipt 8 Oct 2026):** Samuel's tailnet plan is Premium - Self Serve.

Live enable / provision: **NOT DONE**.
