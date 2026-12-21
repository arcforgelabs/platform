# Console V0 Signals

The source adapters use [revision 1](https://github.com/arcforgelabs/platform/blob/dd722eae/docs/handover/console-v0/CONTRACTS.md). Keep the feature disabled until its producers and the gates below are verified.

## Wiring

- Access registers [0046.sql](0046.sql) and [22-policy.sql](22-policy.sql) together with the D1 checksum and consecutive Postgres migration 22. Only the system service reads the tables. Account scope alone cannot protect a recipient. Confirm registration and operator application before enabling either database.
- Resolve inventory at observation time. Check current ownership again before ingest. Call `recordSignal` with accepted server observations, using the original sample receipt time from [connector storage](../connector/store.ts). Never assign a fresh sequence to a duplicate poll. Use gateway scope once per shared failure. A source sequence is monotonic for each resource and generation.
- Allocate one `shadowScheduler()` per bounded batch. Refresh inventory and signed report times before each minute tick. Only the existing restricted Alloy read credential is used. Missing points cannot resolve an incident. Schedule `expireSignals` even if collection is disabled. Drain additional batches of 50 as needed. Report monitoring failures to staff separately.
- Platform 7 registers [notificationsRoute](route.ts) in the existing authenticated route list after session, JSON and origin checks. Supply `{enabled, db, load, inventory}` from trusted Worker bindings. Use the private Signals database, the Access grant loader and current Gateways inventory for the verified actor. Keep absent dependencies disabled. GET `/api/accounts/{account}/notifications` lists current incidents. PUT `/api/accounts/{account}/notifications/{occurrence}/receipt` takes only a read or dismiss action. The GET returns a complete snapshot. Call [inboxNavigation](../../src/components/layout/signals-navigation.ts) with a live snapshot getter and a details callback. Supply the account, recipient, grant revision, expiry and permitted targets. Include a gateway row with null agentId. Mount `SignalsInbox` only when the returned props are non-null. Its label and details callbacks must resolve current permitted targets. On account change or revocation unmount it, discard the old query and reload access. The release lead owns sidebar and route registration.
- Account consumes `incidentEvents` using current grants. Recheck that the occurrence and exact target remain visible when sending. Use Account preferences and deduplication. The receipt endpoint never edits the signal. Staff can call `investigate` with an authorizer that commits the audit record. Resolve its path only against the configured staff Grafana origin.

## Write boundaries

| Owner                  | Path                                                                                                                           | Required gate                                                                                         |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------- |
| Console integration    | [Appearance](../routes/appearance.ts) and [connector edits](../routes/connector.ts) call [changeWanted](../connector/store.ts) | Check before changing desired state. Require an exact agent or whole-host scope.                      |
| Customize and Gateways | New jobs, retries, batch changes and existing-host placement                                                                   | Bind the actor, account, canonical operation and revision at enqueue. Recheck before claim and apply. |
| Connector integration  | [Wanted state polling](../connector-api.ts) and the installed runtime                                                          | Reject stale cached intent after reconnect. A GET does not prove that an operation was applied.       |
| Support                | Independent diagnostics and recovery                                                                                           | Keep existing consent and approval boundaries. No implicit connector edit.                            |

Use the revision returned by `availability` for a change. Supply the same inventory revision and a maintenance revision that advances on entry and exit, including after a short lease. The raw connector revision alone cannot authorize a queued operation.

Provide `checkWrite` a transaction implementation that reloads grants, generation, configuration, maintenance and `currentEvidence` inside the write fence. The action owner must check the callback result and deadline before committing its mutation in that same transaction. Do not reuse a successful result across stages. Pass no fence when the providers cannot enforce that boundary. Legacy v1 does not carry a claim or apply fence. Do not expose new writes through it.

## Release gates

Compare shadow decisions with the private dashboard for a week before a pilot. Check failed probes, gaps, recurrence, upgrades, stale clients, revocation, duplicate operations and restart during apply. Confirm no persisted writes on denial. Record query spend and false positives on #2393. Require a reviewed migration, a guarded pilot with two organisations and a rollback that keeps server denials active. No live acceptance is implied by the local tests.

## Shadow acceptance for Platform 7

Run [compareShadow](shadow.ts) on each recorded minute for seven consecutive days before a pilot. Use already approved observations only. Each input row pairs the verified host generation and signed report times with an independent online, offline or unknown reference for that same minute. Use the original observation clock and raw up and probe_success pairs. A missed interval is a gap. Record gaps separately from sampled unknowns. Never treat them as agreement or use this replay to unlock writes.

Aggregate matched, falseOffline, falseRecovery, unknown and ambiguous counts by day. Keep raw timelines and target identities in staff systems. Record query cost and alert volume, compare with the independent dead-man signal, and investigate every disagreement before enabling writes. Confirm that monitoring failure leaves recovery available, a shared outage yields one incident, revoked members lose visibility and an old queued edit fails after maintenance. Record the review window, owners, discrepancies and rollback decision on #2393. Disable collection and delivery separately on rollback and keep server denials active.
