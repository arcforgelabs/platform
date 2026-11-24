// The Arc Forge HubSpot app (issue #1723): one HubSpot OAuth app for every
// customer box, in place of a private app each customer makes by hand.
//
// Design (docs/plans/hubspot-oauth-app.md):
//   - The app's client secret lives here only (Worker secret
//     HUBSPOT_CLIENT_SECRET). No customer box holds it.
//   - Each box keeps its own refresh token. The console never stores a
//     HubSpot token: it hands the first one to the box and forgets it, and
//     it refreshes for the box on request, keeping nothing.
//   - HubSpot sends every portal's webhooks to one address here. The router
//     checks HubSpot's signature, finds the box by portal id, and sends the
//     events on to that box's hooks host, signed with that box's own key.
//   - Each box key is derived from one Worker secret (HUBSPOT_BOX_KEY) and
//     the box id, so there is no per-box key list to keep.
//
// Routes:
//   GET    /api/accounts/:id/boxes/:box/hubspot          the linked portal
//   POST   /api/accounts/:id/boxes/:box/hubspot/connect  Owner or Admin:
//                                 the HubSpot sign-in address to open
//   DELETE /api/accounts/:id/boxes/:box/hubspot          Owner or Admin:
//                                 unlink the portal (events stop)
//   GET    /api/hubspot/callback  HubSpot sends the person back here
//   POST   /webhooks/hubspot      public: HubSpot's signed events
//   POST   /hubspot/token         public: a box asks for a fresh access
//                                 token, signed with its box key
//
// All of it answers 404 until the HubSpot bindings exist (hubspotFrom).
import { audit } from './audit'
import { authorizeBox } from './authz'
import { parseClaws } from './claws'
import { json, type Route, type RouteContext } from './routes/context'

export interface HubSpotEnv {
  // The app's public client id (developer account, tofu/console).
  HUBSPOT_CLIENT_ID?: string
  // Worker secrets. Never sent to a box, never logged.
  HUBSPOT_CLIENT_SECRET?: string
  HUBSPOT_BOX_KEY?: string
  // The zone of the box hooks hosts: <box>-hooks.<zone>.
  HUBSPOT_HOOKS_ZONE?: string
  CONSOLE_ORIGIN?: string
  CHECKOUT_DB?: D1Database
}

export type HubSpotConfig = {
  clientId: string
  clientSecret: string
  boxKey: string
  hooksZone: string
  origin: string
}

export function hubspotFrom(env: HubSpotEnv): HubSpotConfig | null {
  const {
    HUBSPOT_CLIENT_ID: clientId,
    HUBSPOT_CLIENT_SECRET: clientSecret,
    HUBSPOT_BOX_KEY: boxKey,
    HUBSPOT_HOOKS_ZONE: hooksZone,
    CONSOLE_ORIGIN: origin,
  } = env
  if (!clientId || !clientSecret || !boxKey || !hooksZone || !origin)
    return null
  return { clientId, clientSecret, boxKey, hooksZone, origin }
}

// The same scopes as Eli's project app (reef-project app-hsmeta.json), and
// the same as extensions/hubspot/app. Change all three together.
export const SCOPES = [
  'crm.objects.contacts.read',
  'crm.objects.contacts.write',
  'crm.objects.companies.read',
  'crm.objects.companies.write',
  'crm.objects.deals.read',
  'crm.objects.deals.write',
  'tickets',
  'crm.objects.owners.read',
  'crm.extensions_calling_transcripts.read',
]

export const AUTHORIZE_URL = 'https://app.hubspot.com/oauth/authorize'
export const TOKEN_URL = 'https://api.hubspot.com/oauth/2026-03/token'
export const CALLBACK_PATH = '/api/hubspot/callback'
export const WEBHOOK_PATH = '/webhooks/hubspot'
export const TOKEN_PATH = '/hubspot/token'
// On the box (extensions/hubspot): the plugin's webhook route, and the
// route that takes the first refresh token.
export const BOX_WEBHOOK_PATH = '/hubspot/webhook'
export const BOX_INSTALL_PATH = '/hubspot/oauth/install'

const STATE_TTL_MS = 10 * 60 * 1000
const MAX_AGE_MS = 5 * 60 * 1000
const MAX_EVENTS_BODY = 512 * 1024
const MAX_TOKEN_BODY = 4 * 1024
const BOX_ID = /^[bc][0-9a-hjkmnp-tv-z]{5}$/
const PORTAL_ID = /^\d{1,20}$/

const enc = new TextEncoder()

function b64(bytes: ArrayBuffer | Uint8Array): string {
  let s = ''
  for (const b of new Uint8Array(bytes)) s += String.fromCharCode(b)
  return btoa(s)
}
const b64url = (bytes: ArrayBuffer | Uint8Array) =>
  b64(bytes).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')

async function hmac(key: string, data: string): Promise<ArrayBuffer> {
  const k = await crypto.subtle.importKey(
    'raw',
    enc.encode(key),
    { name: 'HMAC', hash: 'SHA-256' },
    false,
    ['sign']
  )
  return crypto.subtle.sign('HMAC', k, enc.encode(data))
}

function same(a: string, b: string): boolean {
  if (a.length !== b.length) return false
  let diff = 0
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i)
  return diff === 0
}

// One box's key: HMAC(HUBSPOT_BOX_KEY, "hubspot-box:" + box id), hex. The
// box gets it once, at build (step 2 of the plan), as a box secret.
export async function boxKey(master: string, boxId: string): Promise<string> {
  const raw = new Uint8Array(await hmac(master, `hubspot-box:${boxId}`))
  return [...raw].map((b) => b.toString(16).padStart(2, '0')).join('')
}

// HubSpot signature v3: base64 HMAC-SHA256 of method + URI + body +
// timestamp. The box plugin checks the same shape (webhook.ts), so the
// router signs its forwards this way too, with the box key.
export async function signV3(
  secret: string,
  method: string,
  uri: string,
  body: string,
  timestamp: string
): Promise<string> {
  return b64(await hmac(secret, `${method}${uri}${body}${timestamp}`))
}

export async function verifyV3(input: {
  secret: string
  method: string
  uri: string
  body: string
  timestamp: string | null
  signature: string | null
  now: number
}): Promise<boolean> {
  const { timestamp, signature } = input
  if (!timestamp || !signature || !/^\d{10,16}$/.test(timestamp)) return false
  if (Math.abs(input.now - Number(timestamp)) > MAX_AGE_MS) return false
  const expected = await signV3(
    input.secret,
    input.method,
    input.uri,
    input.body,
    timestamp
  )
  return same(expected, signature)
}

// The OAuth state: who asked, for which box, until when. Signed with the
// client secret, so only this console makes one.
type State = { a: string; b: string; u: string; e: number; n: string }

export async function makeState(
  secret: string,
  s: Omit<State, 'n'>
): Promise<string> {
  const n = b64url(crypto.getRandomValues(new Uint8Array(12)))
  const body = b64url(enc.encode(JSON.stringify({ ...s, n })))
  return `${body}.${b64url(await hmac(secret, `state:${body}`))}`
}

export async function readState(
  secret: string,
  value: string | null,
  now: number
): Promise<State | null> {
  const [body, sig, extra] = (value ?? '').split('.')
  if (!body || !sig || extra !== undefined) return null
  if (!same(b64url(await hmac(secret, `state:${body}`)), sig)) return null
  let s: State
  try {
    s = JSON.parse(atob(body.replace(/-/g, '+').replace(/_/g, '/')))
  } catch {
    return null
  }
  if (typeof s?.e !== 'number' || s.e < now) return null
  if (!BOX_ID.test(s.b) || !/^c[0-9a-hjkmnp-tv-z]{5}$/.test(s.a)) return null
  return s
}

export function authorizeUrl(cfg: HubSpotConfig, state: string): string {
  const q = new URLSearchParams({
    client_id: cfg.clientId,
    redirect_uri: cfg.origin + CALLBACK_PATH,
    scope: SCOPES.join(' '),
    state,
  })
  return `${AUTHORIZE_URL}?${q}`
}

// Events grouped by portal, in arrival order. An event with no good portal
// id is dropped. HubSpot sends at most 100 events in one call.
export function byPortal(events: unknown): Map<string, unknown[]> {
  const out = new Map<string, unknown[]>()
  if (!Array.isArray(events)) return out
  for (const e of events.slice(0, 100)) {
    if (!e || typeof e !== 'object') continue
    const portal = String((e as { portalId?: unknown }).portalId ?? '')
    if (!PORTAL_ID.test(portal)) continue
    const list = out.get(portal) ?? []
    list.push(e)
    out.set(portal, list)
  }
  return out
}

export const hooksUrl = (cfg: HubSpotConfig, boxId: string, path: string) =>
  `https://${boxId}-hooks.${cfg.hooksZone}${path}`

// Sign and send one body to a box's hooks host.
async function toBox(
  cfg: HubSpotConfig,
  boxId: string,
  path: string,
  body: string,
  fetcher: typeof fetch,
  now: number
): Promise<Response> {
  const uri = hooksUrl(cfg, boxId, path)
  const timestamp = String(now)
  const key = await boxKey(cfg.boxKey, boxId)
  return fetcher(uri, {
    method: 'POST',
    headers: {
      'content-type': 'application/json',
      'x-hubspot-request-timestamp': timestamp,
      'x-hubspot-signature-v3': await signV3(key, 'POST', uri, body, timestamp),
    },
    body,
  })
}

type TokenReply = {
  access_token?: string
  refresh_token?: string
  expires_in?: number
  hub_id?: number | string
}

async function tokenCall(
  cfg: HubSpotConfig,
  fields: Record<string, string>,
  fetcher: typeof fetch
): Promise<TokenReply | null> {
  const res = await fetcher(TOKEN_URL, {
    method: 'POST',
    headers: { 'content-type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({
      ...fields,
      client_id: cfg.clientId,
      client_secret: cfg.clientSecret,
    }),
  })
  if (!res.ok) return null
  const reply = (await res.json()) as TokenReply
  return reply?.access_token && reply.refresh_token ? reply : null
}

// ---------------------------------------------------------------- D1

export type PortalLink = {
  portal_id: string
  account_id: string
  box_id: string
  connected_by: string
  connected_at: number
}

const linkOfBox = (db: D1Database, boxId: string) =>
  db
    .prepare('SELECT * FROM hubspot_portals WHERE box_id = ?')
    .bind(boxId)
    .first<PortalLink>()

const linkOfPortal = (db: D1Database, portal: string) =>
  db
    .prepare('SELECT * FROM hubspot_portals WHERE portal_id = ?')
    .bind(portal)
    .first<PortalLink>()

// ---------------------------------------------------------------- person routes

const BASE =
  /^\/api\/accounts\/(c[0-9a-hjkmnp-tv-z]{5})\/boxes\/([bc][0-9a-hjkmnp-tv-z]{5})\/hubspot(\/connect)?$/

export const handleHubSpot: Route = async (request, ctx) => {
  const path = ctx.url.pathname
  if (path === CALLBACK_PATH) return callback(ctx)
  const m = BASE.exec(path)
  if (!m) return null
  const cfg = ctx.hubspot
  if (!cfg || !ctx.db || !ctx.dir) return json({ error: 'not found' }, 404)
  const [, accountId, boxId, connect] = m
  const box = parseClaws(await ctx.claws.get('claws')).find(
    (r) => r.name === boxId && r.account === accountId
  )
  if (!box) return json({ error: 'not found' }, 404)
  if (!connect && request.method === 'GET') {
    await authorizeBox(ctx.dir, ctx.identity, accountId, boxId, 'boxes.read')
    const link = await linkOfBox(ctx.db, boxId)
    return json({
      portal: link
        ? { id: link.portal_id, connectedAt: link.connected_at }
        : null,
    })
  }
  await authorizeBox(
    ctx.dir,
    ctx.identity,
    accountId,
    boxId,
    'boxes.apps.manage'
  )
  if (connect && request.method === 'POST') {
    const state = await makeState(cfg.clientSecret, {
      a: accountId,
      b: boxId,
      u: ctx.identity.uid ?? '',
      e: Date.now() + STATE_TTL_MS,
    })
    return json({ url: authorizeUrl(cfg, state) })
  }
  if (!connect && request.method === 'DELETE') {
    await ctx.db
      .prepare('DELETE FROM hubspot_portals WHERE box_id = ?')
      .bind(boxId)
      .run()
    await audit(ctx, accountId, 'hubspot.unlink', boxId)
    return json({ ok: true })
  }
  return json({ error: 'method not allowed' }, 405)
}

// HubSpot sends the person back with a code. The person must be the one who
// asked, and still an Owner or Admin. One portal goes to one box only.
async function callback(ctx: RouteContext): Promise<Response> {
  const cfg = ctx.hubspot
  const fetcher = ctx.fetcher ?? fetch
  if (!cfg || !ctx.db || !ctx.dir) return json({ error: 'not found' }, 404)
  const now = Date.now()
  const state = await readState(
    cfg.clientSecret,
    ctx.url.searchParams.get('state'),
    now
  )
  const code = ctx.url.searchParams.get('code')
  if (!state || !code || !ctx.identity.uid || state.u !== ctx.identity.uid)
    return json({ error: 'bad or old sign-in, start again' }, 400)
  await authorizeBox(
    ctx.dir,
    ctx.identity,
    state.a,
    state.b,
    'boxes.apps.manage'
  )
  const page = (result: string) =>
    Response.redirect(
      `${cfg.origin}/accounts/${state.a}/boxes/${state.b}?hubspot=${result}`,
      303
    )

  const token = await tokenCall(
    cfg,
    {
      grant_type: 'authorization_code',
      code,
      redirect_uri: cfg.origin + CALLBACK_PATH,
    },
    fetcher
  )
  const portal = String(token?.hub_id ?? '')
  if (!token || !PORTAL_ID.test(portal)) return page('failed')
  const other = await linkOfPortal(ctx.db, portal)
  if (other && other.box_id !== state.b) return page('portal-in-use')

  // Hand the refresh token to the box, then forget it. If the box does not
  // take it, nothing is linked and the person tries again.
  const body = JSON.stringify({
    portalId: portal,
    refreshToken: token.refresh_token,
    accessToken: token.access_token,
    expiresIn: token.expires_in ?? 1800,
  })
  const taken = await toBox(cfg, state.b, BOX_INSTALL_PATH, body, fetcher, now)
    .then((res) => res.ok)
    .catch(() => false)
  if (!taken) return page('box-unreachable')

  await ctx.db
    .prepare(
      `INSERT INTO hubspot_portals (portal_id, account_id, box_id, connected_by, connected_at)
       VALUES (?, ?, ?, ?, ?)
       ON CONFLICT (box_id) DO UPDATE SET portal_id = excluded.portal_id,
         connected_by = excluded.connected_by, connected_at = excluded.connected_at`
    )
    .bind(portal, state.a, state.b, ctx.identity.uid, now)
    .run()
  await audit(ctx, state.a, 'hubspot.link', `${state.b}:${portal}`)
  return page('connected')
}

// ---------------------------------------------------------------- public routes

async function readLimited(
  request: Request,
  max: number
): Promise<string | null> {
  const length = Number(request.headers.get('content-length') ?? '0')
  if (!Number.isFinite(length) || length > max) return null
  const text = await request.text()
  return enc.encode(text).length > max ? null : text
}

// HubSpot's events: check the app signature, answer at once, then send each
// portal's events to its box. A portal with no box is dropped.
export async function handleHubSpotPublic(
  request: Request,
  env: HubSpotEnv,
  deps: {
    fetcher?: typeof fetch
    waitUntil?: (p: Promise<unknown>) => void
    now?: number
  } = {}
): Promise<Response | null> {
  const url = new URL(request.url)
  if (url.pathname !== WEBHOOK_PATH && url.pathname !== TOKEN_PATH) return null
  const cfg = hubspotFrom(env)
  const db = env.CHECKOUT_DB
  if (!cfg || !db) return json({ error: 'not found' }, 404)
  if (request.method !== 'POST')
    return json({ error: 'method not allowed' }, 405)
  const fetcher = deps.fetcher ?? fetch
  const now = deps.now ?? Date.now()
  const limit = url.pathname === WEBHOOK_PATH ? MAX_EVENTS_BODY : MAX_TOKEN_BODY
  const body = await readLimited(request, limit)
  if (body === null) return json({ error: 'too large' }, 413)
  return url.pathname === WEBHOOK_PATH
    ? events(cfg, db, request, url, body, fetcher, now, deps.waitUntil)
    : refresh(cfg, db, request, url, body, fetcher, now)
}

async function events(
  cfg: HubSpotConfig,
  db: D1Database,
  request: Request,
  url: URL,
  body: string,
  fetcher: typeof fetch,
  now: number,
  waitUntil?: (p: Promise<unknown>) => void
): Promise<Response> {
  const ok = await verifyV3({
    secret: cfg.clientSecret,
    method: 'POST',
    // HubSpot signs the address it called, as set in the app's webhooks.
    uri: cfg.origin + WEBHOOK_PATH + url.search,
    body,
    timestamp: request.headers.get('x-hubspot-request-timestamp'),
    signature: request.headers.get('x-hubspot-signature-v3'),
    now,
  })
  if (!ok) return json({ error: 'bad signature' }, 401)
  let parsed: unknown
  try {
    parsed = JSON.parse(body)
  } catch {
    return json({ error: 'bad json' }, 400)
  }
  const sends: Promise<unknown>[] = []
  for (const [portal, list] of byPortal(parsed)) {
    const link = await linkOfPortal(db, portal)
    if (!link) continue
    sends.push(
      toBox(
        cfg,
        link.box_id,
        BOX_WEBHOOK_PATH,
        JSON.stringify(list),
        fetcher,
        now
      ).catch(() => undefined)
    )
  }
  const all = Promise.all(sends)
  if (waitUntil) waitUntil(all)
  else await all
  return json({ ok: true })
}

// A box asks for a fresh access token. It signs the call with its box key
// and sends its own refresh token. The console adds the client secret, asks
// HubSpot, checks the answer is for this box's portal, and keeps nothing.
async function refresh(
  cfg: HubSpotConfig,
  db: D1Database,
  request: Request,
  url: URL,
  body: string,
  fetcher: typeof fetch,
  now: number
): Promise<Response> {
  let ask: { box?: unknown; refreshToken?: unknown }
  try {
    ask = JSON.parse(body)
  } catch {
    return json({ error: 'bad json' }, 400)
  }
  const boxId = typeof ask?.box === 'string' ? ask.box : ''
  const refreshToken =
    typeof ask?.refreshToken === 'string' ? ask.refreshToken : ''
  if (!BOX_ID.test(boxId) || !refreshToken || refreshToken.length > 512)
    return json({ error: 'bad request' }, 400)
  const ok = await verifyV3({
    secret: await boxKey(cfg.boxKey, boxId),
    method: 'POST',
    uri: cfg.origin + TOKEN_PATH + url.search,
    body,
    timestamp: request.headers.get('x-hubspot-request-timestamp'),
    signature: request.headers.get('x-hubspot-signature-v3'),
    now,
  })
  if (!ok) return json({ error: 'bad signature' }, 401)
  const link = await linkOfBox(db, boxId)
  if (!link) return json({ error: 'not connected' }, 404)
  const token = await tokenCall(
    cfg,
    { grant_type: 'refresh_token', refresh_token: refreshToken },
    fetcher
  )
  // HubSpot refused: uninstalled, or the token is gone. The box asks its
  // people to connect again.
  if (!token) return json({ error: 'reconnect' }, 409)
  if (String(token.hub_id ?? '') !== link.portal_id)
    return json({ error: 'wrong portal' }, 403)
  return json({
    accessToken: token.access_token,
    expiresIn: token.expires_in ?? 1800,
    // HubSpot keeps the same refresh token today; if it ever sends a new
    // one, the box keeps that one instead.
    refreshToken:
      token.refresh_token !== refreshToken ? token.refresh_token : undefined,
  })
}
