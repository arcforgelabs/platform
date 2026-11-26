# Console and Keycloak on PlanetScale Postgres (V0)

Status: in build (26 November 2026). Issue
[#1909](https://github.com/arcforgelabs/platform/issues/1909), milestone
**V0 go-live**. Samuel moved it from V1 into V0 on 26 November 2026: paying
customers must have sign-in and data that are secure and survive a crash.
Account switching and workspaces stay V1
([#1871](https://github.com/arcforgelabs/platform/issues/1871)). Keycloak high
availability ([#1877](https://github.com/arcforgelabs/platform/issues/1877))
moves into V0 with its own PlanetScale database and a second Keycloak box
(spend approved by Samuel on 26 November 2026 at 20:50 UTC).

## Target

```
Browser ── Cloudflare Access ── console Worker ── Hyperdrive ──┐
                                                               ├─ PlanetScale "arcforge-console"
                                                               │   Sydney aws-ap-southeast-2, HA PS-5
                                                               │   1 primary + 2 replicas, 3 zones
Browser ── tunnel accounts.arcforge.au ─┬─ keycloak-1 (Linode Sydney) ─┐
                                        └─ keycloak-2 (Linode Sydney) ─┴─ PlanetScale "arcforge-keycloak"
                                                                            Sydney, HA PS-5
Nightly: each database ── pg_dump, encrypted ── R2 (our copy, outside PlanetScale)
```

- One function per database: console data and sign-in data are separate
  PlanetScale databases, so a fault or a heavy load in one does not stop both.
- Linode Sydney and AWS Sydney are in the same city. A database round trip is
  a few milliseconds.
- Keycloak and its host name `accounts.arcforge.au` do not change. Passkeys
  are bound to that host name.

## Why this is safe from a crash

| Failure | What happens |
| --- | --- |
| A PlanetScale node or zone fails | A replica becomes primary in under 30 s. No data loss for committed rows. |
| One Keycloak box fails | Its tunnel connector goes with it. Cloudflare sends sign-ins to the other box. Sessions are in the database, so nobody signs in again. |
| A Keycloak restart for an update | Rolling: stop the tunnel connector on box 1, restart, check `/health/ready`, start the connector, then box 2. No sign-in gap. |
| PlanetScale loses data or the account | Restore from our own nightly encrypted dump in R2. PlanetScale keeps only 2 days, and its restore resets passwords. |
| A console query forgets its account filter | Row-level security returns only the current account's rows. |

## Console data: how row-level security works

Source: [`ui/worker/pg/schema.ts`](../../ui/worker/pg/schema.ts),
[`ui/worker/pg/roles.ts`](../../ui/worker/pg/roles.ts),
[`ui/worker/db.ts`](../../ui/worker/db.ts).

- The Worker has two logins, each through its own Hyperdrive config:
  `console_app_login` (account pages) and `console_system_login` (the
  runner, webhooks and staff pages). Each has `NOINHERIT` and is a member of
  one role only, so it reads nothing by itself, and the app login can never
  become the system role.
- Each statement (or batch) is one transaction. It starts with one
  `set_config` call: the role, and for account pages `app.account_id` and
  `app.box_ids` for the account the console already authorised.
- `LOCAL` settings end with the transaction, so Hyperdrive's shared
  connections never carry one request's account into the next.
- Every table has `FORCE ROW LEVEL SECURITY`. Three kinds of rule: the row's
  `account_id`; the parent row (an order, ticket or top-up) is visible; the
  row's box is one of the account's boxes (from the box list).
- A row of an account that names a box (backup requests, settings,
  appearance, ticket access, tickets) must name one of that account's boxes.
- Least rights: account pages never write orders, Stripe events, top-ups,
  credit, usage or runner rows (system code writes those), and never change
  or remove the activity log.
- Limit: row-level security stops a query that forgets its account filter.
  It does not stop SQL injected into an account statement from changing
  `app.account_id`. Bound parameters, never string-built SQL, guard that.

Tests: `ui/worker/pg/rls.test.ts` (PGlite, a real Postgres) and
`ui/worker/pg/parity.test.ts` (every D1 table and column is in Postgres).

## Steps

Each step is one PR, merged by the agent after CI and review. A merge never
deploys. Live steps go as gateway journal pastes; Samuel only touches the
YubiKey approval link.

| # | Step | Live effect |
| --- | --- | --- |
| 1 | Schema, roles, RLS, the database door (`db.ts`), tests. This plan. Steps 1 and 2 are one PR (#1910). | None |
| 2 | Every console query goes through `data.ts` and `db.ts`, with `forAccount()` or `system()`. A guard test (`worker/data.test.ts`) fails any other use of the bindings. The worker tests run on D1 and on Postgres (`worker-pg` project); `worker/pg/statements.test.ts` prepares every console statement on Postgres. SQLite-only SQL (`json_each`, `INSERT OR IGNORE`, loose `GROUP BY`) made portable. | None (D1 stays) |
| 3 | OpenTofu (`tofu/console/postgres.tf`): two flags, `console_pg_setup` (admin Hyperdrive config with Cloudflare-managed PlanetScale credentials, and the two login passwords as Worker secrets) and `console_pg` (the two login Hyperdrive configs). Passwords are `random_password` in state: no person sees one. Runner API `pg/setup` and `pg/copy` (`ui/worker/pg/setup.ts`), called by the gateway jobs `console-pg-setup`, `console-pg-count` and `console-pg-copy`. A third flag, `console_write_freeze`, makes the console read-only for the copy (writes answer 503). Login passwords reach Postgres only as SCRAM verifiers. Register rows. | None until applied |
| 4 | Nightly encrypted `pg_dump` to R2 for each database, and `restore-test` into a throwaway branch. | None until applied |
| 5 | Done in step 3: `pg/copy` replaces the Postgres rows with D1's in one transaction, compares row counts and a checksum per table, and sets the identity sequences past the highest copied id. | — |
| 6 | Keycloak: role reads its database from OpenBao (PlanetScale), cluster cache over the Linode private network (JGroups mTLS, firewall peer only), second box in `tofu/keycloak-host`, cloudflared on both, rolling restart. | None until applied |

## Samuel's one sitting

Cloudflare bills PlanetScale through a one-time account link. Prepared first,
then asked once, with every value filled in:

1. Cloudflare dashboard, Storage and databases, Postgres and MySQL
   (Hyperdrive), **Create PlanetScale database**. This links the accounts.
2. Database `arcforge-console`, region AWS Sydney (`aws-ap-southeast-2`),
   cluster PS-5 with high availability. Then `arcforge-keycloak` the same
   way.
3. In PlanetScale, a service token with database admin rights for the two
   databases, sent straight to OpenBao by the gateway intake route (never
   pasted in chat).

Everything after that is gateway jobs.

## Cutover (journal)

1. Apply with `console_pg_setup = true` (and `planetscale_organization`).
   Then `console-pg-setup`, `console-pg-count`, restore test. Each prints
   counts only.
2. Change freeze: the runner halts (`runner_halt`), then apply with
   `console_write_freeze = true`. The console still reads; every write
   answers 503 "Saving is paused for a few minutes" with Retry-After, so
   Stripe sends its webhooks again later. D1 holds still.
3. `console-pg-copy`: it writes only during the freeze, and rolls back
   unless every table's count and checksum match.
4. Apply with `console_pg = true` (and `console_pg_host`) and
   `console_write_freeze = false`: the Worker uses Postgres. D1 stays
   bound and is not changed. `console-pg-copy` now refuses, so it cannot
   overwrite newer rows.
5. Checks: sign-in, Agents, Billing, Activity, a backup request, a support
   ticket, Stripe test webhook. Then the runner halt ends.
6. Rollback for 14 days: `console_pg = false`, the Worker uses D1 again. A
   forward copy then refuses, because Postgres holds rows the last copy did
   not write. Rows written to Postgres after the cutover are not copied
   back to D1: a reverse copy is not built (open check below). Keep
   `console_pg_setup` on for these 14 days, so the passwords stay.
7. After the 14 days: apply with `console_pg_setup = false`. The admin
   config and the password secrets go.

Keycloak cutover follows the move-data-safety checks in
`/mnt/project-files/keycloak-zero-downtime/move-data-safety.md` (113 of 114
facts matched in the dry run; only `jgroups_ping` differs, as expected).

## Cost

| Item | Monthly | Approved |
| --- | --- | --- |
| PlanetScale `arcforge-console`, HA PS-5 Sydney | about US$15 | Yes, 26 Nov 2026 06:49 UTC |
| PlanetScale `arcforge-keycloak`, HA PS-5 Sydney | about US$15 | Yes, 26 Nov 2026 20:50 UTC |
| Second 4 GB Keycloak box, Linode Sydney | about US$24 | Yes, 26 Nov 2026 20:50 UTC |
| Hyperdrive | included in Workers Paid | n/a |
| R2 dumps | under US$1 | n/a |

## Open checks

- PlanetScale Postgres: confirm the default role can `CREATE ROLE` with
  `NOINHERIT` and `GRANT ... TO CURRENT_USER`. `console-pg-setup` stops
  with the runner API's error if not, and nothing is changed (one
  transaction).
- Hyperdrive caches reads. Roles, billing and job pages need fresh rows, so
  the console's Hyperdrive config turns the cache off (V0 load is small).
- A reverse copy (Postgres back to D1) for a rollback after real writes is
  not built. Decide before the cutover whether the 14-day rollback needs it.
- PlanetScale has no pgaudit. The console activity log stays the audit trail.
