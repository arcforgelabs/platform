// Row-level security proof for the console database (#1909): account A
// cannot read or change account B's rows, even with a query that forgets
// its account filter, and the login role alone reads nothing.
import { beforeAll, beforeEach, describe, expect, it } from 'vitest'
import { pgDatabase, type ConsoleDb } from '../db'
import { testPool } from './test-pool'

let pool: Awaited<ReturnType<typeof testPool>>
let system: ConsoleDb
let a: ConsoleDb
let b: ConsoleDb

beforeAll(async () => {
  pool = await testPool()
  system = pgDatabase(pool, { role: 'system' })
  a = pgDatabase(pool, { role: 'app', account: 'acct0a', boxes: ['ba0001'] })
  b = pgDatabase(pool, { role: 'app', account: 'acct0b', boxes: ['bb0001'] })
}, 60000)

beforeEach(async () => {
  await pool.reset()
  const order = system.prepare(
    `INSERT INTO checkout_orders (id, capability_hash, sku, price_id, created_at, origin, account_id)
     VALUES (?, 'h', 'personal', 'price_1', 1, 'https://o', ?)`
  )
  const audit = system.prepare(
    `INSERT INTO account_audit (account_id, actor_uid, action, target, at) VALUES (?, 'u', 'x', ?, ?)`
  )
  await system.batch([
    order.bind('order-a', 'acct0a'),
    order.bind('order-b', 'acct0b'),
    audit.bind('acct0a', 'ba0001', 1),
    audit.bind('acct0b', 'bb0001', 2),
    system
      .prepare(
        `INSERT INTO runner_orders (order_id, state, stage, box_id, updated_at) VALUES (?, 'built', 9, ?, 1)`
      )
      .bind('order-a', 'ba0001'),
    system
      .prepare(
        `INSERT INTO runner_orders (order_id, state, stage, box_id, updated_at) VALUES (?, 'built', 9, ?, 1)`
      )
      .bind('order-b', 'bb0001'),
    system
      .prepare(
        `INSERT INTO box_backups (box_id, state, points, reported_at) VALUES (?, 'on', '[]', 1), (?, 'on', '[]', 1)`
      )
      .bind('ba0001', 'bb0001'),
  ])
})

describe('row-level security', () => {
  it('shows an account only its own rows when the query has no filter', async () => {
    const rows = (await a.prepare('SELECT account_id FROM account_audit').all())
      .results
    expect(rows).toEqual([{ account_id: 'acct0a' }])
    expect(
      await b.prepare('SELECT id FROM checkout_orders').all()
    ).toMatchObject({
      results: [{ id: 'order-b' }],
    })
  })

  it('filters child rows by their parent and box rows by the account boxes', async () => {
    expect(
      (await a.prepare('SELECT order_id FROM runner_orders').all()).results
    ).toEqual([{ order_id: 'order-a' }])
    expect(
      (await b.prepare('SELECT box_id FROM box_backups').all()).results
    ).toEqual([{ box_id: 'bb0001' }])
  })

  it('cannot change or delete another account row', async () => {
    const update = await a
      .prepare(
        "UPDATE account_audit SET action = 'hacked' WHERE account_id = ?"
      )
      .bind('acct0b')
      .run()
    expect(update.meta.changes).toBe(0)
    const remove = await a.prepare('DELETE FROM account_audit').run()
    expect(remove.meta.changes).toBe(1)
    expect(
      await system.prepare('SELECT COUNT(*) AS n FROM account_audit').first('n')
    ).toBe(1)
    expect(
      await system.prepare('SELECT action FROM account_audit').first('action')
    ).toBe('x')
  })

  it('cannot write a row for another account', async () => {
    await expect(
      a
        .prepare(
          `INSERT INTO account_audit (account_id, actor_uid, action, target, at) VALUES (?, 'u', 'x', 't', 3)`
        )
        .bind('acct0b')
        .run()
    ).rejects.toThrow(/row-level security/)
  })

  it('keeps no account between transactions on the same connection', async () => {
    await a.prepare('SELECT 1').run()
    const leaked = await pool.transaction((q) =>
      q(
        "SELECT current_setting('app.account_id', true) AS a, current_user AS u",
        []
      )
    )
    expect(leaked.rows).toEqual([{ a: '', u: 'console_login' }])
  })

  it('gives the login role alone no table rights', async () => {
    await expect(
      pool.transaction((q) => q('SELECT * FROM console.account_audit', []))
    ).rejects.toThrow(/permission denied/)
  })

  it('hides runner_halt from accounts and keeps orders undeletable', async () => {
    await system
      .prepare("INSERT INTO runner_halt (id, tag, at) VALUES (1, 'manual', 1)")
      .run()
    expect(
      await a.prepare('SELECT COUNT(*) AS n FROM runner_halt').first('n')
    ).toBe(0)
    await expect(
      a.prepare('DELETE FROM checkout_orders').run()
    ).rejects.toThrow(/permission denied/)
  })

  it('keeps a checkout request immutable', async () => {
    await expect(
      system
        .prepare(
          "UPDATE checkout_orders SET request_id = 'r2' WHERE id = 'order-a'"
        )
        .run()
    ).rejects.toThrow(/immutable/)
  })

  it('runs a batch in one transaction', async () => {
    await expect(
      system.batch([
        system.prepare(
          `INSERT INTO account_audit (account_id, actor_uid, action, target, at) VALUES ('acct0a', 'u', 'y', 't', 4)`
        ),
        system
          .prepare('INSERT INTO runner_halt (id, tag, at) VALUES (2, ?, 1)')
          .bind('manual'),
      ])
    ).rejects.toThrow()
    expect(
      await system
        .prepare("SELECT COUNT(*) AS n FROM account_audit WHERE action = 'y'")
        .first('n')
    ).toBe(0)
  })
})
