// Account model, Part 1 (self sign-up): make an account, and buy a box for
// it (design review section 3).
//   POST /api/accounts {name} -> 201 {id, name, role}, or 202 with pending
//   GET  /api/accounts/:id/orders -> {products: [{sku, label}]} (Owner)
//   POST /api/accounts/:id/orders {sku, agent_name} -> 201 {order_id, url}
//   GET  /api/accounts/:id/orders/:orderId -> {status} (any member)
// index.ts runs the write guard (Origin, JSON, 8 KB) and maps HttpError,
// ConflictError and KeycloakError. With no directory every route is 404.
import { audit } from '../audit'
import { authorize, HttpError } from '../authz'
import {
  Rejection,
  accountOrderStatus,
  accountProducts,
  createAccountOrder,
  paidAccounts,
  type CheckoutEnv,
} from '../checkout'
import { json, type Route, type RouteContext } from './context'

// A person may own five accounts, and only one of them may have no paid box
// (design review Part 1, Security).
export const MAX_OWNED = 5

// Letters, digits, spaces and plain punctuation; 1 to 60 characters. The
// name shows in the console and Keycloak only, never in a host name.
const NAME = /^[\p{L}\p{N}][\p{L}\p{N} .,'&()+-]{0,59}$/u
// The agent's name goes into the box's OpenClaw setup and the order: a
// short plain pattern (design review Part 3, Security).
const AGENT = /^[A-Za-z0-9][A-Za-z0-9 -]{0,39}$/
const ACCOUNT_ID = /^c[0-9a-hjkmnp-tv-z]{5}$/
const ORDER_ID =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/

export function accountName(raw: unknown): string | null {
  if (typeof raw !== 'string') return null
  const name = raw.normalize('NFC').trim().replace(/\s+/g, ' ')
  return NAME.test(name) ? name : null
}

// checkout.ts, behind one seam so the route tests need no Stripe or D1.
// Each throws a Rejection (status and message) that the route passes on.
export interface OrdersPort {
  paidAccounts(ids: string[]): Promise<Set<string>>
  products(): Promise<{ sku: string; label: string }[]>
  create(input: {
    accountId: string
    uid: string
    sku: string
    agentName: string
  }): Promise<{ order_id: string; url: string }>
  status(accountId: string, orderId: string): Promise<{ status: string }>
}

export function ordersFrom(env: CheckoutEnv): OrdersPort {
  return {
    paidAccounts: (ids) => paidAccounts(env, ids),
    products: async () => accountProducts(env),
    create: (input) => createAccountOrder(env, input),
    status: (accountId, orderId) => accountOrderStatus(env, accountId, orderId),
  }
}

async function body(request: Request): Promise<Record<string, unknown>> {
  try {
    const value: unknown = await request.json()
    if (value && typeof value === 'object' && !Array.isArray(value))
      return value as Record<string, unknown>
  } catch {
    // Fall through.
  }
  return {}
}

export function accountsRoute(orders: (ctx: RouteContext) => OrdersPort) {
  const route: Route = async (request, ctx) => {
    const path = ctx.url.pathname
    const order = path.match(/^\/api\/accounts\/([^/]+)\/orders(?:\/([^/]+))?$/)
    if (!order && path !== '/api/accounts') return null
    if (!ctx.dir || !ctx.identity.uid)
      return json({ error: 'not connected' }, 404)
    try {
      if (order)
        return await orderRoute(request, ctx, orders(ctx), order[1], order[2])
      if (request.method !== 'POST')
        return json({ error: 'method not allowed' }, 405)
      return await create(request, ctx, orders(ctx))
    } catch (e) {
      if (e instanceof Rejection) return json({ error: e.message }, e.status)
      throw e
    }
  }
  return route
}

async function create(request: Request, ctx: RouteContext, orders: OrdersPort) {
  const dir = ctx.dir!
  const uid = ctx.identity.uid
  const input = await body(request)
  if (Object.keys(input).some((k) => k !== 'name'))
    return json({ error: 'Only a name is accepted' }, 400)
  const name = accountName(input.name)
  if (!name)
    return json(
      { error: 'Use 1 to 60 letters, digits, spaces or simple punctuation' },
      400
    )

  const owned = (await dir.accountsOf(uid)).filter((a) => a.role === 'owner')
  // Repeat of the same create after a lost answer: return it.
  const same = owned.find((a) => a.name === name)
  if (same) return json({ id: same.id, name: same.name, role: 'owner' })
  if (owned.length >= MAX_OWNED)
    return json(
      { error: `You own ${MAX_OWNED} accounts, the most allowed` },
      409
    )
  const paid = await orders.paidAccounts(owned.map((a) => a.id))
  if (owned.some((a) => !paid.has(a.id)))
    return json({ error: 'You have an account with no box. Use it first' }, 409)

  // Keycloak makes the account and invites its creator; they become Owner
  // after the email link. A repeat returns (and resends) the same one.
  const made = await dir.createAccount(uid, name)
  await audit(ctx, made.id, 'account.create', uid)
  return json(
    {
      id: made.id,
      name: made.name,
      role: 'owner',
      ...(made.pending ? { pending: true } : {}),
    },
    made.pending ? 202 : 201
  )
}

async function orderRoute(
  request: Request,
  ctx: RouteContext,
  orders: OrdersPort,
  accountId: string,
  orderId: string | undefined
) {
  if (!ACCOUNT_ID.test(accountId)) throw new HttpError(404, 'not found')
  const dir = ctx.dir!
  if (orderId !== undefined) {
    if (request.method !== 'GET')
      return json({ error: 'method not allowed' }, 405)
    await authorize(dir, ctx.identity, accountId, 'account.read')
    if (!ORDER_ID.test(orderId)) return json({ error: 'Order not found' }, 404)
    return json(await orders.status(accountId, orderId))
  }
  if (request.method !== 'GET' && request.method !== 'POST')
    return json({ error: 'method not allowed' }, 405)
  // Buying is the Owner's alone (the role table, authz.ts).
  await authorize(dir, ctx.identity, accountId, 'boxes.buy')
  if (request.method === 'GET')
    return json({ products: await orders.products() })
  const input = await body(request)
  if (Object.keys(input).some((k) => !['sku', 'agent_name'].includes(k)))
    return json({ error: 'Only a product and an agent name are accepted' }, 400)
  if (typeof input.sku !== 'string' || !input.sku)
    return json({ error: 'Select an available product' }, 400)
  const agentName =
    typeof input.agent_name === 'string' ? input.agent_name.trim() : ''
  if (!AGENT.test(agentName))
    return json(
      {
        error: 'Name the agent with 1 to 40 letters, digits, spaces or dashes',
      },
      400
    )
  const made = await orders.create({
    accountId,
    uid: ctx.identity.uid,
    sku: input.sku,
    agentName,
  })
  await audit(ctx, accountId, 'order.create', made.order_id)
  return json(made, 201)
}

// index.ts joins this. Orders read Stripe and D1 from the Worker's env.
export const handleAccounts: Route = (request, ctx) =>
  accountsRoute((c) => ordersFrom(c.checkout ?? {}))(request, ctx)
