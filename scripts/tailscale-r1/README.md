# R1 Tailscale audit detection (offline)

Design docs: [`docs/tailscale-r1-detection-relay.md`](../../docs/tailscale-r1-detection-relay.md).

| Script | Role |
|---|---|
| `match-receipt-to-audit.py` | One receipt ↔ one in-window policy update; ≤1h window; mandatory SSH sig |
| `scan-unmatched-audit.py` | Default-deny; property required; ACL/logstream never allow-listed; verified receipts only |
| `test-relay-policy.py` | Deny **every** gateway→relay port; hosts CIDR aliases; top-level `ipsets`; ACL `alias:*`; separate v4/`-v6` hosts; logstream accident-guard |
| `push-receipt-grafana` / `*-heartbeat` | Committed Loki host:port + exact `/loki/api/v1/push`; operator-declared `logs:write` marker; secure opener |
| `poll-config-audit.py` | Ark pull: `logs:configuration:read` → `/logging/configuration` |
| `collect-stream-dump` | Produce stream dump for reconcile (missing dump ≠ empty set) |
| `reconcile-stream-vs-pull.py` | Alert when stream missed API events (one ALERT line per gap) |
| `run-audit-poll` | End-to-end poll + heartbeat + gap/scan Loki push; lag/overlap; advance position only after push OK |
| `alerts/*.yaml` | Absence / gap / scan / dump-missing — **unprovisioned** |
| `test-r1-offline.sh` | Offline suite |

**Loki pin:** committed `loki_config` host + port `443` + path `/loki/api/v1/push`
(`logs-prod-us-central1.grafana.net`). Value is **unverified until checked live**.

**Premium fact (receipt 8 Oct 2026):** Samuel's tailnet plan is Premium - Self Serve.

**Relay policy coverage (honest):** gateway tags `tag:gateway` +
`tag:openclaw-gateway` (+ `autogroup:tagged`); hosts aliases as CIDR sources /
grant dst / ACL `alias:*`; top-level `ipsets` (IPs + `host:` refs) as src and
dst; separate dual-stack hosts (primary + `-v6`); monitoring Vector-port deny;
`logstream@tailscale` accident-guard including `[v6]:port`. Expected-negative
cases print `denied:` (not `FAIL`).

Live enable / provision: **NOT DONE**.
