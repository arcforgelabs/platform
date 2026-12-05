import { Miniflare, convertV4MiniflareOptions } from 'miniflare'
import { readFileSync } from 'node:fs'
import { afterAll, beforeAll, beforeEach, describe, expect, it } from 'vitest'
import type { Identity } from '../access'
import { handleApi, type Env } from '../index'
import type { AccountsDirectory, Role } from '../keycloak'
import { handleRunner } from '../runner'
import { freshSignIn } from './removals'

const OWNER = '11111111-1111-4111-8111-111111111111'
const ADMIN = '22222222-2222-4222-8222-222222222222'
const ORIGIN = 'https://platform.example'
const ORDER = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'

const records = [
  {
    name: 'cqrs00',
    account: 'cqrs00',
    label: 'Quarry',
    hostname: 'cqrs00.arcforge.space',
  },
  {
    name: 'bhand0',
    account: 'cqrs00',
    label: 'By hand',
    hostname: 'bhand0.arcforge.space',
  },
]

let mf: Miniflare
let db: D1Database

beforeAll(async () => {
  mf = new Miniflare(
    convertV4MiniflareOptions({
      workers: [
        {
          name: 'removals-d1',
          modules: true,
          compatibilityDate: '2026-10-01',
          script: 'export default { fetch() { return new Response("") } }',
          d1Databases: { CHECKOUT_DB: 'removals' },
        },
      ],
    })
  )
  db = (await mf.getD1Database(
    'CHECKOUT_DB',
    'removals-d1'
  )) as unknown as D1Database
  for (const file of [
    '0001_checkout.sql',
    '0002_order_account.sql',
    '0003_account_audit.sql',
    '0005_order_runner.sql',
    '0024_box_removals.sql',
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
    db.prepare('DELETE FROM box_removals'),
    db.prepare('DELETE FROM runner_orders'),
    db.prepare('DELETE FROM stripe_events'),
    db.prepare('DELETE FROM checkout_orders'),
    db.prepare(
      `INSERT INTO checkout_orders (id, capability_hash, sku, price_id, created_at, origin, session_id, account_id, created_by, agent_name, paid_at)
       VALUES ('${ORDER}', 'h', 'team', 'price_1', 1, 'console', 'cs_1', 'cqrs00', '${OWNER}', 'Quarry', 2)`
    ),
    db.prepare(
      `INSERT INTO stripe_events (event_id, order_id, subscription_id, received_at) VALUES ('evt_1', '${ORDER}', 'sub_12345678', 3)`
    ),
    db.prepare(
      `INSERT INTO runner_orders (order_id, state, stage, box_id, updated_at) VALUES ('${ORDER}', 'built', 9, 'cqrs00', 4)`
    ),
  ])
})

const roles: Record<string, Role> = { [OWNER]: 'owner', [ADMIN]: 'admin' }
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
    CONSOLE_SIGNIN: 'on',
    KEYCLOAK_ISSUER: 'https://accounts.example/realms/arcforge',
    KEYCLOAK_CLIENT_SECRET: 'fixture-secret',
    BOX_REMOVALS: 'on',
    CONSOLE_ORIGIN: ORIGIN,
    CHECKOUT_DB: db,
    RUNNER_ACCESS_AUD: 'runner-aud',
    RUNNER_CLIENT_ID: 'runner.access',
  }) as unknown as Env

const person = (uid: string, authAgo = 60): Identity => ({
  email: 'x@quarry.example',
  name: 'x',
  uid,
  orgs: ['cqrs00'],
  authTime: Math.floor(Date.now() / 1000) - authAgo,
})

// Test verifier injection observes the normal audience, never Staff high.
let audiences: string[] = []
const call = (
  method: string,
  path: string,
  who: Identity,
  body?: unknown,
  e: Env = env()
) => {
  const text = body === undefined ? undefined : JSON.stringify(body)
  return handleApi(
    new Request(`${ORIGIN}${path}`, {
      method,
      body: text,
      headers: text
        ? {
            origin: ORIGIN,
            'content-type': 'application/json',
            'content-length': String(text.length),
          }
        : {},
    }),
    e,
    {
      verify: async (_req, opts) => {
        audiences.push(opts.audience)
        return { ...who }
      },
      directory: dir,
    }
  )
}
const ask = (who: Identity, confirm: unknown = 'cqrs00', box = 'cqrs00') =>
  call('POST', `/api/high/claws/${box}/removal`, who, { confirm })

const rows = async () =>
  (
    await db
      .prepare('SELECT box_id, order_id, state, requested_by FROM box_removals')
      .all()
  ).results

describe('freshSignIn', () => {
  it('takes a sign-in less than 10 minutes old, with any factor', () => {
    const now = Date.now()
    const at = (ago: number) => Math.floor(now / 1000) - ago
    expect(freshSignIn({ authTime: at(30) }, now)).toBe(true)
    expect(freshSignIn({ authTime: at(9 * 60) }, now)).toBe(true)
    expect(freshSignIn({ authTime: at(11 * 60) }, now)).toBe(false)
    expect(freshSignIn({}, now)).toBe(false)
  })
})

describe('POST /api/high/claws/:box/removal', () => {
  beforeEach(() => {
    audiences = []
  })

  it('records an Owner delete of a paid box after a fresh sign-in', async () => {
    const res = await ask(person(OWNER))
    expect(res.status).toBe(202)
    expect(await res.json()).toMatchObject({
      removal: { state: 'requested', stage: 0 },
    })
    expect(audiences).toEqual(['aud'])
    expect(await rows()).toEqual([
      {
        box_id: 'cqrs00',
        order_id: ORDER,
        state: 'requested',
        requested_by: OWNER,
      },
    ])
    const logged = await db
      .prepare('SELECT action, target FROM account_audit')
      .all()
    expect(logged.results).toEqual([{ action: 'box.remove', target: 'cqrs00' }])
  })

  it('asks for a new sign-in when the last one is old', async () => {
    const res = await ask(person(OWNER, 20 * 60))
    expect(res.status).toBe(401)
    expect(await res.json()).toMatchObject({ reason: 'fresh' })
    expect(await rows()).toEqual([])
  })

  it('refuses an Admin: only the Owner deletes a box', async () => {
    const res = await ask(person(ADMIN))
    expect(res.status).toBe(403)
    expect(await rows()).toEqual([])
  })

  it('refuses a wrong typed name', async () => {
    for (const confirm of ['Quarry', 'CQRS00', ' cqrs00', null]) {
      const res = await ask(person(OWNER), confirm)
      expect(res.status).toBe(400)
    }
    expect(await rows()).toEqual([])
  })

  it('refuses a box that no paid order built', async () => {
    const res = await ask(person(OWNER), 'bhand0', 'bhand0')
    expect(res.status).toBe(409)
    expect(await rows()).toEqual([])
  })

  it('takes one delete for a box', async () => {
    expect((await ask(person(OWNER))).status).toBe(202)
    const again = await ask(person(OWNER))
    expect(again.status).toBe(409)
    expect((await rows()).length).toBe(1)
  })

  it('is not there on the console path without the fresh sign-in', async () => {
    const res = await call('POST', '/api/claws/cqrs00/removal', person(OWNER), {
      confirm: 'cqrs00',
    })
    expect(res.status).toBe(405)
    expect(await rows()).toEqual([])
  })
})

describe('GET /api/high/ready', () => {
  // With the console's own sign-in on (signin.ts).
  const signIn = {
    ...env(),
    CONSOLE_SIGNIN: 'on',
    KEYCLOAK_ISSUER: 'https://accounts.example/realms/arcforge',
    KEYCLOAK_CLIENT_SECRET: 'fixture-secret',
  } as Env
  const ready = (to: string, who: Identity, e = signIn) =>
    call('GET', `/api/high/ready?to=${to}`, who, undefined, e)

  it('goes back to the page after a fresh sign-in, else to a fresh sign-in first', async () => {
    const fresh = await ready('/claws', person(OWNER))
    expect(fresh.status).toBe(302)
    expect(fresh.headers.get('location')).toBe('/claws')

    const old = await ready('/claws', person(OWNER, 20 * 60))
    const to = new URL(old.headers.get('location')!, ORIGIN)
    expect(to.pathname).toBe('/auth/sign-in')
    expect(to.searchParams.get('fresh')).toBe('1')
    expect(to.searchParams.get('to')).toBe('/api/high/ready?to=%2Fclaws')

    const away = await ready('//evil.example', person(OWNER))
    expect(away.headers.get('location')).toBe('/')
  })

  it('closes legacy deletion instead of using Staff-only factors', async () => {
    const legacy = { ...env(), CONSOLE_SIGNIN: undefined }
    const res = await ready('/claws', person(OWNER, 20 * 60), legacy)
    expect(res.status).toBe(404)
    expect(
      (
        await call(
          'POST',
          '/api/high/claws/cqrs00/removal',
          person(OWNER),
          { confirm: 'cqrs00' },
          legacy
        )
      ).status
    ).toBe(404)
    expect(await rows()).toEqual([])
  })
})

describe('closed', () => {
  it('answers 404 until box_removals is on', async () => {
    const res = await handleApi(
      new Request(`${ORIGIN}/api/claws/cqrs00/removal`),
      { ...env(), BOX_REMOVALS: undefined },
      { verify: async () => person(OWNER), directory: dir }
    )
    expect(res.status).toBe(404)
  })
})

describe('GET /api/claws/:box/removal', () => {
  it('shows the box delete state to the people on the account', async () => {
    const none = await call('GET', '/api/claws/cqrs00/removal', person(ADMIN))
    expect(await none.json()).toEqual({ removal: null })
    await ask(person(OWNER))
    const res = await call('GET', '/api/claws/cqrs00/removal', person(ADMIN))
    expect(await res.json()).toMatchObject({
      removal: { state: 'requested', stage: 0 },
    })
  })
})

describe('runner removals API', () => {
  const runner = (method: string, path: string, body?: unknown) => {
    const text = body === undefined ? undefined : JSON.stringify(body)
    return handleRunner(
      new Request(`${ORIGIN}${path}`, {
        method,
        body: text,
        headers: text
          ? {
              'content-type': 'application/json',
              'content-length': String(text.length),
            }
          : {},
      }),
      env(),
      { verify: async () => undefined as never }
    )
  }

  it('lists the asks with their subscription and records each move', async () => {
    await ask(person(OWNER))
    const list = (await (
      await runner('GET', '/api/runner/removals')
    ).json()) as {
      removals: { removal_id: string; subscription_id: string }[]
    }
    expect(list.removals).toMatchObject([
      {
        account_id: 'cqrs00',
        box_id: 'cqrs00',
        order_id: ORDER,
        sku: 'team',
        subscription_id: 'sub_12345678',
        requested_by: OWNER,
        state: 'requested',
      },
    ])
    const id = list.removals[0].removal_id
    const post = (state: string, stage = 1) =>
      runner('POST', `/api/runner/removals/${id}`, { state, stage })
    expect((await post('removing')).status).toBe(200)
    expect((await post('removed', 9)).status).toBe(200)
    // A removed box stays removed.
    expect((await post('removing')).status).toBe(409)
    expect(
      (
        (await (await runner('GET', '/api/runner/removals')).json()) as {
          removals: unknown[]
        }
      ).removals
    ).toEqual([])
  })
})
