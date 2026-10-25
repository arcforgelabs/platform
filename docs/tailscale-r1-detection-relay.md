# R1 — Tailscale config-audit detection & relay

Docs + code stubs only. **No live plan/apply, no enabling the stream, no
Grafana writes from this PR.** Stacks on the design (#134). Must land before
write-path PRs (#135 / #136) leave hold.

Relay node name (this PR): **`prod-arc-ts-audit-relay`**

## 1. Match rule — one receipt ↔ one audit event

Matching is **not** a time window.

| Field | Source | Rule |
|---|---|---|
| Plan hash | Workstation apply **receipt** (`plan_sha256=…`) | Must equal the policy-update audit event’s plan/content hash |
| Commit | Receipt (`commit=…`) | Post-apply drift compares **live policy** to this commit’s `tofu/tailscale` |
| Token hour | Receipt (`token_minted_at` … `token_expires_at`) | Any **extra** policy, DNS, or settings audit event in that hour → **alert** |

Scripts (stubs in this PR):

- `scripts/tailscale-r1/receipt-schema.md` — receipt fields
- `scripts/tailscale-r1/match-receipt-to-audit.py` — offline matcher (fixture-driven)
- `scripts/tailscale-r1/post-apply-drift-check` — compare live export to receipt commit

## 2. Workstation → Grafana Cloud (never via gateway)

Samuel’s workstation pushes the receipt **directly** to Grafana Cloud Loki (or
the chosen logs ingest) with a **write-only** logs token (no read, no delete).
The gateway must never see that token or proxy the receipt.

Stub: `scripts/tailscale-r1/push-receipt-grafana` (honour-flagged; refuses unless
`ARCFORGE_R1_RECEIPT_PUSH_OK=1`; token via fd/file, never argv).

## 3. Relay heartbeat + policy test

Node: **`prod-arc-ts-audit-relay`** (separate from `prod-forge-gateway`).

- Vector (or HEC-compatible) receives Tailscale config-audit stream → Grafana.
- Relay emits its own **heartbeat** into Grafana Cloud.
- Alert to **Samuel** when the heartbeat stops.
- Policy test (this PR): gateway tag is **denied** the relay’s SSH and admin
  ports. Stub: `scripts/tailscale-r1/test-relay-policy.py`.

`logstream@tailscale` → relay private endpoint grant lands in the reconcile
policy PR (not this PR’s live enablement).

## 4. First-real-run verification

When the stream is first enabled (operator run, not this PR):

1. Mint a read or write OAuth access token under controlled conditions.
2. Confirm the audit stream contains **“Create OAuth access token”** (or the
   current Tailscale wording for that event).
3. If it does **not** appear → record a **gap** in tracking / the runbook and
   do not treat R1 as complete for token-mint visibility.

Stub checklist: `scripts/tailscale-r1/first-real-run-checklist.md`.

## 5. Out of scope here

- Enabling Tailscale log streaming in the admin console
- Creating Grafana contact points / alert rules in the live stack
- Merging #135 / #136
- Any cloud-agent live API call

## 6. Hold gate

#135 / #136 stay **`blocked` / do-not-merge** until this R1 build is reviewed
and the live enablement path is agreed. Reviews of this PR are **Rig** /
**Ark** unless Samuel writes them.
