# Connect your own OpenClaw Gateway

**Arc Forge product and engineering design · 19 November 2026 · proposed, not shipped**

The customer signs in to one Agents page. Their home Gateway appears beside their cloud Gateway. They can open either one from outside their network. If they later want managed hosting, they click **Migrate**, then **Use included box & migrate** or **Pay & migrate**. They do not handle a file. Arc Forge manages the new box, never the original hardware.

```text
Agents → Connect existing Gateway → pair on the customer's box → Self-hosted card
                                                               ├─ Open → Cloudflare Access → existing Gateway
                                                               └─ Migrate → confirm funding → new managed Gateway
Agents → Import from file ──────────────────────────────────────────────────┘
```

The last two paths share a destination importer. Only the connected path can ask the source to send a backup. Neither needs remote shell access.

## 1. What the customer sees

| Action | What happens | What does not happen |
|---|---|---|
| Connect existing Gateway | Confirm this machine and this account. See a Self-hosted card. | No purchase, state copy, backup schedule, support grant, or change to existing agents. |
| Enable protected access | Add a private browser route to the existing Gateway. | No public port, change of service manager, or replacement of the customer's sign-in by default. |
| Open | Open the protected address in a new tab. Reuse the Arc Forge identity session when policy permits. | Console cookies, Gateway passwords and permanent tokens never travel in the launch link. |
| Migrate | Run a fresh local compatibility check. Show the managed plan, full price, renewal, data scope and expected interruption. | No archive leaves the machine. No charge. A failed check leaves Open available. |
| Use included box & migrate / Pay & migrate | Confirm the funding source and one transfer to one new managed box. Show progress on Agents. | No upload dialog, second pairing, pasted prompt, existing-box picker, or overwrite. |
| Disconnect | Remove the Arc Forge pairing and route. Keep the Gateway, its data and its original local access. | Does not cancel a managed subscription or erase a completed import. |

Show actions by capability, not by label. A native managed card keeps its existing management menu. A self-hosted card shows its name, **Self-hosted**, last contact, protected access state, and migration availability. Do not show “No backup yet,” update actions or support-shell controls. Use “Last contact 12 min ago,” not “Gateway healthy.” The server observed contact; it did not inspect the host. A stored bookmark, if retained, is a third kind: **Link only**. Never upgrade one to Connected from its URL.

## 2. Pair once, on the actual box

1. A signed-in account Owner selects **Connect existing Gateway**. The console starts a short-lived pairing request. It shows the account name and setup directions for a supported local helper.
2. The customer runs a signed, versioned connector locally as the Gateway service user. It selects the existing Gateway through a supported local interface. It checks the service identity, version, listener and authenticated local readiness. Never ask the platform to probe an address entered in a form.
3. The connector generates a key outside OpenClaw's archived state. It proves possession against a fresh challenge. The local screen and the console display a matching confirmation and the target account. Both sides confirm before the request expires. A short display code alone cannot bind a box. Limit attempts, consume the request once, and reject replay.
4. The server rechecks the Owner role and binds the connector key to one account and one external box ID. A human-readable agent name, host address or local agent ID is not this ID. Pairing proves control of a connector with local Gateway access. It does not certify the hardware, software or legal ownership.
5. The connector reports only bounded capability results: supported access mode, supported backup format, migration eligibility or a reason, software version and time. No chat, config contents, key values or backup leaves the box. Offer optional browser access now. Leave **Migrate** ready to recheck later, even when no tunnel is enabled.

Start with one tested Linux service profile. Publish the exact supported versions and runtime before enabling the option. Do not alter arbitrary Docker, desktop or multi-Gateway installations to make them fit. If only export is unsupported, keep the usable access feature. Reinstall with a lost key requires a new local confirmation and Owner approval; revoke the old identity. Never silently move a live pairing to a new account.

## 3. Protected browser access

Use the existing customer identity provider and Cloudflare Access pattern, not a new Arc Forge password. Give each external box a generated hostname, its own Access application audience and its own outbound Cloudflare Tunnel credential. Provision from reviewed platform code. The box never receives a Cloudflare account token. Use an isolated hostname domain for customer-controlled content; do not share parent-domain console or identity cookies. Verify isolation before choosing the production domain.

**Order matters:** install deny-by-default Access policy → authorize named box users → configure only the approved local Gateway origin → establish outbound tunnel → verify the protected route → enable **Open**. Route configuration grants no private-network routing, SSH, or fleet reach. Use an exact public origin and a fixed local HTTP/WebSocket target. Do not publish a general reverse proxy. A customer host is untrusted even after pairing.

Default to **Access in front of existing Gateway authentication**. This can require a second local sign-in. Offer seamless sign-in only on tested configurations where a trusted proxy validates the signed assertion for this app and maps it to the right local user and scope. Do not trust a header by itself. Do not silently change global Gateway auth, weaken LAN access, or break existing clients. If a small reversible config change is necessary, preview it, get local consent, preserve the old configuration and test existing access before declaring success. The Arc Forge route does not secure any pre-existing public address owned by the customer.

Recheck access on direct launch, not just on the card list. The edge must deny an unassigned user who knows the URL. Revocation must cover existing browser/WebSocket sessions, not just the next page load. Define and measure a maximum revocation delay; propose 60 seconds. Use a short, renewable access lease or an edge-enforced connection cutoff if Access alone cannot meet it. Do not advertise immediate revocation without proof. Disconnect disables the edge route even if the host is offline or refuses cleanup.

## 4. Who owns which fact

| Owner | Authoritative facts or operations |
|---|---|
| Account directory / console Worker | Current account roles and per-box assignment; authorize every read and mutation. Owner pairs, enables access, disconnects and buys. Admins cannot buy. Assigned users can Open only at the granted local scope. No implied support access. |
| External-box registry in the console database | External ID, account ID, display name, connector public key and generation, last contact, capability report and timestamp, revocation state. Unique active key binding. Keep it separate from managed inventory. |
| Customer connector | Local pairing key and local consent, Gateway adapter, optional tunnel, and fixed preflight/export/handoff operations. Poll outbound with backoff. No agent prompt execution, arbitrary commands, paths, URLs or remote terminal. |
| Edge provisioning worker | Exact external box → app, hostname, audience, tunnel and policy. Scoped provider credentials stay off the guest. Remove or deny the route before cleaning up resources. |
| Existing checkout and order service | Account grant or subscription allowance, class, price, payer if applicable, verified funding, unique order, destination reservation and billing disposition. Browser redirects do not prove payment. |
| Migration worker and existing importer | One migration ID linked to one authorized order, source key generation and new target; stage, verify, restore, test, switch or recover. A source report alone cannot mark a target ready. |

Return a common **read-only** Agents card projection over both inventories. Use a typed ID and an explicit capability list. Keep mutations separate. Every managed operation must reject external IDs, including direct requests. Connector credentials cannot list an account, read other boxes, purchase hosting, fetch stored backups or claim fleet jobs. Rotate or revoke a single credential without affecting other boxes.

Suggested contract: Owner begins/confirms pairing; connector signs a challenge and posts its bounded report; Owner enables/disables the route; Owner requests a migration quote; the Owner confirms a slot or purchase for a bound order; connector claims only a signed operation for its own box; importer reports the result against the reserved target. Bind grants to purpose, account, source key, destination, order, expiry and nonce. Separate pairing identity, tunnel identity and transfer grant. The tunnel is for humans, not migration transport.

## 5. Managed migration: two customer actions

**Click 1 — Migrate.** The connector runs a fresh stock backup dry run and local readiness checks. V0 admits one agent, all included state under the supported state directory, and a stock archive within the existing 5 GB upload limit. Check free space, version compatibility, adapter availability, active work and whether every external channel or automation can be paused and resumed safely. Report estimates and reasons, not file contents. Multi-agent or unsupported layouts can stay connected; never pick one agent silently. If a provider requires manual re-pairing, disclose it before purchase. Do not offer the automatic move when a required dependency cannot be brought over safely.

**Click 2 — Confirm.** If a matching slot or grant is available, show **Use included box & migrate**, the class, grant term and $0 due. Otherwise show **Pay & migrate** on the existing quick purchase page. Never switch from included to paid without fresh consent. Name the source, new plan, total due now, recurring price, expected downtime, what travels, and failure/refund terms. Explain that sessions, workspace and user-entered credentials can travel. Confirmation authorizes one export and the bounded pause/switch needed for that move. No previous connection or tunnel consent substitutes for this authorization. Bank-required confirmation may still occur.

After a verified payment or a valid slot reservation, the browser may close. The server drives these steps:

1. Claim the order exactly once. Recheck current authority, pairing generation, input limits and destination ownership at each consequential step. Provision a **new reserved host**. Keep it inaccessible through list, hostname, direct APIs and jobs until ready. Never substitute an existing box.
2. Reconcile active source work and block new writes for the final snapshot. For V0, prefer a short, disclosed maintenance window to an unreliable live copy. Leave the source installed. If the source cannot be quiesced through a tested local adapter, stop. No remote stop command or root login.
3. The connector invokes stock backup create/verify locally. It transfers the archive over TLS with expiring, write-only multipart permission for one object. Bind size and digest, enforce limits, and resume interrupted parts under the same job. The customer never handles the file. Use the existing temporary transfer store and importer; keep manual file import as a separate entry point. The new source adapter must not rely on the older manual path's archive-before-payment assumption.
4. Verify the object at intake. Treat every archive as hostile. Enforce expanded size, member count and safe extraction boundaries. Restore in an isolated target with no production credentials or external channel access. Do not execute imported plugins, skills, startup hooks or schedules during verification. Impose the managed policy and fresh box keys before the first functional check. Exclude source pairing/tunnel credentials; never copy the source's management trust. Verify the original agent ID, expected state and a working Gateway RPC.
5. Switch external channels and schedules only after the destination passes, using a tested handoff for each supported integration. Prefer provider-side fencing (a mechanism which invalidates the previous consumer). A root-controlled source can copy credentials or restart itself; its promise to stop is not a fence. If exclusive handoff cannot be verified, keep destination integrations disabled and report the exact recovery action. Never silently enable two responders.
6. Publish the managed card and **Open** after sign-in and readiness checks. Show which integrations are active and which need attention. Mark the source **Moved to [new box]**; keep it distinct and never erase it. Do not repoint the old hostname to a new machine without explicit policy. Offer Disconnect. Expire the transfer grant and remove temporary files according to the retention policy.

**State retained after every step:** `preflight → confirm funding → authorized → target reserved → source paused → transferring → verifying → switching → ready`. Exceptions: `waiting for source`, `action required`, `cancelled`, `failed/refund pending`. Keep the real stage and last safe checkpoint when paused; never infer success from a timeout. Use one active move per source, one target per order, and idempotency keys for payment, provisioning, upload completion and switch. Ignore stale or duplicate events. A checkout retry shows the existing order instead of starting another charge.

### Account box allowances (proposed)

Use the same order check for Create, Import to new box, and Migrate. Pairing customer hardware uses no managed slot. Reuse the fixed slots in [grant work #1575](https://github.com/arcforgelabs/platform/issues/1575); its local validation has no live provisioning caller yet. An operator grant needs no Stripe customer, coupon, invoice or checkout. An operator grant to build a box does not authorize export from a customer's existing Gateway.

A plan or operator grant names the account, exact box class, quantity, start/end dates and source reference. Define the limit as concurrent managed boxes, not a monthly creation counter. A subscription slot is occupied until confirmed deprovisioning, not while the VM is merely online. A one-use grant authorizes one named destination, not a reusable subscription slot. State how long hosting is covered. Block new allocations on expiry or downgrade; flag existing excess for review and notice. Never delete boxes or convert them to paid orders automatically.

In the existing order database, reserve one eligible slot and bind it to the order in one atomic transaction before any provider write. Count both reserved and occupied slots. A confirmed build assigns the slot to the destination. A retry reuses the same order, slot and destination. After cancellation or failure, release an unused reservation only after checking no billable VM remains. If the outcome is unknown, hold and reconcile. Recover paid orders through the payment path; do not issue a cash refund for a slot.

Stripe can report subscription access. Map the active product and purchased quantity to a class limit; reconcile subscription changes from the billing owner. Arc Forge owns actual reservations. Do not increment grants on each webhook delivery. Metronome can price measured usage or contracts; neither an invoice credit balance nor delayed usage events should admit a build. No new billing vendor is needed for this gate.

## 6. Failure rules

| Event | Required result |
|---|---|
| Source offline or incompatible before payment | No charge or copy. Say what failed, when it was checked and how to retry. |
| Customer leaves checkout | No export or interruption. Expire the reservation or quote. |
| Payment confirmed; source disappears | Show the paid order and retry deadline. Retry the same order. Offer cancellation/refund before cutover; do not bill indefinitely for an unusable host. |
| Upload or restore fails before switch | Keep the target hidden. Resume the original source if it was paused and the destination never became active. Invalidate incomplete transfer grants and clean up staged bytes. |
| Switch result unknown after a crash | Stop automatic restarts. Reconcile which side owns each channel before enabling either. Show **Action required**, not **Ready**. Do not silently roll a live conversation back to an older snapshot. |
| Membership lost, box disconnected or consent revoked during transfer | Deny new actions, invalidate grants, block activation and reconcile the order and its funding source. If cutover already completed, treat the managed box and subscription separately. |
| Customer wants to undo a completed move | Never restore an old source over newer managed data. Offer a separately authorized managed export or recovery process. |

Arc Forge supports its pairing, login route, purchase and migration job. The customer maintains the self-hosted OS, Gateway, plugins and network. Support can see the order, stage, timestamps and reason codes, not the archive or shell. A failed paid move needs a named billing owner and a resolution deadline. Proposed pilot terms: allow a 24-hour retry window, then offer a refund and stop renewal if service was not delivered. Ratify billing terms before taking money.

## 7. Privacy and operations

Do not send backups through chat, models, application logs or analytics. Encrypt temporary storage, deny listing and use separate scoped identities for object write and import read. Revoke upload access on cancel; remove staged data at completion. Use the existing design's two-day expiry as a backstop and its one-day limit for unfinished uploads. Check deletion after expiry. Protect temporary source files and destination staging as carefully as offsite copies. The connector never needs the owner's platform password or a fleet credential.

Audit pairing, revocation, edge-policy changes, purchase consent, payment, transfer stage, cutover and cleanup by opaque identifiers. Record state transitions, byte counts and reason codes, not tokens, filenames, chat contents or key values. Limit claims and bytes per box/account. Alert on stuck paid moves, conflicting handoffs, failed revocations and missed cleanup. Use separate feature flags for pairing, browser access and paid migration. Turning purchases off must not abandon paid jobs or disable already working local Gateways.

## 8. Existing work and build order

Reviewed Platform `6b577964`. These are source and tracker findings, not deployment proof:

- Reuse the [Agents card](https://github.com/arcforgelabs/platform/blob/6b577964/ui/src/features/claws/claw-card.tsx), [live account authorization](https://github.com/arcforgelabs/platform/blob/6b577964/ui/worker/authz.ts) and [customer sign-in model](https://github.com/arcforgelabs/platform/blob/6b577964/docs/handover/sign-in-and-v0-tests.md). Do not apply a managed-box role to a self-hosted machine.
- Reuse the [backup design](https://github.com/arcforgelabs/platform/blob/6b577964/docs/plans/agent-backup-import.md), [stock import PR #1522](https://github.com/arcforgelabs/platform/pull/1522) and [Agents entry PR #1566](https://github.com/arcforgelabs/platform/pull/1566). Both PRs merged. The importer restores whole agent state, not selected chats. User-entered keys may travel; plugin contents depend on the stock version. Do not assume an archive contains data only.
- [Deploy #1552](https://github.com/arcforgelabs/platform/issues/1552#issuecomment-6977422495) records the installed runner, disabled console import, local-only new-host work and missing end-to-end proof. [Storage PR #1567](https://github.com/arcforgelabs/platform/pull/1567) is open. Preserve the local work before changing it. Do not treat a merged UI or an installed runner as live import.

| Slice | Build | Release evidence |
|---|---|---|
| 1. Pair and list | Registry, connector identity, capability checks, revocation, mixed Agents cards. | Pair an existing synthetic Gateway behind NAT. Refuse expired/replayed pairing and cross-account claims. No archive, new public route, fleet identity or managed control. |
| 2. Protected Open | One isolated hostname, tunnel and Access app per opted-in box. | From outside the LAN, open both a managed and self-hosted Gateway with the intended identity. Prove chat WebSocket, direct URL denial for a second tenant, removal of an active user's access, and unchanged local access. |
| 3. Import foundation | Finish #1552: destination reservation, hidden target, storage, migration/binding and runner proof. | Restore a real synthetic stock archive from another machine to a new empty target. Prove different source paths, retained agent identity, clean credentials, cleanup and post-restore RPC. |
| 4. Two-click move | Connector-origin transfer, checkout binding, safe pause/switch, order recovery and refund. | Test-mode checkout from a paired source. Close the browser. Recover from interrupted transfer and duplicate payment events. See one order, one target, one responding agent, preserved history, and no customer file handling. |

Use two synthetic accounts, distinct identities, one real supported Gateway behind NAT, and disposable managed targets. Include denial tests with valid IDs from the wrong account, oversized or incompatible archives, stale pairings, repeated callbacks, offline source and restart during switch. Prove the managed target cannot be reached while reserved. Measure both time without service and time to revoke real sessions. No personal archive, production charge or customer hardware is necessary for acceptance.

**Release decision:** Prove the included path with no Stripe call. Race a Create and a Migrate for the last slot; exactly one may build. Reject a wrong-class or expired grant. Replay a successful order without consuming a second slot.

 Pairing and protected Open can ship without paid migration. Do not sell the move until the test-mode flow passes, billing recovery terms are approved, and at least one supported source profile can complete a safe cutover without a third customer step.
