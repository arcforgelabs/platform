import { Miniflare, convertV4MiniflareOptions } from 'miniflare'
import { readFileSync } from 'node:fs'
import { URL } from 'node:url'
import ts from 'typescript'
import { expect, it } from 'vitest'

it('delivers only scoped, payload-free hints through real Worker WebSockets', async () => {
  const source = readFileSync(new URL('./push.ts', import.meta.url), 'utf8')
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: {
      target: ts.ScriptTarget.ES2022,
      module: ts.ModuleKind.ES2022,
    },
  })
  // This Worker only makes the already-authorized internal connection; the
  // user/account and gateway auth are tested at their own API boundaries.
  const mf = new Miniflare(
    convertV4MiniflareOptions({
      workers: [
        {
          name: 'connector-push',
          compatibilityDate: '2026-10-01',
          modules: true,
          durableObjects: {
            EVENTS: { className: 'ConnectorUpdates', useSQLite: true },
          },
          script:
            outputText +
            `
      export default { async fetch(req, env) {
        const [account, ...rest] = new URL(req.url).pathname.split('/').slice(1)
        const channel = env.EVENTS.get(env.EVENTS.idFromName(account))
        return channel.fetch('https://connector.internal/' + rest.join('/'), {
          method: req.method, headers: req.headers, body: req.method === 'POST' ? req.body : undefined,
        })
      } }
    `,
        },
      ],
    })
  )
  const headers = { Upgrade: 'websocket' }
  async function connect(path: string) {
    const response = await mf.dispatchFetch('https://console.test/' + path, {
      headers,
    })
    expect(response.status).toBe(101)
    const socket = response.webSocket!
    const seen: unknown[] = []
    socket.addEventListener('message', (event) => seen.push(event.data))
    socket.accept()
    return { socket, seen }
  }
  const notify = (account: string, event: string, box?: string) =>
    mf.dispatchFetch('https://console.test/' + account + '/signal', {
      method: 'POST',
      body: JSON.stringify({ event, box, secret: 'never-forwarded' }),
    })
  try {
    const gateway = await connect('first/gateway/cqrs00')
    const sibling = await connect('first/gateway/b4x9tz')
    const browser = await connect('first/console')
    const outsider = await connect('other/console')
    expect((await notify('first', 'wanted', 'cqrs00')).status).toBe(204)
    await expect.poll(() => gateway.seen).toEqual(['wanted'])
    expect(sibling.seen).toEqual([])
    expect(browser.seen).toEqual([])
    expect((await notify('first', 'reported')).status).toBe(204)
    await expect.poll(() => browser.seen).toEqual(['reported'])
    expect(outsider.seen).toEqual([])
    expect((await notify('first', 'setup', 'cqrs00')).status).toBe(204)
    await expect.poll(() => gateway.seen).toEqual(['wanted', 'setup'])
    await expect.poll(() => browser.seen).toEqual(['reported', 'setup'])
    browser.socket.send('ping')
    await expect.poll(() => browser.seen).toEqual(['reported', 'setup', 'pong'])
    expect(sibling.seen).toEqual([])
    expect(outsider.seen).toEqual([])
    const closed = new Promise<number>((resolve) =>
      browser.socket.addEventListener('close', (event) => resolve(event.code), {
        once: true,
      })
    )
    browser.socket.send('wanted')
    expect(await closed).toBe(1008)
  } finally {
    await mf.dispose()
  }
})
