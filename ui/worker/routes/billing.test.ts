import { Miniflare, convertV4MiniflareOptions } from 'miniflare'
import { readFileSync } from 'node:fs'
import { afterAll, beforeAll, beforeEach, describe, expect, it } from 'vitest'
import { consoleData } from '../data'
import type { AccountsDirectory, Role } from '../keycloak'
import { billingRoute, portalFrom, type PortalPort } from './billing'
import type { RouteContext } from './context'

// The portal route against a real D1 and a fake Stripe port. Only an Owner
// opens the portal, and only for a paid box of their own account.
const ACCOUNT = 'c7k2mq'
const ORIGIN = 'https://console.example'
let mf: Miniflare
let db: D1Database
let opened: string[] = []
let customers: Record<string, string | null> = {}
let portalUrl = 'https://billing.stripe.com/p/session/synthetic'

beforeAll(async () => {
  mf = new Miniflare(
    convertV4MiniflareOptions({
      workers: [
        {
          name: 'billing',
          modules: true,
          script: 'export default { fetch() { return new Response("") } }',
          d1Databases: { DB: 'billing' },
        },
      ],
    })
  )
  db = (await mf.getD1Database('DB', 'billing')) as unknown as D1Database
  for (const file of [
    '0001_checkout.sql',
    '0002_order_account.sql',
    '0003_account_audit.sql',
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
  opened = []
  customers = { cs_a: 'cus_a', cs_b: 'cus_b', cs_other: 'cus_other' }
  portalUrl = 'https://billing.stripe.com/p/session/synthetic'
  await db.batch([
    db.prepare('DELETE FROM checkout_orders'),
    db.prepare('DELETE FROM account_audit'),
  ])
})

async function order(
  id: string,
  session: string,
  account = ACCOUNT,
  paid = true
) {
  await db
    .prepare(
      "INSERT INTO checkout_orders(id, capability_hash, sku, price_id, created_at, origin, account_id, agent_name, session_id, paid_at) VALUES (?, 'h', 'team-server', 'price_x', 1, 'x', ?, 'Helper', ?, ?)"
    )
    .bind(id, account, session, paid ? Date.now() : null)
    .run()
}

const port: PortalPort = {
  customerOf: async (s) => customers[s] ?? null,
  open: async (customer, returnUrl) => {
    opened.push(customer + ' ' + returnUrl)
    return portalUrl
  },
}

async function call(
  role: Role | null,
  body: unknown = {},
  path = ACCOUNT,
  method = 'POST'
) {
  const ctx = {
    url: new URL(`${ORIGIN}/api/accounts/${path}/billing/portal`),
    identity: { email: 'me@x.example', name: 'me', uid: 'u-1', orgs: [] },
    dir: {
      roleOf: async () => role,
    } as unknown as AccountsDirectory,
    data: consoleData({ CHECKOUT_DB: db }),
    checkout: { CHECKOUT_ORIGIN: ORIGIN },
  } as unknown as RouteContext
  const res = await billingRoute(() => port)(
    new Request(ctx.url, {
      method,
      body: method === 'POST' ? JSON.stringify(body) : undefined,
    }),
    ctx
  ).catch((e: { status: number; message: string }) =>
    Response.json({ error: e.message }, { status: e.status })
  )
  return {
    status: res!.status,
    body: (await res!.json()) as Record<string, unknown>,
  }
}

describe('billing portal', () => {
  it('opens the portal for the Owner of a one-box account, with an audit row', async () => {
    await order('o-a', 'cs_a')
    const res = await call('owner')
    expect(res).toEqual({ status: 200, body: { url: portalUrl } })
    expect(opened).toEqual(['cus_a https://console.example/billing'])
    expect(
      await db.prepare('SELECT action, target FROM account_audit').first()
    ).toEqual({ action: 'billing.portal', target: 'o-a' })
  })

  it('refuses an Admin, a Member and an outsider before Stripe', async () => {
    await order('o-a', 'cs_a')
    for (const role of ['admin', 'member', null] as const)
      expect((await call(role)).status).toBeGreaterThanOrEqual(403)
    expect(opened).toEqual([])
  })

  it('asks the Owner to pick a box when there are two, and opens the one picked', async () => {
    await order('o-a', 'cs_a')
    await order('o-b', 'cs_b')
    const pick = await call('owner')
    expect(pick.status).toBe(409)
    expect(pick.body.boxes).toEqual([
      { order_id: 'o-a', sku: 'team-server', name: 'Helper' },
      { order_id: 'o-b', sku: 'team-server', name: 'Helper' },
    ])
    expect((await call('owner', { order_id: 'o-b' })).status).toBe(200)
    expect(opened).toEqual(['cus_b https://console.example/billing'])
  })

  it('never opens another account or an unpaid box', async () => {
    await order('o-other', 'cs_other', 'c9zzzz')
    await order('o-unpaid', 'cs_a', ACCOUNT, false)
    expect((await call('owner')).status).toBe(404)
    expect((await call('owner', { order_id: 'o-other' })).status).toBe(404)
    expect(opened).toEqual([])
  })

  it('refuses other input, a wrong-mode session and a foreign portal address', async () => {
    await order('o-a', 'cs_a')
    expect((await call('owner', { customer: 'cus_evil' })).status).toBe(400)
    expect((await call('owner', {}, ACCOUNT, 'GET')).status).toBe(405)
    customers.cs_a = null
    expect((await call('owner')).status).toBe(503)
    customers.cs_a = 'cus_a'
    portalUrl = 'https://evil.example/p'
    expect((await call('owner')).status).toBe(503)
  })

  it('stays closed until the key and the portal configuration are placed', () => {
    expect(portalFrom({})).toBeNull()
    expect(
      portalFrom({ STRIPE_SECRET_KEY: 'rk_test_x', CHECKOUT_ORIGIN: ORIGIN })
    ).toBeNull()
    expect(
      portalFrom({
        STRIPE_SECRET_KEY: 'sk_live_x',
        PORTAL_CONFIGURATION: 'bpc_1',
        CHECKOUT_ORIGIN: ORIGIN,
      })
    ).toBeNull()
    expect(
      portalFrom({
        STRIPE_SECRET_KEY: 'rk_test_x',
        PORTAL_CONFIGURATION: 'bpc_1',
        CHECKOUT_ORIGIN: ORIGIN,
      })
    ).not.toBeNull()
  })
})
