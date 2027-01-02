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

D1 0044 and Postgres 20 implement the append-only member grant history.
0045–0047 and Postgres 21–23 register Gateways, Signals and Customize.
0048/24 registers Billing. 0049/25 registers Account. Account checks the
recipient before using the account-scoped preference policy. The delivery
ledger requires a system connection.

The Gateways, Signals and Customize stores have forced RLS and no direct app grants. Use
[operations.ts](operations.ts) only from trusted services. Gateway jobs run
in a serializable transaction. Propagate conflicts and reconcile uncertain
outcomes before retrying. Customize binds the upstream ID alongside the
stable agent ID. Its caller must verify the payload, live actor, inventory,
health, grant and evidence before each transition. Signals owns receipt
filtering by recipient and target before paging. Billing verifies financial
authority before accessing records. Billing records and heads are private.
Only usage aggregation columns have account-scoped read privileges. Event keys are unique across accounts.

| D1   | Postgres | Owner           | Intended change                                |
| ---- | -------- | --------------- | ---------------------------------------------- |
| 0044 | 20       | Access #2391    | Member assignments, overrides and revision     |
| 0045 | 21       | Gateways #2390  | Hosts, generations and stable agent identities |
| 0046 | 22       | Signals #2389   | Health evidence and incident state             |
| 0047 | 23       | Customize #2398 | Versioned operations                           |
| 0048 | 24       | Billing #2380   | Orders and fulfilment deduplication            |
| 0049 | 25       | Account #2396   | Recipient preferences and delivery receipts    |
| 0050 | 26       | Access #2391    | Member activity index and scoped reads         |
| 0051 | 27       | Support         | Customer conversation read positions           |
| 0052 | 28       | Support         | Message images                                 |
| 0053 | 29       | Support         | Private draft attempts and note receipts       |
| 0054 | 30       | Support         | Who closed a request                           |
| 0055 | 31       | Support         | Details of files on replies                    |
| 0056 | 32       | Account         | Individual website terms acceptance receipts   |
| 0057 | 33       | Account         | Read-only wallet display after billing.manage  |

Supply table definitions and denial cases to Access before integration.
Access reconciles new main migrations and changes this list if order changes.
Land each D1 migration, checksum, consecutive [Postgres entry](migrations.ts),
grants and forced row policies together. Never fill a gap with an empty migration.

## Revision and revocation producer

Construct `memberGrants(data, directory, policy)` from [member-grants.ts](member-grants.ts).
Pass its `load` method to `accessShadow`. A missing row denies access.
The directory integration supplies a stable ID for each membership lifetime.
It must change after removal and re-invitation. Never substitute a user ID.
The inventory producer supplies current account, actor, role, expiry, generations
and per-computer policy. Management requires authority over the entire account
inventory, including future computers. Return null for partial authority.

Call `get(identity, account, member)` for the allowed levels, grouped computers,
assignment and opaque expectedRevision. Pass that revision and an Assignment
to `save`. Passing null records a revocation. The unique predecessor constraint
admits one successor, even under concurrent writes. Refresh after conflict.
Each successful append records the manager, target, role and time.

Stream owners construct [grantRevocation](grant-revocation.ts) with a fresh
identity-bound recheck. Subscribe before opening, bind abort to transport
closure, check current before each delivery or input and close on disconnect.
The policy's revoke callback must reach every owner for the account and member.
The registry is local to an owner. Cross-worker notification is a release
dependency. A revocationPending result means the revision committed but
delivery needs reconciliation. Do not repeat the edit.

## Before activation

Verify the native mapping and whole-host permissions with identity and security
owners. Review every difference, especially expansions. Wire revision changes,
stream and lease revocation, and checked queries for the remaining surfaces.
[backupActivity](member-activity.ts) requires telemetry, binds one current
computer and checks the grant again after counting. Supply the uncached app
pool for Postgres. The additional member policies apply only inside that
transaction. D1 binds the same account and computer in SQL.

Current account RLS alone does not hide restricted computers on all tables.
The [cutover plan](../../../docs/plans/planetscale-postgres.md) still requires
separate operator evidence for an R2 restore, write pause, reconciliation,
Sydney cutover and rollback. Reconcile new writes before switching back.
Disabling this shadow requires no data rollback.
