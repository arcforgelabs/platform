import test from 'node:test'
import assert from 'node:assert/strict'
import worker from './sure-outage.mjs'

const headers = {accept:'text/html', 'sec-fetch-mode':'navigate', 'sec-fetch-dest':'document'}
const outage = () => new Response('error code: 1033', {status:530})

for (const host of ['money.arcforge.au', 'personal-money.arcforge.au']) {
  test(host + ' shows retry only while disconnected', async t => {
    const req = new Request('https://' + host + '/accounts', {headers})
    const healthy = new Response('ok')
    const fetch = t.mock.method(globalThis, 'fetch', () => healthy)
    fetch.mock.mockImplementationOnce(outage)
    const result = await worker.fetch(req)
    assert.equal(result.status, 503)
    assert.match(result.headers.get('cache-control'), /no-store/)
    assert.equal(result.headers.get('retry-after'), '60')
    assert.match(await result.text(), /href="">Try again/)
    assert.equal(await worker.fetch(req), healthy)
    assert.deepEqual(fetch.mock.calls.map(c => c.arguments), [[req,{redirect:'manual'}],[req,{redirect:'manual'}]])
  })
}

test('preserves protocol, browser authentication and non-navigation responses', async t => {
  t.mock.method(globalThis, 'fetch', outage)
  for (const path of ['/api/v1/accounts','/oauth/authorize','/auth/openid_connect/callback',
    '/webhooks/redbark','/mcp','/.well-known/oauth-authorization-server','/register','/?code=abc']) {
    const response = await worker.fetch(new Request('https://money.arcforge.au' + path, {headers}))
    assert.equal(response.status, 530, path)
  }
  for (const init of [{}, {headers,method:'POST'}, {headers:{...headers,authorization:'Bearer test'}},
    {headers:{...headers,accept:'application/json'}}]) {
    assert.equal((await worker.fetch(new Request('https://money.arcforge.au/',init))).status, 530)
  }
})

test('keeps ordinary failures, login redirects and ambiguous gateway errors intact', async t => {
  const req = new Request('https://money.arcforge.au/', {headers})
  const fetch = t.mock.method(globalThis, 'fetch', outage)
  for (const status of [302,401,403,404,500,502,503,530]) {
    const original = new Response('ordinary error', {status})
    fetch.mock.mockImplementationOnce(() => original)
    const result = await worker.fetch(req)
    assert.equal(result, original)
    assert.equal(await result.text(), 'ordinary error')
  }
  fetch.mock.mockImplementationOnce(() => new Response('Unable to reach the origin service. The service may be down or it may not be responding to traffic from cloudflared', {status:502}))
  assert.equal((await worker.fetch(req)).status, 503)
})

test('stalled inspection releases the original stream without eating bytes', async t => {
  let controller
  const stream = new ReadableStream({start(c) { controller = c }})
  const original = new Response(stream, {status:502,headers:{'content-type':'text/plain'}})
  t.mock.method(globalThis, 'fetch', () => original)
  const req = new Request('https://money.arcforge.au/', {headers})
  const result = await worker.fetch(req)
  assert.equal(result, original)
  controller.enqueue(new TextEncoder().encode('slow response'))
  controller.close()
  assert.equal(await result.text(), 'slow response')
})

test('distinguishes a formatted tunnel error from an app discussing one', async t => {
  const req = new Request('https://money.arcforge.au/', {headers})
  const fetch = t.mock.method(globalThis, 'fetch', outage)
  for (const [status,body,expected] of [
    [530,'<title>Cloudflare Tunnel error</title><span class="cf-error-code">1033</span>',503],
    [530,'An article about Cloudflare Tunnel error 1033',530],
    [502,'We heard "Unable to reach the origin service." from cloudflared.',502],
  ]) {
    fetch.mock.mockImplementationOnce(() => new Response(body,{status,headers:{'content-type':'text/html'}}))
    assert.equal((await worker.fetch(req)).status,expected)
  }
})
