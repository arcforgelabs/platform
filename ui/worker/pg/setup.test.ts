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

it('counts without writing, then copies, matches and moves the ids on', async () => {
  const dry = await copy(pools.admin, d1, { write: false, onPostgres: false })
  expect(dry.written).toBe(false)
  expect(dry.match).toBe(false)
  expect(report(dry, 'account_audit')).toEqual({
    table: 'account_audit',
    d1: 1,
    postgres: 0,
    match: false,
  })

  const done = await copy(pools.admin, d1, { write: true, onPostgres: false })
  expect(done.match).toBe(true)
  expect(report(done, 'support_messages')).toMatchObject({ d1: 1, postgres: 1 })
  // Children after their parents.
  const order = done.tables.map((t) => t.table)
  expect(order.indexOf('support_tickets')).toBeLessThan(
    order.indexOf('support_messages')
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

  // Copied again: Postgres is replaced by D1, and the extra row goes.
  const again = await copy(pools.admin, d1, { write: true, onPostgres: false })
  expect(report(again, 'account_audit')).toMatchObject({
    postgres: 1,
    match: true,
  })
})

it('never writes once the Worker is on Postgres', async () => {
  await expect(
    copy(pools.admin, d1, { write: true, onPostgres: true })
  ).rejects.toBeInstanceOf(CopyRefused)
  // Counting is still allowed (the rollback check).
  expect(
    (await copy(pools.admin, d1, { write: false, onPostgres: true })).written
  ).toBe(false)
})
