# R1 heartbeat / relay-signal isolation options (Ark item 9)

**Status:** docs-only research. No provision, no spend, no live Grafana/Tailscale changes.  
**Source:** Ark review of platform #138 @ `0c2d4e3` — item **9** and answer **(c)**.  
**Audience:** Samuel (decision); #138 worker (paste the PR-ready section into `docs/`).

## Requirement (Ark, exact)

> Heartbeats must not be forgeable from the gateway: `drift-job-heartbeat` gives gateway a Loki `logs:write` token and labels aren't authenticated. Relay signals go to a stack/tenant whose write token only the relay (and workstation, for receipts) holds. No gateway or prod-monitoring token may edit those alert rules or contact points. Samuel's call if it costs money: don't build spend.

Also from Ark **(c)** (liveness context for the same signals):

> Vector emits no heartbeat; liveness marker always green. Reconcile catches dead Vector via the relay's own per-poll mint (in pull, not in dump) within ~10–20 min even on quiet days: keep per-poll mint as deliberate canary; verify on first run that `Create OAuth access token` streams. Distinguishing dead Vector vs cut stream needs (8) plus stream status API if Samuel grants `log_streaming:read`.

**What must be isolated**

| Signal | Where it is produced | Why forgeability matters |
| --- | --- | --- |
| Config-audit / unmatched-change alerts | Relay poll → Loki → Grafana rules | Gateway with shared Loki write can inject “matched” or silence by flooding |
| Per-poll mint canary (Ark **c**) | Relay pull path (not dump) → Loki | Proves reconcile + stream; must not be writable from gateway |
| Stream / relay liveness (Ark **8** + **c**) | Relay (Vector metrics / dump mtime / unit) → Loki | Today’s static marker is always green; after fix, still must not be gateway-writable |
| Drift-job heartbeat | Today: gateway → Loki | Must leave the R1 Loki tenant (or die); it is the example of the anti-pattern |

**Hard facts from Grafana docs (not opinions)**

- Loki **labels are not a trust boundary**. A second `logs:write` token to the **same** Loki tenant can emit the same streams/labels.
- Cloud Access Policy LBAC selectors apply to **`logs:read` / `metrics:read` only**, not write — so you cannot “LBAC-protect” R1 write labels against another writer on the same tenant. ([LBAC with access policies](https://grafana.com/docs/grafana-cloud/platform/security-and-account-management/security-and-access/authentication-and-permissions/access-policies/label-access-policies/))
- `logs:write` tokens do **not** authorize Grafana HTTP API (alert rules, contact points). Those use **service accounts** + RBAC. ([Access policies](https://grafana.com/docs/grafana-cloud/platform/security-and-account-management/security-and-access/authentication-and-permissions/access-policies/); [Auth layers](https://grafana.com/docs/grafana-cloud/security-and-account-management/authentication-and-permissions/))
- Folder permissions can scope **alert rules**; they **cannot** customize access to **notification resources** (contact points / policies). ([Folder access for alerting](https://grafana.com/docs/grafana-cloud/observe-and-act/alert-and-measure-reliability/alerting/set-up/configure-rbac/access-folders/))
- Each Cloud **stack** is a separate Grafana + Loki + Alerting instance; stacks are “completely isolated.” Creating a stack has **no stack fee**; included ingestion is **shared** across stacks in the org. ([Create stacks](https://grafana.com/docs/grafana-cloud/platform/security-and-account-management/account-management/cloud-stacks/create-update-stacks/); [Stack architecture](https://grafana.com/docs/grafana-cloud/platform/security-and-account-management/account-management/cloud-stacks/stack-architecture-guidance/))

---

## Option A — Separate Grafana Cloud stack (R1-only)

**What:** One Cloud stack whose Loki and Grafana Alerting exist only for R1 (audit stream, canary mints, relay/stream heartbeats, unmatched alerts). Access policy realm = that stack; token scopes = `logs:write` (relay) and a workstation-held path for receipt-related writes if needed. Gateway and prod-monitoring tokens stay on the **prod** stack only. R1 alert rules + Samuel contact point live **only** in the R1 stack’s Grafana.

**Meets Ark 9?** Yes — separate Loki tenant ⇒ gateway cannot forge R1 streams without the R1 write token; separate Grafana ⇒ prod service accounts cannot edit R1 rules/contact points.

**Costs (cited)**

| Item | Cost | Citation |
| --- | --- | --- |
| Create additional stack | **$0** stack fee | [Create and manage stacks](https://grafana.com/docs/grafana-cloud/platform/security-and-account-management/account-management/cloud-stacks/create-update-stacks/): *“There are no costs for creating a new stack. However, your plan’s included data ingestion is shared across all stacks.”* |
| Stack quota | Free = **1** stack; Pro / contracted = **3** by default | [Key features](https://grafana.com/docs/grafana-cloud/cost-management-and-billing/understand-grafana-cloud-features/); [Plans and stack tiers](https://grafana.com/docs/grafana-cloud/platform/pricing-and-usage/stack-plans/) |
| If org is already **Pro** and has a free stack slot | **$0** incremental platform fee | Pro includes up to 3 stacks ([stack plans](https://grafana.com/docs/grafana-cloud/platform/pricing-and-usage/stack-plans/)); Pro platform fee is already **$19 / month** ([pricing](https://grafana.com/pricing/)) |
| If org is **Free** (1 stack max) and needs a second | Upgrade to Pro → **from $19 / month** + usage | [Pricing](https://grafana.com/pricing/); Free limited to one stack ([stack plans](https://grafana.com/docs/grafana-cloud/platform/pricing-and-usage/stack-plans/)) |
| R1 log volume | Heartbeats + Tailscale config-audit stream are small; almost certainly inside the **50 GB / month** included logs allotment → **$0** usage if under that shared allotment | Free/Pro include 50 GB logs; overage: Process from **$0.050 / GB**, Write from **$0.400 / GB**, Retain from **$0.100 / GB** ([pricing — Logs](https://grafana.com/pricing/); [Logs pricing docs](https://grafana.com/docs/grafana-cloud/platform/pricing-and-usage/logs/)) |
| Extra Grafana “active users” | Billed once per month across stacks | [Create stacks](https://grafana.com/docs/grafana-cloud/platform/security-and-account-management/account-management/cloud-stacks/create-update-stacks/) |

**Trade-offs**

- Strongest isolation Grafana Cloud offers without a second billing org; matches Grafana’s own “multiple production stacks for isolation” guidance ([architecture](https://grafana.com/docs/grafana-cloud/platform/security-and-account-management/account-management/cloud-stacks/stack-architecture-guidance/)).
- Ops: second Grafana URL, second Loki host/user, second access-policy token; R1 docs/IaC must point at the R1 stack only.
- Drift-job heartbeat must **not** write to the R1 stack (move to prod stack metrics/logs that are *not* R1’s trust path, or drop).
- If already Free with one stack: second stack **requires Pro** → real spend; Ark said don’t build spend without Samuel’s call.

---

## Option B — Same stack: separate `logs:write` token + folder RBAC

**What:** Keep one Loki. Mint an R1-only access policy (`logs:write`, stack realm, optionally IP-allowlist to relay egress). Put R1 alert rules in a locked folder; strip gateway/prod-monitoring **service accounts** of `alert.rules:*` / contact-point write on that folder (and avoid Editor/Admin on those SAs).

**Meets Ark 9?** **No** for forgeability. Same Loki tenant + any other `logs:write` (today: gateway drift heartbeat) can emit identical labels/streams. LBAC cannot restrict writers ([LBAC is read-only](https://grafana.com/docs/grafana-cloud/platform/security-and-account-management/security-and-access/authentication-and-permissions/access-policies/label-access-policies/)). Folder RBAC also **does not** protect contact points ([folder access note](https://grafana.com/docs/grafana-cloud/observe-and-act/alert-and-measure-reliability/alerting/set-up/configure-rbac/access-folders/)).

**Costs:** **$0** for extra access policies/tokens/folders (no Grafana fee for those objects).

**Trade-offs:** Cheap and easy; fails the stated threat (gateway forges heartbeats). Only useful as a *complement* inside Option A (least-privilege token + IP allowlist), not as the isolation boundary.

**IP allowlist add-on (same token):** [IP range access policies](https://grafana.com/docs/grafana-cloud/platform/security-and-account-management/security-and-access/authentication-and-permissions/access-policies/ip-ranges-access-policies/) can bind the R1 write token to relay CIDRs — **$0**, defense in depth — but does not stop a second token on the same tenant.

---

## Option C — Separate contact points only (same stack)

**What:** Dedicated Grafana contact point for Samuel; route only R1 rules to it. Rely on RBAC (`alert.notifications.receivers:*`) so prod automation SAs cannot edit that receiver ([RBAC — contact points](https://grafana.com/docs/grafana-cloud/observe-and-act/alert-and-measure-reliability/alerting/set-up/configure-rbac/)).

**Meets Ark 9?** **No** alone. Stops some “retarget paging” edits if RBAC is tight, but does not stop forging Loki heartbeats or editing/silencing rules from a privileged SA. Folders cannot scope notification resources.

**Costs:** **$0** (contact points are included; alerting is on Free and Pro — [key features](https://grafana.com/docs/grafana-cloud/cost-management-and-billing/understand-grafana-cloud-features/)).

**Trade-offs:** Still required *inside* Option A (R1 stack’s contact point only R1 can fire). Insufficient as the only control.

---

## Option D — Separate Grafana Cloud **organization** (second billing org)

**What:** New grafana.com org + stack; R1 entirely off the prod org’s IAM and billing.

**Meets Ark 9?** Yes (stronger than A for portal/org-admin blast radius).

**Costs:** Second org can sit on **Cloud Free** ($0) with its own 50 GB / 14-day logs, **or** Pro (**from $19 / month**) if you want paid retention/support on that org alone ([pricing](https://grafana.com/pricing/); Free = 1 stack / 14-day retention). Two bills, two portals, two SSO surfaces.

**Trade-offs:** Max separation; more Samuel toil (two logins, two invoices). Overkill if a second stack in the existing org is available at $0 incremental.

---

## Option E — Non-Grafana sink (external SIEM / webhook pager)

**What:** Relay ships to something the gateway has no credential for (e.g. separate vendor, or signed webhook to PagerDuty/email API with a secret only on the relay).

**Meets Ark 9?** Possible if the sink’s write credential never exists on gateway/prod-monitoring **and** alert routing cannot be edited with those tokens.

**Costs:** Vendor-dependent (often free tiers; else new spend). Not Grafana-priced — out of scope to quote without a chosen vendor. Conflicts with current design (“Grafana Cloud contact point” in `docs/tailscale-iac-yubikey-design.md`).

**Trade-offs:** Avoid unless Grafana stack split is blocked. More moving parts; leaves Grafana Cloud R1 design.

---

## Recommendation

**Choose Option A — separate R1 Grafana Cloud stack in the existing org**, with Option C’s dedicated contact point **on that stack**, and Option B’s least-privilege `logs:write` + optional IP allowlist **only as hardening on the R1 stack**.

| If Samuel’s org is… | Incremental $ | Action |
| --- | --- | --- |
| **Pro** (or contracted) with &lt; 3 stacks | **$0** platform; **~$0** usage at R1 volume under shared 50 GB | Prefer A; do not provision until Samuel says go |
| **Free** (already using the one stack) | **≥ $19 / month** to unlock a second stack (Pro) | Per Ark: **do not build spend** — hold R1 Loki isolation until Samuel accepts Pro or picks D on a Free org |
| Unwilling to add a stack | — | Do **not** ship gateway `logs:write` into the R1 trust path; Option B alone is **rejected** by Ark’s forgeability finding |

**Do not provision in this workstream.** Record the choice; #138 documents the design; live stack/token creation is a later, explicit Samuel-approved step.

**Tie to Ark (c):** Keep the per-poll `Create OAuth access token` mint as the deliberate canary **written only via the relay’s isolated path** into the R1 stack. Fix static stream liveness (item 8) on the relay; do not put those markers on a Loki the gateway can write.

---

## PR-ready section (paste into `docs/` under R1 / detection)

```markdown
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

**Recommendation.** Option A when a second stack fits the current plan at **$0** incremental (already Pro with a free slot). If the only way is paid upgrade, **do not spend** until Samuel explicitly accepts cost (Ark). Full write-up: Project store `internal/r1-heartbeat-isolation-options.md`.

**Also (Ark c).** Keep per-poll OAuth mint as canary on the relay pull path into the isolated stack; verify `Create OAuth access token` streams on first real run. Distinguishing dead Vector vs cut stream needs item-8 liveness plus optional Tailscale stream status API (`log_streaming:read`) if granted.
```

## Citations index

- Ark #138 @ `0c2d4e3` item 9, answer (c) — `/cursor/stores/self/ark-138-r1-review-0c2d4e3.md`
- [Grafana Cloud pricing](https://grafana.com/pricing/)
- [Plans and stack tiers](https://grafana.com/docs/grafana-cloud/platform/pricing-and-usage/stack-plans/)
- [Create / manage stacks](https://grafana.com/docs/grafana-cloud/platform/security-and-account-management/account-management/cloud-stacks/create-update-stacks/)
- [Stack architecture recommendations](https://grafana.com/docs/grafana-cloud/platform/security-and-account-management/account-management/cloud-stacks/stack-architecture-guidance/)
- [Key features (stack counts)](https://grafana.com/docs/grafana-cloud/cost-management-and-billing/understand-grafana-cloud-features/)
- [Logs pricing](https://grafana.com/docs/grafana-cloud/platform/pricing-and-usage/logs/)
- [Access policies + scopes](https://grafana.com/docs/grafana-cloud/platform/security-and-account-management/security-and-access/authentication-and-permissions/access-policies/)
- [LBAC (read-only)](https://grafana.com/docs/grafana-cloud/platform/security-and-account-management/security-and-access/authentication-and-permissions/access-policies/label-access-policies/)
- [IP range access policies](https://grafana.com/docs/grafana-cloud/platform/security-and-account-management/security-and-access/authentication-and-permissions/access-policies/ip-ranges-access-policies/)
- [Auth: service accounts vs access policies](https://grafana.com/docs/grafana-cloud/security-and-account-management/authentication-and-permissions/)
- [Alerting folder access (no notification scoping)](https://grafana.com/docs/grafana-cloud/observe-and-act/alert-and-measure-reliability/alerting/set-up/configure-rbac/access-folders/)
- [Alerting RBAC — contact points](https://grafana.com/docs/grafana-cloud/observe-and-act/alert-and-measure-reliability/alerting/set-up/configure-rbac/)
