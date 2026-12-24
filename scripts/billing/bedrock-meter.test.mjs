import test from 'node:test'
import assert from 'node:assert/strict'
import { DatabaseSync } from 'node:sqlite'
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
    function open() {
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
          commits: ['commit-' + name],
        }),
        async metronome(method, path, body) {
          if (method === 'GET')
            return {
              status: 200,
              data: {
                data: [
                  {
                    id: 'inv-' + name,
                    status: 'DRAFT',
                    customer_id: name,
                    contract_id: state.contract,
                    line_items: [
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
      })
    }
    return { state, open }
  }
  return { account, events, turn }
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
