import { Miniflare, convertV4MiniflareOptions } from 'miniflare'
import { readFileSync } from 'node:fs'
import { afterAll, beforeAll, expect, it } from 'vitest'
import type { Claw } from './claws'
import { handleApi, type Env } from './index'

let mf: Miniflare
let db: D1Database
beforeAll(async () => {
  mf = new Miniflare(
    convertV4MiniflareOptions({
      workers: [
        {
          name: 'appearance',
          modules: true,
          script: 'export default { fetch() { return new Response("") } }',
          d1Databases: { DB: 'appearance' },
        },
      ],
    })
  )
  db = (await mf.getD1Database('DB', 'appearance')) as unknown as D1Database
  const sql = readFileSync(
    'worker/migrations/0013_agent_appearance.sql',
    'utf8'
  ).replace(/^--.*$/gm, '')
  await db.batch(
    sql
      .split(';')
      .filter((s) => s.trim())
      .map((s) => db.prepare(s))
  )
}, 60000)
afterAll(async () => {
  await mf?.dispose()
})

// Primary boundary: authenticated API plus real D1. A render-time random
// choice, name hash, duplicate assignment or browser-only store fails here.
it('assigns distinct characters, retains them across reads, and keeps the pixel option off by default', async () => {
  const records = Array.from({ length: 50 }, (_, i) => ({
    name: 'agent-' + i,
    label: 'Agent ' + i,
    hostname: 'agent-' + i + '.example',
    emails: ['sam@example.com'],
  }))
  records.push({
    name: 'hidden',
    label: 'Hidden',
    hostname: 'hidden.example',
    emails: ['other@example.com'],
  })
  const env = {
    CHECKOUT_DB: db,
    CLAWS: { get: async () => JSON.stringify(records) },
  } as unknown as Env
  const get = async () => {
    const response = await handleApi(
      new Request('https://console.example/api/me/claws'),
      env,
      {
        verify: async () => ({
          email: 'sam@example.com',
          name: 'Sam',
          uid: 'test-person',
          orgs: [],
        }),
      }
    )
    expect(response.status).toBe(200)
    return ((await response.json()) as { claws: Claw[] }).claws
  }
  const first = await get()
  expect(first).toHaveLength(50)
  expect(first.every((c) => c.appearance?.style === 'lobster')).toBe(true)
  expect(new Set(first.map((c) => c.appearance?.palette)).size).toBe(49)
  expect(first.every((c) => /^[a-z]+$/.test(c.appearance?.palette ?? ''))).toBe(
    true
  )
  const saved = new Map(first.map((c) => [c.name, c.appearance]))
  records.reverse()
  records.find((c) => c.name === 'agent-0')!.label = 'Renamed'
  const again = await get()
  for (const claw of again)
    expect(claw.appearance).toEqual(saved.get(claw.name))
  expect(
    (
      await db
        .prepare('SELECT COUNT(*) AS n FROM agent_appearance')
        .first<{ n: number }>()
    )?.n
  ).toBe(50)
  await db
    .prepare(
      "UPDATE agent_appearance SET style = 'pixel' WHERE box_id = 'agent-0'"
    )
    .run()
  expect(
    (await get()).find((c) => c.name === 'agent-0')?.appearance?.style
  ).toBe('pixel')
}, 30000)
