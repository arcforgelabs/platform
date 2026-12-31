import test from 'node:test'
import assert from 'node:assert/strict'
import { DatabaseSync } from 'node:sqlite'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { randomUUID } from 'node:crypto'
import { model } from '../clawrouter/bedrock-au.mjs'
import { bedrockMeter, reconcileAccounts } from './bedrock-meter.mjs'

function harness(t) {
  const db = new DatabaseSync(':memory:')
  t.after(() => db.close())
  const events = new Map()
  const turn = () => ({
    id: 'scout-' + randomUUID(),
    model,
    tokens: 10,
    inputTokens: 5,
    outputTokens: 5,
    usdNanos: 3300,
    costMicros: 4,
  })
  function account(name) {
    const state = {
      customer: name,
      contract: 'contract-' + name,
      remaining: 10000000,
      applied: 0,
      posted: 0,
    }
    function open(options = {}) {
      return bedrockMeter({
        account: name,
        db,
        metric: 'metric',
        product: 'shared',
        capMicros: 8100,
        toAudE8: (n) => Math.round(n * 0.15),
        payer: () => state,
        validate: async () => {},
        balance: async () => ({
          balanceE8: state.remaining,
          commits: ['commit-' + name, ...(state.extra ?? [])],
        }),
        async metronome(method, path, body) {
          if (method === 'GET')
            return {
              status: 200,
              data: {
                data: [
                  {
                    id: state.period ?? 'inv-' + name,
                    status: 'DRAFT',
                    customer_id: name,
                    contract_id: state.contract,
                    line_items: [
                      ...(state.dayLines ?? []),
                      {
                        product_id: 'shared',
                        type: 'usage',
                        total: state.posted / 1e8,
                        quantity: state.posted / 1e8,
                      },
                      {
                        product_id: 'shared',
                        type: 'applied_commit_or_credit',
                        total: -state.applied / 1e8,
                        commit_id: 'commit-' + name,
                      },
                    ],
                  },
                ],
              },
            }
          if (path === '/v1/ingest') {
            const [e] = body
            if (state.fail) throw Error('offline')
            assert.equal(e.customer_id, name)
            events.set(e.transaction_id, {
              ...e,
              id: randomUUID(),
              processed_at: e.timestamp,
              is_duplicate: false,
              matched_customer: { id: name },
              billable_metrics: [
                {
                  id: 'metric',
                  aggregation_key: 'amount_aud_1e8',
                  aggregation_type: 'sum',
                },
              ],
            })
            return { status: 200 }
          }
          assert.equal(path, '/v1/events/search')
          return {
            status: 200,
            data: body.transactionIds.map((id) => events.get(id)).filter(Boolean).reverse(),
          }
        },
        ...options,
      })
    }
    return { state, open }
  }
  return { account, events, turn, db }
}

test('two payers recover independently, duplicate receipts and cross-payer claims cannot move funds', async (t) => {
  const { account, events, turn } = harness(t)
  const a = account('a'),
    b = account('b'),
    x = turn(),
    y = turn()
  const m = a.open(),
    n = b.open()
  await Promise.all([m.reserve(x), n.reserve(y)])
  assert.throws(() => m.record(y))
  assert.equal(n.release(x).released, false)
  await assert.rejects(n.reserve(x))
  m.record(x)
  n.record(y)
  await Promise.all([m.flush(), n.flush()])
  for (const r of [a, b]) {
    r.state.remaining -= 495
    r.state.posted = r.state.applied = 495
  }
  events.get(x.id).matched_customer.id = 'b'
  await assert.rejects(reconcileAccounts([a.open(), b.open()]))
  assert.equal(n.receipts()[0].state, 'reflected')
  assert.equal(m.outstanding().settledNotPostedE8, 495)
  events.get(x.id).matched_customer.id = 'a'
  a.state.applied = 0
  assert.equal(await m.reconcile(), 0)
  a.state.applied = 495
  a.state.remaining++
  assert.equal(await m.reconcile(), 0)
  a.state.remaining--
  assert.equal(await m.reconcile(), 1)
  m.record(x)
  assert.equal(await m.reconcile(), 0)
  assert.equal(events.size, 2)
  a.state.contract = 'other'
  await assert.rejects(m.reserve(turn()))
})

test('an unfunded account cannot borrow another balance and restarts keep outstanding reservations', async (t) => {
  const { account, turn } = harness(t)
  const a = account('a'),
    b = account('b')
  b.state.remaining = 0
  const x = turn()
  assert.equal((await a.open().reserve(x)).funded, true)
  assert.equal((await b.open().reserve(turn())).funded, false)
  assert.equal((await a.open().reserve(turn())).funded, false)
  assert.equal(a.open().release(x).released, true)
  assert.equal((await a.open().reserve(turn())).funded, true)
})

test('multiple calls for one tool turn match out-of-order events', async (t) => {
  const { account, turn } = harness(t)
  const a = account('a')
  const m = a.open()
  for (const row of [turn(), turn()]) {
    assert.equal((await m.reserve(row)).funded, true)
    m.record(row)
  }
  await m.flush()
  a.state.remaining -= 990
  a.state.posted = a.state.applied = 990
  assert.equal(await m.reconcile(), 2)
  assert.equal(await m.reconcile(), 0)
})

test('paired evidence survives restart, reordering, lost delivery and duplicate ACKs', async t => {
  const {account, events, turn} = harness(t)
  const a = account('a'), b = account('b')
  const open = () => a.open({capMicros: 20000})
  const x = turn(), y = turn(), z = turn()
  let m = open()
  const other = b.open()
  const results = await Promise.all([m.reserve({...x,paired:true}),m.reserve({...y,paired:true}),other.reserve({...z,paired:true})])
  assert.ok(results.every(r => r.paired))
  const part = (r,part) => ({...r,part})
  assert.throws(() => m.record(x))
  assert.throws(() => other.record(part(x,'native')))
  assert.equal(m.record(part(x,'wire')),false)
  assert.equal(m.record(part(y,'native')),false)
  assert.equal(m.release(y).released,false)
  assert.equal(other.record(part(z,'native')),false)
  m = open()
  assert.throws(() => m.record({...x,part:'native',costMicros:5}))
  assert.throws(() => m.record({...y,part:'wire',inputTokens:6}))
  assert.equal(m.receipts().length,0)
  assert.equal(m.record(part(y,'wire')),true)
  assert.equal(m.record(part(x,'native')),true)
  assert.equal(m.record(part(x,'wire')),true)
  a.state.fail = true
  await assert.rejects(m.flush())
  assert.equal(events.size,0)
  a.state.fail = false
  await open().flush()
  assert.equal(events.size,2)
  assert.deepEqual(Object.keys(events.get(x.id).properties).sort(),['amount_aud_1e8','service'])
  assert.equal(other.receipts().length,0)
})

test('one balance cannot fund AI and a claw day together in either order', async t => {
  const {account, db, turn} = harness(t)
  db.exec(`CREATE TABLE credit_topups(account_id,commit_cents,commit_id,paid_at);
    CREATE TABLE credit_usage(transaction_id PRIMARY KEY,account_id,kind,cents,created_at,sent_at);`)
  const now = Date.now()
  const day = {day:new Date(now).toISOString().slice(0,10),now,cents:2,balanceE8:2000000}
  for (const name of ['a','b']) {
    db.prepare("INSERT INTO credit_topups VALUES(?,2,?,?)").run(name,'commit-'+name,now)
    const owner = account(name)
    owner.state.remaining = 2000000
    const m = owner.open({sharedAlias:name,capMicros:20000})
    if (name === 'a') {
      const holds = await Promise.all([m.reserve(turn()),m.reserve(turn())])
      assert.equal(holds.filter(x=>x.funded).length,1)
      assert.equal(m.holdDay(day),false)
    } else {
      assert.ok(m.holdDay(day))
      assert.ok(m.holdDay(day))
      assert.equal((await m.reserve(turn())).funded,false)
    }
  }
})

test('verified top-ups and Claw days reconcile alongside pending AI', async t => {
  const {account, db, turn} = harness(t)
  db.exec(`CREATE TABLE credit_topups(account_id,commit_cents,commit_id,paid_at);
    CREATE TABLE credit_usage(transaction_id PRIMARY KEY,account_id,kind,cents,created_at,sent_at);`)
  const now = Date.now()
  db.prepare("INSERT INTO credit_topups VALUES('a',10,'commit-a',?)").run(now)
  const a = account('a')
  const m = a.open({sharedAlias:'a'})
  const row = turn()
  a.state.remaining -= 2000000
  await assert.rejects(m.reserve(row))
  a.state.remaining += 2000000
  await m.reserve(row)
  m.record(row)
  await m.flush()
  assert.ok(m.holdDay({day:new Date(now).toISOString().slice(0,10), cents:2, now, balanceE8:10000000}))
  db.prepare("UPDATE credit_usage SET sent_at=?").run(now)
  db.prepare("INSERT INTO credit_topups VALUES('a',5,'new',?)").run(now)
  a.state.extra = ['new']
  a.state.remaining += 5000000 - 2000000 - 495
  a.state.applied = a.state.posted = 495
  assert.equal(await m.reconcile(),0)
  const product_id = 'e4ffd4d3-956f-4ec7-97ef-bbfefd520d8d'
  a.state.dayLines = [
    {product_id,type:'usage',total:0.02},
    {product_id,type:'applied_commit_or_credit',commit_id:'commit-a',total:-0.02}
  ]
  assert.equal(await m.reconcile(),1)
  a.state.period = 'next'
  a.state.dayLines = []
  a.state.posted = a.state.applied = 0
  const next = a.open({sharedAlias:'a'})
  assert.equal((await next.reserve(turn())).funded,true)
})

test('settlement uses the rate at reservation even after the daily rate changes', async t => {
  const {account,db,turn} = harness(t)
  const a = account('a')
  const row = turn()
  const m = a.open()
  await m.reserve(row)
  const at = Date.parse(db.prepare('SELECT at FROM inference_calls').get().at)
  a.open({toAudE8:(nanos,when) => {
    assert.equal(when,at)
    return Math.round(nanos * (when === at ? 0.15 : 0.2))
  }}).record(row)
  assert.equal(m.outstanding().settledNotPostedE8,495)
})

test('an unconfirmed day retry cannot block another payer', async t => {
  const {account,turn} = harness(t)
  const studio = account('studio')
  const meter = studio.open()
  const row = turn()
  await meter.reserve(row)
  meter.record(row)
  studio.state.remaining -= 495
  studio.state.posted = studio.state.applied = 495
  const day = {async reconcile() { throw Error('unconfirmed day') }}
  await assert.rejects(reconcileAccounts([day,meter]))
  assert.equal(meter.receipts()[0].state,'reflected')
})

test('pre-migration Scout charges count once for AI and day admission, never for Studio', async t => {
  const {account, db, turn} = harness(t)
  const now = Date.now()
  db.exec(`CREATE TABLE credit_topups(account_id,commit_cents,commit_id,paid_at);
    CREATE TABLE credit_usage(transaction_id PRIMARY KEY,account_id,kind,cents,created_at,sent_at);
    CREATE TABLE router_usage(id TEXT PRIMARY KEY,sent INTEGER,amount_e8 INTEGER);
    INSERT INTO router_usage VALUES('legacy',1,1000000);`)
  db.prepare("INSERT INTO credit_topups VALUES('north',3,'commit-c7k2mq',?)").run(now)
  const north = account('c7k2mq')
  north.state.remaining = 2000000
  const open = () => north.open({sharedAlias:'north'})
  const m = open()
  const request = turn()
  assert.equal((await m.reserve(request)).funded,true)
  assert.equal(m.release(request).released,true)
  const day = {day:new Date(now).toISOString().slice(0,10),now,cents:3,balanceE8:3000000}
  assert.equal(m.holdDay(day),false)
  assert.equal((await open().reserve(turn())).funded,true)
  db.prepare('UPDATE router_usage SET id=?').run(request.id)
  await assert.rejects(open().reserve(turn()))
  db.exec("UPDATE router_usage SET id='legacy'")
  db.exec('UPDATE router_usage SET sent=0')
  await assert.rejects(open().reserve(turn()))
  assert.equal((await account('c2t2pv').open().reserve(turn())).funded,true)
})

test('an expired balance never funds a call while Metronome is unavailable', async t => {
  t.mock.timers.enable({apis:['Date'], now:Date.UTC(2026,11,24,12)})
  const {account, db, turn} = harness(t)
  const a = account('a')
  let down = false
  const m = a.open({capMicros:100000, balance: async () => {
    if (down) throw Error('offline')
    return {balanceE8:a.state.remaining, commits:['commit-a']}
  }})
  assert.equal((await m.reserve(turn())).funded,true)
  down = true
  t.mock.timers.tick(29999)
  assert.equal((await m.reserve(turn())).funded,true)
  t.mock.timers.tick(1)
  await assert.rejects(m.reserve(turn()),/offline/)
  assert.equal(db.prepare('SELECT count(*) n FROM inference_calls').get().n,2)
  down = false
  a.state.remaining = 0
  assert.equal((await m.reserve(turn())).funded,false)
})

test('separate connections with cached balances cannot both take the last funds', async t => {
  const {account, turn} = harness(t)
  const dir = mkdtempSync(join(tmpdir(),'meter-race-'))
  const dbs = [0,1].map(() => new DatabaseSync(join(dir,'credits.db')))
  t.after(() => {
    for (const db of dbs) db.close()
    rmSync(dir,{recursive:true,force:true})
  })
  const a = account('a')
  a.state.remaining = 2000000
  const meters = dbs.map(db => a.open({db, capMicros:100000}))
  // Prime both caches with the full balance before competing for it.
  for (const m of meters) {
    const x = turn()
    assert.equal((await m.reserve(x)).funded,true)
    assert.equal(m.release(x).released,true)
  }
  const results = await Promise.all(meters.map(m => m.reserve(turn())))
  assert.equal(results.filter(r => r.funded).length,1)
})

test('a cached balance cannot restore funds after another handle settles', async t => {
  const {account, turn} = harness(t)
  const a = account('a')
  const open = () => a.open({capMicros:100000})
  const probe = turn(), charge = turn()
  await open().reserve(probe)
  const limit = open().outstanding().heldE8
  open().release(probe)
  // Exactly two holds fit until a small charge posts through another handle.
  a.state.remaining = limit * 2
  const stale = open(), writer = open()
  assert.equal((await stale.reserve(charge)).funded,true)
  await writer.reserve(turn())
  writer.record(charge)
  await writer.flush()
  a.state.remaining -= 495
  a.state.posted = a.state.applied = 495
  assert.equal(await writer.reconcile(),1)
  assert.equal(writer.outstanding().heldE8,limit)
  assert.equal((await stale.reserve(turn())).funded,false)
})

test('lost reserve replies and half-finished streams keep funds held across restarts', async t => {
  const {account, events, turn} = harness(t)
  const a = account('a')
  const open = () => a.open({capMicros:100000})
  const lost = turn(), partial = turn()
  await open().reserve({...lost,paired:true})
  await open().reserve({...partial,paired:true})
  const {heldE8} = open().outstanding()
  // The caller never saw the reply. A retry cannot open a second hold or dispatch.
  await assert.rejects(open().reserve({...lost,paired:true}))
  assert.equal(open().outstanding().heldE8,heldE8)
  assert.equal(open().record({...partial,part:'native'}),false)
  assert.equal(open().release(partial).released,false)
  await open().flush()
  assert.equal(events.size,0)
  assert.equal(open().outstanding().heldE8,heldE8)
  assert.equal(open().release(lost).released,true)
  assert.equal(open().outstanding().heldE8,heldE8/2)
  assert.throws(() => open().record({...lost,part:'wire'}))
})
