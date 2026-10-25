# R1 Tailscale audit detection (offline)

Design docs: [`docs/tailscale-r1-detection-relay.md`](../../docs/tailscale-r1-detection-relay.md).

| Script | Role |
|---|---|
| `match-receipt-to-audit.py` | One receipt ↔ one in-window policy update; ≤1h window; mandatory SSH sig |
| `scan-unmatched-audit.py` | Default-deny; property required; ACL/logstream never allow-listed; verified receipts only; per-receipt skip+alert |
| `test-relay-policy.py` | Deny **every** gateway→relay port; shared `relay_identity` helpers only; hosts CIDR aliases; top-level `ipsets`; ACL `alias:*`; separate v4/`-v6` hosts; logstream accident-guard |
| `push-receipt-grafana` / `*-heartbeat` | Committed Loki host:port + exact `/loki/api/v1/push`; operator-declared `logs:write` marker; secure opener |
| `poll-config-audit.py` | Ark pull: `logs:configuration:read` → `/logging/configuration` |
| `collect-stream-dump` | Produce stream dump for reconcile (missing dump ≠ empty set) |
| `vector/r1-stream-dump.yaml` | Vector `splunk_hec` → `stream-events.json` (unprovisioned) |
| `reconcile-stream-vs-pull.py` | Alert when stream missed API events (one ALERT line per gap) |
| `run-audit-poll` | E2E poll + heartbeat + gap/scan Loki push; lag/overlap; dedupe; `--receipts-dir` + `--allowed-signers`; advance only after push OK and scanner exit 0/1 |
| `relay_identity.py` | Shared relay identity (aliases + ipsets; membership fingerprint) for policy test + scanner |
| `alerts/*.yaml` | Absence / gap / scan / dump-missing / poll_state_corrupt — **unprovisioned** |
| `test-r1-offline.sh` | Offline suite |

**Loki pin:** committed `loki_config` host + port `443` + path `/loki/api/v1/push`
(`logs-prod-us-central1.grafana.net`). Value is **unverified until checked live**.
Rejects query/fragment/`;params`/trailing `/`.

**Pull path receipts:** `run-audit-poll --receipts-dir` reads all
`*.receipt.json` (+ `.sig` + `.policy.json`) synced to the relay. Trust
anchor is a **separate root-owned** `--allowed-signers` (never inside the
receipts dir — a writer there must not mint forge keys). A fixed
`--verified-receipt` in the timer unit is refused. Bad/orphan receipts are
skipped per-item (alert + keep scanning); scanner exit other than 0/1 does
not advance state. **Without receipts on the relay, every legitimate ACL
apply alerts on the pull path** (by design).

**Stream dump:** Vector `splunk_hec` → file sink at
`/var/lib/arcforge/r1/stream-events.json` (one filename throughout).
`ExecStartPre=-collect-stream-dump` is non-fatal so `stream_dump_missing`
can still fire.

**`receipt_absent` cadence:** 24h lookback + `for: 24h` ≈ ~48h quiet before
page (intentional).

**Premium fact (receipt 8 Oct 2026):** Samuel's tailnet plan is Premium - Self Serve.

**Relay policy coverage (honest):** gateway tags `tag:gateway` +
`tag:openclaw-gateway` (+ `autogroup:tagged`); hosts aliases as CIDR sources /
grant dst / ACL `alias:*`; top-level `ipsets` with `add`/`remove`/TAB, IP ranges
(including >4096 via shared helpers only — no local redefinition), `host:` /
nested `ipset:`, destinations `ipset:name` / `:*` / `:port`; relay-identity
fingerprint is **membership-only** for broad aliases/ipsets (receipt-silenceable
when membership unchanged); same-IP aliases that add relay membership never
allow-listable; separate dual-stack hosts; monitoring Vector-port deny;
`logstream@tailscale` accident-guard including `[v6]:port`. Expected-negative
cases print `denied:` (not `FAIL`).

Live enable / provision: **NOT DONE**.
