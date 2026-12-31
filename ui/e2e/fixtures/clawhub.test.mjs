import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import test from 'node:test'

const { clawHubPreview } = createRequire(import.meta.url)('./clawhub.cjs')
const hash = 'a'.repeat(64)
const png = Buffer.from('89504e470d0a1a0a00', 'hex')

// Run one request through the helper. `handled: false` means it fell through.
async function request(hub, path) {
  const res = {
    writeHead(status) {
      this.status = status
      return this
    },
    end(body) {
      this.body = body
    },
  }
  const req = {
    method: 'GET',
    headers: { cookie: 'mode=team', authorization: 'Bearer local' },
  }
  const handled = await hub.handle(req, res, new URL(path, 'http://127.0.0.1'))
  return { handled, status: res.status, body: res.body }
}

function mockClawHub(t, reply) {
  const calls = []
  t.mock.method(globalThis, 'fetch', async (url, init) => {
    calls.push({ url: new URL(url), init })
    return reply(new URL(url))
  })
  return calls
}

test('full lab tools are live and templates stay frozen', async (t) => {
  const calls = mockClawHub(t, ({ pathname }) => {
    if (pathname.startsWith('/api/v1/skill-icons/')) return new Response(png)
    if (pathname === '/api/v1/plugins/search')
      return Response.json({
        results: [
          {
            package: {
              name: '@openclaw/calendar',
              displayName: 'Calendar',
              latestVersion: '1.2.0',
              icon: '/api/v1/skill-icons/' + hash,
            },
          },
        ],
      })
    if (pathname === '/api/v1/packages/%40openclaw%2Fcalendar')
      return Response.json({
        package: { name: '@openclaw/calendar', latestVersion: '1.2.0' },
      })
    return new Response(null, { status: 404 })
  })
  const hub = clawHubPreview({ templates: false })

  // console.mjs uses the frozen catalogue when the hub has no template list.
  assert.equal(hub.list, undefined)
  for (const path of ['templates', 'templates?id=x', 'template-icons/' + hash])
    assert.equal(
      (await request(hub, '/api/preview/clawhub-' + path)).handled,
      false,
      path
    )
  assert.equal(calls.length, 0)

  const invalid = await request(hub, '/api/preview/clawhub-tools?kind=check')
  assert.equal(invalid.status, 400)
  assert.equal(calls.length, 0)

  const found = await request(
    hub,
    '/api/preview/clawhub-tools?kind=plugin&q=calendar&account=c7k2mq'
  )
  assert.equal(found.status, 200)
  const [tool] = JSON.parse(found.body).tools
  assert.equal(tool.ref, '@openclaw/calendar')
  assert.equal(hub.offered('plugin', tool.ref).version, '1.2.0')

  const detail = await request(
    hub,
    '/api/preview/clawhub-plugin?ref=%40openclaw%2Fcalendar&version=1.2.0'
  )
  assert.equal(detail.status, 200)
  assert.equal(JSON.parse(detail.body).version, '1.2.0')

  const icon = await request(hub, tool.icon)
  assert.equal(icon.status, 200)
  assert.deepEqual(icon.body, png)

  // Only public reads leave the kit, with nothing from the browser request.
  assert.ok(calls.length)
  for (const { url, init } of calls) {
    assert.equal(url.origin, 'https://clawhub.ai')
    assert.ok(url.pathname.startsWith('/api/v1/'))
    assert.equal(init.redirect, 'error')
    assert.equal(url.searchParams.has('account'), false)
    assert.deepEqual(Object.keys(init).sort(), ['redirect', 'signal'])
  }
})

test('a ClawHub outage returns an error and can be retried', async (t) => {
  let online = false
  mockClawHub(t, () => {
    if (!online) throw new TypeError('fetch failed')
    return Response.json({ results: [] })
  })
  const hub = clawHubPreview({ templates: false })
  const path = '/api/preview/clawhub-tools?kind=skill&q=notes'
  assert.equal((await request(hub, path)).status, 502)
  online = true
  assert.equal((await request(hub, path)).status, 200)
})

test('the lightweight console keeps live templates', async (t) => {
  mockClawHub(t, () => Response.json({ items: [] }))
  const hub = clawHubPreview()
  assert.equal(typeof hub.list, 'function')
  const res = await request(hub, '/api/preview/clawhub-templates')
  assert.equal(res.status, 200)
  assert.deepEqual(JSON.parse(res.body), { templates: [] })
})

test('search terms stay in the ClawHub query', async (t) => {
  const calls = mockClawHub(t, () => Response.json({ results: [] }))
  const q = 'calendar & mail/notes?new'
  const query = new URLSearchParams({ kind: 'plugin', q })
  const res = await request(clawHubPreview(), '/api/preview/clawhub-tools?' + query)
  assert.equal(res.status, 200)
  assert.equal(calls.length, 1)
  const [{ url }] = calls
  assert.equal(url.origin, 'https://clawhub.ai')
  assert.equal(url.pathname, '/api/v1/plugins/search')
  assert.equal(url.searchParams.get('q'), q)
})
