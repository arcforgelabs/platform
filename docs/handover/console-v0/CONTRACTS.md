# Console V0 • contract revision 1

Start all six sessions against [the types](contracts.ts) and [the synthetic examples](examples.ts). This is the agreed working shape for parallel development. It defines the seams between sessions. It does not grant privileges, switch the database, approve billing changes or claim live API support.

Use main at 801909cb or later for implementation. Read [#2399](https://github.com/arcforgelabs/platform/issues/2399) for scope. Preserve existing routes and connector version 1. Map local types at each boundary. Keep examples out of production builds. The types are internal messages between trusted services, never proof of identity or authority.

## Shared rules

- Each owner supplies their adapter behind a feature flag. Start with local test inputs while a producer is unfinished. Hide or disable unavailable production actions. Never promote examples to a fallback.
- Derive the actor from the verified session. Validate account membership before lookup. Treat all client IDs as selectors. Resolve target ownership and permissions again at execution. Filter before paging, search, counts, exports and event delivery.
- Use opaque IDs and revision strings, UTC epoch milliseconds and positive integer generations. At or beyond expiry a decision is invalid. Amounts use safe integers in currency minor units. Null means unknown. Zero means measured zero.
- Bind a retry key to account, actor, action and canonical input. Replay the same result for the same request. Reject different input under the same key. Check current authority before returning a replay. Reconcile uncertain external outcomes before retrying.
- Return not_found for hidden targets, denied for known forbidden actions, conflict for mismatched versions, expired for stale authority, invalid for malformed requests and unavailable for missing dependencies. Keep provider details private. Retry only safe transient failures. Existing route adapters retain their established HTTP envelopes.
- Owners may add optional fields. For breaking changes, publish a new revision and paired examples in #2399. Keep the old adapter until consumers switch. One integration owner sequences shared files. No session edits a sibling’s interface in place.

## 1 · Access → every session

[Directory](../../../ui/worker/keycloak.ts) and [authorisation](../../../ui/worker/authz.ts) retain owner, admin and member. Only owner has billing.manage. Keep last-owner protection. Separate organisation membership from computer rights. The computerId maps to the immutable box ID. Restricted defaults to none for every unlisted computer, including new ones. All uses its default level on existing and future computers. A shared host gives its agents the same computer grant. Paired nodes inherit that boundary and require their own action checks. No separate editable device grant.

Use this **development ceiling** until Access verifies the platform and gateway mapping. A level never implies an unsupported operation. Effective capabilities are the intersection of the ceiling, current grant, server policy and verified runtime support. Keep unverified levels disabled in production.

| Level | Maximum candidate capabilities |
| --- | --- |
| None | No discovery or resource actions |
| Guest | discover, agent.open |
| Viewer | Guest plus telemetry and desktop.view |
| Operator | Viewer plus desktop.control and desktop.audio when separately permitted |
| Admin | Operator plus agent.edit and gateway.edit within the authorised scope |

Check desktop.view before control or audio. Require whole-host authority for shared changes. A gateway role alone never permits billing, support SSH or member administration. Existing rights remain in force until the reviewed migration. Do not infer new rights from a legacy name. Access owns Postgres row policies, revision changes and the migration sequence. Revoke active leases and subscriptions when access changes.

## 2 · Gateways → Access, Signals, Customize and Account

Discover the account, computer, gateway and current generation before mapping an upstream ID to a stable console agentId. Bind paired node IDs to the same host. A rebuild invalidates previous generation evidence. Names, avatars and DNS cannot select a target. Open must resolve the exact authorised upstream agent or stop. The Home picker, Systems and Customize use the same filtered inventory. Desktop streams use separate short-lived tickets and input leases. Never put credentials in a new tab URL.

Gateways owns CreateRequest and Fulfilment. Use a new gateway by default. Revalidate any existing host against capacity, compatibility, access and health. Bind the template or import revision before requesting a quote. Advance accepted → provisioning → configuring → verifying → ready. Existing hosts can skip provisioning. Report failed with a safe reason. Only ready confirms a verified target. Removing one agent never deletes the host.

## 3 · Signals → all action owners and Account

Use [connector freshness](../../../ui/worker/connector/health.ts). A report aged 180000 ms is stale. Replayed polls cannot renew it. Order evidence by source, generation and sequence. Missing data means unknown. Only fresh independent inventory can prove missing or disabled. Pause affected actions while offline, updating, stale or unknown. A gateway outage affects all residents. Agent failure affects only that agent. A connector outage leaves independently authorised recovery, support and desktop routes available when they do not rely on the connector.

Signals returns one effective decision per target with the controlling source and the earliest applicable expiry. Intersect allowed actions with Access. Check at enqueue, claim and apply. On recovery refresh inventory, grants and revision. Keep one shared incident per affected resource and cause. Send only a safe reason and incident reference to customers. Keep Grafana diagnostics private. Dismissal changes only the recipient receipt.

## 4 · Customize → Gateways and Signals

Use [the connector adapter](../../../ui/worker/connector/contract.ts). Scope plugin changes to the gateway and skills or overrides to the intended agent. Bind the operation envelope to the validated patch or versioned draft. Compare expectedRevision with the current server revision and both decision revisions with fresh evidence. On mismatch stop and reload. Return Applied only after reading back the intended target and revision. A queued acknowledgement is pending. Keep offline drafts separate. Automatic connector repair and automatic customer restore remain V1.

## 5 · Billing ↔ Gateways

Billing owns [checkout](../../../ui/worker/checkout.ts), pricing, payment verification, usage and invoices. Gateways owns provider execution. Persist the request before checkout. A quote binds the request, placement, revision, currency, amount due now and expiry. Show recurring charges and usage terms from the bound offer separately. Reject expired quotes before acceptance. Reconcile late payments against the accepted order and price rather than charging again.

Only an independently verified order can start fulfilment. Validate provider signature, environment, account, price, amount and currency. Persist event IDs and enforce one fulfilment per account and order even when event IDs differ. Never trust the return URL. For zero due, verify entitlement server side. Reconcile refunds manually before any destructive action. Migrate one verified organisation at a time with a paid-through boundary. Stop on ambiguous ownership or overlapping collection.

[Prepaid spend](../../../ui/worker/routes/spend.ts) supplies computerCents in AUD for recorded days. Adapt to computersMinor. Keep unavailable token and backup values null. Use 7, 30, 90 days or paged lifetime. Retain the service date, timezone and pending corrections. Reconcile totals to invoices before enabling collection.

## 6 · Account ↔ Signals, Access and Billing

Account owns the user interface for verified settings, Activity, ticket handling and notification delivery. Keep the administrative audit feed separate from runtime sessions. Use the existing [ticket routes](../../../ui/worker/routes/tickets.ts). Keep private ticket text, secrets and machine identifiers out of emails. Bind Keycloak callbacks to the user. Scope support grants to one computer and expiry, including explicit revocation.

Signals owns incident state and Inbox receipts. Account stores preferences per organisation, recipient, category and channel. Deduplicate by account, event, recipient and channel. Recheck verified destination and grants at send time, even after retries. Suppress bounces. Keep mandatory security notices separate. Acknowledgement cannot unlock edits.

## Minimum shared examples

| Inputs in examples.ts | Expected result |
| --- | --- |
| inventory, writer, node | Select writer, never main. Both siblings share one host. Node control requires a separate capability. |
| foreign with the same upstream name | No disclosure across organisations, including counts or deep links. |
| assignments[2] | Organisation remains visible. Zero machines and zero streams. |
| access, healthy, change at revision r4 | With current authority and matching inventory, apply once. Read back r5 before success. |
| revoked after enqueue | Reject the pending edit, close input and suppress delayed delivery. |
| stale or previousGeneration | No connector write and no false claim of removal. |
| payment, retry | Same order with different events produces one job. Duplicate delivery never creates a second charge. |
| usage | Unknown token cost stays unavailable. A measured zero backup cost stays zero. |
| delivery twice | One eligible delivery. A revoked recipient receives none. |

These are acceptance expectations for implementation. The handoff itself does not prove the live service meets them.
