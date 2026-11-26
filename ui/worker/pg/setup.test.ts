// The move from D1 to Postgres (pg/setup.ts): set-up runs again safely, and
// the copy replaces Postgres rows with D1's, compares them, and moves the
// identity sequences on. testPools() itself is made by setup().
import { afterAll, beforeAll, expect, it } from 'vitest'
import { d1Data, pgDatabase, type ConsoleDb } from '../db'
import { migratedD1 } from './d1-migrated'
import { copy, CopyRefused, setup } from './setup'
import { testPools, type TestPools } from './test-pool'

let pools: TestPools
let d1: ConsoleDb
let dispose: () => Promise<void>
beforeAll(async () => {
  pools = await testPools()
  const made = await migratedD1('pg-copy')
  dispose = made.dispose
  d1 = d1Data(made.d1).system()
  await d1.batch([
    d1
      .prepare(
        'INSERT INTO account_audit (id, account_id, actor_uid, action, target, at) VALUES (?, ?, ?, ?, ?, ?)'
      )
      .bind(7, 'cabcde', 'u-1', 'member.add', 'u-2', 1_700_000_000_000),
    d1
      .prepare(
        `INSERT INTO support_tickets (id, account_id, title, opened_by, opened_name, source, created_at, updated_at)
         VALUES (?, ?, ?, ?, ?, ?, ?, ?)`
      )
      .bind('t1', 'cabcde', 'Help', 'u-1', 'Ann', 'console', 1, 2),
    d1
      .prepare(
        'INSERT INTO support_messages (id, ticket_id, author_uid, author_name, author_kind, body, at) VALUES (?, ?, ?, ?, ?, ?, ?)'
      )
      .bind(41, 't1', 'u-1', 'Ann', 'customer', 'It broke', 3),
  ])
}, 60000)
afterAll(async () => {
  await dispose?.()
})

const report = (r: Awaited<ReturnType<typeof copy>>, table: string) =>
  r.tables.find((t) => t.table === table)

const frozen = { onPostgres: false, frozen: true }

it('runs set-up again without change', async () => {
  expect(
    await setup(pools.admin, { app: 'b'.repeat(48), system: 't'.repeat(48) })
  ).toEqual({ roles: 'ok', schema: 'present', passwords: 'set' })
})

it('refuses a password that is not letters and digits', async () => {
  await expect(
    setup(pools.admin, {
      app: "x'; DROP ROLE x; --" + 'a'.repeat(32),
      system: 's'.repeat(48),
    })
  ).rejects.toThrow(/letters and digits/)
})

it('gives Postgres a SCRAM verifier, never the password', async () => {
  const password = 'b'.repeat(48)
  await setup(pools.admin, { app: password, system: 't'.repeat(48) })
  const { rows } = await pools.pg.query<{ p: string }>(
    "SELECT rolpassword AS p FROM pg_authid WHERE rolname = 'console_app_login'"
  )
  expect(rows[0].p).toMatch(
    /^SCRAM-SHA-256\$4096:[A-Za-z0-9+/=]{24}\$[A-Za-z0-9+/=]{44}:[A-Za-z0-9+/=]{44}$/
  )
  expect(rows[0].p).not.toContain(password)
})

it('writes only during the write freeze', async () => {
  await expect(
    copy(pools.admin, d1, { write: true, onPostgres: false, frozen: false })
  ).rejects.toBeInstanceOf(CopyRefused)
})

it('counts without writing, then copies, matches and moves the ids on', async () => {
  const dry = await copy(pools.admin, d1, { write: false, ...frozen })
  expect(dry.written).toBe(false)
  expect(dry.match).toBe(false)
  expect(report(dry, 'account_audit')).toEqual({
    table: 'account_audit',
    d1: 1,
    postgres: 0,
    match: false,
  })

  const done = await copy(pools.admin, d1, { write: true, ...frozen })
  expect(done.match).toBe(true)
  expect(report(done, 'support_messages')).toMatchObject({ d1: 1, postgres: 1 })
  // Children after their parents.
  const order = done.tables.map((t) => t.table)
  expect(order.indexOf('support_tickets')).toBeLessThan(
    order.indexOf('support_messages')
  )
  // The same copy again: Postgres holds what the last copy wrote.
  expect((await copy(pools.admin, d1, { write: true, ...frozen })).match).toBe(
    true
  )

  // A new row gets an id past the copied ones.
  const db = pgDatabase(pools.system, { role: 'system' })
  await db
    .prepare(
      'INSERT INTO account_audit (account_id, actor_uid, action, target, at) VALUES (?, ?, ?, ?, ?)'
    )
    .bind('cabcde', 'u-1', 'member.remove', 'u-2', 2)
    .run()
  const ids = (
    await db.prepare('SELECT id FROM account_audit ORDER BY id').all<{
      id: number
    }>()
  ).results.map((r) => r.id)
  expect(ids).toEqual([7, 8])

  // That row was written after the copy (as after a cutover and a
  // rollback): a copy would lose it, so it refuses, and the row stays.
  await expect(
    copy(pools.admin, d1, { write: true, ...frozen })
  ).rejects.toThrow(/last copy did not write/)
  expect(
    await db.prepare('SELECT count(*) AS n FROM account_audit').first('n')
  ).toBe(2)
})

it('rolls a write back when a table does not match', async () => {
  const before = (await copy(pools.admin, d1, { write: false, ...frozen }))
    .tables
  // A D1 value that Postgres stores in another form (a number in a text
  // column) cannot match after the copy.
  const odd: ConsoleDb = {
    prepare: (sql) => {
      const s = d1.prepare(sql)
      if (!/FROM support_tickets$/.test(sql)) return s
      return {
        ...s,
        all: async () => {
          const r = await s.all()
          return {
            ...r,
            results: r.results.map((row) => ({ ...row, title: 123 })),
          }
        },
      } as typeof s
    },
    batch: (st) => d1.batch(st),
  }
  await pools.pg.exec('COMMENT ON SCHEMA console IS NULL')
  await pools.reset()
  const r = await copy(pools.admin, odd, { write: true, ...frozen })
  expect(r).toMatchObject({ written: false, match: false })
  expect(report(r, 'support_tickets')?.match).toBe(false)
  // Nothing was kept: Postgres is as it was (empty after the reset).
  const { rows } = await pools.pg.query<{ n: number }>(
    'SELECT count(*)::int AS n FROM console.account_audit'
  )
  expect(rows[0].n).toBe(0)
  expect(before.length).toBe(r.tables.length)
})

it('never writes once the Worker is on Postgres', async () => {
  await expect(
    copy(pools.admin, d1, { write: true, onPostgres: true, frozen: true })
  ).rejects.toBeInstanceOf(CopyRefused)
  // Counting is still allowed (the rollback check).
  expect(
    (
      await copy(pools.admin, d1, {
        write: false,
        onPostgres: true,
        frozen: false,
      })
    ).written
  ).toBe(false)
})
