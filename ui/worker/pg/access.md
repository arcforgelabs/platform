# Console V0 access and migration order

[Contract revision 1](https://github.com/arcforgelabs/platform/blob/dd722eae6f7155448a59f5cab7f19588fc92f4b8/docs/handover/console-v0/CONTRACTS.md) · #2391 · #1909 · #2399

## Shadow reads

[access.ts](access.ts) has no registered route. Only trusted Worker code may
construct `accessShadow({ enabled, directory, load })`. Leave it disabled
until a server producer can provide a fresh `GrantSnapshot` for the verified
session UID and account. Bind each policy to that actor and the current
inventory. Include only verified levels, runtime capabilities and operations
permitted across the entire host. Omit unsupported actions. Change the
revision on every assignment or authority change. Never accept a snapshot,
role, enabled switch or capability list from a client.

- `compare(identity, accountId)` is private migration evidence. Compare
  baseline and proposed levels per computer, including lost and newly
  requested access. Never send these rows or their count to a customer.
- `visible(identity, accountId)` returns only discoverable Access decisions.
  Use before search, counts and paging. Restricted has no implicit grants.
  All also applies to newly discovered computers.
- `permits(access, target, capability)` checks a fresh decision against the
  actor and account plus the exact host and generation. Gateways must resolve
  the exact agent or paired node from current inventory. Siblings share the
  computer grant. A node still needs its own action checks.
- `recheck(identity, previous, capability)` refreshes authority. Repeat at
  claim and apply. Stop on false or error. Health, target and operation
  validation remain with the action owner.
- `agent(identity, accountId, target, capability, inventory, expectedRevision)`
  checks the exact stable and upstream agent IDs using Gateways discovery.
  Pass a fresh trusted inventory reader and the saved revision at claim and
  apply. The result is internal. Health, expiry, resource revisions and
  native write permissions remain separate checks.
- `labels(data, identity, accountId)` is the first scoped query. It binds
  account and visible computer IDs on both stores, then checks authority
  again before returning rows. Add specific reads here. Keep database
  handles and arbitrary SQL out of callers.

The directory's read-only membership and roster calls avoid the owner repair
in `roleOf`. The effective `boxUsers` list includes customer defaults and
explicit grants. Staff need an explicit grant. A block or absent grant wins.
For comparison, operate maps to Operator and administer to Admin. These
labels only bound the ceiling. Unverified levels grant nothing. Guest and
Viewer have no native legacy equivalent. Organisation roles, owner protection,
billing and support remain under [existing checks](../authz.ts).

## Migration allocations

Main at d25ff022 ends at D1 0043 and Postgres 19. Access reserves the
following pairs in integration order. These are reservations only.

| D1   | Postgres | Owner           | Intended change                                |
| ---- | -------- | --------------- | ---------------------------------------------- |
| 0044 | 20       | Access #2391    | Member assignments, overrides and revision     |
| 0045 | 21       | Gateways #2390  | Hosts, generations and stable agent identities |
| 0046 | 22       | Signals #2389   | Health evidence and incident state             |
| 0047 | 23       | Customize #2398 | Versioned operations                           |
| 0048 | 24       | Billing #2380   | Orders and fulfilment deduplication            |
| 0049 | 25       | Account #2396   | Recipient preferences and delivery receipts    |

Supply table definitions and denial cases to Access before integration.
Access reconciles new main migrations and changes this list if order changes.
Land each D1 migration, checksum, consecutive [Postgres entry](migrations.ts),
grants and forced row policies together. Never fill a gap with an empty migration.

## Before activation

Verify the native mapping and whole-host permissions with identity and security
owners. Review every difference, especially expansions. Wire revision changes,
stream and lease revocation, and checked queries for the remaining surfaces.
Current account RLS alone does not hide restricted computers on all tables.
The [cutover plan](../../../docs/plans/planetscale-postgres.md) still requires
separate operator evidence for an R2 restore, write pause, reconciliation,
Sydney cutover and rollback. Reconcile new writes before switching back.
Disabling this shadow requires no data rollback.
