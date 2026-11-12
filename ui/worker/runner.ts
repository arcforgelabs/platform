// The console runner API (platform#1078): the order runner on
// prod-forge-gateway pulls its work here and reports back. The gateway takes
// no inbound call; it calls out, through its own Access app with one service
// token (tofu/console runner.tf), and the Worker checks that token's
// audience and client ID itself (access.ts verifyService).
//
//   GET  /api/runner/orders       paid orders not yet built
//   POST /api/runner/orders/:id   {state, stage, box_id}
//
// Nothing here is build authority. The runner checks each order again with
// Stripe and Keycloak (platform-order-runner, stage 1). These routes only
// say what to look at, and record what the runner did, so the console can
// show it. Box user changes need no route: platform-box-users-sync on the
// gateway reads the Keycloak groups itself (docs/gateway-access.md).
import { AccessError, verifyService } from './access'
import type { CheckoutEnv } from './checkout'
import { json } from './routes/context'

export interface RunnerEnv extends CheckoutEnv {
  ACCESS_TEAM_DOMAIN: string
  // tofu/console runner.tf: the runner Access app's audience and the
  // service token's client ID. With either unset the API answers 404.
  RUNNER_ACCESS_AUD?: string
  RUNNER_CLIENT_ID?: string
}

const UUID =
  '([0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})'
const BOX_ID = /^[bc][0-9a-hjkmnp-tv-z]{5}$/
const ORDER = new RegExp(`^/api/runner/orders/${UUID}$`)
const STATES = ['building', 'built', 'halted'] as const
const MAX_BODY = 1024
const PAGE = 20

class BadRequest extends Error {}

async function body(request: Request): Promise<Record<string, unknown>> {
  const type = request.headers.get('content-type') ?? ''
  const length = Number(request.headers.get('content-length') ?? 'NaN')
  if (!type.startsWith('application/json')) throw new BadRequest('send JSON')
  if (!Number.isFinite(length) || length > MAX_BODY)
    throw new BadRequest('too large')
  let value: unknown
  try {
    value = JSON.parse(await request.text())
  } catch {
    throw new BadRequest('send JSON')
  }
  if (typeof value !== 'object' || value === null || Array.isArray(value))
    throw new BadRequest('send a JSON object')
  return value as Record<string, unknown>
}

function only(value: Record<string, unknown>, keys: string[]) {
  if (Object.keys(value).some((k) => !keys.includes(k)))
    throw new BadRequest('unknown field')
}

export async function handleRunner(
  request: Request,
  env: RunnerEnv,
  deps: { verify?: typeof verifyService } = {}
): Promise<Response> {
  // Fail closed: no runner app, no token or no order table, no API.
  if (!env.RUNNER_ACCESS_AUD || !env.RUNNER_CLIENT_ID || !env.CHECKOUT_DB)
    return json({ error: 'not found' }, 404)
  try {
    await (deps.verify ?? verifyService)(request, {
      teamDomain: env.ACCESS_TEAM_DOMAIN,
      audience: env.RUNNER_ACCESS_AUD,
      clientId: env.RUNNER_CLIENT_ID,
    })
  } catch (e) {
    if (e instanceof AccessError) return json({ error: 'forbidden' }, 403)
    throw e
  }
  const db = env.CHECKOUT_DB
  const path = new URL(request.url).pathname
  try {
    if (path === '/api/runner/orders') {
      if (request.method !== 'GET')
        return json({ error: 'method not allowed' }, 405)
      return json({ orders: await openOrders(db) })
    }
    const order = ORDER.exec(path)
    if (order) {
      if (request.method !== 'POST')
        return json({ error: 'method not allowed' }, 405)
      return await reportOrder(db, order[1], await body(request))
    }
    return json({ error: 'not found' }, 404)
  } catch (e) {
    if (e instanceof BadRequest) return json({ error: e.message }, 400)
    throw e
  }
}

// Paid orders that name an account, a buyer and an agent name, and that the
// runner has not built. A halted order stays, with its state: the runner
// resumes it once Samuel removes the halt latch. The oldest first, halted
// orders last, so they never hide a new paid order behind the page size.
// subscription_id lets the runner ask Stripe again; paid is only a hint.
async function openOrders(db: D1Database) {
  const rows = await db
    .prepare(
      `SELECT o.id AS order_id, o.account_id, o.created_by AS buyer_uid,
              o.sku, o.agent_name, o.paid_at,
              (SELECT e.subscription_id FROM stripe_events e
                 WHERE e.order_id = o.id ORDER BY e.received_at LIMIT 1)
                AS subscription_id,
              r.state, r.stage, r.box_id
         FROM checkout_orders o LEFT JOIN runner_orders r ON r.order_id = o.id
        WHERE o.paid_at IS NOT NULL AND o.account_id IS NOT NULL
          AND o.created_by IS NOT NULL AND o.agent_name IS NOT NULL
          AND (r.state IS NULL OR r.state != 'built')
        ORDER BY r.state = 'halted', o.paid_at, o.id LIMIT ?`
    )
    .bind(PAGE)
    .all()
  return rows.results.map((r) => ({
    order_id: r.order_id,
    account_id: r.account_id,
    buyer_uid: r.buyer_uid,
    sku: r.sku,
    agent_name: r.agent_name,
    paid_at: r.paid_at,
    subscription_id: r.subscription_id ?? null,
    runner:
      r.state === null || r.state === undefined
        ? null
        : { state: r.state, stage: r.stage, box_id: r.box_id ?? null },
  }))
}

// The runner's report on one order. A built order stays built: only the
// same built report again is accepted (a retry after a lost answer), so a
// replay cannot undo what the console shows.
async function reportOrder(
  db: D1Database,
  orderId: string,
  value: Record<string, unknown>
): Promise<Response> {
  only(value, ['state', 'stage', 'box_id'])
  const { state, stage } = value
  const boxId = value.box_id ?? null
  if (!STATES.includes(state as (typeof STATES)[number]))
    throw new BadRequest('state is building, built or halted')
  if (
    typeof stage !== 'number' ||
    !Number.isInteger(stage) ||
    stage < 0 ||
    stage > 9
  )
    throw new BadRequest('stage is a whole number from 0 to 9')
  if (boxId !== null && (typeof boxId !== 'string' || !BOX_ID.test(boxId)))
    throw new BadRequest('invalid box id')
  if (state === 'built' && (boxId === null || stage !== 9))
    throw new BadRequest('a built order names its box at stage 9')
  const paid = await db
    .prepare(
      `SELECT id FROM checkout_orders WHERE id = ? AND paid_at IS NOT NULL
         AND account_id IS NOT NULL AND created_by IS NOT NULL
         AND agent_name IS NOT NULL`
    )
    .bind(orderId)
    .first()
  if (!paid) return json({ error: 'not found' }, 404)
  const now = Date.now()
  const done = await db
    .prepare(
      `INSERT INTO runner_orders (order_id, state, stage, box_id, updated_at)
       VALUES (?1, ?2, ?3, ?4, ?5)
       ON CONFLICT(order_id) DO UPDATE SET
         state = ?2, stage = ?3, box_id = COALESCE(?4, box_id), updated_at = ?5
       WHERE (runner_orders.state != 'built'
              OR (?2 = 'built' AND runner_orders.box_id = ?4))
         AND (runner_orders.box_id IS NULL OR ?4 IS NULL OR runner_orders.box_id = ?4)`
    )
    .bind(orderId, state, stage, boxId, now)
    .run()
  if (!done.meta.changes)
    return json({ error: 'the order is built, or names another box' }, 409)
  return json({ order_id: orderId, state, stage, box_id: boxId })
}
