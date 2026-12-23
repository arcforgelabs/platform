import assert from 'node:assert/strict'
import { test } from 'node:test'
import { relayFor } from './prepaid-relay.mjs'
import { walletClient } from './prepaid-wallet.mjs'

const owner = { account: 'c00001', policy: 'box_b00001', generation: 'one', credentialId: 'box_b00001_key' }
const operation = { ...owner, resource: 'b00001', requestId: 'r1', catalog: 'openai/model.1',
  model: 'model.1', input: 'hello', outputLimit: 32 }

test('binding alone can classify and issue one admission with independent challenges', async () => {
  const requests = []
  const client = walletClient({ async fetch(request) {
    const { nonce, at, payload } = await request.json()
    assert.equal(request.url, 'https://wallet.internal/v1/' + (requests.length ? 'admit' : 'classify'))
    assert.equal(request.redirect, 'manual')
    assert.equal(request.method, 'POST')
    assert.equal(request.headers.get('cache-control'), 'no-store')
    assert.equal(request.headers.get('authorization'), null)
    assert.match(nonce, /^[0-9a-f]{32}$/)
    assert.ok(Number.isSafeInteger(at))
    assert.deepEqual(payload, requests.length ? operation : owner)
    requests.push(nonce)
    return Response.json(requests.length === 1 ? { nonce, mode: 'dedicated' } : { nonce, status: 'duplicate' })
  } })
  assert.equal(await client.classify(owner), 'dedicated')
  const winner = client.admit(operation)
  await assert.rejects(client.admit(operation), /unavailable/)
  assert.deepEqual(await winner, { status: 'duplicate' })
  assert.equal(new Set(requests).size, 2)
  await assert.rejects(client.classify(owner), /unavailable/)
})

test('no downgrade to legacy on ambiguous, excessive, malformed, redirected or stale replies', async () => {
  assert.throws(() => walletClient({ classify: () => 'legacy' }), /unavailable/)
  for (const reply of [
    () => Response.redirect('https://elsewhere.invalid', 307),
    () => Response.json({ nonce: 'old', mode: 'legacy' }),
    nonce => Response.json({ nonce, mode: 'legacy', extra: true }),
    nonce => Response.json({ nonce, mode: 'legacy' }, { status: 403 }),
    nonce => new Response(JSON.stringify({ nonce, mode: 'legacy' })),
    nonce => new Response('{"nonce":"' + nonce + '","mode":"dedicated","mode":"legacy"}',
      { headers: { 'content-type': 'application/json' } }),
    nonce => Response.json({ nonce, mode: 'x'.repeat(17000) }),
    () => { throw Error('sensitive transport detail') },
  ]) {
    let calls = 0
    const client = walletClient({ async fetch(req) { calls++; return reply((await req.json()).nonce) } })
    await assert.rejects(client.classify(owner), { message: 'Private wallet unavailable' })
    await assert.rejects(client.admit(operation), /unavailable/)
    assert.equal(calls, 1)
  }
})

test('changed owner or lost claim cannot retry on a fresh nonce within one operation', async () => {
  for (const changed of [true, false]) {
    let calls = 0
    const client = walletClient({ async fetch(req) {
      if (++calls > 1) throw Error('ambiguous')
      return Response.json({ nonce: (await req.json()).nonce, mode: 'dedicated' })
    } })
    await client.classify(owner)
    await assert.rejects(client.admit(changed ? { ...operation, generation: 'two' } : operation), /unavailable/)
    await assert.rejects(client.admit(operation), /unavailable/)
    assert.equal(calls, changed ? 1 : 2)
  }
})
test('relay forwards one fixed path over mTLS only, strips caller and supplier headers', async () => {
  const origin = 'https://private.example.invalid'
  const relay = relayFor(origin)
  const hops = []
  const certificate = { async fetch(request) {
    assert.equal(request.redirect, 'manual')
    assert.equal(request.headers.get('authorization'), null)
    assert.equal(request.headers.get('cookie'), null)
    const { nonce, payload } = await request.json()
    hops.push([request.url, payload])
    const result = hops.length === 1 ? { mode: 'dedicated' } : { status: 'insufficient' }
    return Response.json({ nonce, ...result }, { headers: { 'set-cookie': 'fixture' } })
  } }
  const client = walletClient({ async fetch(request) {
    request.headers.set('authorization', 'not-forwarded')
    request.headers.set('cookie', 'not-forwarded')
    const response = await relay(request, certificate)
    assert.equal(response.headers.get('set-cookie'), null)
    return response
  } })
  assert.equal(await client.classify(owner), 'dedicated')
  assert.deepEqual(await client.admit(operation), { status: 'insufficient' })
  assert.deepEqual(hops, [[origin + '/v1/classify', owner], [origin + '/v1/admit', operation]])
})

test('relay rejects unpinned origins, other routes, redirects and missing mTLS', async () => {
  for (const invalid of [null, '', 'http://localhost', 'https://other.invalid@localhost',
    'https://name.invalid/path', 'https://name.invalid:8000', 'https://name.invalid?x']) {
    assert.throws(() => relayFor(invalid), /unavailable/)
  }
  let calls = 0
  const relay = relayFor('https://private.example.invalid')
  const mtls = { fetch() { calls++; return Response.redirect('https://other.invalid', 307) } }
  const make = (url, method = 'POST') => new Request(url, {
    method, body: '{}', headers: { 'content-type': 'application/json' },
  })
  const url = 'https://wallet.internal/v1/observe'
  for (const request of [make(url + '?to=other'), make(url + '/more'), make(url, 'PUT'),
    make('https://other.invalid/v1/classify'), make('https://wallet.internal/v1/admin')]) {
    assert.equal((await relay(request, mtls)).status, 503)
  }
  assert.equal((await relay(make(url), null)).status, 503)
  assert.equal(calls, 0)
  assert.equal((await relay(make(url), mtls)).status, 503)
  assert.equal(calls, 1)
})
