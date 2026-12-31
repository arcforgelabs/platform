# Customize inventory and drafts

These adapters implement the Customize boundary of [console V0 revision 1](https://github.com/arcforgelabs/platform/blob/dd722eae/docs/handover/console-v0/CONTRACTS.md) for #2385 and #2398. Only the server may set `enabled` after checking the account rollout flag.

## What a customer sees today

The [Worker entry point](../index.ts) defaults to no inventory services. The release owner can call `consoleWorker(services)` with [trusted read services](../gateways/inventory-access.ts) for a limited rollout. Keep both account switches off until Access, registry claims, enrolled keys and an authenticated reverse channel have been verified. See [the connector runbook](../gateways/connector-runtime.md#read-only-inventory). The existing broader ConsolePilot remains a separate path. No page change is needed.

With those services, [InventoryWorkspace](../../src/features/customize/inventory-workspace.tsx) shows installed plugins and the selected agent's skills, read-only. It names other agents on the same computer only from the list the server already limited to that person. A missing report shows as unavailable, never as empty. The signed reader refuses reports older than 180 seconds and nothing stores the last one, so an offline computer shows as unavailable. The page marks a report out of date when it stays open past that age.

## Connector support

Source inspection at d25ff022 covers the [v1 field list](../connector/contract.ts), [report loop](../../../extensions/connector/src/service.ts) and [default agent selection](../../../extensions/connector/src/index.ts). Installed gateway versions and operator permissions still need verification on disposable gateways.

| Surface                    | Scope                                   | What v1 supplies                                                                      |
| -------------------------- | --------------------------------------- | ------------------------------------------------------------------------------------- |
| Plugins                    | Gateway generation, shared by residents | No inventory. Verify `plugins.list` and its permissions before connecting a reader.   |
| Skills                     | Exact upstream agent on that generation | No inventory. Verify `skills.status({agentId})` with two siblings. Never omit the ID. |
| Name and picture           | Default agent only                      | No exact-agent profile revision. Reuse the name validation rule for drafting only.    |
| Automatic updates          | Computer                                | User setting. Keep it on the existing route.                                          |
| Update channel and metrics | Computer                                | Platform-owned. Keep customer edits disabled.                                         |

## Integration boundary

Resolve the verified session and current computer grant before fetching the filtered inventory. Use the server clock. Supply only bounded, authenticated snapshots from the integration owner, with customer-safe IDs and normalized fields. Never pass browser state or raw connector payloads as context. The account route verifies signed snapshots. A signature conveys no user permissions.

Clear the previous selection on switch. A missing snapshot returns `null`. Only a successful list with zero entries means empty. Stale reports retain their observation time for display. Each list and the profile have separate revisions.

A name draft records its actor, account, grant revision, exact target and base profile revision. Keep drafts separate from v1 wanted state. Publishing needs a reviewed exact-target transport, operation binding, fresh Access and Signals checks at submission, claim and apply, and verified read-back before returning Applied. No write, repair or migration is enabled here.

## Connector and release handoff

The integration owner supplies [SignedSource](signed.ts) after checking the signed computer identity, agent mapping and negotiated capabilities. Bound each list, strip private paths and diagnostics, and reject duplicate IDs before accepting a report. The Worker resolves access again after the reads using the Gateways resolver and Access checks. A denied or failed method cannot supply inventory. Mount [CustomizePage](../../src/features/customize/index.tsx) only for a current authorized selection. Remove it on account, visibility or grant loss. Keep the shell picker and routes with the release lead.

For an exact-agent rename, require a separately negotiated compare-and-set method that takes the full Change envelope and approved name. Never map it to the default agent. Persist approval against that immutable request before enqueue. Refresh the server context, Signals evidence and runtime capability for each advance. Dispatch only on the first successful claimed-to-dispatched transition. The connector must recheck authority and expected revision at apply. Verify signed receipts against the authenticated account, actor, target, generation and operation before confirmation. Reconcile uncertain or expired operations through a fresh read before releasing the lock. No automatic retries or repair.

[Proposed tables](schema.sql) are input to Access for 0047/23. Install only with paired migrations, grants and forced row policies. Limit version reads and inserts to the current account, actor and authorized computer. Deny version updates and deletions. Restrict operation transitions to the checked service. Prove foreign account, sibling, revoked actor, changed generation and omitted-filter denial before activation. Run the same checks against Postgres. Only the isolated SQLite test adapter uses these tables. Access must bind OperationStorage and VersionStorage to the checked data layer once both schemas exist. No production SQL references the proposed tables.

Template v1 accepts JSON up to 16 KiB with optional name, model, avatar, voice, tools, skills and plugin references. The preview is informational. Only allowlisted public catalogue references can leave via export. Workshop versions are inert text. No provider call, package installation, arbitrary file import or template execution is offered. The local workshop keeps up to twenty versions in memory while the selected page stays mounted. Durable history requires the scoped database and an authorized route.

## Account route

The release lead can mount [customizeRoute](route.ts) after authentication and same-origin checks. It requires the account rollout switch, verified current grants and filtered inventory. The Access shadow comparison is insufficient. [fetchCustomize](../../src/features/customize/client.ts) supplies the page view and file preview. Pass a fresh abort signal for each selection. Abort, unmount and discard the response at expiry, on grant loss or on selection change.

All requests use the account path and the five target selectors (computer, gateway, generation, agent and upstream agent). An import or version request also supplies grantRevision and expectedRevision. Never put content in query strings.

| Method and suffix under the account | Result                                                                                                                                                         |
| ----------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| GET /customize                      | Scoped report with grant revision and expiry.                                                                                                                  |
| POST /customize/preview             | Bounded JSON profile diff. No deployment.                                                                                                                      |
| GET /customize/export               | Portable public catalogue references only.                                                                                                                     |
| POST /customize/versions            | Append a template manifest or JSON string of inert workshop notes with kind, documentId and prior version. Requires a storage binding and same-origin request. |
| GET /customize/versions             | Restore a private draft by kind, documentId and version. Templates return a fresh preview.                                                                     |

The [native reader](native.ts) projects the pinned [plugin list](https://github.com/openclaw/openclaw/blob/5fecd066ad5fd78ffe3a38cf25cc2cae73e71f21/src/gateway/server-methods/plugins.ts) and [skill status](https://github.com/openclaw/openclaw/blob/5fecd066ad5fd78ffe3a38cf25cc2cae73e71f21/src/skills/discovery/status.types.ts) shapes. The connector owner must authenticate each report and bind its revision and observation time. Never use plugin registry generation as computer generation. The skill reply must echo the requested upstream ID. Unverified restart requirements remain unknown.

Access should register [23-policy.sql](23-policy.sql) with the paired schema. Actor identity is absent from the current Postgres app role, so direct app access stays denied. The checked service must restrict every transaction by actor, account, grant and full target. Bind the Signals fence and operation store in one transaction and enforce the earliest expiry at commit. If those guarantees are unavailable leave publication disabled. There is no HTTP publication endpoint.

## Platform 7 activation checklist

1. Keep the page and route off until the server can supply authoritative grants, current inventory, a trusted clock and the signed read capability. Register `customizeRoute({enabled, grants, inventory, publicIds, source, versions})` in the authenticated account router. Omit optional `versions` until checked storage is bound. Keep `publicIds` empty without a reviewed catalogue.
2. Call `fetchCustomize({accountId, actorId, grantRevision, target}, signal)` from the shell. Use its successful return value as CustomizePage props. Clear the view on a null result, error, expiry or scope change. Use the exact agent picker result. Never infer a default agent.
3. Supply `source.now` in Unix milliseconds and resolve `source.key` independently by account, computer, gateway and generation. Return the trusted raw Ed25519 public key encoded as unpadded base64url or null. Do not enroll keys from reports. The proposed capability below requires a connector producer. Computer authentication alone cannot enable it.

For `source.read`, return null when unsupported. Otherwise echo the requested kind, challenge and target in the signature. Send observedAt, revision, body and signature. Use a bounded UTF-8 JSON string for body (256 KiB maximum), a nonempty revision up to 256 characters and an observation less than 180 seconds old. Use native plugins.list for gateway scope, skills.status with upstreamAgentId as agentId for agent scope and profile.read with name and optional defaults and overrides for agent scope. Only portable references are accepted for settings.

Sign the exact UTF-8 JSON.stringify array and use unpadded base64url. Expand identity into accountId, computerId, gatewayId, generation and scope, followed for agent scope only by agentId and upstreamAgentId.

```js
['customize.read.v1', kind, challenge, ...identity, observedAt, revision, body]
['customize.applied.v1', 'agent.name', ...identity, actorId, operationId, grantRevision, healthRevision, expectedRevision, expiresAt, name, revision, completedAt]
```

Require a separate exact-agent compare-and-set capability for the second signature. Send only the first dispatch command from advanceRename after commit. The producer must reject expired or stale commands at execution. Return operationId, revision, completedAt and signature. confirmRename requires a subsequent signed profile read, refreshed authorization and a checked store. Verify with two agents on a disposable gateway before activation. Leave all unsupported actions and automatic repair disabled.

## Signed connector integration

The [opt-in producer](https://github.com/arcforgelabs/platform-core/blob/main/extensions/connector/src/signed-inventory.ts) exports signedInventory(port, key). It has no listener and does not change v1 wanted settings. Construct a port per authenticated actor with a generation-specific signing key. Supply a current grant and verified stable-to-upstream mapping independently of the request. Return no authority on disconnect. Never share a port between actors or load keys from reply data.

Supply actual snapshot timestamps and revisions. Map agents.list and node.list to the private runtime roster and paired node reports. Map plugins.list and skills.status to the native methods above. Pass the explicit upstream ID for skills. For profile.read, supply the exact configuration entries and their configuration revision. This producer exposes only the name. An existing unnamed entry returns an explicit null with the current revision. A missing entry has no profile. It omits settings until a portable settings projection is available.

Bind the same trusted SignedSource to signedDiscovery(source) and signedReader(source). The discovery calls use the gateway scope and their own method names and fresh challenges under customize.read.v1. Resolve the pinned public key independently before and after each response. Keep raw roster evidence private and use gatewayEvidence for customer visibility.

Pass execute only the command from a committed dispatch. The optional commit provider must lock the current grant, health and config with the approved unconsumed operation. Supply an isolated mutable profile draft. Commit changes and consume the operation exactly once only if the callback returns a deadline still in the future. Roll back on refusal or error. Keep execution disabled if the backend cannot provide those guarantees. A missing receipt after dispatch is uncertain. Reconcile before taking any further action. A signed receipt still requires confirmRename with a fresh signed profile and renewed authorization.
