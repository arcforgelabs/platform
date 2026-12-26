import test from 'node:test'
import assert from 'node:assert/strict'
import { DatabaseSync } from 'node:sqlite'
import { randomUUID } from 'node:crypto'
import { nativePart, responsesWirePart } from '../agent-lab/native-receipt.mjs'
import * as bedrock from '../clawrouter/bedrock-au.mjs'
import * as ember from '../clawrouter/cloudflare-ember.mjs'
import { bedrockMeter } from './bedrock-meter.mjs'
import { compareSupplier } from './supplier-check.mjs'

const tenant = 'c7k2mq',
  policy = 'box_bbc123'
const newId = () => 'inference-' + randomUUID()
const reply = (input, output, cached = 0, extra = {}) => ({
  object: 'response',
  status: 'completed',
  output: [{ type: 'reasoning' }, { type: 'message' }],
  usage: {
    input_tokens: input,
    output_tokens: output,
    total_tokens: input + output,
    input_tokens_details: { cached_tokens: cached },
  },
  ...extra,
})
const native = (id, input, output, cached, micros) =>
  nativePart(
    {
      tenant_id: tenant,
      policy_id: policy,
      credential_id: policy + '_key',
      request_id: id,
      grant_key: 'oauth/tenants/' + tenant + '/' + ember.provider,
      provider: ember.provider,
      model: ember.model,
      input_tokens: input,
      output_tokens: output,
      cached_input_tokens: cached,
      actual_cost_micros: micros,
    },
    tenant,
    policy,
    ember
  )
const wire = (id, supplierId, ...usage) =>
  responsesWirePart(id, JSON.stringify(reply(...usage)), false, supplierId)
function open(db, options) {
  return bedrockMeter({
    account: 'a',
    db,
    metric: 'metric',
    product: 'shared',
    capMicros: 50000,
    toAudE8: (n) => Math.ceil(n * 0.15),
    payer: () => ({ customer: 'a', contract: 'contract-a' }),
    validate: async () => {},
    balance: async () => ({ balanceE8: 100000000, commits: [] }),
    metronome: async () => ({ status: 200, data: { data: [] } }),
    routes: [bedrock, ember],
    ...options,
  })
}
function database(t) {
  const db = new DatabaseSync(':memory:')
  t.after(() => db.close())
  return db
}

test('Ember prices match the published token rates', () => {
  // 97 input and 914 output tokens, from the example in Cloudflare's model page.
  assert.equal(ember.ratedUsage(97, 914, 327).usdNanos, 97 * 70 + 914 * 350)
  assert.equal(ember.ratedUsage(1000, 0, 16, 800).usdNanos, 200 * 70 + 800 * 2)
  assert.throws(() => ember.ratedUsage(1000, 0, 16, 1001))
  assert.throws(() => ember.ratedUsage(1000, 0, 70, 800))
  assert.throws(() => bedrock.ratedUsage(1000, 0, 110, 1))
  assert.equal('cachedInputTokens' in bedrock.ratedUsage(8, 1, 2), false)
})

test('a Responses reply is evidence only when it is whole and priced by tokens', () => {
  const id = newId(),
    log = randomUUID()
  const line = (type, response) =>
    'data: ' + JSON.stringify({ type, response }) + '\n\n'
  const done = line('response.completed', reply(8, 1, 4))
  const start = line('response.created', { object: 'response' })
  const expected = {
    id,
    part: 'wire',
    inputTokens: 8,
    outputTokens: 1,
    supplierId: log,
    cachedInputTokens: 4,
  }
  for (const text of [start + done, start + done + 'data: [DONE]\n\n'])
    assert.deepEqual(responsesWirePart(id, text, true, log), expected)
  for (const text of [start, start + 'data: [DONE]\n\n', done + done, start + done.slice(0, -5), line('response.failed', reply(8, 1)) + done])
    assert.throws(() => responsesWirePart(id, text, true, log))
  const limited = reply(8, 1, 0, { status: 'incomplete' })
  assert.equal(responsesWirePart(id, JSON.stringify(limited), false, log).outputTokens, 1)
  for (const bad of [reply(8, 1, 9), reply(8, 1, 0, { status: 'failed' }), reply(8, 1, 0, { output: [{ type: 'web_search_call' }] })])
    assert.throws(() => responsesWirePart(id, JSON.stringify(bad), false, log))
  assert.throws(() => responsesWirePart(id, JSON.stringify(reply(8, 1)), false, undefined))
})

test('Bedrock and Ember share one cap and keep their own prices', async (t) => {
  const db = database(t)
  const m = open(db, { capMicros: 15000 })
  const a = newId(),
    b = newId(),
    c = newId()
  assert.equal((await m.reserve({ id: a, paired: true })).funded, true)
  assert.equal((await m.reserve({ id: b, paired: true, model: ember.model })).funded, true)
  // Holds: 8054 + 6022 micros. The cap has no room for a third call on either route.
  assert.equal((await m.reserve({ id: c, model: ember.model })).funded, false)
  await assert.rejects(m.reserve({ id: c, model: 'cloudflare/other' }))
  // An Ember receipt cannot settle a Bedrock hold at the Ember price.
  // One input token costs one micro on both, so the model itself must be checked.
  assert.throws(() => m.record(native(a, 1, 0, 0, 1)))
  const log = randomUUID()
  assert.equal(m.record(wire(b, log, 1000, 100, 800)), false)
  // The two halves must agree on cached tokens, because they change the price.
  assert.throws(() => m.record(native(b, 1000, 100, 700, 58)))
  assert.equal(m.record(native(b, 1000, 100, 800, 51)), true)
  const row = db.prepare('SELECT * FROM inference_calls WHERE id=?').get(b)
  assert.equal(row.supplier_id, log)
  assert.equal(JSON.parse(row.rating).usdNanos, 50600)
  assert.equal(row.amount_e8, 7590)
})

test('rows from before this change still settle as Bedrock with the same stored rating', async (t) => {
  const db = database(t)
  const id = newId()
  await open(db, { routes: undefined }).reserve({ id, paired: true })
  db.exec('DROP INDEX inference_supplier; ALTER TABLE inference_calls DROP COLUMN model; ALTER TABLE inference_calls DROP COLUMN supplier_id')
  const m = open(db)
  m.record({ id, part: 'wire', inputTokens: 8, outputTokens: 1 })
  assert.equal(m.supplierCalls(undefined, '2000', '3000')[0].model, bedrock.model)
  assert.equal(m.record({ id, part: 'native', inputTokens: 8, outputTokens: 1, costMicros: 2 }), true)
  assert.equal(
    db.prepare('SELECT rating FROM inference_calls').get().rating,
    `{"model":"${bedrock.model}","inputTokens":8,"outputTokens":1,"costMicros":2,"usdNanos":1430}`
  )
})

test('the supplier comparison finds each kind of gap', async (t) => {
  const m = open(database(t))
  const ids = [newId(), newId(), newId(), newId()]
  const logs = ids.map(() => randomUUID())
  for (const id of ids) await m.reserve({ id, paired: true, model: ember.model })
  for (const i of [0, 1, 2]) {
    m.record(wire(ids[i], logs[i], 1000, 100))
    m.record(native(ids[i], 1000, 100, 0, 105))
  }
  m.record(wire(ids[3], logs[3], 1000, 100))
  assert.throws(() => m.record(wire(ids[3], logs[0], 1000, 100)))
  const log = (id, extra) => ({
    id, provider: 'meta', model: ember.profile, cached: false, success: true,
    tokens_in: 1000, tokens_out: 100, cost: 0.000105, ...extra,
  })
  const read = (...result) => ember.supplierRecords({ success: true, result })
  const calls = m.supplierCalls(ember.model, '2000', '3000')
  const extra = randomUUID()
  const report = compareSupplier(calls, read(
    log(logs[0]), log(logs[1], { tokens_out: 101 }), log(logs[3]), log(extra),
    log(randomUUID(), { success: false, tokens_in: null, tokens_out: null, cost: 0 })
  ))
  assert.deepEqual(report, {
    matched: 1, different: [ids[1]], priced: [], unsettled: [ids[3]], unknown: [extra],
    missing: [ids[2]], unlinked: [], ourUsdNanos: 315000, supplierUsdNanos: 420000, agrees: false,
  })
  const settled = calls.filter((c) => c.rating)
  assert.equal(compareSupplier(settled, read(...logs.slice(0, 3).map((id) => log(id)))).agrees, true)
  // The log has no cached token count, so only the cost shows a missed discount.
  const dear = compareSupplier([settled[0]], read(log(logs[0], { cost: 0.00015 })))
  assert.deepEqual([dear.priced, dear.agrees], [[ids[0]], false])
  const held = { id: 'held', model: ember.model, supplierId: null, rating: null }
  assert.deepEqual(compareSupplier([held], []).unlinked, ['held'])
  assert.equal(m.supplierCalls(undefined, '2000', '3000').length, 0)
  assert.throws(() => read(log(extra, { cached: true })))
  assert.throws(() => compareSupplier([], read(log(extra), log(extra))))
})

test('a call that still holds money never agrees, whatever the supplier shows', async (t) => {
  const m = open(database(t))
  const id = newId(),
    log = randomUUID()
  await m.reserve({ id, paired: true, model: ember.model })
  m.record(wire(id, log, 1000, 100))
  const calls = m.supplierCalls(ember.model, '2000', '3000')
  const failed = { supplierId: log, model: ember.model, success: false, inputTokens: 0, outputTokens: 0, usdNanos: 0 }
  for (const records of [[], [failed]]) {
    const report = compareSupplier(calls, records)
    assert.deepEqual([report.unsettled, report.missing, report.agrees], [[id], [], false])
  }
})

test('request headers keep prompts out of logs and refuse personal caller IDs', () => {
  const requestId = newId()
  const headers = ember.requestHeaders({ gateway: 'platform-lab', callerId: policy, requestId })
  assert.equal(headers['cf-aig-collect-log-payload'], 'false')
  assert.deepEqual(JSON.parse(headers['cf-aig-metadata']), { caller_id: policy, request_id: requestId })
  assert.throws(() => ember.requestHeaders({ gateway: 'platform-lab', callerId: 'person@example.com', requestId }))
})
