# Customer state preservation

Related: [#780](https://github.com/arcforgelabs/platform/issues/780), [queue #763](https://github.com/arcforgelabs/platform/issues/763).

**Existing customers retain their state. A new host is not an empty customer account.**

Samuel authorized official implementation on 9 November 2026 in the
[Platform coordinator](https://team.arcforge.au/chat/arc/~key/dashboard/254f7f8b-87b7-446f-838f-be40065d003b).
The coordinator confirmed the [implementation lane](https://team.arcforge.au/chat/arc/~key/dashboard/be35a9ef-d9e8-44c8-a52d-b456d9be049c)
as the sole current owner for #780/#763.
Native Goal: **83efbd8f-5692-44e7-90e9-557f3d1992a1**.
The completed architecture review stays complete.

## Contract

This contract replaces the historical “customers start from zero” assumption for existing customers.
It does not approve a provider effect or make draft queue #763 executable.
Use that queue and its existing Deploy records, not a second migration queue.
Keep customer IDs and their existing declaration PRs.
Keep all old hosts, routes, archives and keys until their separate retirement decision.
This goal authorizes no deletion.

The c0test host proves new provisioning and R2 recovery only.
It cannot prove preservation or acceptance for another customer.
A restored agent count and successful startup are necessary but insufficient.
A source merge is not customer acceptance.

## Private inventory

Keep each completed inventory in protected customer evidence, outside source and public records.
Use names, counts, stable IDs and evidence references; never include credential values.
Record the source host, runtime version, capture time, owner and archive identifier.
Mark every row as verified, unresolved, or inapplicable with evidence.
An empty result is not an inapplicable row.
Compare source and isolated destination against the same final recovery point.

| State class | Required inventory and comparison |
| --- | --- |
| Gateway and agents | Configuration, agent IDs, workspaces, roots, settings and external paths. |
| Conversations | Sessions, groups, transcripts, attachments, archived state and retained database coverage. |
| Plugins | Exact versions, configuration, enabled state, declared stores, external resources and rebuildable dependencies. |
| Knowledge and recall | Vaults, original sources, claims, attachments, Lossless records and representative successful recall. |
| Integrations | Selected consumers, account owners, scopes, native credential references and functional read checks. |
| Jobs and channels | Automations, schedules, hooks, webhooks, channel state and each sender or writer. |
| People | Stable profiles, verified identities, linked aliases, roles, grants and denial rules. |
| Devices | Device IDs, pairing state, revoked grants, node policy, selected permissions and per-Gateway client record continuity. |
| Recovery | Backup locations, namespaces, encryption custody, restore dependencies, checksums and tested recovery commands. |
| Runtime | Exact Gateway, plugin, Companion, Windows and helper versions, signatures and supported compatibility evidence. |

Use the maintained backup inventory before custom scanners.
Current upstream backup verification checks declared database resources and archive integrity.
It does not prove arbitrary plugin semantics or external integration continuity.
Rebuildable plugin dependencies need a supported reinstall step.
External links need an explicit path map and separate coverage checks.
Do not copy credentials between customers or put runtime credentials in customer YAML.
Provider remints use the existing protected route and named consumers.

## Isolation before restore

1. List every possible sender, schedule, hook, worker and external writer.
2. Define its enforced isolation before any restored process starts.
3. Use separate state, configuration, ports and backup namespaces.
4. Deny external effects from restored plugins and integration clients.
5. Verify isolation with harmless synthetic targets before customer data enters the test.
6. Prove that no duplicate send, job or writer occurred.

The existing restore helper disables channels, cron, Gmail watching and browser control.
Those switches do not establish complete isolation for all plugins or integrations.
Do not start an unrestricted restored customer Gateway to discover its side effects.
Do not weaken live permissions to make the isolated test pass.

## Consistent cutover

1. Complete inventory and isolated restore acceptance for one customer.
2. Confirm current people, target names and the exact supported version contract.
3. Allocate the admitted gateway slot; Team keeps priority.
4. Stop source writers through the approved lifecycle.
5. Capture and verify the final consistent recovery point.
6. Restore that point with destination writers disabled.
7. Compare every inventory row and record any approved change.
8. Admit destination writers only after the source writer stops.
9. Run the named customer's actual-PC acceptance.
10. Retain the old host and final archive for rollback.

A live source can change after a rehearsal snapshot.
Never use that older snapshot as the final customer state.
Do not run source and destination jobs at the same time.

## Rollback

Stop destination writers before a routing reversal.
If destination writes occurred, capture their newest consistent state first.
Use the supported recovery process to retain those writes.
Do not restart the old snapshot and lose destination changes.
Keep the original namespace distinct from the destination namespace.
Record the chosen recovery point, source owner and verification result.
No passing restore authorizes deletion of an old resource.

## Activation gates

- Three live OpenBao voters and tested recovery.
- A real R2 restore on c0test.
- Supported identity and runtime versions.
- Listener and workload hardening from #645/#784.
- Complete private inventory and proven isolation.
- Reviewed source, required current-head checks and a Deploy record.
- Exact effect authority, fixed controller and runtime/YubiKey admission.

Provider writes run only through the fixed controller on prod-forge-gateway.
No customer activation can bypass these gates.
A draft queue must retain unresolved plan counts until the real plan exists.

## Actual-PC acceptance

Use a clean Windows 11 x64 PC first.
Name the customer and the actual PC in protected evidence.
Keep ARM64 qualification separate.
Require a customer guide that needs no copied service token or operator intervention.

Prove business sign-in, authorized discovery, pairing, both sockets and native media.
Prove selected local permissions with a harmless task.
A screen-only grant must not allow input or command execution.
Prove expiry recovery, app restart, PC reboot and network reconnect.
Deny an unlisted person, another customer's device and an expired setup credential.
Revoke the test device and measure denial on active and new connections.
Agree the revocation bound before the test; no bound is established by this record.
Keep browser access working throughout the change.
Retire temporary access only after the permanent path passes on the actual PC.

## Current evidence boundary

This source contract records the preservation requirement.
It does not claim a completed customer inventory, live restore, cutover or actual-PC test.
The [native support record](customer-computer-native-support.md) identifies the current Windows gap.
