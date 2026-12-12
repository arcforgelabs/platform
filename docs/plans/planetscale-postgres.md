# Console and Keycloak on PlanetScale Postgres (V0)

Customer Keycloak went live on PlanetScale on 11 December 2026. Its
[architecture map](../architecture/maps/customer-keycloak.html) shows the
live deployment and the original single-host design. Two Sydney Linodes
use the same PostgreSQL 18.7 HA writer through verified TLS. The cutover
matched table fingerprints and sequences. Live checks on both hosts
confirmed new sign-in and refresh of an existing session when the other
host's Keycloak service was offline. See
[#1877](https://github.com/arcforgelabs/platform/issues/1877) and the
[operator runbook](../../ansible/roles/keycloak/README.md).

The team restored a current PlanetScale backup to a temporary Sydney branch
and checked the Keycloak tables. On 11 December 2026 the gateway then checked
both live nodes and confirmed removal of the original stopped PostgreSQL
container and volume on `prod-keycloak`. The former volume had 97.7 MiB allocated.

The separate console migration is tracked under
[#1909](https://github.com/arcforgelabs/platform/issues/1909) in the V0
go-live milestone. Account switching and workspaces remain in V1
([#1871](https://github.com/arcforgelabs/platform/issues/1871)).

## Original V0 design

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
| PlanetScale loses data or the account | Restore from our own nightly encrypted copy in R2. PlanetScale keeps only 2 days, and its restore resets passwords. Worst case: the rows of up to 24 hours since the last copy (PlanetScale's own point-in-time restore covers the usual cases). The copies, the Worker and its state are in one Cloudflare account: the copy does not cover the loss of that account. |
| A console query forgets its account filter | Row-level security returns only the current account's rows. |

## Console data: how row-level security works

Source: [`ui/worker/pg/schema.ts`](../../ui/worker/pg/schema.ts),
[`ui/worker/pg/roles.ts`](../../ui/worker/pg/roles.ts),
[`ui/worker/db.ts`](../../ui/worker/db.ts).

- The Worker has two scopes, each through its own Hyperdrive config:
  `console_app_login_<slot>` (account pages) and
  `console_system_login_<slot>` (the runner, webhooks and staff pages).
  Each scope has two logins, slots `a` and `b`, so a password changes with
  no outage (`tofu/console` header). Each login has `NOINHERIT` and is a
  member of one role only, so it reads nothing by itself, and an app login
  can never become the system role. Each has a `statement_timeout` (10 s
  app, 30 s system), a 5 s `lock_timeout` and a 15 s
  `idle_in_transaction_session_timeout`.
- Each statement (or batch) is one transaction. It starts with one
  `set_config` call: the role, and for account pages `app.account_id` and
  `app.box_ids` for the account the console already authorised.
- `LOCAL` settings end with the transaction, so Hyperdrive's shared
  connections never carry one request's account into the next.
- Every table has `FORCE ROW LEVEL SECURITY`. Three kinds of rule: the row's
  `account_id`; the parent row (an order, ticket or top-up) is visible; the
  row's box is one of the account's boxes (from the box list).
- A row of an account that names a box (backup requests, settings,
  appearance, ticket access, tickets) is read by its account, and written
  only when it names one of that account's boxes.
- `runner_halt` has no account rule, and account pages have no right on it.
- No login can make a table in `public`, and (where the setup role owns the
  database) no temporary table. `console-pg-setup` prints what is still
  open.
- Least rights: account pages never write orders, Stripe events, top-ups,
  credit, usage or runner rows (system code writes those), and never change
  or remove the activity log.
- Limit: row-level security stops a query that forgets its account filter.
  It does not stop SQL injected into an account statement from changing
  `app.account_id`. Bound parameters, never string-built SQL, guard that.

Tests: `ui/worker/pg/rls.test.ts` (PGlite, a real Postgres),
`ui/worker/pg/parity.test.ts` (every D1 table and column is in Postgres),
`ui/worker/pg/migrations.test.ts` (every D1 migration has its Postgres
migration; every table has forced RLS, a system rule, and an account rule
wherever account pages have a right), `ui/worker/pg/system-paths.test.ts`
(the system-scope reads on a person's path keep a second account out), and
`ui/worker/pg/hyperdrive.test.ts` (postgres.js on a real server: SCRAM
login, scopes, time limits, one retry on a dropped connection; CI's
`checks-ui` runs it against a disposable Postgres 16).

## Schema changes after the cutover

Postgres migrations are numbered in `ui/worker/pg/migrations.ts`; set-up
applies each one not yet in `console_meta.schema_version`. Migration 1 is
`schema.ts` (D1 0001 to 0025). A new D1 migration needs its Postgres
migration in the same PR (the test fails otherwise). The new Worker runs
before `console-pg-setup` applies it, so a migration only adds; a removal
waits for a later PR. While `console_pg` is on, `console-pg-setup` is a
required journal step right after every console apply (it prints the
schema version).

## Steps

Each step is one PR, merged by the agent after CI and review. A merge never
deploys. Live steps go as gateway journal pastes; Samuel only touches the
YubiKey approval link.

| # | Step | Live effect |
| --- | --- | --- |
| 1 | Schema, roles, RLS, the database door (`db.ts`), tests. This plan. Steps 1 and 2 are one PR (#1910). | None |
| 2 | Every console query goes through `data.ts` and `db.ts`, with `forAccount()` or `system()`. A guard test (`worker/data.test.ts`) fails any other use of the bindings. The worker tests run on D1 and on Postgres (`worker-pg` project); `worker/pg/statements.test.ts` prepares every console statement on Postgres. SQLite-only SQL (`json_each`, `INSERT OR IGNORE`, loose `GROUP BY`) made portable. | None (D1 stays) |
| 3 | OpenTofu (`tofu/console/postgres.tf`): two flags, `console_pg_setup` (admin Hyperdrive config with Cloudflare-managed PlanetScale credentials, and the two login passwords as Worker secrets) and `console_pg` (the two login Hyperdrive configs). Passwords are `random_password` in state: no person sees one. Runner API `pg/setup` and `pg/copy` (`ui/worker/pg/setup.ts`), called by the gateway jobs `console-pg-setup`, `console-pg-count`, `console-pg-copy` and (rollback) `console-pg-copy-back`. A third flag, `console_write_freeze`, makes the console read-only for the copy (writes answer 503). Login passwords reach Postgres only as SCRAM verifiers. Register rows. | None until applied |
| 4 | Console: the Worker's nightly copy (`ui/worker/pg/backup.ts`, `tofu/console/backups.tf`, flag `console_pg_backups`). At 16:30 UTC it reads every table as the system scope in one REPEATABLE READ READ ONLY transaction, gzips it, encrypts it with AES-256-GCM (`PG_BACKUP_KEY` from state; the object name is bound in), writes it to R2 `arcforge-console-pg-backups` (tofu/bootstrap: 35-day lock, deleted after 40 days), and reads it back to check every table's count and checksum. A failure is a Worker error report. No new login, box or install. Runner API `pg/backups` (the newest copies) and `pg/restore`: write false is the restore test (temporary tables, always rolled back), write true loads an empty database after `console-pg-setup`. Keycloak now takes its own nightly `pg_dump` from PlanetScale and sends the encrypted archive to its R2 bucket. | None until applied |
| 5 | Done in step 3: `pg/copy` replaces the Postgres rows with D1's in one transaction, compares row counts and a checksum per table, and sets the identity sequences past the highest copied id. | — |
| 6 | Customer Keycloak production cutover completed on 11 December 2026. The gateway reads the database login from OpenBao. The two Sydney nodes use the shared writer, cluster over Tailscale and each run a Cloudflare connector. | Applied and failover verified |

## Console provider setup

Cloudflare bills through its linked PlanetScale account. The console plan
uses its own `arcforge-console` database on a Sydney HA PS-5 cluster. Check
the existing database and its connection roles before applying the console
gateway steps below. See [#1909](https://github.com/arcforgelabs/platform/issues/1909).

## Console cutover journal

1. Apply with `console_pg_setup = true` (and `planetscale_organization`).
   Then `console-pg-setup`, `console-pg-count`. Each prints counts only.
   The restore test (`pg/restore`, write false) runs after the first
   nightly copy, once `console_pg_backups` is on (after step 5 below).
2. Change freeze: the runner halts (`runner_halt`), then apply with
   `console_write_freeze = true`. The console still reads; every write
   answers 503 "Saving is paused for a few minutes" with Retry-After, so
   Stripe sends its webhooks again later. D1 holds still.
3. `console-pg-copy`: it writes only during the freeze, and rolls back
   unless every table's count and checksum match.
4. Apply with `console_pg = true` (and `console_pg_host`), the freeze still
   on: the Worker reads Postgres. Then `console-pg-count`: it must show
   every table matching, through the Worker's own path. If not, apply
   `console_pg = false` and stop: nothing was written to Postgres.
5. Apply with `console_write_freeze = false`: writes go to Postgres. D1
   stays bound and is not changed. `console-pg-copy` now refuses, so it
   cannot overwrite newer rows.
6. Checks: sign-in, Agents, Billing, Activity, a backup request, a support
   ticket, Stripe test webhook. Then the runner halt ends.
   Then apply with `console_pg_backups = true` (after the tofu/bootstrap
   apply made the bucket), then `console-pg-backup-key`. The next morning:
   `console-pg-backups` shows the first copy, and `console-pg-restore-test`
   prints every table matching. The gateway timer then tests each day.
   Then apply tofu/grafana with `console_pg_backups_live = true`: a missing
   check metric then alerts too.
7. Rollback for 14 days (keep `console_pg_setup` on): the runner halts,
   apply with `console_write_freeze = true`, then `console-pg-copy-back`
   (Postgres rows back to D1 in one D1 batch; it writes only while on
   Postgres and frozen; on a mismatch it prints "D1 changed, not
   verified" and fails, and the switch back waits). Then apply
   `console_pg = false` and `console_write_freeze = false`. A forward copy
   is allowed again later, because the copy-back stamps Postgres.
8. After the 14 days: apply with `console_pg_setup = false`. The admin
   config and the password secrets go.

Password rotation (any time, `console_pg_setup` on): taint the idle slot's
`random_password`, apply, `console-pg-setup`, then apply with
`console_pg_slot` set to that slot.

## Cost

| Item | Monthly | Approved |
| --- | --- | --- |
| PlanetScale `arcforge-console`, HA PS-5 Sydney | about US$15 | Yes, 26 Nov 2026 06:49 UTC |
| PlanetScale `arcforge-keycloak`, HA PS-5 Sydney | about US$15 | Yes, 26 Nov 2026 20:50 UTC |
| Second 4 GB Keycloak box, Linode Sydney | about US$24 | Yes, 26 Nov 2026 20:50 UTC |
| Hyperdrive | included in Workers Paid | n/a |
| R2 dumps | under US$1 | n/a |

## Console migration checks

- PlanetScale Postgres: confirm the default role can `CREATE ROLE` with
  `NOINHERIT` and `GRANT ... TO CURRENT_USER`. `console-pg-setup` stops
  with the runner API's error if not, and nothing is changed (one
  transaction).
- Hyperdrive caches reads. Roles, billing and job pages need fresh rows, so
  the console's Hyperdrive config turns the cache off (V0 load is small).
- PlanetScale: confirm a role made with SQL (`CREATE ROLE ... LOGIN`) can
  log in through Hyperdrive, with its SCRAM verifier. `hyperdrive.test.ts`
  proves it on Postgres 16; PlanetScale's proxy is the open part.
- PlanetScale PS-5: confirm `max_connections` is above 35 (Hyperdrive
  limits: app 20, system 10, admin 5).
- TLS: Hyperdrive's default `require` checks the certificate against public
  roots, but not the host name. `verify-full` needs an uploaded CA
  certificate (a `cloudflare_mtls_certificate`); add it if PlanetScale's CA
  is stable.
- Latency: measure a page's statements through Hyperdrive to Sydney on a
  PlanetScale branch before the cutover (one transaction per statement).
- PlanetScale has no pgaudit. The console activity log stays the audit trail.
- The nightly copy holds the whole database in the Worker's memory (128 MB).
  V0 is far below that; when a copy passes 20 MB (`pg/backups` shows the
  size), write it in parts per table.
- Done in the follow-up to #1918 (B1, B4): gateway jobs
  `console-pg-backups`, `console-pg-restore-test`, `console-pg-restore`
  (write, its own mode) and `console-pg-backup-key` through
  `platform-console`; a daily gateway timer (`platform-console-pg-watch`,
  17:30 UTC) runs the restore test and writes Alloy metrics; Grafana alerts
  when the newest copy is older than 26 hours, or the last good restore test
  or the check itself is older than 50 hours (`tofu/grafana/console-backups.tf`).
- The copy key's second holder: `console-pg-backup-key` keeps it in OpenBao
  `secret/console/pg-backup-key` (KV versions keep old keys). Run it after
  the apply that makes the key and after a rotation. Rotation makes old
  copies need the old version, so take a fresh copy after one.
- A second store for the ciphertext with a supplier already in use would
  cover the loss of the Cloudflare account; the object is encrypted, so
  that store need not be trusted.
- Restore takes an older copy after later migrations: a column the copy
  lacks must have a default or allow NULL, and a table the copy lacks stays
  empty. Restore with write true needs the write freeze.
