import assert from 'node:assert/strict'
import { test } from 'node:test'
import { DatabaseSync } from 'node:sqlite'
import { prepaidObject } from './prepaid-dispatch.mjs'
import { PrepaidIdentity, identityBytes } from './prepaid-identity.mjs'

const keypair = () => crypto.subtle.generateKey('Ed25519', false, ['sign', 'verify'])
const gateway = await keypair()
const object = await keypair()
const sign = async (keys, bytes) => Buffer.from(
  await crypto.subtle.sign('Ed25519', keys.privateKey, bytes)).toString('hex')
const account = 'c00001'
const freezeId = 'a'.repeat(64)
const freeze = { op: 'freeze', expectedRevision: 7, previousFreezeId: null, freezeId,
  legacyEvidence: 'b'.repeat(64) }
const binding = { account, customer: 'cust', contract: 'con', grantId: 'grant', purchase: 'p',
  project: 'proj_fixture', serviceAccountId: 'svc', keyRef: 'id1', provider: 'openai',
  version: 1, secretRef: 'prod/openai/c00001/v1' }
const replace = { op: 'replace', expectedRevision: 7, freezeId, binding,
  responsesOnly: true, custodyEvidence: 'c'.repeat(64) }
const routes = [{ resource: 'b00001', policy: 'box_b00001', credentialId: 'box_b00001_key',
  generation: 'one', model: 'model.1', priceId: 'rate' }]
const resume = { op: 'resume', expectedRevision: 8, freezeId, routes, leaseExpires: Date.now() + 60000 }
const rotate = { op: 'freeze', previousFreezeId: freezeId, freezeId: 'd'.repeat(64),
  expectedRevision: 8, legacyEvidence: null }

function fixture(t) {
  const db = new DatabaseSync(':memory:')
  t.after(() => db.close())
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
  const Dispatch = prepaidObject(class { constructor(ctx, env) { this.ctx = ctx; this.env = env } })
  new Dispatch({ storage }, {})
  const open = (signer = bytes => sign(object, bytes)) =>
    new PrepaidIdentity(storage, account, gateway.publicKey, signer)
  let n = 0
  const prepare = async data => {
    const at = Date.now()
    const command = { account, nonce: (++n).toString(16).padStart(64, '0'), at, expires: at + 60000, ...data }
    return { command, signature: await sign(gateway, identityBytes('command', command)) }
  }
  const call = async (data = { op: 'read' }) => {
    const request = await prepare(data)
    const { receipt, signature } = await open().execute(request)
    assert.equal(receipt.nonce, request.command.nonce)
    assert.ok(await crypto.subtle.verify('Ed25519', object.publicKey,
      Buffer.from(signature, 'hex'), identityBytes('receipt', receipt)))
    return receipt
  }
  return { call, open, prepare, db, storage }
}

test('signed bootstrap and replacement require trusted evidence, exact tenant, fresh nonce and immutable custody', async t => {
  const { call, prepare, open } = fixture(t)
  await assert.rejects(call())
  for (const bad of [{ legacyEvidence: null }, { account: 'c00002' }, { expires: 1 }]) {
    await assert.rejects(call({ ...freeze, ...bad }))
  }
  const request = await prepare(freeze)
  request.command.expectedRevision++
  await assert.rejects(open().execute(request))
  request.command.expectedRevision--
  const { receipt } = await open().execute(request)
  assert.equal(receipt.legacyVerified, true)
  await assert.rejects(open().execute(request))
  for (const bad of [{ responsesOnly: false }, { custodyEvidence: null }, { expectedRevision: 0 },
    { binding: { ...binding, secretRef: 'other' } }, { binding: { ...binding, value: 'extra' } }]) {
    await assert.rejects(call({ ...replace, ...bad }))
  }
  await assert.rejects(open(() => { throw Error('lost') }).execute(await prepare(replace)))
  const read = await call()
  assert.deepEqual(read.binding, binding)
  assert.equal(read.revision, 8)
  assert.equal(read.frozen, true)
  assert.equal(read.exclusive, true)
  await assert.rejects(call(replace))
})

test('tenant freeze clears every dispatch row, stale epochs cannot resume or rotate, duplicate routes roll back', async t => {
  const { call, db } = fixture(t)
  await call(freeze)
  await call(replace)
  const rows = () => db.prepare('SELECT binding FROM prepaid_identity').all()
  await assert.rejects(call({ ...resume, routes: [...routes, ...routes] }))
  assert.equal(rows().length, 0)
  await call(resume)
  const b = JSON.parse(rows()[0].binding)
  assert.equal(b.freezeId, freezeId)
  assert.equal(b.revision, 8)
  assert.equal(b.active, true)
  await call(rotate)
  assert.equal(rows().length, 0)
  await assert.rejects(call(resume))
  await assert.rejects(call({ ...rotate, previousFreezeId: rotate.freezeId, freezeId }))
  const next = { ...replace, expectedRevision: 8, freezeId: rotate.freezeId,
    binding: { ...binding, version: 2, secretRef: 'prod/openai/c00001/v2', keyRef: 'id2' } }
  await assert.rejects(call({ ...next, freezeId }))
  for (const bad of [{ keyRef: 'id1' }, { customer: 'other' }, { version: 3 }]) {
    await assert.rejects(call({ ...next, binding: { ...next.binding, ...bad } }))
  }
  assert.equal((await call(next)).revision, 9)
  await assert.rejects(call({ ...resume, freezeId: rotate.freezeId }))
})

test('open allowance or unresolved dispatch prevents drain while freeze remains durable', async t => {
  const { call, db } = fixture(t)
  await call(freeze)
  await call(replace)
  await call(resume)
  db.exec("INSERT INTO prepaid_pools VALUES ('pool','terms',1,0)")
  assert.equal((await call(rotate)).drained, false)
  const again = { ...resume, freezeId: rotate.freezeId }
  await assert.rejects(call(again))
  db.exec("UPDATE prepaid_pools SET closed=1; INSERT INTO prepaid_dispatch VALUES ('req','hold','digest',1)")
  assert.equal((await call()).drained, false)
  await assert.rejects(call(again))
  db.exec("INSERT INTO prepaid_usage VALUES ('hold','req','generation','supplier','{}')")
  assert.equal((await call()).drained, true)
  assert.equal((await call(again)).frozen, false)
  db.exec('DELETE FROM prepaid_identity')
  await assert.rejects(call())
})

test('private object checks identity authority and signs the installed readback', async t => {
  const { storage, prepare } = fixture(t)
  const Dispatch = prepaidObject(class { constructor(ctx, env) { this.ctx = ctx; this.env = env } })
  const env = {
    ARC_PREPAID_CONTROL: 'enabled', ARC_PREPAID_IDENTITY: 'enabled',
    ARC_PREPAID_DISPATCH: { idFromName: a => a },
    ARC_IDENTITY_VERIFY_KEY: Buffer.from(await crypto.subtle.exportKey('raw', gateway.publicKey)).toString('hex'),
    ARC_IDENTITY_RECEIPTS: { signReceipt(a, bytes) { assert.equal(a, account); return sign(object, bytes) } },
  }
  const tenant = new Dispatch({ storage, id: { equals: a => a === account } }, env)
  const request = await prepare(freeze)
  env.ARC_PREPAID_IDENTITY = 'disabled'
  await assert.rejects(tenant.identity(request))
  env.ARC_PREPAID_IDENTITY = 'enabled'
  const { receipt, signature } = await tenant.identity(request)
  assert.equal(receipt.frozen, true)
  assert.ok(await crypto.subtle.verify('Ed25519', object.publicKey,
    Buffer.from(signature, 'hex'), identityBytes('receipt', receipt)))
})

test('oversize route projection rolls back before it can strand the tenant', async t => {
  const { call } = fixture(t)
  await call(freeze)
  await call(replace)
  const many = Array.from({ length: 120 }, (_, i) => {
    const resource = 'b' + String(i).padStart(5, '0')
    return { ...routes[0], resource, policy: 'box_' + resource, credentialId: 'box_' + resource + '_key' }
  })
  await assert.rejects(call({ ...resume, routes: many }))
  assert.equal((await call()).frozen, true)
  assert.equal((await call(resume)).frozen, false)
})
