import test from 'node:test'
import assert from 'node:assert/strict'
import worker from './status.mjs'

const origin = 'https://status.arcforge.au/'
const day = 86400000
function setup(t, sample = () => 1) {
  const cache = new Map()
  const ids = []
  const prior = globalThis.caches
  globalThis.caches = { default: {
    match: async key => cache.get(key.url)?.clone(),
    put: async (key, response) => cache.set(key.url, response),
  } }
  t.after(() => { globalThis.caches = prior })
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    assert.equal(new URL(url).origin, 'https://arcforgelabs.grafana.net')
    assert.equal(options.redirect, 'manual')
    assert.equal(options.headers.Cookie, undefined)
    const id = Number(url.split('/').at(-2))
    ids.push(id)
    const now = Number(JSON.parse(options.body).timeRange.to)
    const midnight = Math.floor(now / day) * day
    const values = [3, 5, 8, 10].includes(id)
      ? [[midnight - day, midnight - day / 2, midnight], [99, 0, 100]]
      : [[now], [sample(id)]]
    return Response.json({ results: { A: { frames: [{ data: { values } }] } } })
  })
  const read = (url = origin, method = 'GET') =>
    worker.fetch(new Request(url, { method, headers: { Cookie: 'example=private' } }), {}, { waitUntil() {} })
  return { read, ids }
}

test('fixed panels, completed UTC days, no backfill or query cache bypass', async t => {
  const { read, ids } = setup(t)
  const html = await (await read()).text()
  assert.match(html, /All monitored services are up/)
  assert.equal(html.match(/<li class="unknown"/g).length, 112)
  assert.equal(html.match(/<li class="partial"/g).length, 4)
  assert.equal(html.match(/<li class="up"/g).length, 4)
  assert.equal(await (await read(origin + '?url=other')).text(), html)
  assert.deepEqual(ids.sort((a,b) => a-b), [2, 3, 4, 5, 7, 8, 9, 10])
})

test('unavailable data is unknown and cannot inject markup', async t => {
  const { read } = setup(t, id => {
    if (id === 7) throw Error('timeout')
    return id === 9 ? '<script>bad</script>' : 1
  })
  const html = await (await read()).text()
  assert.match(html, /Some checks are unavailable/)
  assert.doesNotMatch(html, /<script|All monitored services are up/)
  assert.equal(html.match(/aria-label="unknown"/g).length, 2)
})

test('a failed service takes precedence over missing results', async t => {
  const { read } = setup(t, id => id === 7 ? 0 : -1)
  assert.match(await (await read()).text(), /Some services are unavailable/)
})

test('only the public homepage can query Grafana', async t => {
  const { read, ids } = setup(t)
  assert.equal((await read(origin + '_cache/current')).status, 404)
  assert.equal((await read('https://arcforge.au/')).status, 404)
  assert.equal((await read(origin, 'POST')).status, 405)
  assert.equal((await read(origin, 'HEAD')).status, 200)
  assert.deepEqual(ids, [])
})
