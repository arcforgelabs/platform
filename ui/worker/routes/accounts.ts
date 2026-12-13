// Account model, Part 1 (self sign-up): buy a box, or make an empty
// account. New people still start with a first box: that is the onboarding
// path, not a rule. A person who is signed in may make an empty account and
// is then guided to its first agent, with a Skip (Samuel, 24 Nov 2026).
//   POST /api/accounts {name} -> 201 {id, name, pending}: an empty account;
//        the creator becomes its Owner after the email link (keycloak.ts)
//   GET  /api/orders -> {products: [{sku, label}]} (signed in)
//   POST /api/orders {sku, agent_name?, account_name, request_id} -> 201 {order_id}:
//        a first box; the first paid invoice makes the account (checkout.ts)
//   GET  /api/orders/:orderId -> {status, account_id} (its buyer)
//   GET  /api/accounts/:id/orders -> {products: [{sku, label}]} (Owner)
//   POST /api/accounts/:id/orders {sku, agent_name?, request_id} -> 201 {order_id}
//   POST either /:orderId/session -> private same-order payment resume
//   GET  /api/accounts/:id/orders/:orderId -> {status} (any member)
// index.ts runs the write guard (Origin, JSON, 8 KB) and maps HttpError,
// ConflictError and KeycloakError. With no directory every route is 404.
import { audit } from '../audit'
import { authorize, HttpError } from '../authz'
import {
  Rejection,
  approveAccountOrderSetup,
  accountOrderStatus,
  accountProducts,
  createAccountOrder,
  firstBoxStatus,
  resumeAccountOrder,
  type Offer,
  type OrderSession,
  type CheckoutEnv,
} from '../checkout'
import { parseOrderProfile, type OrderProfile } from '../connector/order-setup'
import { KeycloakError } from '../keycloak'
import { json, type Route, type RouteContext } from './context'

// A person may own five accounts (design review Part 1, Security).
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
  products(accountId: string | null): Promise<Offer[]>
  create(input: {
    accountId: string | null
    accountName?: string
    uid: string
    sku: string
    agentName: string
    previousDefaultAgentName?: string
    requestId: string
    profile?: OrderProfile
  }): Promise<{ order_id: string }>
  resume(
    uid: string,
    orderId: string,
    accountId?: string
  ): Promise<OrderSession>
  status(
    accountId: string,
    orderId: string,
    uid?: string
  ): Promise<{ status: string }>
  firstStatus(
    uid: string,
    orderId: string
  ): Promise<{ status: string; account_id?: string | null }>
  approveSetup?(
    order: string,
    uid: string,
    account: string | undefined,
    review: unknown
  ): Promise<{ ok: boolean }>
}

export function ordersFrom(env: CheckoutEnv): OrdersPort {
  return {
    products: (accountId) => accountProducts(env, accountId),
    resume: (uid, orderId, accountId) =>
      resumeAccountOrder(env, uid, orderId, accountId),
    create: (input) => createAccountOrder(env, input),
    status: (accountId, orderId, uid) =>
      accountOrderStatus(env, accountId, orderId, uid),
    firstStatus: (uid, orderId) => firstBoxStatus(env, uid, orderId),
    approveSetup: (order, uid, account, review) =>
      approveAccountOrderSetup(env, order, uid, account, review),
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
    if (path === '/api/accounts') return emptyAccount(request, ctx)
    const order = path.match(
      /^\/api\/accounts\/([^/]+)\/orders(?:\/([^/]+)(\/session|\/setup)?)?$/
    )
    const first = path.match(
      /^\/api\/orders(?:\/([^/]+)(\/session|\/setup)?)?$/
    )
    if (!order && !first) return null
    if (!ctx.dir || !ctx.identity.uid)
      return json({ error: 'not connected' }, 404)
    try {
      const match = order || first!
      const orderId = order ? match[2] : match[1]
      const session = order ? match[3] : match[2]
      if (session) {
        if (request.method !== 'POST')
          return json({ error: 'method not allowed' }, 405)
        if (!ORDER_ID.test(orderId))
          return json({ error: 'Order not found' }, 404)
        if (order) {
          if (!ACCOUNT_ID.test(order[1])) throw new HttpError(404, 'not found')
          await authorize(ctx.dir, ctx.identity, order[1], 'boxes.buy')
        }
        if (session === '/setup') {
          const approve = orders(ctx).approveSetup
          if (!approve) return json({ error: 'not connected' }, 404)
          return json(
            await approve(
              orderId,
              ctx.identity.uid,
              order?.[1],
              (await body(request)).review
            )
          )
        }
        return json(
          await orders(ctx).resume(ctx.identity.uid, orderId, order?.[1])
        )
      }
      if (order)
        return await orderRoute(request, ctx, orders(ctx), order[1], order[2])
      return await firstBox(request, ctx, orders(ctx), first![1])
    } catch (e) {
      if (e instanceof Rejection) return json({ error: e.message }, e.status)
      if (e instanceof HttpError || e instanceof KeycloakError) throw e
      // Never let provider errors (which may carry request bodies) reach logs.
      return json(
        { error: 'Checkout unavailable. Resume this order later.' },
        503
      )
    }
  }
  return route
}

// An empty account. KeycloakError and ConflictError go to index.ts.
async function emptyAccount(request: Request, ctx: RouteContext) {
  if (!ctx.dir || !ctx.identity.uid)
    return json({ error: 'not connected' }, 404)
  if (request.method !== 'POST')
    return json({ error: 'method not allowed' }, 405)
  const input = await body(request)
  if (Object.keys(input).some((k) => k !== 'name'))
    return json({ error: 'Only a name is accepted' }, 400)
  const name = accountName(input.name)
  if (!name) return json({ error: NAME_ERROR }, 400)
  const uid = ctx.identity.uid
  const owned = (await ctx.dir.accountsOf(uid)).filter(
    (a) => a.role === 'owner'
  )
  if (owned.length >= MAX_OWNED)
    return json(
      { error: `You own ${MAX_OWNED} accounts, the most allowed` },
      409
    )
  const made = await ctx.dir.createAccount(uid, name)
  await audit(ctx, made.id, 'account.create', made.id)
  return json(made, 201)
}

const NAME_ERROR =
  'Name the account with 1 to 60 letters, digits, spaces or simple punctuation'

// A first box, for a person who will own its new account.
async function firstBox(
  request: Request,
  ctx: RouteContext,
  orders: OrdersPort,
  orderId: string | undefined
) {
  const uid = ctx.identity.uid
  if (orderId !== undefined) {
    if (request.method !== 'GET')
      return json({ error: 'method not allowed' }, 405)
    if (!ORDER_ID.test(orderId)) return json({ error: 'Order not found' }, 404)
    return json(await orders.firstStatus(uid, orderId))
  }
  if (request.method === 'GET')
    return json({ products: await orders.products(null) })
  if (request.method !== 'POST')
    return json({ error: 'method not allowed' }, 405)
  const input = await body(request)
  if (typeof input.request_id !== 'string' || !ORDER_ID.test(input.request_id))
    return json({ error: 'A purchase request ID is required' }, 400)
  if (
    Object.keys(input).some(
      (k) =>
        ![
          'sku',
          'agent_name',
          'account_name',
          'request_id',
          'profile',
        ].includes(k)
    )
  )
    return json(
      { error: 'Only a product, an agent name and an account name' },
      400
    )
  const name = accountName(input.account_name)
  if (!name) return json({ error: NAME_ERROR }, 400)
  const agentName = agent(input)
  if (typeof input.sku !== 'string' || !input.sku)
    return json({ error: 'Select an available product' }, 400)
  if (!agentName) return json({ error: AGENT_ERROR }, 400)
  const profile =
    'profile' in input ? parseOrderProfile(input.profile, agentName) : undefined
  if (profile === null)
    return json(
      { error: 'Check the template release and profile choices.' },
      400
    )
  const owned = (await ctx.dir!.accountsOf(uid)).filter(
    (a) => a.role === 'owner'
  )
  if (owned.length >= MAX_OWNED)
    return json(
      { error: `You own ${MAX_OWNED} accounts, the most allowed` },
      409
    )
  return json(
    await orders.create({
      accountId: null,
      accountName: name,
      uid,
      sku: input.sku,
      agentName,
      ...previousDefault(input),
      requestId: input.request_id,
      ...(profile && { profile }),
    }),
    201
  )
}

const AGENT_ERROR =
  'Name the agent with 1 to 40 letters, digits, spaces or dashes'

// The previous pool is only used to recognize in-flight checkout retries.
const PREVIOUS_NAMES = [
  'Aspen',
  'Banjo',
  'Cove',
  'Ember',
  'Fern',
  'Harbour',
  'Juniper',
  'Kestrel',
  'Lark',
  'Marlo',
  'Nova',
  'Quill',
  'Reef',
  'Sage',
  'Tasman',
  'Wren',
] as const

const AGENT_NAMES = [
  'Rock Lobster',
  'Clawdia',
  'Coral',
  'Crabcake',
  'Pincer',
  'Barnacle',
  'Scuttle',
  'Mantis',
  'Snapper',
  'Pebble',
  'Reef',
  'Tidepool',
  'Shelly',
  'Lobster Roll',
  'Crusty',
  'Crawdad',
] as const

function pickName(requestId: string, pool: readonly string[]): string {
  return pool[parseInt(requestId.slice(0, 8), 16) % pool.length]
}

function unnamed(value: unknown): boolean {
  return value === undefined || (typeof value === 'string' && !value.trim())
}

function previousDefault(input: Record<string, unknown>) {
  return unnamed(input.agent_name)
    ? {
        previousDefaultAgentName: pickName(
          input.request_id as string,
          PREVIOUS_NAMES
        ),
      }
    : {}
}

function agent(input: Record<string, unknown>): string | null {
  if (unnamed(input.agent_name))
    return pickName(input.request_id as string, AGENT_NAMES)
  const name =
    typeof input.agent_name === 'string' ? input.agent_name.trim() : ''
  return AGENT.test(name) ? name : null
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
    return json(await orders.status(accountId, orderId, ctx.identity.uid))
  }
  if (request.method !== 'GET' && request.method !== 'POST')
    return json({ error: 'method not allowed' }, 405)
  // Buying is the Owner's alone (the role table, authz.ts).
  await authorize(dir, ctx.identity, accountId, 'boxes.buy')
  if (request.method === 'GET')
    return json({ products: await orders.products(accountId) })
  const input = await body(request)
  if (typeof input.request_id !== 'string' || !ORDER_ID.test(input.request_id))
    return json({ error: 'A purchase request ID is required' }, 400)
  if (
    Object.keys(input).some(
      (k) => !['sku', 'agent_name', 'request_id', 'profile'].includes(k)
    )
  )
    return json({ error: 'Only a product and an agent name are accepted' }, 400)
  if (typeof input.sku !== 'string' || !input.sku)
    return json({ error: 'Select an available product' }, 400)
  const agentName = agent(input)
  if (!agentName) return json({ error: AGENT_ERROR }, 400)
  const profile =
    'profile' in input ? parseOrderProfile(input.profile, agentName) : undefined
  if (profile === null)
    return json(
      { error: 'Check the template release and profile choices.' },
      400
    )
  const made = await orders.create({
    accountId,
    uid: ctx.identity.uid,
    sku: input.sku,
    agentName,
    ...previousDefault(input),
    requestId: input.request_id,
    ...(profile && { profile }),
  })
  await audit(ctx, accountId, 'order.create', made.order_id)
  return json(made, 201)
}

// index.ts joins this. Orders read Stripe and D1 from the Worker's env.
export const handleAccounts: Route = (request, ctx) =>
  accountsRoute((c) => ordersFrom(c.checkout ?? {}))(request, ctx)
