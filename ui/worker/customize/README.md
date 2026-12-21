# Customize inventory and drafts

This Worker adapter implements the first read-only slice of [console V0 revision 1](https://github.com/arcforgelabs/platform/blob/dd722eae/docs/handover/console-v0/CONTRACTS.md) for #2385 and #2398. No route enables it. Only the server may set `enabled` after checking the account rollout flag.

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

Resolve the verified session and current computer grant before fetching the filtered inventory. Use the server clock. Supply only bounded, authenticated snapshots from the integration owner, with customer-safe IDs and normalized fields. Never pass browser state or raw connector payloads as context. The adapter does not validate signatures or grant new rights.

Clear the previous selection on switch. A missing snapshot returns `null`. Only a successful list with zero entries means empty. Stale reports retain their observation time for display. Each list and the profile have separate revisions.

A name draft records its actor, account, grant revision, exact target and base profile revision. Keep drafts separate from v1 wanted state. Publishing needs a reviewed exact-target transport, operation binding, fresh Access and Signals checks at submission, claim and apply, and verified read-back before returning Applied. No write, repair or migration is enabled here.

## Connector and release handoff

The integration owner supplies the methods in [CustomizeReader](connector.ts) after checking the signed computer identity, agent mapping and negotiated capabilities. Bound each list, strip private paths and diagnostics, and reject duplicate IDs before accepting a report. The Worker resolves access again after the reads. A denied or failed method cannot supply inventory. Mount [CustomizePage](../../src/features/customize/index.tsx) only for a current authorized selection. Remove it on account, visibility or grant loss. Keep the shell picker and routes with the release lead.

For an exact-agent rename, require a separately negotiated compare-and-set method that takes the full Change envelope and approved name. Never map it to the default agent. Persist approval against that immutable request before enqueue. Refresh the server context, Signals evidence and runtime capability for each advance. Dispatch only on the first successful claimed-to-dispatched transition. The connector must recheck authority and expected revision at apply. Verify signed receipts against the authenticated account, actor, target, generation and operation before confirmation. Reconcile uncertain or expired operations through a fresh read before releasing the lock. No automatic retries or repair.

[Proposed tables](schema.sql) are input to Access for 0047/23. Install only with paired migrations, grants and forced row policies. Limit version reads and inserts to the current account, actor and authorized computer. Deny version updates and deletions. Restrict operation transitions to the checked service. Prove foreign account, sibling, revoked actor, changed generation and omitted-filter denial before activation. Run the same checks against Postgres. Only the isolated SQLite test adapter uses these tables. Access must bind OperationStorage and VersionStorage to the checked data layer once both schemas exist. No production SQL references the proposed tables.

Template v1 accepts JSON up to 16 KiB with optional name, model, avatar, voice, tools, skills and plugin references. The preview is informational. Only allowlisted public catalogue references can leave via export. Workshop versions are inert text. No provider call, package installation, arbitrary file import or template execution is offered. The local workshop keeps up to twenty versions in memory while the selected page stays mounted. Durable history requires the scoped database and an authorized route.
