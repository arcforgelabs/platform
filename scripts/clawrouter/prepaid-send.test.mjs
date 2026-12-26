import assert from 'node:assert/strict'
import { DatabaseSync } from 'node:sqlite'
import { test } from 'node:test'
import { createHash } from 'node:crypto'
import { prepaidObject } from './prepaid-dispatch.mjs'
import { allowanceBytes } from './prepaid-allowance.mjs'
import { prepaidRoute } from './prepaid-route.mjs'
import { installFence } from './prepaid-fence.mjs'
import { admissionBytes, dedicatedSender, operationBytes } from './prepaid-send.mjs'

const scoped = account => 'req_' + createHash('sha256')
  .update(JSON.stringify([account, 'r1'])).digest('hex')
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
  return { send, state, ticket, calls, sign, db }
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
  assert.equal(init.redirect, 'manual')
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

test('box routing requires explicit ownership and sends only the claimed text operation', async t => {
  const { send, state, ticket, calls, sign } = await fixture(t)
  Object.assign(ticket.claim, { requestId: scoped(state.account), policy: 'box_b00001', resource: 'b00001' })
  Object.assign(state, ticket.claim)
  ticket.signature = await sign(ticket)
  const catalog = 'openai/model.1'
  const auth = { policyId: state.policy, authType: 'proxy_key', credentialId: state.policy + '_key',
    policy: { generation: 'one', enabled: true, tokenRole: 'service',
      tenantId: state.account, providers: ['openai'], models: [catalog] } }
  const select = () => ({ catalog, model: state.model,
    request: new Request('https://router.invalid/v1/responses', {
      method: 'POST', headers: { 'idempotency-key': 'r1' },
    }),
    body: { input: ticket.input, model: catalog, max_output_tokens: 32 },
  })
  let mode = 'dedicated'
  const wire = { claim: ticket.claim, priceId: ticket.priceId, maximumE8: ticket.maximumE8,
    sha256: ticket.sha256, signature: Buffer.from(ticket.signature).toString('hex') }
  let result = { status: 'claimed', ticket: wire }
  const operations = []
  const env = {
    ARC_PREPAID_WALLET: { async fetch(request) {
      const { nonce, payload } = await request.json()
      if (request.url === 'https://wallet.internal/v1/classify') return Response.json({ nonce, mode })
      assert.equal(request.url, 'https://wallet.internal/v1/admit')
      operations.push(payload)
      return Response.json({ nonce, ...result })
    } },
    ARC_PREPAID_DISPATCH: { getByName: account => account === state.account && { dispatch: send } },
  }
  assert.equal((await prepaidRoute({}, auth, select)).status, 503)
  assert.equal((await prepaidRoute(env, auth)).status, 403)
  assert.equal((await prepaidRoute(env, { ...auth, authType: 'access' }, select)).status, 403)
  assert.equal((await prepaidRoute(env, auth, () => ({ ...select(), body: {
    ...select().body, background: true,
  } }))).status, 403)
  mode = 'pending'
  assert.equal((await prepaidRoute(env, auth, select)).status, 503)
  mode = 'legacy'
  assert.equal(await prepaidRoute(env, auth, select), null)
  mode = 'dedicated'
  assert.equal(operations.length, 0)
  for (const [status, code] of [['insufficient', 402], ['duplicate', 409], ['unverified', 503]]) {
    result = { status }
    assert.equal((await prepaidRoute(env, auth, select)).status, code)
  }
  const other = { ...auth, policy: { ...auth.policy, tenantId: 'c00002' } }
  const dispatch = env.ARC_PREPAID_DISPATCH
  env.ARC_PREPAID_DISPATCH = { getByName: () => ({ dispatch: send }) }
  result = { status: 'duplicate' }
  assert.equal((await prepaidRoute(env, other, select)).status, 409)
  assert.equal(operations.at(-1).requestId, scoped('c00002'))
  assert.notEqual(operations.at(-1).requestId, operations.at(-2).requestId)
  env.ARC_PREPAID_DISPATCH = dispatch
  result = { status: 'claimed', ticket: { ...wire, input: 'different' } }
  assert.equal((await prepaidRoute(env, auth, select)).status, 503)
  assert.equal(calls.length, 0)
  result = { status: 'claimed', ticket: wire }
  const replies = await Promise.all([prepaidRoute(env, auth, select), prepaidRoute(env, auth, select)])
  assert.deepEqual(replies.map(r => r.status).sort(), [200, 503])
  assert.equal(calls.length, 1)
  assert.deepEqual(operations.at(-1), { account: 'c00001', policy: 'box_b00001',
    generation: 'one', credentialId: 'box_b00001_key', resource: 'b00001', requestId: scoped('c00001'),
    catalog, model: 'model.1', input: 'hello', outputLimit: 32 })
})

async function objectFixture(t, local = false) {
  const { state, ticket, db } = await fixture(t)
  if (local) Object.assign(state, { policy: 'box_b00001', resource: 'b00001',
    generation: 'one', credentialId: 'box_b00001_key' })
  const { credential, ...metadata } = state
  const identity = { ...metadata, expires: Date.now() + 60000, identityVerified: true, responsesOnly: true }
  const storage = {
    sql: { exec(query, ...args) {
      const stmt = db.prepare(query)
      return stmt.columns().length ? stmt.all(...args) : stmt.run(...args)
    } },
    transactionSync(fn) {
      db.exec('BEGIN IMMEDIATE')
      try { fn(); db.exec('COMMIT') } catch (e) { db.exec('ROLLBACK'); throw e }
    },
  }
  const ctx = { storage, id: { equals: name => name === state.account } }
  const change = values => db.prepare('INSERT OR REPLACE INTO prepaid_identity VALUES(?, ?, ?)')
    .run(state.policy, state.resource, JSON.stringify({ ...identity, ...values }))
  let reads = 0, sends = 0
  const reply = { object: 'response', id: 'resp_fixture', model: state.model, status: 'completed',
    error: null, output: 'private response',
    usage: { input_tokens: 50, output_tokens: 20, total_tokens: 70, input_tokens_details: { cached_tokens: 5 } } }
  const published = []
  const env = {
    ARC_PREPAID_WALLET: { async fetch(request) {
      assert.equal(request.url, 'https://wallet.internal/v1/observe')
      const { nonce, payload } = await request.json()
      published.push(payload)
      return Response.json({ nonce, status: 'recorded' })
    } },
    ARC_PREPAID_DISPATCH: { idFromName: name => name },
    ARC_PREPAID_VERIFY_KEY: Buffer.from(await crypto.subtle.exportKey('raw', keys.publicKey)).toString('hex'),
    ARC_PREPAID_CUSTODY: { readDedicated(owner) {
      reads++
      return { ...owner, credential, responsesOnly: true }
    } },
  }
  class Base { constructor(ctx, env) { this.ctx = ctx; this.env = env } }
  const ObjectClass = prepaidObject(Base, () => {
    sends++
    return Response.json(reply, { headers: { 'x-request-id': 'req_test' } })
  })
  const open = () => new ObjectClass(ctx, env)
  const object = open()
  change({})
  const usage = () => open().usage(state.account, ticket.claim.requestId, ticket.claim.reservationId)
  return { object, open, ticket, change, env, reply, usage, published, db, reads: () => reads, sends: () => sends }
}

test('private object commits one usage receipt and supports restart and repeat read', async t => {
  const f = await objectFixture(t)
  const replies = await Promise.allSettled([f.object.dispatch(f.ticket), f.object.dispatch(f.ticket)])
  assert.equal(replies.filter(item => item.status === 'fulfilled').length, 1)
  await assert.rejects(f.open().dispatch(f.ticket), /held/)
  assert.equal(f.sends(), 1)
  const { expires, freezeId, ...expected } = f.ticket.claim
  const receipt = f.usage()
  assert.deepEqual(receipt, { status: 'observed', sha256: f.ticket.sha256, providerRequest: 'req_test',
    event: { ...expected, generationId: 'resp_fixture', input: 50, output: 20, cached: 5 } })
  assert.deepEqual(f.usage(), receipt)
  assert.deepEqual(f.published, [receipt])
  assert.throws(() => f.object.usage('c00002', 'r1', 'hold1'), /held/)
  assert.deepEqual(f.object.usage('c00001', 'other', 'hold1'), { status: 'held' })
})

test('ambiguous response leaves consumed ticket held without a usage receipt', async t => {
  const f = await objectFixture(t)
  f.reply.usage.input_tokens_details.cached_tokens = 51
  await assert.rejects(f.object.dispatch(f.ticket), /held/)
  assert.deepEqual(f.usage(), { status: 'held' })
  assert.deepEqual(f.published, [])
  await assert.rejects(f.open().dispatch(f.ticket), /held/)
  assert.equal(f.sends(), 1)
})

test('private observation acknowledgement loss retains receipt and prevents duplicate egress', async t => {
  const f = await objectFixture(t)
  let posts = 0
  f.env.ARC_PREPAID_WALLET.fetch = () => { posts++; throw Error('private bridge failure') }
  await assert.rejects(f.object.dispatch(f.ticket), /held/)
  assert.equal(f.usage().status, 'observed')
  await assert.rejects(f.open().dispatch(f.ticket), /held/)
  assert.equal(posts, 1)
  assert.equal(f.sends(), 1)
})

test('tenant, expiry, freeze and mid-lookup revision changes cannot send', async t => {
  const f = await objectFixture(t)
  for (const stale of [{ expires: Date.now() }, { frozen: true }, { project: 'proj_other' }]) {
    f.change(stale)
    await assert.rejects(f.object.dispatch(f.ticket), /held/)
  }
  assert.equal(f.reads(), 0)
  f.change({})
  const read = f.env.ARC_PREPAID_CUSTODY.readDedicated
  f.env.ARC_PREPAID_CUSTODY.readDedicated = owner => {
    f.change({ revision: 3 })
    return read(owner)
  }
  await assert.rejects(f.object.dispatch(f.ticket), /held/)
  assert.equal(f.reads(), 1)
  assert.equal(f.sends(), 0)
  assert.deepEqual(f.usage(), { status: 'held' })
})

async function localFixture(t) {
  t.mock.timers.enable({ apis: ['Date'], now: 86400001 })
  const f = await objectFixture(t, true)
  const { requestId, reservationId, supplier, ...owner } = f.ticket.claim
  const allowance = { ...owner, allowanceId: 'edge_pool_' + 'a'.repeat(32),
    policy: 'box_b00001', generation: 'one', credentialId: 'box_b00001_key',
    resource: 'b00001', priceId: 'daily', maxInputBytes: 5, maxOutputTokens: 32, maximumE8: 37050, calls: 2 }
  const signature = Buffer.from(await crypto.subtle.sign(
    'Ed25519', keys.privateKey, allowanceBytes(allowance))).toString('hex')
  const wire = { allowance, signature }
  const op = { account: allowance.account, policy: allowance.policy, generation: allowance.generation,
    credentialId: allowance.credentialId, model: allowance.model, resource: allowance.resource,
    input: 'hello', outputLimit: 32, requestId, catalog: 'openai/model.1' }
  const auth = { policyId: op.policy, credentialId: op.credentialId, authType: 'proxy_key',
    policy: { tenantId: op.account, enabled: true, tokenRole: 'service', generation: op.generation,
      providers: ['openai'], models: [op.catalog] } }
  f.env.ARC_PREPAID_MODE = 'allowance'
  f.env.ARC_PREPAID_DISPATCH.getByName = account => account === op.account && f.object
  delete f.env.ARC_PREPAID_WALLET
  const send = (key = requestId) => prepaidRoute(f.env, auth, () => ({
    request: new Request('https://router.invalid/v1/responses', {
      method: 'POST', headers: { 'idempotency-key': key },
    }), model: op.model, catalog: op.catalog,
    body: { model: op.catalog, input: op.input, max_output_tokens: op.outputLimit },
  }))
  const address = [op.account, allowance.allowanceId]
  return { ...f, wire, op, send, address }
}

test('pilot permits only pinned legacy owners and keeps the selected tenant prepaid', async t => {
  const f = await localFixture(t)
  const dedicated = [f.op.account, f.op.policy, f.op.generation, 'dedicated']
  const legacy = ['c00002', 'box_b00002', 'two', 'legacy']
  const owner = { policyId: legacy[1], credentialId: legacy[1] + '_key',
    policy: { tenantId: legacy[0], generation: legacy[2], enabled: true } }
  f.env.ARC_PREPAID_PILOT = JSON.stringify([dedicated, legacy])
  assert.equal(await prepaidRoute(f.env, owner), null)
  for (const change of [{ tenantId: f.op.account }, { tenantId: 'c00003' }, { generation: 'new' }]) {
    assert.equal((await prepaidRoute(f.env, { ...owner, policy: { ...owner.policy, ...change } })).status, 503)
  }
  assert.equal((await prepaidRoute(f.env, { ...owner, credentialId: f.op.credentialId })).status, 503)
  assert.equal((await f.send()).status, 503)
  await f.object.installAllowance(f.wire)
  f.env.ARC_PREPAID_SEND = 'enabled'
  assert.equal((await f.send()).status, 200)
  assert.equal((await f.send()).status, 409)
  for (const rows of [[], [legacy], [legacy, dedicated], [dedicated, legacy, legacy],
    [dedicated, legacy, [f.op.account, 'box_b00003', 'one', 'legacy']]]) {
    f.env.ARC_PREPAID_PILOT = JSON.stringify(rows)
    assert.equal((await prepaidRoute(f.env, owner)).status, 503)
    assert.equal((await f.send('other')).status, 503)
  }
  assert.equal(f.reads(), 1)
})

test('limited pool works offline, survives restart and terminally closes', async t => {
  const f = await localFixture(t)
  const { allowanceId } = f.wire.allowance
  assert.equal((await f.send()).status, 503)
  assert.deepEqual(await f.object.installAllowance(f.wire), { allowanceId, closed: false, consumed: 0 })
  assert.equal((await f.send()).status, 503)
  f.env.ARC_PREPAID_SEND = 'enabled'
  const race = await Promise.all([f.send(), f.send()])
  assert.deepEqual(race.map(r => r.status).sort(), [200, 409])
  assert.equal(f.reads(), 1)
  const slot = f.open().allowanceSlot(...f.address, 1)
  assert.equal(slot.reservationId, 'allow_' + allowanceId + '_1')
  assert.equal(slot.sha256, slot.receipt.sha256)
  assert.equal(slot.receipt.event.at, slot.at)
  assert.equal(slot.receipt.event.requestId, scoped(f.op.account))
  assert.equal(slot.receipt.event.reservationId, slot.reservationId)
  const restarted = f.open()
  const second = { ...f.op, requestId: 'next' }
  await assert.rejects(restarted.dispatchAllowance(second), /held/)
  assert.equal((await restarted.installAllowance(f.wire)).consumed, 1)
  f.reply.usage.total_tokens = 0
  await assert.rejects(restarted.dispatchAllowance(second), /held/)
  assert.deepEqual(restarted.allowanceSlot(...f.address, 2).receipt, { status: 'held' })
  assert.equal((await f.send('third')).status, 402)
  const end = { allowanceId, closed: true, consumed: 2 }
  assert.deepEqual(restarted.closeAllowance(...f.address), end)
  assert.deepEqual(f.open().closeAllowance(...f.address), end)
  await assert.rejects(restarted.installAllowance(f.wire), /held/)
  assert.equal((await f.send()).status, 503)
  assert.equal(f.sends(), 2)
  assert.equal(f.reads(), 2)
})

test('local allowance rejects forgery, wrong lease, unsupported limits and ticket fallback', async t => {
  const f = await localFixture(t)
  const { allowance } = f.wire
  f.env.ARC_PREPAID_SEND = 'enabled'
  for (const bad of [{ maximumE8: 1 }, { calls: 1001 }, { ceilingMicros: 50001 }, { expires: allowance.expires + 1 }]) {
    await assert.rejects(f.object.installAllowance({ ...f.wire, allowance: { ...allowance, ...bad } }), /held/)
  }
  assert.equal(f.reads(), 0)
  await f.object.installAllowance(f.wire)
  for (const bad of [{ input: '🌏🌏' }, { outputLimit: 33 }, { generation: 'two' },
    { requestId: 'allow_fake' }, { account: 'c00002' }, { model: 'other' }]) {
    await assert.rejects(f.object.dispatchAllowance({ ...f.op, ...bad }), /held/)
  }
  f.env.ARC_PREPAID_MODE = 'ticket'
  await assert.rejects(f.object.dispatch(f.ticket), /held/)
  f.env.ARC_PREPAID_MODE = 'allowance'
  f.change({ frozen: true })
  assert.equal((await f.send()).status, 503)
  f.change({})
  t.mock.timers.tick(60000)
  assert.equal((await f.send()).status, 503)
  assert.equal(f.sends(), 0)
  assert.equal(f.reads(), 1)
  assert.equal(f.object.closeAllowance(...f.address).consumed, 0)
})

test('closing before installation fences delayed delivery forever', async t => {
  const f = await localFixture(t)
  assert.equal(f.object.closeAllowance(...f.address).consumed, 0)
  await assert.rejects(f.open().installAllowance(f.wire), /held/)
  assert.equal(f.reads(), 0)
})

test('dispatch fence failure rolls back slot consumption atomically', async t => {
  const f = await localFixture(t)
  f.env.ARC_PREPAID_SEND = 'enabled'
  await f.object.installAllowance(f.wire)
  const reservation = 'allow_' + f.address[1] + '_1'
  f.db.prepare('INSERT INTO prepaid_dispatch VALUES (?, ?, ?, ?)').run('old', reservation, 'hash', 1)
  assert.equal((await f.send()).status, 503)
  assert.equal(f.sends(), 0)
  assert.equal(f.object.closeAllowance(...f.address).consumed, 0)
  assert.throws(() => f.object.allowanceSlot(...f.address, 1), /held/)
})
