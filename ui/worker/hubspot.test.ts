import { Miniflare, convertV4MiniflareOptions } from 'miniflare'
import { readFileSync } from 'node:fs'
import { afterAll, beforeAll, beforeEach, describe, expect, it } from 'vitest'
import {
  BOX_INSTALL_PATH,
  BOX_WEBHOOK_PATH,
  TOKEN_URL,
  boxKey,
  byPortal,
  handleHubSpotPublic,
  makeState,
  readState,
  signV3,
  verifyV3,
} from './hubspot'
import { handleApi, type Env } from './index'
import type { AccountsDirectory, Role } from './keycloak'

const OWNER = '11111111-1111-4111-8111-111111111111'
const ADMIN = '22222222-2222-4222-8222-222222222222'
const USER = '33333333-3333-4333-8333-333333333333'
const ORIGIN = 'https://platform.example'
const SECRET = 'app-client-secret'
const MASTER = 'box-master-key'
const PORTAL = '443706372'

const records = [
  {
    name: 'cqrs00',
    account: 'cqrs00',
    label: 'Quarry',
    hostname: 'cqrs00.arcforge.space',
  },
  {
    name: 'b4x9tz',
    account: 'cqrs00',
    label: 'Sales',
    hostname: 'b4x9tz.arcforge.space',
  },
]

let mf: Miniflare
let db: D1Database

beforeAll(async () => {
  mf = new Miniflare(
    convertV4MiniflareOptions({
      workers: [
        {
          name: 'hubspot-d1',
          modules: true,
          compatibilityDate: '2026-10-01',
          script: 'export default { fetch() { return new Response("") } }',
          d1Databases: { CHECKOUT_DB: 'hubspot' },
        },
      ],
    })
  )
  db = (await mf.getD1Database(
    'CHECKOUT_DB',
    'hubspot-d1'
  )) as unknown as D1Database
  for (const file of ['0003_account_audit.sql', '0017_hubspot_portals.sql']) {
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
    db.prepare('DELETE FROM hubspot_portals'),
    db.prepare('DELETE FROM account_audit'),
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
} as unknown as AccountsDirectory

const env = (over: Partial<Env> = {}): Env =>
  ({
    ASSETS: {} as Fetcher,
    CLAWS: {
      get: async () => JSON.stringify(records),
    } as unknown as KVNamespace,
    ACCESS_TEAM_DOMAIN: 'https://team.cloudflareaccess.com',
    ACCESS_AUD: 'aud',
    CONSOLE_ORIGIN: ORIGIN,
    CHECKOUT_DB: db,
    HUBSPOT_CLIENT_ID: 'client-id',
    HUBSPOT_CLIENT_SECRET: SECRET,
    HUBSPOT_BOX_KEY: MASTER,
    HUBSPOT_HOOKS_ZONE: 'arcforge.space',
    ...over,
  }) as unknown as Env

type Sent = { url: string; init: RequestInit }
function fakeFetch(reply: (url: string, init: RequestInit) => Response) {
  const sent: Sent[] = []
  const fetcher = (async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const url = String(input)
    sent.push({ url, init })
    return reply(url, init)
  }) as typeof fetch
  return { sent, fetcher }
}

const call = (
  uid: string,
  path: string,
  method = 'GET',
  e = env(),
  fetcher?: typeof fetch
) =>
  handleApi(
    new Request(`${ORIGIN}${path}`, {
      method,
      headers:
        method === 'GET'
          ? { origin: ORIGIN }
          : {
              origin: ORIGIN,
              'content-type': 'application/json',
              'content-length': '0',
            },
    }),
    e,
    {
      verify: async () => ({
        email: 'x@quarry.example',
        name: 'x',
        uid,
        orgs: ['cqrs00'],
      }),
      directory: dir,
      fetcher,
    }
  )

const link = (portal = PORTAL, box = 'cqrs00') =>
  db
    .prepare(
      'INSERT INTO hubspot_portals (portal_id, account_id, box_id, connected_by, connected_at) VALUES (?, ?, ?, ?, ?)'
    )
    .bind(portal, 'cqrs00', box, OWNER, 1)
    .run()

describe('signing', () => {
  it('checks a v3 signature and refuses an old or changed one', async () => {
    const now = 1_800_000_000_000
    const sig = await signV3(SECRET, 'POST', 'https://x/y', '[]', String(now))
    const base = {
      secret: SECRET,
      method: 'POST',
      uri: 'https://x/y',
      body: '[]',
      timestamp: String(now),
      signature: sig,
    }
    expect(await verifyV3({ ...base, now })).toBe(true)
    expect(await verifyV3({ ...base, body: '[1]', now })).toBe(false)
    expect(await verifyV3({ ...base, now: now + 6 * 60 * 1000 })).toBe(false)
  })

  it('gives each box its own key', async () => {
    expect(await boxKey(MASTER, 'cqrs00')).not.toBe(
      await boxKey(MASTER, 'b4x9tz')
    )
    expect(await boxKey(MASTER, 'cqrs00')).toBe(await boxKey(MASTER, 'cqrs00'))
  })

  it('refuses a changed, old or foreign state', async () => {
    const now = Date.now()
    const s = await makeState(SECRET, {
      a: 'cqrs00',
      b: 'b4x9tz',
      u: OWNER,
      e: now + 1000,
    })
    expect((await readState(SECRET, s, now))?.b).toBe('b4x9tz')
    expect(await readState(SECRET, s, now + 2000)).toBeNull()
    expect(await readState('other', s, now)).toBeNull()
    expect(await readState(SECRET, s.replace(/^./, 'x'), now)).toBeNull()
  })

  it('groups events by portal and drops bad ones', () => {
    const groups = byPortal([
      { portalId: 1, objectId: 1 },
      { portalId: 2 },
      { portalId: 1 },
      { objectId: 9 },
      'x',
    ])
    expect([...groups.keys()]).toEqual(['1', '2'])
    expect(groups.get('1')).toHaveLength(2)
  })
})

describe('person routes', () => {
  it('answers 404 until the HubSpot bindings exist', async () => {
    const res = await call(
      OWNER,
      '/api/accounts/cqrs00/boxes/b4x9tz/hubspot',
      'GET',
      env({ HUBSPOT_BOX_KEY: undefined })
    )
    expect(res.status).toBe(404)
  })

  it('lets an Owner or Admin start a connect, not a User', async () => {
    const res = await call(
      ADMIN,
      '/api/accounts/cqrs00/boxes/b4x9tz/hubspot/connect',
      'POST'
    )
    expect(res.status).toBe(200)
    const { url } = (await res.json()) as { url: string }
    const q = new URL(url).searchParams
    expect(q.get('client_id')).toBe('client-id')
    expect(q.get('redirect_uri')).toBe(`${ORIGIN}/api/hubspot/callback`)
    expect(url).not.toContain(SECRET)
    expect(
      (
        await call(
          USER,
          '/api/accounts/cqrs00/boxes/b4x9tz/hubspot/connect',
          'POST'
        )
      ).status
    ).toBe(403)
  })

  it('hands the token to the box, keeps only the portal link', async () => {
    const state = await makeState(SECRET, {
      a: 'cqrs00',
      b: 'b4x9tz',
      u: OWNER,
      e: Date.now() + 60000,
    })
    const { sent, fetcher } = fakeFetch((url) =>
      url === TOKEN_URL
        ? Response.json({
            access_token: 'at-1',
            refresh_token: 'rt-1',
            expires_in: 1800,
            hub_id: Number(PORTAL),
          })
        : new Response('ok')
    )
    const res = await call(
      OWNER,
      `/api/hubspot/callback?code=c1&state=${state}`,
      'GET',
      env(),
      fetcher
    )
    expect(res.status).toBe(303)
    expect(res.headers.get('location')).toBe(
      `${ORIGIN}/accounts/cqrs00/boxes/b4x9tz?hubspot=connected`
    )
    const install = sent.find((s) => s.url.endsWith(BOX_INSTALL_PATH))!
    expect(install.url).toBe(
      `https://b4x9tz-hooks.arcforge.space${BOX_INSTALL_PATH}`
    )
    const headers = install.init.headers as Record<string, string>
    const key = await boxKey(MASTER, 'b4x9tz')
    expect(
      await verifyV3({
        secret: key,
        method: 'POST',
        uri: install.url,
        body: String(install.init.body),
        timestamp: headers['x-hubspot-request-timestamp'],
        signature: headers['x-hubspot-signature-v3'],
        now: Date.now(),
      })
    ).toBe(true)
    const row = await db
      .prepare('SELECT * FROM hubspot_portals')
      .first<Record<string, unknown>>()
    expect(row).toMatchObject({ portal_id: PORTAL, box_id: 'b4x9tz' })
    expect(JSON.stringify(row)).not.toContain('rt-1')
  })

  it('refuses a portal that is already on another box', async () => {
    await link(PORTAL, 'cqrs00')
    const state = await makeState(SECRET, {
      a: 'cqrs00',
      b: 'b4x9tz',
      u: OWNER,
      e: Date.now() + 60000,
    })
    const { sent, fetcher } = fakeFetch(() =>
      Response.json({ access_token: 'a', refresh_token: 'r', hub_id: PORTAL })
    )
    const res = await call(
      OWNER,
      `/api/hubspot/callback?code=c1&state=${state}`,
      'GET',
      env(),
      fetcher
    )
    expect(res.headers.get('location')).toContain('hubspot=portal-in-use')
    expect(sent.some((s) => s.url.includes('-hooks.'))).toBe(false)
  })

  it('links nothing when the box does not take the token', async () => {
    const state = await makeState(SECRET, {
      a: 'cqrs00',
      b: 'b4x9tz',
      u: OWNER,
      e: Date.now() + 60000,
    })
    const { fetcher } = fakeFetch((url) =>
      url === TOKEN_URL
        ? Response.json({
            access_token: 'a',
            refresh_token: 'r',
            hub_id: PORTAL,
          })
        : new Response('no', { status: 502 })
    )
    const res = await call(
      OWNER,
      `/api/hubspot/callback?code=c1&state=${state}`,
      'GET',
      env(),
      fetcher
    )
    expect(res.headers.get('location')).toContain('hubspot=box-unreachable')
    expect(await db.prepare('SELECT * FROM hubspot_portals').first()).toBeNull()
  })

  it('refuses a callback from another person', async () => {
    const state = await makeState(SECRET, {
      a: 'cqrs00',
      b: 'b4x9tz',
      u: ADMIN,
      e: Date.now() + 60000,
    })
    expect(
      (await call(OWNER, `/api/hubspot/callback?code=c1&state=${state}`)).status
    ).toBe(400)
  })
})

describe('public routes', () => {
  const signed = async (
    path: string,
    body: string,
    secret: string,
    now: number
  ) =>
    new Request(`${ORIGIN}${path}`, {
      method: 'POST',
      body,
      headers: {
        'content-type': 'application/json',
        'x-hubspot-request-timestamp': String(now),
        'x-hubspot-signature-v3': await signV3(
          secret,
          'POST',
          `${ORIGIN}${path}`,
          body,
          String(now)
        ),
      },
    })

  it('sends each portal its own events, signed with the box key', async () => {
    await link(PORTAL, 'b4x9tz')
    const now = Date.now()
    const body = JSON.stringify([
      { portalId: Number(PORTAL), objectId: 1, objectTypeId: '0-48' },
      { portalId: 999, objectId: 2, objectTypeId: '0-48' },
    ])
    const { sent, fetcher } = fakeFetch(() => new Response('ok'))
    const res = await handleHubSpotPublic(
      await signed('/webhooks/hubspot', body, SECRET, now),
      env(),
      { fetcher, now }
    )
    expect(res?.status).toBe(200)
    expect(sent).toHaveLength(1)
    expect(sent[0].url).toBe(
      `https://b4x9tz-hooks.arcforge.space${BOX_WEBHOOK_PATH}`
    )
    expect(JSON.parse(String(sent[0].init.body))).toHaveLength(1)
    const h = sent[0].init.headers as Record<string, string>
    expect(h['x-hubspot-signature-v3']).toBe(
      await signV3(
        await boxKey(MASTER, 'b4x9tz'),
        'POST',
        sent[0].url,
        String(sent[0].init.body),
        h['x-hubspot-request-timestamp']
      )
    )
  })

  it('refuses events without the app signature', async () => {
    const now = Date.now()
    const { sent, fetcher } = fakeFetch(() => new Response('ok'))
    const res = await handleHubSpotPublic(
      await signed('/webhooks/hubspot', '[]', 'wrong', now),
      env(),
      { fetcher, now }
    )
    expect(res?.status).toBe(401)
    expect(sent).toHaveLength(0)
  })

  it('refreshes for a linked box and keeps nothing', async () => {
    await link(PORTAL, 'b4x9tz')
    const now = Date.now()
    const body = JSON.stringify({ box: 'b4x9tz', refreshToken: 'rt-1' })
    const { sent, fetcher } = fakeFetch(() =>
      Response.json({
        access_token: 'at-2',
        refresh_token: 'rt-1',
        expires_in: 1800,
        hub_id: PORTAL,
      })
    )
    const res = await handleHubSpotPublic(
      await signed('/hubspot/token', body, await boxKey(MASTER, 'b4x9tz'), now),
      env(),
      { fetcher, now }
    )
    expect(res?.status).toBe(200)
    expect(await res?.json()).toEqual({ accessToken: 'at-2', expiresIn: 1800 })
    expect(String(sent[0].init.body)).toContain('client_secret=')
  })

  it('refuses a refresh signed with another box key, or for the wrong portal', async () => {
    await link(PORTAL, 'b4x9tz')
    const now = Date.now()
    const body = JSON.stringify({ box: 'b4x9tz', refreshToken: 'rt-1' })
    const { fetcher } = fakeFetch(() =>
      Response.json({ access_token: 'a', refresh_token: 'rt-1', hub_id: '1' })
    )
    const other = await handleHubSpotPublic(
      await signed('/hubspot/token', body, await boxKey(MASTER, 'cqrs00'), now),
      env(),
      { fetcher, now }
    )
    expect(other?.status).toBe(401)
    const wrong = await handleHubSpotPublic(
      await signed('/hubspot/token', body, await boxKey(MASTER, 'b4x9tz'), now),
      env(),
      { fetcher, now }
    )
    expect(wrong?.status).toBe(403)
  })
})
