import assert from 'node:assert/strict'
import { DatabaseSync } from 'node:sqlite'
import { test } from 'node:test'
import { createHash } from 'node:crypto'
import { installFence } from './prepaid-fence.mjs'
import { admissionBytes, dedicatedSender, operationBytes } from './prepaid-send.mjs'

const keys = await crypto.subtle.generateKey('Ed25519', false, ['sign', 'verify'])

async function fixture(t) {
  const db = new DatabaseSync(':memory:')
  t.after(() => db.close())
  const storage = {
    sql: { exec: (query, ...args) => db.prepare(query).run(...args) },
    transactionSync(fn) {
      db.exec('BEGIN IMMEDIATE')
      try { fn(); db.exec('COMMIT') } catch (e) { db.exec('ROLLBACK'); throw e }
    },
  }
  installFence(storage)
  const at = Date.now()
  const claim = { account: 'c00001', customer: 'customer', contract: 'contract',
    grantId: 'grant', purchase: 'purchase', project: 'proj_fixture', serviceAccountId: 'svc',
    keyRef: 'key', version: 1, revision: 2, policy: 'policy', resource: 'box',
    freezeId: 'a'.repeat(64), supplier: 'openai', requestId: 'r1', reservationId: 'hold1',
    model: 'model.1', at, expires: at + 60000, ceilingMicros: 247 }
  const input = 'hello'
  const body = operationBytes(claim.model, input, 32)
  const ticket = { claim, input, outputLimit: 32, priceId: 'daily', maximumE8: 37050,
    sha256: createHash('sha256').update(body).digest('hex') }
  const sign = async row => new Uint8Array(await crypto.subtle.sign(
    'Ed25519', keys.privateKey, admissionBytes(row)))
  ticket.signature = await sign(ticket)
  const state = { ...claim, mode: 'dedicated', active: true, frozen: false, fallback: false,
    priceId: 'daily', credential: ['sk', 'proj', 'synthetic'].join('-') }
  const calls = []
  const send = dedicatedSender({ storage, account: state.account, walletPublicKey: keys.publicKey,
    current: () => state, transport(url, init) {
      calls.push({ url, init })
      if (state.lost) throw Error('private transport detail')
      return new Response('ok', { status: state.status ?? 200 })
    } })
  return { send, state, ticket, calls, sign }
}

test('canonical signer fixture and exact single egress', async t => {
  const { send, ticket, calls } = await fixture(t)
  const fixed = { ...ticket, claim: { ...ticket.claim, at: 1000, expires: 2000 } }
  const encoded = admissionBytes(fixed)
  assert.equal(createHash('sha256').update(encoded).digest('hex'), '5792acabb22c96a2b45fffc8c9461046eb363e85333f546d5b5c6dee328bdce5')
  const results = await Promise.allSettled([send(ticket), send(ticket)])
  assert.equal(results.filter(r => r.status === 'fulfilled').length, 1)
  assert.equal(calls.length, 1)
  const { url, init } = calls[0]
  assert.equal(url, 'https://api.openai.com/v1/responses')
  assert.equal(init.redirect, 'error')
  assert.equal(init.headers['openai-project'], ticket.claim.project)
  assert.equal(init.headers['x-client-request-id'], ticket.claim.requestId)
  assert.equal(new TextDecoder().decode(init.body),
    '{"model":"model.1","input":"hello","max_output_tokens":32,"store":false}')
})

test('forgery, price, changed operation and stale tenant state do not dispatch', async t => {
  const { send, ticket, calls, state, sign } = await fixture(t)
  for (const changed of [{ signature: new Uint8Array(64) }, { priceId: 'other' }, { maximumE8: 1 },
    { outputLimit: 33 }, { input: 'changed' }, { claim: { ...ticket.claim, ceilingMicros: 1000 } }]) {
    await assert.rejects(send({ ...ticket, ...changed }), /held/)
  }
  for (const change of [{ account: 'c00002' }, { expires: ticket.claim.at }, { keyRef: 'other' }]) {
    const altered = { ...ticket, claim: { ...ticket.claim, ...change } }
    await assert.rejects(send({ ...altered, signature: await sign(altered) }), /held/)
  }
  for (const [k, value] of Object.entries({ active: false, mode: 'legacy', fallback: true,
    grantId: 'other', resource: 'other', revision: 3, priceId: 'other', freezeId: 'b'.repeat(64) })) {
    const old = state[k]
    state[k] = value
    await assert.rejects(send(ticket), /held/)
    state[k] = old
  }
  const pending = send(ticket)
  state.frozen = true
  await assert.rejects(pending, /held/)
  assert.equal(calls.length, 0)
})

for (const scenario of [{ lost: true }, { status: 307 }, { status: 503 }]) {
  test('no retry after ' + JSON.stringify(scenario), async t => {
    const { send, ticket, state, calls } = await fixture(t)
    Object.assign(state, scenario)
    for (let i = 0; i < 2; i++) await assert.rejects(send(ticket), {
      message: 'Prepaid dispatch held for reconciliation',
    })
    assert.equal(calls.length, 1)
  })
}
