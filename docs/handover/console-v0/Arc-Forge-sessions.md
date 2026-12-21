# Arc Forge console V0 • 21 December 2026

All six sessions can start. Read [contract revision 1](CONTRACTS.md) and the [shared examples](examples.ts). Copy one section into each session. Implementation starts on current main. Live changes stay with the release operator.

Baseline — dd722eae6f7155448a59f5cab7f19588fc92f4b8

Scope — These interfaces let teams build independently. They do not activate new permissions, approve payments or deploy a release.

Before enabling — Verify the native role mapping, shared desktop permissions and billing cutover. Deny unsupported operations.

Access · #2391 — actorId, accountId, grantRevision, capabilities, expiresAt. Deny an unknown capability. Recheck the revision on claim and apply.

Gateways · #2390 — computerId, gatewayId, generation, agentId, upstreamAgentId, nodeId when paired. Reject stale generations and ambiguous targets.

Signals · #2389 — target, healthRevision, sequence, observedAt, state, allowedActions, reason, expiresAt, incidentId. An expired signal cannot authorise a write.

Customize · #2398 — target, expectedRevision, operationId, appliedRevision. Reject a stale edit and return the latest safe revision.

Billing · #2380 — accountId, orderId, quoteRevision, currency, amountMinor, validUntil, paymentState. One verified order can fulfil once.

Account · #2396 — accountId, recipientId, eventId, category, channel, preferenceRevision. Suppress duplicates and recheck access before delivery.

## 1 · Access

Implement session 1 · Access for Arc Forge console V0 in arcforgelabs/platform. Work from the latest origin/main in an isolated worktree on codex/v0-access. Use the planning commit only for reference.

Read contract revision 1 at https://github.com/arcforgelabs/platform/blob/dd722eae6f7155448a59f5cab7f19588fc92f4b8/docs/handover/console-v0/CONTRACTS.md
https://github.com/arcforgelabs/platform/blob/dd722eae6f7155448a59f5cab7f19588fc92f4b8/docs/handover/console-v0/contracts.ts
https://github.com/arcforgelabs/platform/blob/dd722eae6f7155448a59f5cab7f19588fc92f4b8/docs/handover/console-v0/examples.ts

Own Access, Assignment. File boundary — ui/worker/authz.ts, ui/worker/pg/, team membership, computer grants and the Members screen.

First PR — Map legacy grants into a read-only comparison. Publish the scoped query adapter and a migration allocation list. Preserve unsupported role denials.

Arc Forge V0 · Access

Own the database boundary, directory grants and People membership.

Map the existing role checks. Test two organisations, two agents on one host and a user with no computers.

Move scoped reads behind the data layer. Compare D1 and Postgres results, test row policies and restore an R2 backup before cutover.

Publish the grant revision and capability checks for a user, account, agent and gateway generation. Revoke cached rights immediately.

Only this session assigns migration numbers and updates shared policy files. Other teams supply table definitions and denial tests.

A removed user gets no rows, totals, links or live streams. Restore and rollback have recorded results.

Work only in this scope. Flag missing contracts before changing shared files. Use required proof only. Submit a focused PR for review. Record evidence in each issue. Leave live changes to the release owner.

https://github.com/arcforgelabs/platform/issues/1909

https://github.com/arcforgelabs/platform/issues/2391

Members — Load verified members, invitations and current grants. Protect the owner and deny self-escalation. — Map Admin, Operator, Viewer and Guest to approved capabilities. Save All or Restricted with a revision. Allow zero agents.

#1909 · Cutover — Require the checked query layer in CI. Test a query with the account filter omitted. Compare reads, pause writes, reconcile counts and switch to Sydney Postgres. Keep D1 read-only. Prove an R2 restore and reconcile new writes before any rollback.

Contract summary — actorId, accountId, grantRevision, capabilities, expiresAt. Deny an unknown capability. Recheck the revision on claim and apply.
https://github.com/arcforgelabs/platform/issues/2399

Use local adapters against the shared examples until producers land. Never ship fixture data. The release lead coordinates shared routing, generated bundles and deployment. Access allocates schema migrations. Record the PR, contract revision, evidence and remaining gaps on your issue. No live changes.

## 2 · Gateways

Implement session 2 · Gateways for Arc Forge console V0 in arcforgelabs/platform. Work from the latest origin/main in an isolated worktree on codex/v0-gateways. Use the planning commit only for reference.

Read contract revision 1 at https://github.com/arcforgelabs/platform/blob/dd722eae6f7155448a59f5cab7f19588fc92f4b8/docs/handover/console-v0/CONTRACTS.md
https://github.com/arcforgelabs/platform/blob/dd722eae6f7155448a59f5cab7f19588fc92f4b8/docs/handover/console-v0/contracts.ts
https://github.com/arcforgelabs/platform/blob/dd722eae6f7155448a59f5cab7f19588fc92f4b8/docs/handover/console-v0/examples.ts

Own Inventory, Target, CreateRequest, Fulfilment. File boundary — Home, agent cards, Systems, provisioning, pairing and Desktop. Keep build jobs separate from Stripe handlers.

First PR — Resolve the two siblings in examples.ts by exact upstream ID. Make the inventory adapter return only visible agents. Add the job state machine next.

Arc Forge V0 · Gateways

Own runtime discovery, Create agent, Systems and Desktop.

Discover upstream agent IDs in read-only mode. Match legacy gateways and isolate ambiguous matches.

Build the job state machine and agent picker against sample contracts in tests. Then wire provider jobs, pairing and desktop sessions.

Publish stable account, computer, gateway generation and agent IDs. Consume approved quotes from Billing and grants from Access.

Own job execution. Billing owns payment events. Signals owns the health decision. Keep the runtime adapter separate from Customize.

Opening a sibling selects its exact agent. Retries create one computer. Revocation closes the stream.

Work only in this scope. Flag missing contracts before changing shared files. Use required proof only. Submit a focused PR for review. Record evidence in each issue. Leave live changes to the release owner.

https://github.com/arcforgelabs/platform/issues/2390

https://github.com/arcforgelabs/platform/issues/814

https://github.com/arcforgelabs/platform/issues/2372

Home — Read the signed-in user’s permitted inventory. — Save the last agent per account and user. Clear it on revocation and show Create agent when appropriate.

Agents — Join agents by gateway generation and upstream ID. — Resolve Open and Copy on the server. Show only permitted peers and keep stale edits locked.

Create agent — Request a priced quote for a new gateway by default. Offer an existing gateway after a capacity check. — Recheck grants, price and capacity. Reserve one order key. Reconcile provider results before retry, resize or destruction.

Systems — List permitted hosts and paired nodes. Join measured CPU, storage and memory by gateway generation. — Filter before search and counts. Show gaps when samples expire and list authorised agents sharing the desktop.

Desktop — Authorise the exact host or paired node. Open a view session with a short-lived ticket. — Require a separate control lease and audio permission. End input on disconnect, grant loss or lease expiry. Keep scaling and fullscreen local.

Backups — Read verified backup jobs for the computer, including retention and last success. — Explain the scope of a shared backup. Keep automatic customer restore out of V0.

#814 · Lifecycle — Persist provider operation IDs and reconcile unknown outcomes before retrying. Test purchase, resize and cancellation against the same owner. Require a separate reviewed removal path.

Contract summary — computerId, gatewayId, generation, agentId, upstreamAgentId, nodeId when paired. Reject stale generations and ambiguous targets.
https://github.com/arcforgelabs/platform/issues/2399

Use local adapters against the shared examples until producers land. Never ship fixture data. The release lead coordinates shared routing, generated bundles and deployment. Access allocates schema migrations. Record the PR, contract revision, evidence and remaining gaps on your issue. No live changes.

## 3 · Signals

Implement session 3 · Signals for Arc Forge console V0 in arcforgelabs/platform. Work from the latest origin/main in an isolated worktree on codex/v0-signals. Use the planning commit only for reference.

Read contract revision 1 at https://github.com/arcforgelabs/platform/blob/dd722eae6f7155448a59f5cab7f19588fc92f4b8/docs/handover/console-v0/CONTRACTS.md
https://github.com/arcforgelabs/platform/blob/dd722eae6f7155448a59f5cab7f19588fc92f4b8/docs/handover/console-v0/contracts.ts
https://github.com/arcforgelabs/platform/blob/dd722eae6f7155448a59f5cab7f19588fc92f4b8/docs/handover/console-v0/examples.ts

Own Health. File boundary — ui/worker/connector/health.ts, health decisions, incident records, Inbox, customer-safe monitoring and Grafana correlation.

First PR — Implement a pure decision function against healthy, stale and previousGeneration. Publish the reason, expiry and action set before connecting collectors.

Arc Forge V0 · Signals

Own health, the Inbox and the decision to allow a write.

Replay missing reports, failed probes, upgrades and recovery. Separate a missing sample from a failed probe.

Compare Alloy and connector evidence in shadow mode. Store incidents and per-user receipts. Add server checks at submission and execution.

Publish the affected IDs, observation time, state, allowed actions, reason and expiry. Accept scoped events from the other sessions.

Own customer-safe incident wording and the Grafana handoff. Account owns delivery preferences and email.

One shared outage yields one scoped incident. Dismissing it cannot restore access. Expired decisions stop queued work.

Work only in this scope. Flag missing contracts before changing shared files. Use required proof only. Submit a focused PR for review. Record evidence in each issue. Leave live changes to the release owner.

https://github.com/arcforgelabs/platform/issues/2389

https://github.com/arcforgelabs/platform/issues/2393

Inbox — Store one incident per affected resource and cause. Save read and dismissal state per recipient. — Refresh the affected view from the live decision. Keep staff diagnostics out of customer messages.

Write locks — Check membership, gateway generation, maintenance and report age before enqueue. — Recheck on claim and immediately before applying a change. Reject expired decisions, including from stale tabs.

Monitoring — Correlate Alloy samples and signed reports by gateway generation and time. — Run Grafana rules in shadow mode. Deduplicate alerts and expose a safe reference for staff investigation.

Contract summary — target, healthRevision, sequence, observedAt, state, allowedActions, reason, expiresAt, incidentId. An expired signal cannot authorise a write.
https://github.com/arcforgelabs/platform/issues/2399

Use local adapters against the shared examples until producers land. Never ship fixture data. The release lead coordinates shared routing, generated bundles and deployment. Access allocates schema migrations. Record the PR, contract revision, evidence and remaining gaps on your issue. No live changes.

## 4 · Customize

Implement session 4 · Customize for Arc Forge console V0 in arcforgelabs/platform. Work from the latest origin/main in an isolated worktree on codex/v0-customize. Use the planning commit only for reference.

Read contract revision 1 at https://github.com/arcforgelabs/platform/blob/dd722eae6f7155448a59f5cab7f19588fc92f4b8/docs/handover/console-v0/CONTRACTS.md
https://github.com/arcforgelabs/platform/blob/dd722eae6f7155448a59f5cab7f19588fc92f4b8/docs/handover/console-v0/contracts.ts
https://github.com/arcforgelabs/platform/blob/dd722eae6f7155448a59f5cab7f19588fc92f4b8/docs/handover/console-v0/examples.ts

Own Change, Applied. File boundary — Customize pages, plugin and skill adapters, profile settings and draft publication. Keep shared connector transport changes with the integration owner.

First PR — Read host plugins and agent skills separately. Bind a draft to writer and its revision. Keep unsupported actions disabled.

Arc Forge V0 · Customize

Own the connector inventory, settings, drafts and publishing.

Check which OpenClaw reads the installed connector supports. Record missing capabilities and scope each setting.

Read gateway plugins and agent skills separately. Add revision checks, safe drafts, approval, publish and read-back.

Consume target IDs from Gateways, capabilities from Access and fresh write decisions from Signals. Return the applied revision.

Own plugin and skill adapters. Leave automatic connector repair to V1. Never use a browser mock as authority.

A stale edit fails. A sibling keeps its own settings. A shared change shows who it affects before approval.

Work only in this scope. Flag missing contracts before changing shared files. Use required proof only. Submit a focused PR for review. Record evidence in each issue. Leave live changes to the release owner.

https://github.com/arcforgelabs/platform/issues/2385

https://github.com/arcforgelabs/platform/issues/2398

Profile and import — Validate the profile schema, size, media type and target. — Preview the import, remove secrets from exports and require consent before using a provider.

Plugins and Skills — Read the signed gateway inventory and each agent’s skill list. — Check capability and revision. Apply changes to the right scope and fetch the result again.

Agent settings — Read inherited defaults and agent overrides separately. — Save the smallest change against the current revision. Show conflicts and reload the server value.

Workshop and Templates — Store versioned drafts and allow local work offline. — Check imports and dependencies. Show a diff, confirm the target, publish once and retain the previous version.

Contract summary — target, expectedRevision, operationId, appliedRevision. Reject a stale edit and return the latest safe revision.
https://github.com/arcforgelabs/platform/issues/2399

Use local adapters against the shared examples until producers land. Never ship fixture data. The release lead coordinates shared routing, generated bundles and deployment. Access allocates schema migrations. Record the PR, contract revision, evidence and remaining gaps on your issue. No live changes.

## 5 · Billing

Implement session 5 · Billing for Arc Forge console V0 in arcforgelabs/platform. Work from the latest origin/main in an isolated worktree on codex/v0-billing. Use the planning commit only for reference.

Read contract revision 1 at https://github.com/arcforgelabs/platform/blob/dd722eae6f7155448a59f5cab7f19588fc92f4b8/docs/handover/console-v0/CONTRACTS.md
https://github.com/arcforgelabs/platform/blob/dd722eae6f7155448a59f5cab7f19588fc92f4b8/docs/handover/console-v0/contracts.ts
https://github.com/arcforgelabs/platform/blob/dd722eae6f7155448a59f5cab7f19588fc92f4b8/docs/handover/console-v0/examples.ts

Own Quote, Payment, Usage. File boundary — ui/worker/checkout.ts, billing and spend routes, usage screens, invoices and payment events.

First PR — Reconcile one organisation in read-only mode. Expose the quote and verified payment adapter. Send Gateways one order even on replay.

Arc Forge V0 · Billing

Own the organisation ledger, pricing, Stripe and usage.

Map each existing Stripe record to an organisation. Flag unknown ownership. Build read-only totals before moving subscriptions.

Return an expiring price quote. Deduplicate payment events, reconcile parallel calculations and test one migration in a sandbox.

Send Gateways a verified order ID, quote revision and fulfilment state. Consume measured usage and durable job outcomes.

Only Billing writes Stripe state. #814 belongs to Gateways after payment. Keep existing collection in place until cutover is verified.

One account receives one reconciled invoice. Replayed events and migration retries charge once.

Work only in this scope. Flag missing contracts before changing shared files. Use required proof only. Submit a focused PR for review. Record evidence in each issue. Leave live changes to the release owner.

https://github.com/arcforgelabs/platform/issues/2380

https://github.com/arcforgelabs/platform/issues/2395

Overview and Usage — Aggregate actual daily token and computer costs separately. Keep backup charges distinct. — Offer 7, 30, 90 days and paged lifetime. Preserve currency, timezone, pending corrections and gaps.

Billing — Resolve a verified customer per organisation. Load the credit balance, hosted payment actions and owned invoices. — Test paid-through dates and credits. End the old collection period before new collection begins. Stop on any overlap or uncertain payment.

#2380 · Migration — Dry-run the customer mapping and compare the next invoices. Preserve credits and the paid-through date. Pilot one verified organisation. Quarantine mismatches. Reconcile in-flight invoices before resuming either collector.

Contract summary — accountId, orderId, quoteRevision, currency, amountMinor, validUntil, paymentState. One verified order can fulfil once.
https://github.com/arcforgelabs/platform/issues/2399

Use local adapters against the shared examples until producers land. Never ship fixture data. The release lead coordinates shared routing, generated bundles and deployment. Access allocates schema migrations. Record the PR, contract revision, evidence and remaining gaps on your issue. No live changes.

## 6 · Account

Implement session 6 · Account for Arc Forge console V0 in arcforgelabs/platform. Work from the latest origin/main in an isolated worktree on codex/v0-account. Use the planning commit only for reference.

Read contract revision 1 at https://github.com/arcforgelabs/platform/blob/dd722eae6f7155448a59f5cab7f19588fc92f4b8/docs/handover/console-v0/CONTRACTS.md
https://github.com/arcforgelabs/platform/blob/dd722eae6f7155448a59f5cab7f19588fc92f4b8/docs/handover/console-v0/contracts.ts
https://github.com/arcforgelabs/platform/blob/dd722eae6f7155448a59f5cab7f19588fc92f4b8/docs/handover/console-v0/examples.ts

Own Preference, Delivery. File boundary — Activity only within People, Settings, customer ticket behaviour, consent UI and notification delivery. Access owns membership and Signals owns Inbox receipts.

First PR — Separate the audit feed from scoped activity. Resolve authorised recipients and enforce delivery deduplication. Keep #2056 with its current owner.

Arc Forge V0 · Account

Own customer settings, Activity, Support and notification delivery.

List supported identity and ticket operations. Keep unavailable actions hidden. Separate audit records from session history.

Build scoped session reads, secure account actions, existing support consent controls, ticket handling and the delivery queue.

Use Access for grants, Signals for incident IDs, Billing for plan details and Gateways for the exact agent target.

Own Activity and account pages. Access owns member editing. Consume the existing support lane and Chatwoot service through the Worker.

A revoked member cannot read history or receive delayed mail. Support access ends on expiry or revocation.

Work only in this scope. Flag missing contracts before changing shared files. Use required proof only. Submit a focused PR for review. Record evidence in each issue. Leave live changes to the release owner.

https://github.com/arcforgelabs/platform/issues/2392

https://github.com/arcforgelabs/platform/issues/2396

https://github.com/arcforgelabs/platform/issues/2397

https://github.com/arcforgelabs/platform/issues/2431

Activity — Read scoped OpenClaw session events with stable cursors. — Redact private content. Apply person, date and agent filters before totals, charts and presence.

Support — Connect the request list and replies to the ticket API. Keep Chatwoot behind the Worker. — Reuse stable message IDs and prevent duplicate sends. Quarantine uploads until scanned and recheck access before download.

General and Account — Read the verified profile, organisation ID and plan. Gate billing links by financial authority. — Reject stale organisation renames. Refresh navigation after save. Keep theme and sidebar preferences local.

Security — Read Keycloak capabilities and current sessions. Send sensitive actions through fresh verification. — Bind callbacks to the user. Protect the last login method. Confirm sign-out, display live grant status and use existing revocation controls.

Preferences — Persist preferences by account, recipient, category and channel with a revision. — Queue one delivery per recipient and event. Recheck grants and destination before sending. Suppress bounces and isolate mandatory notices.

Reef owns #2278 Chatwoot sync, diagnostic and SSH enforcement, and live Reef verification. Staff keep stock Chatwoot. Consume #1534 controls only. No parallel bridge or grant implementation.

Contract summary — accountId, recipientId, eventId, category, channel, preferenceRevision. Suppress duplicates and recheck access before delivery.
https://github.com/arcforgelabs/platform/issues/2399

Use local adapters against the shared examples until producers land. Never ship fixture data. The release lead coordinates shared routing, generated bundles and deployment. Access allocates schema migrations. Record the PR, contract revision, evidence and remaining gaps on your issue. No live changes.

Keep the /support design from 917c11eb. Place Support above Usage. Preserve the collapsible sidecar with hover and pin, search, All/Open/Resolved, conversation and composer. Use current main including #2414. Move the working consent controls from ticket.tsx into the thread. Use real data.

Own customer ticket API behaviour (#2397) and optional agent selection. Remove Short title for customers (#2431). Use the Platform utility model on minimal redacted first-message text. Save once with a safe fallback on timeout or failure. Preserve supplied API titles. Never let title generation trigger a reply, consent or access.

Before editing ui/worker/routes/tickets.ts, ui/worker/support-tickets.ts or ui/src/lib/support-api.ts, confirm the shared contract with Reef. Until then, work on customer components using existing APIs. Keep one Console ticket ID and numeric message IDs. Keep provider mapping behind the Worker.

Proposed handoff for Reef review — bind each retry key to the actor, ticket and payload. Reuse the accepted message ID on replay. Use opaque cursors with stable time and ID sorting. Map open and waiting to Open and closed to Resolved. Reject conflicting state revisions and refresh. Emit one durable public-reply event per accepted public message. Exclude private notes, consent and sync echoes.

https://github.com/arcforgelabs/platform/issues/2431

## Release lead

The previous activation attempt ended with SSH exit 255. Recheck live state and the gateway journal before any retry.

Owner — Release operator only. Check current main and verify the exact source, provider prerequisites and installed state before choosing a release.

Database — Verify the gateway role and migration 0043. Verify migration 19 before Postgres serves this version. Stop on unknown results.

Release — Review the exact console plan and obtain native approval. Compare the live assets with the approved build. Test sign-in, People, blocked edits and billing access.

Rollback — If verification fails, stop the rollout and use the previous reviewed Worker through the normal route. Preserve compatible schema changes and write protections.

Use one branch per session. Open Sessions for the six briefs.

Start — Build each adapter independently against contract revision 1. Use fixtures only in tests.

Shared files — The release lead sequences shared router, navigation and bundle edits. Access assigns migrations. Rebuild generated files from combined source when conflicts arise.

Handoff — Each owner records their PR, contract version, tests and remaining risks in the linked issue. Escalate only a breaking contract change or failed cross-team test.

Fewer slots — With four slots, start Access, Gateways, Signals and Billing. Begin Customize after Gateways hands off inventory. Start Account after Signals hands off events.

Prove one complete workflow in a test organisation before expanding access.

Owner — The release lead integrates reviewed changes and records evidence in #2399. One operator owns deployment and rollback.

Join tests — Run the access, billing and outage checks together. Check phone and desktop flows with no preview data or sample fallback.

External work — Track the existing Staff approval work in #2056. Keep protected approvals intact. Verify support expiry and purchase provisioning with the owning operators.

Stop if — Any cross-account leak, duplicate charge, stale write or unverified restore stops expansion. Disable the affected feature, keep server denials, reconcile and retest.

Scope — The milestone has 14 open issues. Track #2372, #2380 and #2385 alongside them. Automatic restore #1879 and automatic connector repair stay in V1.
