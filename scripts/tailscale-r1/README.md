# R1 Tailscale audit detection (offline)

Design docs: [`docs/tailscale-r1-detection-relay.md`](../../docs/tailscale-r1-detection-relay.md).

| Script | Role |
|---|---|
| `match-receipt-to-audit.py` | One receipt ↔ one in-window policy update; ≤1h window; mandatory SSH sig |
| `scan-unmatched-audit.py` | Default-deny; property required; ACL/logstream never allow-listed; verified receipts only; per-receipt skip+alert; traceback→exit 2 |
| `test-relay-policy.py` | Deny **every** gateway→relay port; shared `relay_identity` helpers only; hosts CIDR aliases; top-level `ipsets`; ACL `alias:*` / unbracketed v6:`*`; separate v4/`-v6` hosts; logstream accident-guard |
| `push-receipt-grafana` / `*-heartbeat` | Committed Loki host:port + exact `/loki/api/v1/push`; operator-declared `logs:write` marker; secure opener |
| `poll-config-audit.py` | Ark pull: `logs:configuration:read` → `/logging/configuration` |
| `collect-stream-dump` | **Drill-only** helper — not the production dump producer |
| `vector/r1-stream-dump.yaml` | Vector `splunk_hec` (tailnet bind) → NDJSON `stream-events.json` (sole writer) |
| `reconcile-stream-vs-pull.py` | Alert when stream missed API events; accepts Vector NDJSON |
| `run-audit-poll` | E2E poll + heartbeat + gap/scan Loki push; fail-closed on reconcile/scanner hard-fail; `--receipts-dir` + `--allowed-signers` |
| `relay_identity.py` | Shared relay identity (aliases + ipsets; membership fingerprint) for policy test + scanner |
| `alerts/*.yaml` | Absence / gap / scan / dump-missing / poll_state_corrupt / reconcile_failed / scan_failed — **unprovisioned** |
| `test-r1-offline.sh` | Offline suite (also run by `.github/workflows/r1-offline.yml` + shellcheck) |

**Loki pin:** committed `loki_config` host + port `443` + path `/loki/api/v1/push`
(`logs-prod-us-central1.grafana.net`). Value is **unverified until checked live**.
Rejects query/fragment/`;params`/trailing `/`.

**Pull path receipts:** `run-audit-poll --receipts-dir` reads all
`*.receipt.json` (+ `.sig` + `.policy.json`) synced to the relay. Trust
anchor is a **separate root-owned** `--allowed-signers` (uid 0, no
group/other write; never **under** the receipts tree). A fixed
`--verified-receipt` in the timer unit is refused. Bad/orphan receipts are
skipped per-item (alert + keep scanning); scanner or reconcile exit other
than 0/1 does not advance state and pushes `scan_failed` /
`reconcile_failed`. **Without receipts on the relay, every legitimate ACL
apply alerts on the pull path** (by design).

**Stream dump:** Vector is the **sole** writer — `splunk_hec` bound to the
relay's tailnet address (never `0.0.0.0`) → file sink NDJSON at
`/var/lib/arcforge/r1/stream-events.json`. No `ExecStartPre`
`collect-stream-dump` (that would overwrite Vector). Rotation: move aside +
restart Vector; never `copytruncate`.

**`receipt_absent` cadence:** 24h lookback + `for: 24h` ≈ ~48h quiet before
page (intentional).

**Premium fact (receipt 8 Oct 2026):** Samuel's tailnet plan is Premium - Self Serve.

**Relay policy coverage (honest):** gateway tags `tag:gateway` +
`tag:openclaw-gateway` (+ `autogroup:tagged`); hosts aliases as CIDR sources /
grant dst / ACL `alias:*`; top-level `ipsets` with `add`/`remove`/TAB, IP ranges
(including >4096 via shared helpers only), `host:` / nested `ipset:`,
destinations `ipset:name` / `:*` / `:port`; unbracketed v6 CIDR:`*`;
relay-identity fingerprint is **membership-only** for broad aliases/ipsets;
same-IP aliases that add relay membership never allow-listable; separate
dual-stack hosts; monitoring Vector-port deny; `logstream@tailscale`
accident-guard including `[v6]:port`. Expected-negative cases print `denied:`
(not `FAIL`).

Live enable / provision: **NOT DONE**.
