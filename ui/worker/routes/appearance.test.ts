import { Miniflare, convertV4MiniflareOptions } from 'miniflare'
import { readFileSync } from 'node:fs'
import { afterAll, beforeAll, beforeEach, describe, expect, it } from 'vitest'
import { handleApi, type Env } from '../index'
import type { AccountsDirectory, Role } from '../keycloak'

const OWNER = '11111111-1111-4111-8111-111111111111'
const ADMIN = '22222222-2222-4222-8222-222222222222'
const USER = '33333333-3333-4333-8333-333333333333'
const ORIGIN = 'https://platform.example'

const records = [
  {
    name: 'cqrs00',
    account: 'cqrs00',
    label: 'Quarry',
    hostname: 'cqrs00.arcforge.space',
  },
]

let mf: Miniflare
let db: D1Database

beforeAll(async () => {
  mf = new Miniflare(
    convertV4MiniflareOptions({
      workers: [
        {
          name: 'appearance-d1',
          modules: true,
          compatibilityDate: '2026-10-01',
          script: 'export default { fetch() { return new Response("") } }',
          d1Databases: { CHECKOUT_DB: 'appearance' },
        },
      ],
    })
  )
  db = (await mf.getD1Database(
    'CHECKOUT_DB',
    'appearance-d1'
  )) as unknown as D1Database
  for (const file of [
    '0003_account_audit.sql',
    '0014_agent_appearance.sql',
    '0017_agent_mascot.sql',
    '0023_agent_label.sql',
  ]) {
    const sql = readFileSync(`worker/migrations/${file}`, 'utf8').replace(
      /^--.*$/gm,
      ''
    )
    await db.batch(
      sql
        .split(';')
        .filter((s) => s.trim())
        .map((s) => db.prepare(s))
    )
  }
}, 60000)
afterAll(async () => {
  await mf?.dispose()
})
beforeEach(async () => {
  await db.batch([
    db.prepare('DELETE FROM account_audit'),
    db.prepare('DELETE FROM agent_appearance'),
    db.prepare(
      "INSERT INTO agent_appearance (box_id, account_id, palette, style, mascot) VALUES ('cqrs00', 'cqrs00', 'blue', 'pixel', 'cat')"
    ),
  ])
})

const roles: Record<string, Role> = {
  [OWNER]: 'owner',
  [ADMIN]: 'admin',
  [USER]: 'member',
}
const dir = {
  roleOf: async (account: string, uid: string) =>
    account === 'cqrs00' ? (roles[uid] ?? null) : null,
  inGroup: async () => false,
  accountsOf: async (uid: string) =>
    roles[uid] ? [{ id: 'cqrs00', name: 'Quarry', role: roles[uid] }] : [],
} as unknown as AccountsDirectory

const env = (): Env =>
  ({
    ASSETS: {} as Fetcher,
    CLAWS: {
      get: async () => JSON.stringify(records),
    } as unknown as KVNamespace,
    ACCESS_TEAM_DOMAIN: 'https://team.cloudflareaccess.com',
    ACCESS_AUD: 'aud',
    CONSOLE_ORIGIN: ORIGIN,
    CHECKOUT_DB: db,
  }) as unknown as Env

const put = (
  uid: string,
  body: unknown,
  box = 'cqrs00',
  what: 'mascot' | 'label' = 'mascot'
) => {
  const text = JSON.stringify(body)
  return handleApi(
    new Request(`${ORIGIN}/api/claws/${box}/${what}`, {
      method: 'PUT',
      body: text,
      headers: {
        origin: ORIGIN,
        'content-type': 'application/json',
        'content-length': String(text.length),
      },
    }),
    env(),
    {
      verify: async () => ({
        email: 'x@quarry.example',
        name: 'x',
        uid,
        orgs: ['cqrs00'],
      }),
      directory: dir,
    }
  )
}

const saved = async () =>
  (
    await db
      .prepare("SELECT mascot FROM agent_appearance WHERE box_id = 'cqrs00'")
      .first<{ mascot: string }>()
  )?.mascot

describe('PUT /api/claws/:box/mascot', () => {
  it('lets an Owner or Admin change the mascot, and logs it', async () => {
    const owner = await put(OWNER, { mascot: 'owl' })
    expect(owner.status).toBe(200)
    expect(await owner.json()).toEqual({ mascot: 'owl' })
    expect(await saved()).toBe('owl')

    expect((await put(ADMIN, { mascot: 'fox' })).status).toBe(200)
    expect(await saved()).toBe('fox')

    const rows = await db
      .prepare('SELECT action, target FROM account_audit ORDER BY at')
      .all<{ action: string; target: string }>()
    expect(rows.results).toEqual([
      { action: 'box.mascot', target: 'cqrs00/owl' },
      { action: 'box.mascot', target: 'cqrs00/fox' },
    ])
  })

  it('refuses a member and keeps the mascot', async () => {
    const res = await put(USER, { mascot: 'owl' })
    expect([403, 404]).toContain(res.status)
    expect(await saved()).toBe('cat')
  })

  it('refuses a name that is not one of the mascots', async () => {
    expect((await put(OWNER, { mascot: 'dragon' })).status).toBe(400)
    expect((await put(OWNER, { mascot: 'owl', extra: 1 })).status).toBe(400)
    expect(await saved()).toBe('cat')
  })

  it('does not find an agent that is not listed', async () => {
    expect((await put(OWNER, { mascot: 'owl' }, 'bzzz00')).status).toBe(404)
  })
})

const label = async () =>
  (
    await db
      .prepare("SELECT label FROM agent_appearance WHERE box_id = 'cqrs00'")
      .first<{ label: string | null }>()
  )?.label

describe('PUT /api/claws/:box/label', () => {
  it('lets an Owner rename the agent, as written, and logs it', async () => {
    const res = await put(
      OWNER,
      { label: '  ÜberBot 3000 ✨ ' },
      'cqrs00',
      'label'
    )
    expect(res.status).toBe(200)
    expect(await res.json()).toEqual({ label: 'ÜberBot 3000 ✨' })
    expect(await label()).toBe('ÜberBot 3000 ✨')
    const rows = await db
      .prepare('SELECT action, target FROM account_audit')
      .all<{ action: string; target: string }>()
    expect(rows.results).toEqual([{ action: 'box.label', target: 'cqrs00' }])
  })

  it('goes back to the inventory name on null or blank', async () => {
    await put(OWNER, { label: 'Other' }, 'cqrs00', 'label')
    const res = await put(ADMIN, { label: '   ' }, 'cqrs00', 'label')
    expect(await res.json()).toEqual({ label: 'Quarry' })
    expect(await label()).toBeNull()
    await put(OWNER, { label: 'Other' }, 'cqrs00', 'label')
    await put(OWNER, { label: null }, 'cqrs00', 'label')
    expect(await label()).toBeNull()
  })

  it('refuses a member, a long name, and control or invisible characters', async () => {
    expect([403, 404]).toContain(
      (await put(USER, { label: 'Mine' }, 'cqrs00', 'label')).status
    )
    expect(
      (await put(OWNER, { label: 'x'.repeat(61) }, 'cqrs00', 'label')).status
    ).toBe(400)
    expect(
      (await put(OWNER, { label: 'a\u0007b' }, 'cqrs00', 'label')).status
    ).toBe(400)
    // Invisible format characters: a zero-width space, a right-to-left mark.
    for (const label of ['\u200b', 'a\u202eb'])
      expect((await put(OWNER, { label }, 'cqrs00', 'label')).status).toBe(400)
    expect((await put(OWNER, {}, 'cqrs00', 'label')).status).toBe(400)
    expect(await label()).toBeNull()
  })
})
