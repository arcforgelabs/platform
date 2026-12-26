import assert from 'node:assert/strict'
import { test } from 'node:test'
import { prepaidControl } from './prepaid-control.mjs'

function fixture() {
  const seen = []
  const account = 'c00001'
  const allowanceId = 'edge_pool_' + '1'.repeat(32)
  const nonce = '3'.repeat(32)
  const stub = {
    identity(payload) { seen.push(payload); return { receipt: {}, signature: '0'.repeat(128) } },
    installAllowance(payload) { seen.push(payload); return { allowanceId, consumed: 0, closed: false } },
    closeAllowance(a, id) { seen.push([a, id]); return { allowanceId: id, consumed: 1, closed: true } },
    allowanceSlot(a, id, slot) { seen.push([a, id, slot]); return { allowanceId: id, slot, receipt: { status: 'held' } } },
  }
  const env = { ARC_PREPAID_CONTROL: 'enabled',
    CLAWROUTER_ACCESS_TEAM_DOMAIN: 'arcforgelabs.cloudflareaccess.com',
    ARC_PREPAID_ACCESS_CLIENT_ID: '1'.repeat(32) + '.access',
    CLAWROUTER_ADMIN_TOKEN_SHA256: '0'.repeat(64),
    ARC_PREPAID_ACCESS_AUD: 'a'.repeat(64),
    ARC_PREPAID_DISPATCH: { getByName: name => name === account && stub },
  }
  const now = Math.floor(Date.now() / 1000)
  const token = { common_name: env.ARC_PREPAID_ACCESS_CLIENT_ID, sub: '', type: 'app',
    iat: now - 1, exp: now + 30, aud: [env.ARC_PREPAID_ACCESS_AUD], iss: 'https://' + env.CLAWROUTER_ACCESS_TEAM_DOMAIN }
  const admin = { auth: 'admin_token', role: 'admin' }
  const call = (action, payload, opts = {}) => {
    const request = new Request('https://clawrouter.arcforge.au/v1/admin/prepaid/' + action, {
      method: 'POST', body: JSON.stringify({ account, nonce, payload }),
      headers: { authorization: 'Bearer fixture', 'cf-access-jwt-assertion': 'synthetic',
        'content-type': 'application/json', ...opts.headers },
    })
    const verify = (raw, team, aud) => raw === 'synthetic' && team === env.CLAWROUTER_ACCESS_TEAM_DOMAIN &&
      aud === env.ARC_PREPAID_ACCESS_AUD && { ...token, ...opts.jwt }
    return prepaidControl(request, env, verify, () => ({ ...admin, ...opts.admin }))
  }
  return { call, account, nonce, allowanceId, seen, env }
}

test('control requires explicit release and both independent authorizations', async () => {
  const { call, allowanceId, seen, env } = fixture()
  for (const opts of [{ jwt: { common_name: 'other' } }, { jwt: { aud: ['foreign'] } },
    { jwt: { exp: 1 } }, { jwt: { sub: 'user' } }, { jwt: { email: 'staff@example.invalid' } },
    { admin: { auth: 'access' } }, { admin: { role: 'user' } },
    { headers: { 'cf-access-jwt-assertion': '' } }, { headers: { authorization: '' } },
    { headers: { origin: 'https://elsewhere.invalid' } }]) {
    assert.equal((await call('close', { allowanceId }, opts)).status, 403)
  }
  assert.equal((await call('close?x=1', { allowanceId })).status, 403)
  assert.equal((await call('install', { allowance: { account: 'c00002' }, signature: 'bad' })).status, 403)
  delete env.ARC_PREPAID_CONTROL
  assert.equal((await call('close', { allowanceId })).status, 404)
  assert.deepEqual(seen, [])
})

test('pilot control cannot install for a legacy account or a changed policy', async () => {
  const { call, account, allowanceId, env, seen } = fixture()
  env.ARC_PREPAID_MODE = 'allowance'
  env.ARC_PREPAID_PILOT = JSON.stringify([['c00002', 'box_b00002', 'two', 'dedicated'],
    [account, 'box_b00001', 'one', 'legacy']])
  assert.equal((await call('close', { allowanceId })).status, 403)
  env.ARC_PREPAID_PILOT = JSON.stringify([[account, 'box_b00001', 'one', 'dedicated']])
  const allowance = { account, allowanceId, policy: 'box_b00001', generation: 'two' }
  assert.equal((await call('install', { allowance, signature: 'synthetic' })).status, 403)
  assert.deepEqual(seen, [])
  allowance.generation = 'one'
  assert.equal((await call('install', { allowance, signature: 'synthetic' })).status, 200)
})

test('control echoes account and nonce and exposes only the three fixed RPCs', async () => {
  const { call, allowanceId, account, nonce, seen } = fixture()
  const installation = { allowance: { account, allowanceId }, signature: 'synthetic' }
  for (const [path, payload] of [['install', installation], ['close', { allowanceId }], ['slot', { allowanceId, slot: 1 }]]) {
    const response = await call(path, payload)
    assert.equal(response.status, 200)
    assert.match(response.headers.get('cache-control'), /no-store/)
    const doc = await response.json()
    assert.equal(doc.account, account)
    assert.equal(doc.nonce, nonce)
    assert.equal(doc.result.allowanceId, allowanceId)
  }
  assert.equal((await call('dispatch', installation)).status, 403)
  assert.deepEqual(seen, [installation, [account, allowanceId], [account, allowanceId, 1]])
})

test('identity requires its separate switch and exact tenant scope', async () => {
  const { call, account, seen, env } = fixture()
  const payload = { command: { account }, signature: '1'.repeat(128) }
  assert.equal((await call('identity', payload)).status, 403)
  env.ARC_PREPAID_IDENTITY = 'enabled'
  assert.equal((await call('identity', { ...payload, command: { account: 'c00002' } })).status, 403)
  assert.equal((await call('identity', payload)).status, 200)
  assert.deepEqual(seen, [payload])
})
