# R1 — Tailscale config-audit detection & relay

Docs + offline/code on this PR. **No live stream enablement, no provisioning.**
Must exist before write-path PRs (#135 / #136) leave hold.

Relay hostname (if a box is chosen): **`prod-arc-ts-audit-relay`**  
Relay tag: **`tag:ts-audit-relay`**  
Gateway tag (from repo policy): **`tag:gateway`**

## Status vs Ark’s three (honest)

| Requirement | Status on this PR |
|---|---|
| One receipt ↔ one audit event (hash of event `new` vs policy at receipt commit); extras anytime → alert | **Implemented** offline: `match-receipt-to-audit.py`, `scan-unmatched-audit.py` (default-deny allow-list) |
| Workstation → Grafana Cloud write-only, never via gateway | **Implemented** dry-run + live POST path: `push-receipt-grafana` (refuses `prod-forge-gateway` and `prod-forge-gateway-*`) |
| Relay heartbeat + policy deny + name the node | **Policy test implemented** (`test-relay-policy.py`, fails without `--policy`). **Heartbeat stamp script** for gateway drift job. **Relay box not provisioned** — options below; Samuel’s call |

First-real-run “Create OAuth access token” visibility remains an **operator checklist** (`first-real-run-checklist.md`) — not claimed done.

## 1. Match rule

Tailscale configuration audit events use `action`, `eventTime`, `target`, `old`/`new` ([docs](https://tailscale.com/docs/features/logging/audit-logging)). **No plan hash on the event.**

- Hash canonical JSON of the event’s **`new`** policy.
- Compare to policy file at **`receipt.commit`** (`--policy-at-commit`).
- Receipt SSH signature verified with `ssh-keygen -Y verify` (not `signature_present: true`).
- `scan-unmatched-audit.py`: **every** other change at any time alerts unless on an explicit allow-list (default empty = deny). Covers OAuth token create, node tags, Tailnet Lock, logstream endpoint create/delete, DNS/settings, etc.

## 2. Workstation receipt push

`push-receipt-grafana`: Loki push API, Basic auth from `GRAFANA_LOKI_USER` + `GRAFANA_LOKI_TOKEN` file. Token must be a Grafana Cloud Access Policy with **`logs:write` only** (no read/delete). Dry-run by default; `ARCFORGE_R1_RECEIPT_LIVE=1` sends. Refuses gateway hostnames including CI-style `prod-forge-gateway-*`.

## 3. Post-apply drift

`post-apply-drift-check` runs **`scripts/tailscale/diff-policy`** against `--export` and `--policy-at-commit`. Non-zero diff-policy exit → fail (not a stub print).

## 4. Gateway drift-job heartbeat

`drift-job-heartbeat` writes a stamp file after the gateway drift timer. Grafana alert when stamp/series goes stale → Samuel. This is R1’s second line (design §4).

## 5. Relay placement — options (do not provision)

Tailscale has **no native Grafana Cloud / Loki destination**. First-party destinations are axiom, cribl, datadog, elastic, panther, splunk, s3, gcs ([log streaming](https://tailscale.com/docs/features/logging/log-streaming); [terraform destination_type](https://registry.terraform.io/providers/tailscale/tailscale/latest/docs/resources/logstream_configuration)). Grafana Loki requires **Vector** (or similar) with Splunk HEC source → Loki sink — still a collector somewhere ([Vector path in Tailscale docs](https://tailscale.com/docs/features/logging/log-streaming)).

| Option | What | Approx cost | Off-gateway? | Unreachable from gateway? | Notes |
|---|---|---|---|---|---|
| **A. Existing `tag:monitoring` node** (e.g. prod-monitoring) | Run Vector HEC (8088) + API (8686) there | **$0 incremental** (box already paid) | Yes (not prod-forge-gateway) | Enforce with policy test (deny `tag:gateway` → relay ports) | **Recommend** if capacity/CPU OK; reuse monitoring identity carefully |
| **B. New Linode Nanode 1 GB** as `prod-arc-ts-audit-relay` | Dedicated Vector relay | **~$5 USD/mo** ([Linode shared CPU](https://www.linode.com/pricing/)) | Yes | Same policy deny | Clean blast radius; Samuel pays another VM |
| **C. No box of ours** | Native Tailscale→Grafana Cloud | **N/A — does not exist** | — | — | Cite: Grafana Cloud not in Tailscale destination_type list; docs say use Vector for Loki |

**Recommendation:** **Option A** (Vector on existing monitoring node, tagged `tag:ts-audit-relay` or host alias `prod-arc-ts-audit-relay`) unless Samuel prefers isolation → **B**. Do **not** put Vector on `prod-forge-gateway`. Do **not** provision from this PR.

## 6. Hold gate

#135 / #136 stay **blocked** until R1 live enablement is agreed after this code review.
