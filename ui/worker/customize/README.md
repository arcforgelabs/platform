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
