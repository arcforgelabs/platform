# R1 — Tailscale config-audit detection & relay

Docs + offline/code on this PR. **No live stream enablement, no provisioning.**
Must exist before write-path PRs (#135 / #136) leave hold.

Relay hostname (if chosen): **`prod-arc-ts-audit-relay`** (plus separate
`*-v6` / `*-relay-v6` hosts aliases — not comma-joined dual-stack values)  
Relay tag: **`tag:ts-audit-relay`**  

**Gateway-capable tags (Ark confirms):**
- **`tag:gateway`** — infrastructure mesh gateway (`prod-forge-gateway`);
  cited from infrastructure `configs/tailscale/policy.hujson` (live mesh),
  not platform `tofu/tailscale`. Compromised gateway must not reach the relay.
- **`tag:openclaw-gateway`** — Haven/OpenClaw gateway-class tag; same blast
  radius class (tagged gateway devices must not admin the relay).
- **`autogroup:tagged`** — includes every tagged device (hence both tags).

**Loki host** in `scripts/tailscale-r1/loki_config.py` is the intended Grafana
Cloud endpoint (**unverified until checked live**).

**Pull path E2E (unprovisioned):** Vector is the sole dump writer —
`splunk_hec` bound to the relay's tailnet address (never `0.0.0.0`,
`After=tailscaled`) → dated NDJSON under `stream-events/%Y-%m-%d.json`
(Vector `timezone: UTC`). Poll reads day-before(window start)→today UTC so
late midnight delivery cannot false-gap; quiet days (dir exists, no dated
file) are an empty stream — not `dump_missing`. Retention must be an
integer ≥ 2 (validated before state advance); prune by UTC date.
No `ExecStartPre collect-stream-dump`. Reconcile ignores mid-write last
lines; crashes exit 2; fail-closed on hard-fail (`reconcile_failed` /
`scan_failed`). Trust anchor: root-owned `--allowed-signers` (not under
receipts; parent not group/other-writable). Fixed single receipt refused.
**Without receipts on the relay, every legitimate ACL apply alerts on the
pull path.** `receipt_absent` ≈ ~48h quiet before page (intentional).

**Receipt delivery (Ark 12):** copy signed apply receipts
**workstation → relay over the OpenSSH admin path** (the single named admin
source → `tcp:22`). **Never via the gateway.** Land them in `--receipts-dir`
(e.g. `/var/lib/arcforge/r1/receipts/`), a directory **vector cannot write**
(separate from the setgid `stream-events/` dump). Trust anchor
`--allowed-signers` stays root-owned outside that tree.

**Reach set (Ark (a)):** receipts never silence a change to the relay's
computed reach set (srcs×ports + ssh rules + nodeAttrs). A broad-alias edit
is silenceable only when membership **and** reach are both unchanged.

**Tailworm (Ark 11):** relay `tailscale up` without `--ssh`, then
`tailscale set --ssh=false`; pin + `apt-mark hold`; `relay-heartbeat` reports
`RunSSH` and Tailscale version and alerts on drift.

**Plan fact (from receipt 8 Oct 2026):** Samuel's tailnet plan is
**Premium - Self Serve**, which covers log streaming
([Tailscale pricing / log streaming](https://tailscale.com/docs/features/logging/log-streaming)).
Private endpoints still need a `logstream@tailscale` → relay grant in repo
policy before enablement; `test-relay-policy.py --require-logstream` is an
**accident guard** only — Ark’s pull path is the real control.

## Status (honest)

| Item | Status |
|---|---|
| Mandatory SSH signature; ≤1h token window; in-window match only | Offline code |
| Allow-list requires property; ACL/policy never allow-listed; logstream never allow-listed | Offline code |
| Policy deny **every** gateway→relay port (CIDR/IPv6/alias/IP src) | Offline code |
| push-receipt / heartbeats: exact Loki host pin + secure opener; scopes marker | Offline/dry-run |
| Absence alerts as code under `scripts/tailscale-r1/alerts/` | **Unprovisioned** |
| **Ark pull path:** relay polls config audit API (`logs:configuration:read`) | Offline code |
| Reconcile stream vs pull + poll/stream absence alerts | Offline + alert sketches |
| logstream grant / stream-liveness | Accident guard only |
| Live stream enable / provision relay | **NOT DONE** |

## 1–4. Match, scan, push, drift

See `scripts/tailscale-r1/README.md`. Signatures are mandatory. Token window
capped at **≤ 1 hour** (OAuth lifetime). `scan-unmatched-audit` derives matched
ids from **verified receipts** (refuses `--matched-event-id`). Policy-file
properties and any `logstream@tailscale` touch are never allow-listed — even
with a receipt.

**Heartbeats:** drift + relay + (accident-guard) stream-liveness POST to the
**committed** Loki host in `scripts/tailscale-r1/loki_config.py`
(`logs-prod-us-central1.grafana.net`). `GRAFANA_LOKI_SCOPES=logs:write` is an
**operator-declared marker**, not a live Access Policy proof. Transport matches
#137 (no proxy, system CA, no redirects). Userinfo in the URL is refused.
Alerts never via the gateway. Grafana alert rules use real file-provisioning
format under `alerts/` (**unprovisioned**). Pull path: `run-audit-poll` +
`systemd/r1-audit-poll.{service,timer}` (unprovisioned).

## 5. Relay placement + Ark pull control (do not provision)

Detection must sit **outside the control of every credential the watched host
holds** (Linode token, SSH/tailnet access, Cloudflare tokens). **prod-monitoring fails
that test** (alerts already flow via the gateway path; the gateway’s Linode token
can reboot it and any Linode in the same account).

### Real control (Ark) — pull-based audit

Gateway apply credentials can edit policy and remove `logstream@tailscale`,
silently stopping push delivery while a relay heartbeat stays green. **Do not
rely on the stream alone.**

On the relay, every 5–15 minutes:

1. Poll `GET /api/v2/tailnet/:tailnet/logging/configuration?start=&end=` with a
   relay-only OAuth client scoped **`logs:configuration:read`**
   ([trust credentials](https://tailscale.com/docs/reference/trust-credentials);
   [configuration audit logging](https://tailscale.com/docs/features/logging/audit-logging)).
2. Reconcile against what the stream delivered (`reconcile-stream-vs-pull.py`).
3. Alert from Grafana on pull−stream gaps, poll absence, and stream silence.

`logstream@tailscale` grant changes are **never** allow-listed. Policy-test
`--require-logstream` and `stream-liveness-heartbeat` remain as **accident
guards** only.

### R2 / Cloudflare apply scopes vs log-streaming

Gateway apply tokens documented in this repo are **Workers R2 Storage**
bucket-scoped (and per-stack Cloudflare API tokens for Access/Tunnel/DNS) —
see `tofu/bootstrap/README.md`. Those scopes **cannot** call the Tailscale
API or change Tailscale log-streaming settings. Log-streaming is controlled
only by Tailscale credentials with policy/log scopes. If a future apply token
gains Tailscale write scopes, exclude it from the gateway apply env and say so
here.

### Cloudflare tokens the gateway can hold (README-derived — **unverified**)

Inventory below is taken from repo READMEs. It is **unverified** against what
prod-forge-gateway actually holds today.

| Token / env | Where documented | Scope summary |
|---|---|---|
| `CLOUDFLARE_API_TOKEN` in `plan/*.env` / `apply/*.env` | `ansible/roles/gateway-runner/README.md` | Per-stack plan/apply tokens |
| `platform-bootstrap-plan` | `tofu/bootstrap/README.md` | Workers R2 Storage Bucket Item **Read**, bootstrap state bucket only |
| `platform-bootstrap-apply` | `tofu/bootstrap/README.md` | Workers R2 Storage **Write**, TTL 1d; revoke after apply |
| Customers apply token | `tofu/customers/README.md` | Access, Tunnel, DNS (arcforge.space), R2, … |

A Worker receiving HEC **only counts** if none of those gateway-held tokens can
edit that Worker (separate Cloudflare account / account token with no Workers
write on the relay account).

### Options

| Option | What | Cost | Outside gateway credentials? | Notes |
|---|---|---|---|---|
| **(i) Separate-account Nanode** = **`prod-arc-ts-audit-relay`** | Dedicated Vector/HEC box + Ark pull cron; YubiKey login on that Linode account | ~$5 USD/mo ([Linode shared CPU](https://www.linode.com/pricing/)) | **Yes** | **Rig + Ark pick.** Policy deny every gateway→relay port; own Grafana heartbeat; alerts from Grafana Cloud only |
| **(ii) Restricted Linode user / narrowed PAT** | Same account; gateway token cannot touch the relay Linode | $0 incremental + ops cost | **Only if** grants verified | Restricted user cites as before; PATs are category scopes |
| **(iii) Serverless HEC (e.g. Cloudflare Worker → Loki)** | Public https HEC URL for Tailscale Splunk destination | Worker cheap; egress | **Only if** gateway CF tokens cannot edit the Worker | Inventory above is README-derived / **unverified**. workerd is open source — exit path exists |
| **A (rejected as default)** | Vector on prod-monitoring | $0 | **No** — fails Ark’s test | Inferior alternative only |

**Recommendation (Rig + Ark):** **(i) separate-account Nanode**. Samuel decides;
**provision nothing** from this PR.

### R1 Loki / heartbeat isolation (Ark item 9) — decision pending Samuel

**Problem.** A shared Loki `logs:write` token (e.g. gateway `drift-job-heartbeat`) can forge R1 heartbeats: Loki labels are not authenticated. Alert-rule folder RBAC cannot protect contact points. Access-policy LBAC applies to read scopes only, not write.

**Requirement.** Relay signals (audit alerts, per-poll mint canary, relay/stream liveness) go to a Loki tenant whose write token is held only by the relay (and the workstation for receipts). No gateway or prod-monitoring token may write that tenant or edit those Grafana alert rules / contact points.

**Options (research only; no provision in this PR).**

| Option | Isolates write? | Isolates rules + contact points? | Incremental cost (cited) |
| --- | --- | --- | --- |
| **A. Separate Grafana Cloud stack (recommended)** | Yes (separate Loki) | Yes (separate Grafana Alerting) | Stack create **$0**; usage shares org allotment (50 GB logs included). Free plan = 1 stack; Pro = up to 3. If Free→Pro needed: from **$19/mo**. Logs overage from **$0.050/GB** process, **$0.400/GB** write ([pricing](https://grafana.com/pricing/), [stacks](https://grafana.com/docs/grafana-cloud/platform/security-and-account-management/account-management/cloud-stacks/create-update-stacks/), [stack plans](https://grafana.com/docs/grafana-cloud/platform/pricing-and-usage/stack-plans/)). |
| B. Same stack, separate write token + folder RBAC | **No** (same tenant; labels forgeable) | Rules partly; **not** contact points | **$0** — insufficient alone |
| C. Separate contact points only | No | Partial (RBAC) | **$0** — necessary inside A, not enough alone |
| D. Separate Cloud org | Yes | Yes | Second Free org **$0**, or Pro from **$19/mo**; dual billing |
| E. Non-Grafana sink | If creds never on gateway | Vendor-dependent | Not Grafana-priced |

**Recommendation.** Option A when a second stack fits the current plan at **$0** incremental (already Pro with a free slot). If the only way is paid upgrade, **do not spend** until Samuel explicitly accepts cost (Ark). Full write-up: `docs/r1-heartbeat-isolation-options.md` (from Relay Loki Isolation research).

**Also (Ark c).** Keep per-poll OAuth mint as canary on the relay pull path into the isolated stack; verify `Create OAuth access token` streams on first real run. Distinguishing dead Vector vs cut stream needs item-8 liveness plus optional Tailscale stream status API (`log_streaming:read`) if granted.

### Receipt delivery (Ark 12)

Workstation → relay over the **named-admin OpenSSH** path only (never via the
gateway). Place signed `*.receipt.json` + `.sig` + `.policy.json` into the
relay receipts directory. That directory must **not** be writable by Vector
(`vector-r1.service` `ReadWritePaths` is stream-events only). Trust anchor
(`allowed_signers`) is a separate root-owned real path (no symlinks).

### Tailworm (Ark 11)

Relay brings Tailscale up **without** `--ssh`, then `tailscale set --ssh=false`.
`relay-heartbeat` reports `RunSSH` + version; refuses green push if RunSSH is
true or version ≠ pin; `apt-mark hold` the pin. See
`scripts/tailscale-r1/first-real-run-checklist.md`.

## 6. Hold gate

#135 / #136 stay **blocked** until R1 live enablement is agreed.
