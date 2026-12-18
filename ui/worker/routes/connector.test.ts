import { Miniflare, convertV4MiniflareOptions } from 'miniflare'
import { readFileSync } from 'node:fs'
import { afterAll, beforeAll, beforeEach, describe, expect, it } from 'vitest'
import { handleConnector } from '../connector-api'
import { approveOrderSetup, orderSetupStatus } from '../connector/order-setup'
import { handleApi, type Env } from '../index'
import type { AccountsDirectory, Role } from '../keycloak'

// The box connector contract end to end: a person changes a field in the
// console, the box's connector reads the wanted state with its own token,
// and reports what the box has. Both sides run against a real D1.
const OWNER = '11111111-1111-4111-8111-111111111111'
const ADMIN = '22222222-2222-4222-8222-222222222222'
const USER = '33333333-3333-4333-8333-333333333333'
const MEMBER2 = '44444444-4444-4444-8444-444444444444'
const OUTSIDER = '55555555-5555-4555-8555-555555555555'
const ORIGIN = 'https://platform.example'
const BASE = '/api/accounts/cqrs00/boxes/cqrs00/connector'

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
          name: 'connector-d1',
          modules: true,
          compatibilityDate: '2026-10-01',
          script: 'export default { fetch() { return new Response("") } }',
          d1Databases: { CHECKOUT_DB: 'connector' },
        },
      ],
    })
  )
  db = (await mf.getD1Database(
    'CHECKOUT_DB',
    'connector-d1'
  )) as unknown as D1Database
  for (const file of [
    '0001_checkout.sql',
    '0002_order_account.sql',
    '0005_order_runner.sql',
    '0003_account_audit.sql',
    '0020_support_tickets.sql',
    '0021_ticket_agent_access.sql',
    '0022_box_connector.sql',
    '0042_order_agent_setup.sql',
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
    db.prepare('DELETE FROM order_agent_setup'),
    db.prepare('DELETE FROM runner_orders'),
    db.prepare('DELETE FROM checkout_orders'),
    db.prepare('DELETE FROM box_wanted_state'),
    db.prepare('DELETE FROM box_reported_state'),
    db.prepare('DELETE FROM box_connectors'),
    db.prepare('DELETE FROM account_audit'),
    db.prepare(
      "INSERT INTO box_connectors (client_id, box_id, created_at) VALUES ('quarry.access', 'cqrs00', 1), ('sales.access', 'b4x9tz', 1)"
    ),
  ])
})

const roles: Record<string, Role> = {
  [OWNER]: 'owner',
  [ADMIN]: 'admin',
  [USER]: 'member',
  [MEMBER2]: 'member',
}
const dir = {
  roleOf: async (account: string, uid: string) =>
    account === 'cqrs00' ? (roles[uid] ?? null) : null,
  // USER is on the Quarry box; MEMBER2 is on no box.
  boxUsers: async (_a: string, box: string) =>
    box === 'cqrs00' ? [{ uid: USER, level: 'operate' }] : [],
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
    CONNECTOR_ACCESS_AUD: 'connector-aud',
    ...over,
  }) as unknown as Env

function init(method: string, body?: unknown): RequestInit {
  if (body === undefined) return { method, headers: { origin: ORIGIN } }
  const text = JSON.stringify(body)
  return {
    method,
    body: text,
    headers: {
      origin: ORIGIN,
      'content-type': 'application/json',
      'content-length': String(text.length),
    },
  }
}

const person = (uid: string, method = 'GET', body?: unknown) =>
  handleApi(new Request(`${ORIGIN}${BASE}`, init(method, body)), env(), {
    verify: async () => ({
      email: 'x@quarry.example',
      name: 'x',
      uid,
      orgs: ['cqrs00'],
    }),
    directory: dir,
  })

let clock = 1_000_000
const box = (client: string, path: string, method = 'GET', body?: unknown) =>
  handleConnector(new Request(`${ORIGIN}${path}`, init(method, body)), env(), {
    clientId: async () => client,
    now: () => clock,
  })

it('waits for the matching box, approved native review, and the exact reported profile before marking setup ready', async () => {
  const order = '8fb40f9a-cfd8-46ec-92e6-70cdc6ea5065'
  const path = '/api/connector/setup'
  const id = 'sha256:' + 'a'.repeat(64)
  const fields = { 'agent.name': 'Quarry', 'agent.voice': 'marin' }
  const template = {
    ref: '@openclaw/api-integration-engineer',
    version: '0.1.5',
  }
  const connector = (action?: object) =>
    box('quarry.access', path, action ? 'POST' : 'GET', action)
  await db.batch([
    db
      .prepare(
        `INSERT INTO checkout_orders (id, capability_hash, sku, price_id, created_at, origin, account_id, created_by, paid_at)
      VALUES (?, 'hash', 'pro', 'price', 1, ?, 'cqrs00', ?, 1)`
      )
      .bind(order, ORIGIN, OWNER),
    db
      .prepare(
        'INSERT INTO order_agent_setup (order_id, profile, updated_at) VALUES (?, ?, 1)'
      )
      .bind(order, JSON.stringify({ fields, template })),
    db
      .prepare(
        "INSERT INTO runner_orders (order_id, state, stage, box_id, updated_at) VALUES (?, 'building', 8, 'cqrs00', 1)"
      )
      .bind(order),
  ])
  expect((await connector()).status).toBe(204)
  await db
    .prepare(
      "UPDATE runner_orders SET state = 'built', stage = 9 WHERE order_id = ?"
    )
    .bind(order)
    .run()
  expect((await box('sales.access', path)).status).toBe(204)
  expect(await (await connector()).json()).toMatchObject({
    state: 'pending',
    template,
    wanted_version: null,
  })
  expect(await (await connector({ action: 'claim', id })).json()).toEqual({
    claimed: false,
  })
  expect(
    (
      await connector({
        action: 'review',
        id,
        details: {
          template,
          files: ['SOUL.md'],
          actions: [],
          plugins: [],
          skillWarnings: [],
        },
      })
    ).status
  ).toBe(200)
  expect(await approveOrderSetup(db, order, ADMIN, 'cqrs00', id, clock)).toBe(
    false
  )
  expect(await approveOrderSetup(db, order, OWNER, 'cqrs00', id, clock)).toBe(
    true
  )
  expect(await (await connector({ action: 'claim', id })).json()).toEqual({
    claimed: true,
  })
  expect(await (await connector({ action: 'claim', id })).json()).toEqual({
    claimed: false,
  })
  expect((await connector({ action: 'installed', id })).status).toBe(200)
  expect(await (await connector()).json()).toMatchObject({
    state: 'installed',
    wanted_version: 1,
  })
  expect(await orderSetupStatus(db, order)).toEqual({ setup: 'in_progress' })
  expect(await (await connector({ action: 'complete' })).json()).toEqual({
    waiting: true,
  })
  const reportPath = '/api/connector/report'
  expect(
    (
      await box(
        'quarry.access',
        reportPath,
        'POST',
        report({ contract: 2, fields: { ...fields, 'agent.voice': 'cedar' } })
      )
    ).status
  ).toBe(200)
  expect(await (await connector({ action: 'complete' })).json()).toEqual({
    waiting: true,
  })
  clock++
  expect(
    (
      await box(
        'quarry.access',
        reportPath,
        'POST',
        report({
          contract: 2,
          fields,
          results: { 'agent.name': 'applied', 'agent.voice': 'applied' },
        })
      )
    ).status
  ).toBe(200)
  expect(await (await connector({ action: 'complete' })).json()).toEqual({
    waiting: false,
  })
  expect(await orderSetupStatus(db, order)).toEqual({ setup: 'ready' })
})

const report = (over: Record<string, unknown> = {}) => ({
  contract: 1,
  applied_version: 1,
  fields: { 'agent.name': 'Quarry' },
  results: { 'agent.name': 'applied' },
  status: { openclaw: '2026.11.5', connector: '0.1.0' },
  ...over,
})

it('authorizes push subscriptions and signals changes in both directions', async () => {
  const calls: unknown[] = []
  const namespace = {
    idFromName: (account: string) => account,
    get: (account: string) => ({
      fetch: async (url: string, init: RequestInit) => {
        calls.push({
          account,
          path: new URL(url).pathname,
          body: init.body ? JSON.parse(String(init.body)) : undefined,
        })
        return new Response(null, { status: 204 })
      },
    }),
  } as unknown as DurableObjectNamespace
  const enabled = env({ CONNECTOR_EVENTS: namespace })
  const browser = (request: Request, uid = OWNER) =>
    handleApi(request, enabled, {
      verify: async () => ({
        email: 'x@quarry.example',
        name: 'x',
        uid,
        orgs: ['cqrs00'],
      }),
      directory: dir,
    })
  const gateway = (request: Request, client = 'quarry.access') =>
    handleConnector(request, enabled, {
      clientId: async () => client,
      now: () => clock,
    })
  const browserWatch = (origin = ORIGIN) =>
    new Request(ORIGIN + '/api/accounts/cqrs00/connector/events', {
      headers: { Origin: origin, Upgrade: 'websocket' },
    })
  const gatewayWatch = () =>
    new Request(ORIGIN + '/api/connector/events?box=b4x9tz', {
      headers: { Upgrade: 'websocket' },
    })
  expect(
    (await browser(browserWatch('https://different.example'))).status
  ).toBe(403)
  expect((await browser(browserWatch(), OUTSIDER)).ok).toBe(false)
  expect((await gateway(gatewayWatch(), 'unknown.access')).status).toBe(403)
  expect(calls).toEqual([])
  expect((await browser(browserWatch())).status).toBe(204)
  expect((await gateway(gatewayWatch())).status).toBe(204)
  expect(
    (
      await browser(
        new Request(
          ORIGIN + BASE,
          init('PUT', {
            fields: { 'agent.name': 'Quarry' },
          })
        )
      )
    ).ok
  ).toBe(true)
  const message = report({
    fields: { 'agent.name': 'Quarry' },
    results: { 'agent.name': 'applied' },
  })
  for (let i = 0; i < 2; i++)
    expect(
      (
        await gateway(
          new Request(ORIGIN + '/api/connector/report', init('POST', message))
        )
      ).ok
    ).toBe(true)
  expect(calls).toEqual([
    { account: 'cqrs00', path: '/console' },
    { account: 'cqrs00', path: '/gateway/cqrs00' },
    {
      account: 'cqrs00',
      path: '/signal',
      body: { event: 'wanted', box: 'cqrs00' },
    },
    { account: 'cqrs00', path: '/signal', body: { event: 'reported' } },
  ])
})

type View = {
  can_change: boolean
  wanted: { version: number; fields: Record<string, unknown> }
  reported: { applied_version: number; fields: Record<string, unknown> } | null
  connected: boolean
  pending: boolean
  owners: Record<string, string>
}

describe('box connector contract', () => {
  it('negotiates voice sync without exposing it to a v1 connector', async () => {
    const body = { fields: { 'agent.voice': 'coral' } }
    expect((await person(USER, 'PUT', body)).status).toBe(403)
    expect(
      (await person(ADMIN, 'PUT', { fields: { 'agent.voice': 'unknown' } }))
        .status
    ).toBe(400)
    expect((await person(ADMIN, 'PUT', body)).status).toBe(200)
    const legacy = await box('quarry.access', '/api/connector/wanted?after=0')
    expect(await legacy.json()).toMatchObject({ contract: 1, fields: {} })
    const upgraded = await box(
      'quarry.access',
      '/api/connector/wanted?after=1&contract=2&refresh_contract=1'
    )
    expect(await upgraded.json()).toMatchObject({
      contract: 2,
      version: 1,
      fields: { 'agent.voice': 'coral' },
    })
    const voiceReport = {
      fields: { 'agent.voice': 'coral' },
      results: { 'agent.voice': 'applied' },
    }
    expect(
      (
        await box(
          'quarry.access',
          '/api/connector/report',
          'POST',
          report(voiceReport)
        )
      ).status
    ).toBe(400)
    expect(
      (
        await box(
          'quarry.access',
          '/api/connector/report',
          'POST',
          report({ ...voiceReport, contract: 2 })
        )
      ).status
    ).toBe(200)
    const view = (await (await person(ADMIN)).json()) as View
    expect(view.pending).toBe(false)
    expect(view.reported?.fields['agent.voice']).toBe('coral')
  })

  it('carries a console change to the box and the box report back', async () => {
    let res = await person(ADMIN, 'PUT', {
      fields: {
        'agent.name': 'Quarry',
        'agent.picture': { source: 'mascot', mascot: 'lobster' },
      },
    })
    expect(res.status).toBe(200)
    let view = (await res.json()) as View
    expect(view.wanted.version).toBe(1)
    expect(view.pending).toBe(true)
    expect(view.connected).toBe(false)

    res = await box('quarry.access', '/api/connector/wanted?after=0')
    expect(res.status).toBe(200)
    expect(await res.json()).toEqual({
      box: 'cqrs00',
      contract: 1,
      version: 1,
      fields: {
        'agent.name': 'Quarry',
        'agent.picture': { source: 'mascot', mascot: 'lobster' },
      },
    })
    const named = await box(
      'quarry.access',
      '/api/connector/wanted?after=0&name_revision=1'
    )
    expect(await named.json()).toMatchObject({
      name_revision: { version: 1, source: 'console' },
    })
    // Nothing newer than what the box already has.
    expect(
      (await box('quarry.access', '/api/connector/wanted?after=1')).status
    ).toBe(204)

    clock = Date.now()
    res = await box(
      'quarry.access',
      '/api/connector/report',
      'POST',
      report({
        status: {
          openclaw: '2026.11.5',
          connector: '0.2.0',
          observed_at: clock - 600_000,
        },
      })
    )
    expect(res.status).toBe(200)
    view = (await (await person(USER)).json()) as View
    expect(view.pending).toBe(false)
    expect(view.connected).toBe(true)
    expect(view.can_change).toBe(false)
    expect(view.reported?.fields).toEqual({ 'agent.name': 'Quarry' })

    const firstObservation = clock - 600_000
    clock += 300_000
    res = await box(
      'quarry.access',
      '/api/connector/report',
      'POST',
      report({
        fields: { 'agent.name': 'An older name' },
        status: {
          openclaw: '2026.11.5',
          connector: '0.2.0',
          observed_at: firstObservation - 1,
        },
      })
    )
    expect(res.status).toBe(200)
    view = (await (await person(USER)).json()) as View
    expect(view.connected).toBe(true)
    expect(view.reported?.fields).toEqual({ 'agent.name': 'Quarry' })

    const audit = await db
      .prepare('SELECT action, target FROM account_audit')
      .all()
    expect(audit.results).toEqual([
      { action: 'box.settings', target: 'cqrs00/agent.name,agent.picture' },
    ])
  })

  it('makes a user change in the box the new wanted value', async () => {
    await person(OWNER, 'PUT', { fields: { 'update.auto': false } })
    clock = 5
    const res = await box(
      'quarry.access',
      '/api/connector/report',
      'POST',
      report({
        fields: { 'update.auto': true },
        results: { 'update.auto': 'kept' },
      })
    )
    expect(res.status).toBe(200)
    const view = (await (await person(OWNER)).json()) as View
    expect(view.wanted.version).toBe(2)
    expect(view.wanted.fields).toEqual({ 'update.auto': true })
  })

  it('keeps the source of a gateway rename across unrelated Console edits', async () => {
    await person(OWNER, 'PUT', { fields: { 'agent.name': 'Quarry' } })
    await box(
      'quarry.access',
      '/api/connector/report',
      'POST',
      report({
        fields: { 'agent.name': 'Harbour' },
        results: { 'agent.name': 'kept' },
      })
    )
    await person(OWNER, 'PUT', { fields: { 'update.auto': false } })
    let res = await box(
      'quarry.access',
      '/api/connector/wanted?name_revision=1'
    )
    expect(await res.json()).toMatchObject({
      version: 3,
      fields: { 'agent.name': 'Harbour', 'update.auto': false },
      name_revision: { version: 2, source: 'gateway' },
    })
    await person(OWNER, 'PUT', { fields: { 'agent.name': 'Harbour' } })
    res = await box('quarry.access', '/api/connector/wanted?name_revision=1')
    expect(await res.json()).toMatchObject({
      version: 4,
      name_revision: { version: 4, source: 'console' },
    })
  })

  it('drops the picture wish when the box picture cannot be copied', async () => {
    await person(OWNER, 'PUT', {
      fields: { 'agent.picture': { source: 'mascot', mascot: 'cat' } },
    })
    await box(
      'quarry.access',
      '/api/connector/report',
      'POST',
      report({
        fields: { 'agent.picture': { source: 'emoji', emoji: '🦞' } },
        results: { 'agent.picture': 'kept' },
      })
    )
    const view = (await (await person(OWNER)).json()) as View
    expect(view.wanted.fields).toEqual({})
  })

  it('keeps platform fields and custom uploads out of the person route', async () => {
    let res = await person(OWNER, 'PUT', {
      fields: { 'telemetry.metrics': true },
    })
    expect(res.status).toBe(403)
    res = await person(OWNER, 'PUT', { fields: { 'update.channel': 'beta' } })
    expect(res.status).toBe(403)
    res = await person(OWNER, 'PUT', {
      fields: {
        'agent.picture': {
          source: 'custom',
          sha256: 'a'.repeat(64),
          type: 'image/png',
          bytes: 10,
        },
      },
    })
    expect(res.status).toBe(400)
    res = await person(OWNER, 'PUT', { fields: { 'shell.run': 'rm -rf /' } })
    expect(res.status).toBe(400)
    res = await person(OWNER, 'PUT', { fields: { 'agent.name': 'two\nlines' } })
    expect(res.status).toBe(400)
    expect(
      (
        await db
          .prepare('SELECT COUNT(*) AS n FROM box_wanted_state')
          .first<{ n: number }>()
      )?.n
    ).toBe(0)
  })

  it('lets only Owners and Admins change, and hides the box from others', async () => {
    expect(
      (await person(USER, 'PUT', { fields: { 'update.auto': true } })).status
    ).toBe(403)
    expect((await person(MEMBER2)).status).toBe(404)
    expect((await person(OUTSIDER)).status).toBe(404)
  })

  it('gives each token only its own box', async () => {
    await person(OWNER, 'PUT', { fields: { 'update.auto': true } })
    expect(
      (await box('sales.access', '/api/connector/wanted?after=0')).status
    ).toBe(204)
    expect((await box('unknown.access', '/api/connector/wanted')).status).toBe(
      403
    )
    // A report of a version the console never wrote for that box.
    expect(
      (await box('sales.access', '/api/connector/report', 'POST', report()))
        .status
    ).toBe(409)
  })

  it('refuses reports outside the contract', async () => {
    await person(OWNER, 'PUT', { fields: { 'update.auto': true } })
    for (const bad of [
      report({ contract: 3 }),
      report({ fields: { 'shell.run': 'x' } }),
      report({ results: { 'agent.name': 'maybe' } }),
      report({
        status: { openclaw: '2026.11.5', connector: '0.1.0', token: 'x' },
      }),
      report({ extra: true }),
    ]) {
      const res = await box(
        'quarry.access',
        '/api/connector/report',
        'POST',
        bad
      )
      expect(res.status).toBe(400)
    }
  })

  it('sends ticket calls on with the box from the token', async () => {
    expect((await box('unknown.access', '/api/connector/tickets')).status).toBe(
      403
    )
    const res = await box('sales.access', '/api/connector/tickets')
    expect(res.status).toBe(200)
    expect(((await res.json()) as { box: string }).box).toBe('b4x9tz')
  })

  it('answers 404 until the connector app exists', async () => {
    const res = await handleConnector(
      new Request(`${ORIGIN}/api/connector/wanted`),
      env({ CONNECTOR_ACCESS_AUD: undefined }),
      { clientId: async () => 'quarry.access' }
    )
    expect(res.status).toBe(404)
  })
})
