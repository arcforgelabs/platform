// Only the authenticated upstream adapter supplies identity and selection.
// The wallet is a private service binding. No URL, client tenant or mode.
import { walletClient } from './prepaid-wallet.mjs'
const accountId = /^c[0-9a-hjkmnp-tv-z]{5}$/
const policyId = /^box_[bc][0-9a-hjkmnp-tv-z]{5}$/
const token = /^[a-zA-Z0-9_-]{1,180}$/
const fields = new Set(['input', 'model', 'max_output_tokens', 'store'])

// Optional release-bound inventory, never request data. The first tuple is
// the only prepaid policy. All remaining tuples are verified legacy policies.
// Refuse an ambiguous inventory in its entirety before any legacy decision.
export function pilotInventory(env) {
  const raw = env.ARC_PREPAID_PILOT
  if (raw === undefined) return null
  if (env.ARC_PREPAID_MODE !== 'allowance' || typeof raw !== 'string' || raw.length > 16384)
    throw Error('Invalid pilot')
  const rows = JSON.parse(raw)
  if (!Array.isArray(rows) || !rows.length || JSON.stringify(rows) !== raw) throw Error('Invalid pilot')
  const policies = new Map()
  for (const row of rows) {
    if (!Array.isArray(row) || row.length !== 4 || row.some(x => typeof x !== 'string'))
      throw Error('Invalid pilot')
    const [account, id, generation, mode] = row
    if (mode !== (policies.size ? 'legacy' : 'dedicated') ||
        !accountId.test(account) || account === 'c8g5zq' || !policyId.test(id) ||
        !token.test(generation) || policies.has(id) || (policies.size && account === rows[0][0]))
      throw Error('Invalid pilot')
    policies.set(id, { account, generation })
  }
  return { account: rows[0][0], policies }
}

function stop(status = 503) {
  return Response.json({ error: { code: ({
    402: 'credit_required', 403: 'route_denied', 409: 'already_claimed',
    503: 'credit_unavailable',
  })[status] } }, { status, headers: { 'cache-control': 'no-store' } })
}

// null is the sole permission to continue through the ordinary upstream path.
// Eligibility comes from a fresh authority, never an isolate cache.
export async function prepaidRoute(env, identity, select) {
  try {
    const { policy, policyId: id, credentialId } = identity
    const account = policy.tenantId
    if (!id.startsWith('box_') && !credentialId?.startsWith('box_') &&
        !accountId.test(account)) return null
    if (!accountId.test(account) || account === 'c8g5zq' || !policy.enabled ||
        !policy.generation || !id) return stop()
    const owner = { account, policy: id, generation: policy.generation, credentialId }
    // Select one deployment mode before any network admission. A missing or
    // stale pool cannot fall through to ticket admission or a legacy grant.
    const local = env.ARC_PREPAID_MODE === 'allowance'
    const pilot = pilotInventory(env)
    if (pilot) {
      const row = pilot.policies.get(id)
      if (row?.account !== account || row.generation !== policy.generation ||
          (credentialId != null && credentialId !== id + '_key')) return stop()
      if (account !== pilot.account) return null
    }
    if (!local && env.ARC_PREPAID_MODE !== undefined && env.ARC_PREPAID_MODE !== 'ticket') return stop()
    const wallet = local ? null : walletClient(env.ARC_PREPAID_WALLET)
    const mode = local ? 'dedicated' : await wallet.classify(owner)
    if (mode === 'legacy') return null
    if (mode !== 'dedicated') return stop()
    if (!select || identity.authType !== 'proxy_key' || !policyId.test(id) ||
        credentialId !== id + '_key' || policy.tokenRole !== 'service') return stop(403)
    const selected = select()
    if (!selected) return stop(403)
    const { request, body, catalog, model } = selected
    const url = new URL(request.url)
    const key = request.headers.get('idempotency-key')
    if (url.pathname !== '/v1/responses' || url.search || request.method !== 'POST' ||
        !key || !token.test(key) || /^(sk-|allow_|edge_pool_|openai_day_)/.test(key) ||
        !catalog || body.model !== catalog || !model ||
        policy.providers.length && !policy.providers.includes('openai') ||
        policy.models != null && !policy.models.includes(catalog) ||
        Object.keys(body).some(k => !fields.has(k)) ||
        body.store !== undefined && body.store !== false ||
        typeof body.input !== 'string' || !body.input ||
        !Number.isSafeInteger(body.max_output_tokens) || body.max_output_tokens <= 0 ||
        request.headers.has('x-codex-turn-state')) return stop(403)

    // Gateway request IDs are global across all tenant objects.
    const bytes = new TextEncoder().encode(JSON.stringify([account, key]))
    const hash = await crypto.subtle.digest('SHA-256', bytes)
    const requestId = 'req_' + Array.from(new Uint8Array(hash),
      byte => byte.toString(16).padStart(2, '0')).join('')
    const resource = id.slice(4)
    const object = env.ARC_PREPAID_DISPATCH.getByName(account)
    if (request.signal.aborted) return stop()
    const operation = { ...owner, resource, requestId, catalog, model,
      input: body.input, outputLimit: body.max_output_tokens }
    if (local) {
      if (env.ARC_PREPAID_SEND !== 'enabled') return stop()
      const response = await object.dispatchAllowance(operation)
      if (!(response instanceof Response) || response.redirected) return stop()
      if (response.status === 402 || response.status === 409) return stop(response.status)
      return response.status === 200 ? response : stop()
    }
    if (typeof object.dispatch !== 'function') return stop()
    const result = await wallet.admit(operation)
    if (result.status !== 'claimed') {
      if (result.status === 'insufficient') return stop(402)
      if (result.status === 'duplicate') return stop(409)
      return stop()
    }
    const { ticket } = result
    const { claim } = ticket
    if (claim.account !== account || claim.policy !== id || claim.resource !== resource ||
        claim.requestId !== requestId || claim.model !== model ||
        ticket.input !== operation.input || ticket.outputLimit !== operation.outputLimit ||
        request.signal.aborted) return stop()
    // Private RPC only. The named SQLite object verifies the wallet signature,
    // current credential and revision and consumes both IDs before any egress.
    const response = await object.dispatch(ticket)
    if (!(response instanceof Response) || response.status !== 200 || response.redirected) return stop()
    return new Response(response.body, { headers: {
      'content-type': 'application/json', 'cache-control': 'no-store',
    } })
  } catch {
    return stop()
  }
}
