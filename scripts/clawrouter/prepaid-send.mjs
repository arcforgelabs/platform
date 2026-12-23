// Private SQLite Durable Object adapter. No public route or credential fallback.
import { sendOnce } from './prepaid-fence.mjs'

const endpoint = 'https://api.openai.com/v1/responses'
const identity = ['account', 'customer', 'contract', 'grantId', 'purchase', 'project',
  'serviceAccountId', 'keyRef', 'version', 'revision', 'policy', 'resource', 'freezeId']
const fields = [...identity, 'supplier', 'requestId', 'reservationId', 'model', 'at',
  'expires', 'ceilingMicros']
const encode = value => new TextEncoder().encode(JSON.stringify(value))
const valid = value => typeof value === 'string' && /^[A-Za-z0-9_.-]{1,180}$/.test(value)

function need(ok) {
  if (!ok) throw Error('Prepaid dispatch unavailable')
}

// Fixed, ordered ASCII payload for the independent wallet signer. The signer
// takes price and digest from the original server-quoted operation only.
export function admissionBytes({ claim, priceId, maximumE8, sha256 }) {
  need(valid(priceId) && Number.isSafeInteger(maximumE8) && maximumE8 > 0)
  need(typeof sha256 === 'string' && /^[a-f0-9]{64}$/.test(sha256))
  need(valid(claim.model))
  return encode(['arcforge-prepaid-v1', 'production', 'POST', endpoint,
    ...fields.map(k => claim[k]), priceId, maximumE8, sha256])
}

// This pilot serializes a closed request shape. No client URL, headers, tools,
// server-side continuation, streaming or unquoted generation options.
export function operationBytes(model, input, outputLimit) {
  need(valid(model) && typeof input === 'string' && input.length > 0)
  need(Number.isSafeInteger(outputLimit) && outputLimit > 0)
  return encode({ model, input, max_output_tokens: outputLimit, store: false })
}

// Construct once with trusted object-local dependencies. Never take binding,
// key, account, clock, fetch or policy state from the request.
export function dedicatedSender({ storage, account, walletPublicKey, current, prepare, transport = fetch }) {
  need(typeof account === 'string' && /^c[0-9a-hjkmnp-tv-z]{5}$/.test(account) && account !== 'c8g5zq')
  need(walletPublicKey.type === 'public' && walletPublicKey.algorithm.name === 'Ed25519')

  return async function dispatch({ claim, priceId, maximumE8, sha256, signature, input, outputLimit }, signal) {
    try {
      const c = Object.freeze({ ...claim })
      need(c.account === account && c.project.startsWith('proj_'))
      const body = operationBytes(c.model, input, outputLimit)
      const message = admissionBytes({ claim: c, priceId, maximumE8, sha256 })
      need(signature instanceof Uint8Array && signature.length === 64)
      need(await crypto.subtle.verify('Ed25519', walletPublicKey, new Uint8Array(signature), message))

      // The object can load private custody only after authenticating the ticket.
      // The synchronous transaction below must recheck its installed revision.
      const material = prepare ? await prepare(c) : undefined
      let key
      const authority = {
        currentAndVerified(checked, digest) {
          need(digest === sha256)
          // Synchronous within the same transaction as the irreversible fence.
          const state = current(checked.policy, checked.resource, material)
          need(state.mode === 'dedicated' && state.active === true && state.frozen === false &&
            state.fallback === false && state.priceId === priceId && state.model === checked.model)
          need(identity.every(k => checked[k] === state[k]))
          need(typeof state.credential === 'string' && /^sk-proj-[a-zA-Z0-9_-]+$/.test(state.credential))
          key = state.credential
          return true
        },
      }
      return await sendOnce(storage, authority, c, body,
        (checked, bytes) => sendOpenAI(transport, key, checked, bytes, signal))
    } catch {
      // Never propagate provider text, SQL or credential reader errors.
      throw Error('Prepaid dispatch held for reconciliation')
    }
  }
}

export async function sendOpenAI(transport, key, checked, bytes, signal) {
  // No client fetch options, no SDK retries, no alternate provider. A
  // failed or lost reply leaves both IDs consumed and the wallet held.
  const response = await transport(endpoint, {
    method: 'POST', redirect: 'manual', signal, body: bytes,
    headers: { authorization: 'Bearer ' + key, 'content-type': 'application/json',
      'openai-project': checked.project, 'x-client-request-id': checked.requestId },
  })
  need(response.status === 200 && !response.redirected)
  return response
}
