import { SignJWT, createLocalJWKSet, exportJWK, generateKeyPair } from 'jose'
import { Miniflare, convertV4MiniflareOptions } from 'miniflare'
import { readFileSync } from 'node:fs'
import { afterAll, beforeAll, beforeEach, describe, expect, it } from 'vitest'
import { AccessError, verifyService } from './access'
import { handleRunner, type RunnerEnv } from './runner'

const ORIGIN = 'https://platform.example'
const ORDER = '0f1e2d3c-4b5a-4968-8776-655443322110'
const UNPAID = '11111111-2222-4333-8444-555555555555'
const BUYER = '22222222-2222-4222-8222-222222222222'

let mf: Miniflare
let db: D1Database

beforeAll(async () => {
  mf = new Miniflare(
    convertV4MiniflareOptions({
      workers: [
        {
          name: 'runner-d1',
          modules: true,
          compatibilityDate: '2026-10-01',
          script: 'export default { fetch() { return new Response("") } }',
          d1Databases: { CHECKOUT_DB: 'runner' },
        },
      ],
    })
  )
  db = (await mf.getD1Database(
    'CHECKOUT_DB',
    'runner-d1'
  )) as unknown as D1Database
  for (const file of [
    '0001_checkout.sql',
    '0002_order_account.sql',
    '0003_account_audit.sql',
    '0005_order_runner.sql',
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
    db.prepare('DELETE FROM runner_orders'),
    db.prepare('DELETE FROM stripe_events'),
    db.prepare('DELETE FROM checkout_orders'),
  ])
  const insert = db.prepare(
    `INSERT INTO checkout_orders (id, capability_hash, sku, price_id, created_at, origin,
       account_id, created_by, agent_name, paid_at)
     VALUES (?, 'h', 'personal', 'price_1', 1, ?, ?, ?, 'Quarry', ?)`
  )
  await db.batch([
    insert.bind(ORDER, ORIGIN, 'cqrs00', BUYER, 100),
    insert.bind(UNPAID, ORIGIN, 'cqrs00', BUYER, null),
    db
      .prepare(
        `INSERT INTO stripe_events (event_id, order_id, subscription_id, received_at)
         VALUES ('evt_1', ?, 'sub_1', 100)`
      )
      .bind(ORDER),
  ])
})

const env = (over: Partial<RunnerEnv> = {}): RunnerEnv => ({
  ACCESS_TEAM_DOMAIN: 'https://team.cloudflareaccess.com',
  RUNNER_ACCESS_AUD: 'runner-aud',
  RUNNER_CLIENT_ID: 'runner.access',
  CHECKOUT_DB: db,
  ...over,
})

const ok = async () => {}
const call = (
  path: string,
  method = 'GET',
  body?: unknown,
  e = env(),
  verify: typeof verifyService = ok
) => {
  const init: RequestInit = { method }
  if (body !== undefined) {
    const text = JSON.stringify(body)
    init.body = text
    init.headers = {
      'content-type': 'application/json',
      'content-length': String(text.length),
    }
  }
  return handleRunner(new Request(`${ORIGIN}${path}`, init), e, { verify })
}

describe('runner API access', () => {
  it('answers 404 until the runner app, its token and the order table exist', async () => {
    for (const over of [
      { RUNNER_ACCESS_AUD: undefined },
      { RUNNER_CLIENT_ID: undefined },
      { CHECKOUT_DB: undefined },
    ]) {
      const res = await call('/api/runner/orders', 'GET', undefined, env(over))
      expect(res.status).toBe(404)
    }
  })

  it('refuses a request without the runner token', async () => {
    const refuse = async () => {
      throw new AccessError('no')
    }
    const res = await call(
      '/api/runner/orders',
      'GET',
      undefined,
      env(),
      refuse
    )
    expect(res.status).toBe(403)
  })

  it('verifyService lets in only the named service token on the runner audience', async () => {
    const { publicKey, privateKey } = await generateKeyPair('RS256')
    const keys = createLocalJWKSet({
      keys: [{ ...(await exportJWK(publicKey)), kid: 'k1', alg: 'RS256' }],
    })
    const teamDomain = 'https://team.cloudflareaccess.com'
    const sign = (claims: Record<string, unknown>, aud = 'runner-aud') =>
      new SignJWT(claims)
        .setProtectedHeader({ alg: 'RS256', kid: 'k1' })
        .setIssuer(teamDomain)
        .setAudience(aud)
        .setIssuedAt()
        .setExpirationTime('5m')
        .sign(privateKey)
    const check = async (token: string) =>
      verifyService(
        new Request(ORIGIN, { headers: { 'cf-access-jwt-assertion': token } }),
        { teamDomain, audience: 'runner-aud', clientId: 'runner.access', keys }
      )
    await expect(
      check(await sign({ common_name: 'runner.access' }))
    ).resolves.toBeUndefined()
    for (const token of [
      await sign({ common_name: 'other.access' }),
      await sign({ common_name: 'runner.access' }, 'console-aud'),
      // A person's sign-in on the runner app is not the runner.
      await sign({ common_name: 'runner.access', email: 'a@b.example' }),
    ])
      await expect(check(token)).rejects.toBeInstanceOf(AccessError)
    // A service token with an empty email claim is still the runner.
    await expect(
      check(await sign({ common_name: 'runner.access', email: '' }))
    ).resolves.toBeUndefined()
  })
})

describe('runner orders', () => {
  it('lists paid orders with an account, oldest first, never an unpaid one', async () => {
    const res = await call('/api/runner/orders')
    expect(res.status).toBe(200)
    expect(await res.json()).toEqual({
      orders: [
        {
          order_id: ORDER,
          account_id: 'cqrs00',
          buyer_uid: BUYER,
          sku: 'personal',
          agent_name: 'Quarry',
          paid_at: 100,
          subscription_id: 'sub_1',
          runner: null,
        },
      ],
    })
  })

  it('records each stage, then a built order leaves the list and stays built', async () => {
    const step = (body: unknown) =>
      call(`/api/runner/orders/${ORDER}`, 'POST', body)
    expect((await step({ state: 'building', stage: 3 })).status).toBe(200)
    let list = (await (await call('/api/runner/orders')).json()) as {
      orders: { runner: unknown }[]
    }
    expect(list.orders[0].runner).toEqual({
      state: 'building',
      stage: 3,
      box_id: null,
    })
    expect(
      (await step({ state: 'building', stage: 4, box_id: 'cqrs00' })).status
    ).toBe(200)
    // Another box for the same order is refused.
    expect(
      (await step({ state: 'building', stage: 5, box_id: 'b4x9tz' })).status
    ).toBe(409)
    expect(
      (await step({ state: 'built', stage: 9, box_id: 'cqrs00' })).status
    ).toBe(200)
    list = (await (await call('/api/runner/orders')).json()) as {
      orders: { runner: unknown }[]
    }
    expect(list.orders).toEqual([])
    expect((await step({ state: 'halted', stage: 2 })).status).toBe(409)
    // The same built report again (a retry) is fine.
    expect(
      (await step({ state: 'built', stage: 9, box_id: 'cqrs00' })).status
    ).toBe(200)
  })

  it('refuses a bad report and an unpaid or unknown order', async () => {
    const at = `/api/runner/orders/${ORDER}`
    for (const body of [
      { state: 'done', stage: 1 },
      { state: 'building', stage: 10 },
      { state: 'building', stage: 1.5 },
      { state: 'building', stage: 1, box_id: 'not a box' },
      { state: 'built', stage: 9 },
      { state: 'built', stage: 8, box_id: 'cqrs00' },
      { state: 'building', stage: 1, extra: true },
    ])
      expect((await call(at, 'POST', body)).status).toBe(400)
    expect(
      (
        await call(`/api/runner/orders/${UNPAID}`, 'POST', {
          state: 'building',
          stage: 1,
        })
      ).status
    ).toBe(404)
    expect((await call(at, 'GET')).status).toBe(405)
  })

  it('a halted order stays listed with its state, to resume after the latch', async () => {
    await call(`/api/runner/orders/${ORDER}`, 'POST', {
      state: 'halted',
      stage: 4,
    })
    const list = (await (await call('/api/runner/orders')).json()) as {
      orders: { runner: unknown }[]
    }
    expect(list.orders.map((o) => o.runner)).toEqual([
      { state: 'halted', stage: 4, box_id: null },
    ])
  })
})
