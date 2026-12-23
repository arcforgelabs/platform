// Private tenant object only. One unclosed allowance per tenant. No wallet
// request, credential lookup or usage publication on the inference path.
import { consumeDispatch } from './prepaid-fence.mjs'
import { operationBytes, sendOpenAI } from './prepaid-send.mjs'

const identity = ['account', 'customer', 'contract', 'grantId', 'purchase', 'project',
  'serviceAccountId', 'keyRef', 'version', 'revision', 'policy', 'resource', 'freezeId']
const numeric = ['version', 'revision', 'at', 'expires', 'maxInputBytes', 'maxOutputTokens',
  'ceilingMicros', 'maximumE8', 'calls']
const live = [...identity, 'generation', 'credentialId', 'model', 'priceId']
const fields = ['allowanceId', ...live, ...numeric.slice(2)]
const encoder = new TextEncoder()
const validId = x => typeof x === 'string' && /^(?!sk-)[a-zA-Z0-9_-]{1,180}$/.test(x)
const poolId = x => typeof x === 'string' && /^edge_pool_[a-f0-9]{32}$/.test(x)
const need = ok => { if (!ok) throw Error('Allowance unavailable') }
const day = 86400000

export function allowanceBytes(a) {
  need(Object.keys(a).length === fields.length && fields.every(k => Object.hasOwn(a, k)))
  for (const k of fields) {
    if (numeric.includes(k)) need(Number.isSafeInteger(a[k]) && a[k] > 0)
    else if (k === 'model') need(typeof a[k] === 'string' && /^[A-Za-z0-9_.-]{1,180}$/.test(a[k]))
    else need(validId(a[k]))
  }
  need(poolId(a.allowanceId) && /^c[0-9a-hjkmnp-tv-z]{5}$/.test(a.account) && a.account !== 'c8g5zq')
  need(a.project.startsWith('proj_') && /^[a-f0-9]{64}$/.test(a.freezeId))
  need(/^[bc][0-9a-hjkmnp-tv-z]{5}$/.test(a.resource) && a.policy === 'box_' + a.resource &&
    a.credentialId === a.policy + '_key')
  need(a.expires > a.at && a.expires - a.at <= 60000 &&
    Math.floor(a.at / day) === Math.floor((a.expires - 1) / day))
  need(a.calls <= 1000 && a.calls * a.ceilingMicros <= 100000 &&
    Number.isSafeInteger(a.calls * a.maximumE8))
  return encoder.encode(JSON.stringify(['arcforge-allowance-v1', 'production', 'openai', ...fields.map(k => a[k])]))
}

export function allowanceOpen(storage) {
  const [row] = storage.sql.exec('SELECT pool FROM prepaid_pools WHERE closed=0')
  return Boolean(row)
}

export class LocalPool {
  #active
  constructor(storage, binding) {
    this.storage = storage
    this.binding = binding
    storage.sql.exec(`CREATE TABLE IF NOT EXISTS prepaid_pools (
      pool TEXT PRIMARY KEY, terms TEXT NOT NULL, consumed INTEGER NOT NULL,
      closed INTEGER NOT NULL CHECK(closed IN(0,1))
    ) STRICT`)
    storage.sql.exec('CREATE UNIQUE INDEX IF NOT EXISTS prepaid_open_pool ON prepaid_pools(closed) WHERE closed=0')
    storage.sql.exec(`CREATE TABLE IF NOT EXISTS prepaid_slots (
      pool TEXT NOT NULL, slot INTEGER NOT NULL, reservation_id TEXT NOT NULL UNIQUE,
      PRIMARY KEY(pool,slot)
    ) STRICT`)
  }

  #check(a, now) {
    const state = this.binding(a.policy, a.resource)
    need(live.every(k => state[k] === a[k]) && now >= a.at && now < a.expires)
  }

  async install(envelope, publicKey, prepare) {
    const a = Object.freeze({ ...envelope.allowance })
    const { signature } = envelope
    const bytes = allowanceBytes(a)
    need(typeof signature === 'string' && /^[0-9a-f]{128}$/.test(signature))
    const sig = Uint8Array.from(signature.match(/../g), hex => parseInt(hex, 16))
    need(await crypto.subtle.verify('Ed25519', publicKey, sig, bytes))
    const terms = new TextDecoder().decode(bytes)
    const { storage } = this
    const lookup = () => {
      const [row] = storage.sql.exec('SELECT * FROM prepaid_pools WHERE pool=?', a.allowanceId)
      need(row.closed === 0 && row.terms === terms)
      return row.consumed
    }
    // Persist before custody lookup. Closing during lookup must win. Replays
    // may only refill memory for identical unclosed terms without new funds.
    storage.transactionSync(() => {
      this.#check(a, Date.now())
      storage.sql.exec('INSERT INTO prepaid_pools VALUES (?,?,0,0) ON CONFLICT(pool) DO NOTHING', a.allowanceId, terms)
      lookup()
    })
    const credential = await prepare(a)
    need(typeof credential === 'string' && /^sk-proj-[a-zA-Z0-9_-]+$/.test(credential))
    this.#check(a, Date.now())
    const consumed = lookup()
    this.#active = { a, credential, terms }
    return { allowanceId: a.allowanceId, closed: false, consumed }
  }

  close(allowanceId) {
    need(poolId(allowanceId))
    let consumed
    this.storage.transactionSync(() => {
      const sql = this.storage.sql
      // A lost installation may arrive later. Tombstone even an absent
      // allowance in this exact account's object so it can never be opened.
      sql.exec("INSERT INTO prepaid_pools VALUES (?,'',0,1) ON CONFLICT(pool) DO UPDATE SET closed=1", allowanceId)
      const [result] = sql.exec('SELECT consumed FROM prepaid_pools WHERE pool=? AND closed=1', allowanceId)
      consumed = result.consumed
    })
    if (this.#active?.a.allowanceId === allowanceId) this.#active = undefined
    return { allowanceId, closed: true, consumed }
  }

  slot(allowanceId, slot) {
    need(poolId(allowanceId) && Number.isSafeInteger(slot) && slot > 0 && slot <= 1000)
    const [row] = this.storage.sql.exec(`SELECT request_id, reservation_id, consumed_ms, operation_sha256
      FROM prepaid_slots JOIN prepaid_dispatch USING(reservation_id) WHERE pool=? AND slot=?`, allowanceId, slot)
    return { allowanceId, slot, requestId: row.request_id, reservationId: row.reservation_id,
      at: row.consumed_ms, sha256: row.operation_sha256 }
  }

  async dispatch(operation, transport, finish) {
    const { a, credential, terms } = this.#active
    const { requestId, input, outputLimit } = operation
    need(['account', 'policy', 'resource', 'generation', 'credentialId', 'model'].every(k => operation[k] === a[k]))
    need(operation.catalog === 'openai/' + a.model && validId(requestId) &&
      !/^(openai_day_|edge_pool_|allow_)/.test(requestId))
    need(typeof input === 'string' && input.length <= a.maxInputBytes &&
      encoder.encode(input).byteLength <= a.maxInputBytes && outputLimit <= a.maxOutputTokens)
    const bytes = operationBytes(a.model, input, outputLimit)
    const hash = await crypto.subtle.digest('SHA-256', bytes)
    const digest = Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2, '0')).join('')
    const { storage } = this
    let claim, refusal
    storage.transactionSync(() => {
      const now = Date.now()
      this.#check(a, now)
      const sql = storage.sql
      const [row] = sql.exec('SELECT * FROM prepaid_pools WHERE pool=? AND closed=0', a.allowanceId)
      need(row?.terms === terms)
      const [prior] = sql.exec('SELECT 1 FROM prepaid_dispatch WHERE request_id=?', requestId)
      if (prior) { refusal = 409; return }
      if (row.consumed >= a.calls) { refusal = 402; return }
      const slot = row.consumed + 1
      const reservationId = 'allow_' + a.allowanceId + '_' + slot
      claim = { ...Object.fromEntries(identity.map(k => [k, a[k]])), supplier: 'openai',
        requestId, reservationId, model: a.model, at: now, expires: a.expires, ceilingMicros: a.ceilingMicros }
      sql.exec('UPDATE prepaid_pools SET consumed=? WHERE pool=?', slot, a.allowanceId)
      sql.exec('INSERT INTO prepaid_slots VALUES (?,?,?)', a.allowanceId, slot, reservationId)
      consumeDispatch(storage, claim, digest, now)
    })
    if (refusal) return new Response(null, { status: refusal })
    return finish(await sendOpenAI(transport, credential, claim, bytes), claim, outputLimit)
  }
}
