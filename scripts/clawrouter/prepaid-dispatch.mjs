// No fetch handler or public write API. Only the tenant's private RPC binding
// may dispatch a signed ticket or look up its observed supplier usage.
import { PrepaidIdentity } from './prepaid-identity.mjs'
import { LocalPool, allowanceOpen } from './prepaid-allowance.mjs'
import { installFence } from './prepaid-fence.mjs'
import { dedicatedSender } from './prepaid-send.mjs'
import { publishUsage } from './prepaid-wallet.mjs'

const fail = () => { throw Error('Prepaid dispatch held for reconciliation') }
const need = ok => { if (!ok) fail() }
const id = v => typeof v === 'string' && /^(?!sk-)[a-zA-Z0-9_-]{1,180}$/.test(v)
const count = v => Number.isSafeInteger(v) && v >= 0
const maxBytes = 4 * 1024 * 1024
const credentialFields = ['account', 'project', 'serviceAccountId', 'keyRef', 'version', 'revision']
const eventFields = ['account', 'customer', 'contract', 'grantId', 'purchase', 'project',
  'serviceAccountId', 'keyRef', 'version', 'supplier', 'revision', 'policy', 'resource',
  'at', 'requestId', 'reservationId', 'model', 'ceilingMicros']

async function observe(response, claim, limit) {
  need(response.headers.get('content-type')?.split(';')[0].trim() === 'application/json')
  const providerRequest = response.headers.get('x-request-id')
  need(id(providerRequest) && providerRequest.startsWith('req_'))
  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8', { fatal: true })
  let text = '', length = 0
  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      length += value.length
      need(length <= maxBytes)
      text += decoder.decode(value, { stream: true })
    }
    text += decoder.decode()
  } catch {
    await reader.cancel().catch(() => {})
    fail()
  }
  const result = JSON.parse(text)
  need(result.object === 'response' && result.status === 'completed' &&
    result.error === null && result.model === claim.model &&
    id(result.id) && result.id.startsWith('resp_'))
  const { input_tokens: input, output_tokens: output, total_tokens: total,
    input_tokens_details: { cached_tokens: cached } } = result.usage
  need(count(input) && count(output) && count(cached) && count(total) &&
    total === input + output && cached <= input && output <= limit)
  const event = Object.fromEntries(eventFields.map(field => [field, claim[field]]))
  Object.assign(event, { generationId: result.id, input, output, cached })
  return { event, providerRequest, text }
}

// Pass cloudflare:workers DurableObject in the opt-in overlay. The explicit
// base and transport allow the same implementation to run offline with SQLite.
export function prepaidObject(Base, transport = fetch) {
  return class extends Base {
    #pool

    constructor(ctx, env) {
      super(ctx, env)
      const storage = ctx.storage
      installFence(storage)
      this.#pool = new LocalPool(storage, (policy, resource) => this.#binding(policy, resource))
      // Written only by a separate, verified installation process. Metadata
      // only. A missing or stale lease denies dispatch, even on a warm isolate.
      storage.sql.exec(`CREATE TABLE IF NOT EXISTS prepaid_identity (
        policy TEXT NOT NULL, resource TEXT NOT NULL, binding TEXT NOT NULL,
        PRIMARY KEY(policy, resource)
      ) STRICT`)
      storage.sql.exec(`CREATE TABLE IF NOT EXISTS prepaid_usage (
        reservation_id TEXT PRIMARY KEY, request_id TEXT NOT NULL UNIQUE,
        generation_id TEXT NOT NULL UNIQUE, supplier_request TEXT NOT NULL UNIQUE,
        observation TEXT NOT NULL
      ) STRICT`)
    }

    #owner(account) {
      need(typeof account === 'string' && /^c[0-9a-hjkmnp-tv-z]{5}$/.test(account) &&
        account !== 'c8g5zq' && this.ctx.id.equals(this.env.ARC_PREPAID_DISPATCH.idFromName(account)))
    }

    #binding(policy, resource) {
      const [row] = this.ctx.storage.sql.exec(
        'SELECT binding FROM prepaid_identity WHERE policy=? AND resource=?', policy, resource)
      const state = JSON.parse(row.binding)
      need(state.policy === policy && state.resource === resource && state.active === true &&
        state.frozen === false && state.fallback === false && state.mode === 'dedicated' &&
        state.identityVerified === true && state.responsesOnly === true &&
        Number.isSafeInteger(state.expires) && Date.now() < state.expires)
      return state
    }

    async #verificationKey() {
      const raw = this.env.ARC_PREPAID_VERIFY_KEY
      need(typeof raw === 'string' && /^[0-9a-f]{64}$/.test(raw))
      return crypto.subtle.importKey('raw',
        Uint8Array.from(raw.match(/../g), hex => parseInt(hex, 16)), 'Ed25519', false, ['verify'])
    }

    async identity(envelope) {
      try {
        need(this.env.ARC_PREPAID_CONTROL === 'enabled' && this.env.ARC_PREPAID_IDENTITY === 'enabled')
        const account = envelope.command.account
        this.#owner(account)
        const raw = this.env.ARC_IDENTITY_VERIFY_KEY
        need(typeof raw === 'string' && /^[0-9a-f]{64}$/.test(raw) && raw !== this.env.ARC_PREPAID_VERIFY_KEY)
        const key = await crypto.subtle.importKey('raw',
          Uint8Array.from(raw.match(/../g), h => parseInt(h, 16)), 'Ed25519', false, ['verify'])
        const signer = this.env.ARC_IDENTITY_RECEIPTS
        need(typeof signer?.signReceipt === 'function')
        const control = new PrepaidIdentity(this.ctx.storage, account, key,
          bytes => signer.signReceipt(account, bytes))
        return await control.execute(envelope)
      } catch { fail() }
    }

    async #credential(c) {
      const installed = this.#binding(c.policy, c.resource)
      need(credentialFields.every(k => installed[k] === c[k]))
      const owner = Object.fromEntries(credentialFields.map(k => [k, installed[k]]))
      const key = await this.env.ARC_PREPAID_CUSTODY.readDedicated(owner)
      need(credentialFields.every(k => key[k] === c[k]) && key.responsesOnly === true &&
        typeof key.credential === 'string' && /^sk-proj-[a-zA-Z0-9_-]+$/.test(key.credential))
      return key.credential
    }

    async #finish(response, claim, limit, publish) {
      const { storage } = this.ctx
      const { event, providerRequest, text } = await observe(response, claim, limit)
      storage.transactionSync(() => {
        storage.sql.exec('INSERT INTO prepaid_usage VALUES (?, ?, ?, ?, ?)',
          event.reservationId, event.requestId, event.generationId, providerRequest, JSON.stringify(event))
      })
      // Local pools never depend on a synchronous gateway or publisher.
      if (publish) await publishUsage(this.env.ARC_PREPAID_WALLET,
        this.usage(claim.account, claim.requestId, claim.reservationId))
      return new Response(text, { headers: { 'content-type': 'application/json', 'cache-control': 'no-store' } })
    }

    async installAllowance(envelope) {
      try {
        need(this.env.ARC_PREPAID_MODE === 'allowance')
        const { allowance, signature } = structuredClone(envelope)
        this.#owner(allowance.account)
        return await this.#pool.install({ allowance, signature }, await this.#verificationKey(), c => this.#credential(c))
      } catch { fail() }
    }

    closeAllowance(account, allowanceId) {
      try {
        this.#owner(account)
        return this.#pool.close(allowanceId)
      } catch { fail() }
    }

    allowanceSlot(account, allowanceId, slot) {
      try {
        this.#owner(account)
        const row = this.#pool.slot(allowanceId, slot)
        return { ...row, receipt: this.usage(account, row.requestId, row.reservationId) }
      } catch { fail() }
    }

    async dispatchAllowance(operation) {
      try {
        this.#owner(operation.account)
        need(this.env.ARC_PREPAID_MODE === 'allowance' && this.env.ARC_PREPAID_SEND === 'enabled')
        return await this.#pool.dispatch(operation, transport,
          (response, claim, limit) => this.#finish(response, claim, limit, false))
      } catch { fail() }
    }

    async dispatch(ticket) {
      try {
        const claim = Object.freeze({ ...ticket.claim })
        this.#owner(claim.account)
        const { storage } = this.ctx
        const { outputLimit } = ticket
        const ticketMode = () => {
          need((this.env.ARC_PREPAID_MODE === undefined || this.env.ARC_PREPAID_MODE === 'ticket') &&
            !allowanceOpen(storage))
        }
        ticketMode()
        const send = dedicatedSender({
          storage, account: claim.account, walletPublicKey: await this.#verificationKey(), transport,
          prepare: c => this.#credential(c),
          current: (policy, resource, credential) => {
            ticketMode()
            return { ...this.#binding(policy, resource), credential }
          },
        })
        const response = await send({ ...ticket, claim, outputLimit })
        return await this.#finish(response, claim, outputLimit, true)
      } catch { fail() }
    }

    // A consumed request without an observation remains unresolved forever
    // unless an independent authority supplies final evidence. No release here.
    usage(account, requestId, reservationId) {
      try {
        this.#owner(account)
        need(id(requestId) && id(reservationId))
        const [row] = this.ctx.storage.sql.exec(`SELECT d.operation_sha256, u.observation,
          u.supplier_request FROM prepaid_dispatch d LEFT JOIN prepaid_usage u
          ON u.request_id=d.request_id AND u.reservation_id=d.reservation_id
          WHERE d.request_id=? AND d.reservation_id=?`, requestId, reservationId)
        if (!row?.observation) return { status: 'held' }
        const event = JSON.parse(row.observation)
        need(event.account === account && event.requestId === requestId && event.reservationId === reservationId)
        return { status: 'observed', event, sha256: row.operation_sha256, providerRequest: row.supplier_request }
      } catch { fail() }
    }
  }
}
