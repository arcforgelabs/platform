// Imported only by the optional overlay. Handle before public correlation,
// browser CORS and dashboard session routes. Never log payloads or errors.
import { pilotInventory } from './prepaid-route.mjs'

const team = 'arcforgelabs.cloudflareaccess.com'
const origin = 'https://clawrouter.arcforge.au'
const headers = { 'cache-control': 'private, no-store', 'x-content-type-options': 'nosniff' }
const deny = () => new Response(null, { status: 403, headers })
const exact = (o, keys) => o && typeof o === 'object' && !Array.isArray(o) &&
  Object.keys(o).length === keys.length && keys.every(k => Object.hasOwn(o, k))
const match = (r, s) => typeof s === 'string' && r.test(s)
const current = (request, jwt) => {
  const now = Math.floor(Date.now() / 1000)
  return !request.signal.aborted && Number.isSafeInteger(jwt.iat) && jwt.iat <= now &&
    Number.isSafeInteger(jwt.exp) && jwt.exp > now && (jwt.nbf === undefined || jwt.nbf <= now)
}

async function read(request) {
  const reader = request.body.getReader()
  const decoder = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true })
  let size = 0, text = ''
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      size += value.byteLength
      if (size > 16384) throw Error('oversize')
      text += decoder.decode(value, { stream: true })
    }
  } catch {
    reader.cancel().catch(() => {})
    return null
  }
  text += decoder.decode()
  const doc = JSON.parse(text)
  return JSON.stringify(doc) === text ? doc : null
}

// Read the initialized policy authority directly. The public admin projection
// omits generation, and its list helper can initialize records from legacy KV.
async function inspectPolicy(env, account, pilot, request, token, authority) {
  const state = await authority(env, '/policies/list', {}, 'policy-bindings', request.signal)
  if (state?.initialized !== true || !Array.isArray(state.policies) || !current(request, token)) return null
  const ids = new Set()
  let result
  for (const { policyId, policy } of state.policies) {
    if (typeof policyId !== 'string' || !policyId || ids.has(policyId) || !policy ||
        (policy.tenantId != null && typeof policy.tenantId !== 'string')) return null
    ids.add(policyId)
    if (policy.tenantId !== account) continue
    if (result || !match(/^box_[bc][0-9a-hjkmnp-tv-z]{5}$/, policyId) ||
        !match(/^policy_[0-9a-f]{32}$/, policy.generation) ||
        policy.enabled !== true || policy.tokenRole !== 'service' ||
        !Array.isArray(policy.providers) || !policy.providers.includes('openai')) return null
    if (pilot) {
      const row = pilot.policies.get(policyId)
      if (row?.account !== account || row.generation !== policy.generation) return null
    }
    result = { policyId, generation: policy.generation }
  }
  return result
}

export async function prepaidControl(request, env, verifyAccessJwt, authorizeAdmin, authority) {
  try {
    if (env.ARC_PREPAID_CONTROL !== 'enabled') return new Response(null, { status: 404, headers })
    const action = request.url.slice(request.url.lastIndexOf('/') + 1)
    const h = request.headers
    if (!['install', 'close', 'slot', 'identity', 'policy'].includes(action) ||
        request.url !== origin + '/v1/admin/prepaid/' + action || request.method !== 'POST' ||
        h.has('origin') || h.has('cookie') || h.has('content-encoding') ||
        !match(/^application\/json(?:;\s*charset=utf-8)?$/i, h.get('content-type')) ||
        !match(/^Bearer [!-~]+$/, h.get('authorization')) ||
        !match(/^[a-f0-9]{64}$/, env.CLAWROUTER_ADMIN_TOKEN_SHA256)) return deny()
    const jwt = h.get('cf-access-jwt-assertion')
    const aud = env.ARC_PREPAID_ACCESS_AUD, client = env.ARC_PREPAID_ACCESS_CLIENT_ID
    if (!jwt || env.CLAWROUTER_ACCESS_TEAM_DOMAIN !== team ||
        !match(/^[a-f0-9]{64}$/, aud) || !match(/^[a-f0-9]{32}\.access$/, client)) return deny()
    const token = await verifyAccessJwt(jwt, team, aud, request.signal)
    if (!token || token.iss !== 'https://' + team || token.type !== 'app' ||
        !Array.isArray(token.aud) || token.aud.length !== 1 || token.aud[0] !== aud ||
        token.common_name !== client || token.sub !== '' || token.email !== undefined ||
        !current(request, token)) return deny()
    const admin = await authorizeAdmin(request, env)
    if (admin instanceof Response || admin.auth !== 'admin_token' || admin.role !== 'admin') return deny()
    const doc = await read(request)
    if (!exact(doc, ['account', 'nonce', 'payload']) || !current(request, token)) return deny()
    const { account, nonce, payload } = doc
    if (!match(/^c[0-9a-hjkmnp-tv-z]{5}$/, account) || account === 'c8g5zq' ||
        !match(/^[a-f0-9]{32}$/, nonce)) return deny()
    const pilot = pilotInventory(env)
    if (pilot && pilot.account !== account) return deny()
    if (action === 'policy') {
      if (env.ARC_PREPAID_INSPECT_ACCOUNT !== account || !exact(payload, [])) return deny()
      const result = await inspectPolicy(env, account, pilot, request, token, authority)
      return result ? Response.json({ account, nonce, result }, { headers }) : deny()
    }
    const object = env.ARC_PREPAID_DISPATCH.getByName(account)
    let result
    if (action === 'identity') {
      if (env.ARC_PREPAID_IDENTITY !== 'enabled' || !exact(payload, ['command', 'signature']) ||
          payload.command?.account !== account || !match(/^[0-9a-f]{128}$/, payload.signature)) return deny()
      result = await object.identity(payload)
    } else if (action === 'install') {
      if (!exact(payload, ['allowance', 'signature']) || payload.allowance.account !== account) return deny()
      if (pilot) {
        const row = pilot.policies.get(payload.allowance.policy)
        if (row?.account !== account || row.generation !== payload.allowance.generation) return deny()
        // Recheck on each pilot renewal, never on the inference hot path.
        const live = await inspectPolicy(env, account, pilot, request, token, authority)
        if (!live || live.policyId !== payload.allowance.policy ||
            live.generation !== payload.allowance.generation) return deny()
      }
      result = await object.installAllowance(payload)
    } else {
      if (!match(/^edge_pool_[a-f0-9]{32}$/, payload.allowanceId)) return deny()
      if (action === 'close') {
        if (!exact(payload, ['allowanceId'])) return deny()
        result = await object.closeAllowance(account, payload.allowanceId)
      } else {
        if (!exact(payload, ['allowanceId', 'slot']) || !Number.isSafeInteger(payload.slot) ||
            payload.slot < 1 || payload.slot > 1000) return deny()
        result = await object.allowanceSlot(account, payload.allowanceId, payload.slot)
      }
    }
    return Response.json({ account, nonce, result }, { headers })
  } catch {
    return new Response(null, { status: 503, headers })
  }
}
