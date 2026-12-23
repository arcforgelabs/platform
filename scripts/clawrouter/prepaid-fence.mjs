// Private Worker module. Call only from the owning SQLite Durable Object.
// The authority must verify a wallet claim against the sealed operation,
// including its digest, and read current state synchronously from that object.
// Never expose the authority, clock, database or provider callback to the client.
const ids = ['account', 'customer', 'contract', 'grantId', 'purchase', 'project',
  'serviceAccountId', 'keyRef', 'policy', 'resource', 'requestId', 'reservationId']
const numbers = ['version', 'revision', 'at', 'expires', 'ceilingMicros']
const fields = [...ids, ...numbers, 'model', 'supplier', 'freezeId']
function check(ok) {
  if (!ok) throw Error('Unavailable prepaid operation')
}

export function installFence(storage) {
  storage.sql.exec(`CREATE TABLE IF NOT EXISTS prepaid_dispatch (
    request_id TEXT PRIMARY KEY, reservation_id TEXT NOT NULL UNIQUE,
    operation_sha256 TEXT NOT NULL, consumed_ms INTEGER NOT NULL
  ) STRICT`)
}

// The caller holds transactionSync. Any duplicate aborts the entire
// transaction, including a local allowance slot allocation.
export function consumeDispatch(storage, c, digest, now) {
  check(Object.keys(c).length === fields.length && fields.every(k => Object.hasOwn(c, k)))
  check(ids.every(k => typeof c[k] === 'string' && /^(?!sk-)[a-zA-Z0-9_-]{1,180}$/.test(c[k])))
  check(numbers.every(k => Number.isSafeInteger(c[k]) && c[k] > 0))
  check(c.supplier === 'openai' && c.ceilingMicros <= 100000 &&
    typeof c.model === 'string' && c.model.length > 0 && c.model.length <= 180 &&
    typeof c.freezeId === 'string' && /^[a-f0-9]{64}$/.test(c.freezeId))
  check(Number.isSafeInteger(now) && c.at <= now && now < c.expires &&
    Math.floor(c.at / 86400000) === Math.floor(now / 86400000))
  // Neither a new request ID for a consumed reservation nor a new reservation
  // for an already dispatched request permits another provider attempt.
  storage.sql.exec('INSERT INTO prepaid_dispatch VALUES (?, ?, ?, ?)',
    c.requestId, c.reservationId, digest, now)
}

export async function sendOnce(storage, authority, claim, bytes, send, clock = Date.now) {
  // Copy before the first await. Store no prompt, credentials or supplier response.
  const c = Object.freeze({ ...claim })
  check(bytes instanceof Uint8Array && bytes.length > 0)
  const body = new Uint8Array(bytes)
  const hash = await crypto.subtle.digest('SHA-256', body)
  const digest = Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2, '0')).join('')
  storage.transactionSync(() => {
    check(authority.currentAndVerified(c, digest) === true)
    consumeDispatch(storage, c, digest, clock())
  })
  // The object output gate must cover egress. Any error after consume is
  // indeterminate, even if the caller lost the first response. Never release here.
  return send(c, body)
}
