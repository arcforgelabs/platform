// Private tenant DO only. No route or default authority. Supply the account
// derived from the named object, a dedicated gateway verification key and an
// independent receipt signer. The gateway MUST verify the legacy freeze,
// dedicated custody, scope and separately approved resume before signing.
// Evidence fields are digests of those attestations, never key material.
import { allowanceOpen } from './prepaid-allowance.mjs'

const owner = ['account', 'customer', 'contract', 'grantId', 'purchase', 'project', 'serviceAccountId']
const base = ['op', 'account', 'nonce', 'at', 'expires']
const cas = [...base, 'expectedRevision', 'freezeId']
const fail = () => { throw Error('Identity reconciliation required') }
const need = ok => { if (!ok) fail() }
const exact = (o, fields) => o && typeof o === 'object' && !Array.isArray(o) &&
  Object.keys(o).length === fields.length && fields.every(k => Object.hasOwn(o, k))
const matches = (v, re) => typeof v === 'string' && re.test(v)
const digest = v => matches(v, /^[a-f0-9]{64}$/)
const id = v => matches(v, /^(?!sk-)[a-zA-Z0-9_-]{1,180}$/)
const integer = v => Number.isSafeInteger(v) && v >= 0
const canonical = o => JSON.stringify(o, (_, v) => v && typeof v === 'object' && !Array.isArray(v)
  ? Object.fromEntries(Object.keys(v).sort().map(k => [k, v[k]])) : v)

export function identityBytes(kind, obj) {
  need(kind === 'command' || kind === 'receipt')
  return new TextEncoder().encode(canonical(['arcforge-identity-v1', 'production', kind, obj]))
}

function validJob(j, s) {
  need(exact(j, [...owner, 'keyRef', 'secretRef', 'version', 'provider']))
  need(owner.every(k => id(j[k])) && id(j.keyRef) && j.account === s.account &&
    j.project.startsWith('proj_') && j.provider === 'openai' &&
    integer(j.version) && j.version === (s.binding?.version ?? 0) + 1 &&
    j.secretRef === 'prod/openai/' + s.account + '/v' + j.version)
  need(!s.binding || owner.every(k => j[k] === s.binding[k]))
}

function projection(s) {
  return s.routes.map(r => {
    need(exact(r, ['policy', 'resource', 'credentialId', 'generation', 'model', 'priceId']))
    need(matches(r.resource, /^[bc][0-9a-hjkmnp-tv-z]{5}$/) && r.policy === 'box_' + r.resource &&
      r.credentialId === r.policy + '_key' && id(r.generation) && id(r.priceId) &&
      matches(r.model, /^(?!sk-)[a-zA-Z0-9_.-]{1,180}$/))
    return { ...s.binding, ...r, revision: s.revision, freezeId: s.freezeId,
      active: true, frozen: false, fallback: false, mode: 'dedicated',
      identityVerified: true, responsesOnly: true, expires: s.leaseExpires }
  })
}

export class PrepaidIdentity {
  #storage
  #account
  #verifyKey
  #signReceipt
  constructor(storage, account, verifyKey, signReceipt) {
    need(matches(account, /^c[0-9a-hjkmnp-tv-z]{5}$/) && account !== 'c8g5zq')
    need(verifyKey?.algorithm?.name === 'Ed25519' && typeof signReceipt === 'function')
    this.#storage = storage
    this.#account = account
    this.#verifyKey = verifyKey
    this.#signReceipt = signReceipt
    // Existing prepaidObject must initialize its projection and usage tables.
    const { sql } = storage
    sql.exec('CREATE TABLE IF NOT EXISTS identity_control (singleton INTEGER PRIMARY KEY CHECK(singleton=1), state TEXT NOT NULL) STRICT')
    sql.exec('CREATE TABLE IF NOT EXISTS identity_epochs (epoch TEXT PRIMARY KEY) STRICT')
    sql.exec('CREATE TABLE IF NOT EXISTS identity_versions (version INTEGER PRIMARY KEY, key_ref TEXT UNIQUE NOT NULL, binding TEXT NOT NULL) STRICT')
    sql.exec('CREATE TABLE IF NOT EXISTS identity_challenges (nonce TEXT PRIMARY KEY, expires INTEGER NOT NULL) STRICT')
  }

  #drained() {
    const [pending] = this.#storage.sql.exec(`SELECT 1 FROM prepaid_dispatch d
      LEFT JOIN prepaid_usage u ON u.request_id=d.request_id AND u.reservation_id=d.reservation_id
      WHERE u.request_id IS NULL LIMIT 1`)
    return !pending && !allowanceOpen(this.#storage)
  }

  #apply(c) {
    const { sql } = this.#storage
    const at = Date.now()
    need(c.account === this.#account && digest(c.nonce) && integer(c.at) && integer(c.expires) &&
      c.at <= at && at < c.expires && c.expires - c.at <= 60000)
    sql.exec('DELETE FROM identity_challenges WHERE expires<=?', at)
    sql.exec('INSERT INTO identity_challenges VALUES (?,?)', c.nonce, c.expires)
    const [row] = sql.exec('SELECT state FROM identity_control WHERE singleton=1')
    const s = row && JSON.parse(row.state)
    const rows = [...sql.exec('SELECT * FROM prepaid_identity')]
    const expected = s ? projection(s) : []
    need(rows.length === expected.length && expected.every(b => rows.some(r =>
      b.policy === r.policy && b.resource === r.resource && canonical(b) === r.binding)))
    if (s) need(s.account === this.#account && digest(s.legacyEvidence))
    const drained = this.#drained()
    if (c.op === 'read') {
      need(s && exact(c, base))
    } else {
      need(integer(c.expectedRevision) && digest(c.freezeId))
      if (s) need(s.revision === c.expectedRevision)
      if (c.op === 'freeze') {
        need(exact(c, [...cas, 'previousFreezeId', 'legacyEvidence']))
        need(s ? c.previousFreezeId === s.freezeId && c.legacyEvidence === null
          : c.previousFreezeId === null && digest(c.legacyEvidence))
        sql.exec('INSERT INTO identity_epochs VALUES (?)', c.freezeId)
        sql.exec('DELETE FROM prepaid_identity')
      } else {
        need(s?.frozen && s.freezeId === c.freezeId && drained)
        if (c.op === 'replace') {
          need(exact(c, [...cas, 'binding', 'custodyEvidence', 'responsesOnly']) &&
            digest(c.custodyEvidence) && c.responsesOnly === true && integer(s.revision + 1))
          validJob(c.binding, s)
          sql.exec('INSERT INTO identity_versions VALUES (?,?,?)',
            c.binding.version, c.binding.keyRef, canonical(c.binding))
          s.binding = c.binding
          s.custodyEvidence = c.custodyEvidence
          s.revision++
        } else {
          need(c.op === 'resume' && exact(c, [...cas, 'routes', 'leaseExpires']) && s.binding &&
            Array.isArray(c.routes) && c.routes.length > 0 && c.routes.length <= 1000 &&
            integer(c.leaseExpires) && c.leaseExpires > at)
          s.frozen = false
          s.routes = c.routes
          s.leaseExpires = c.leaseExpires
          for (const b of projection(s)) sql.exec('INSERT INTO prepaid_identity VALUES (?,?,?)',
            b.policy, b.resource, canonical(b))
        }
      }
    }
    const state = s ?? { account: c.account, revision: c.expectedRevision, binding: null,
      legacyEvidence: c.legacyEvidence, custodyEvidence: null }
    if (c.op === 'freeze') Object.assign(state, { frozen: true, freezeId: c.freezeId,
      routes: [], leaseExpires: 0 })
    if (c.op !== 'read') sql.exec('INSERT OR REPLACE INTO identity_control VALUES (1,?)', canonical(state))
    const verified = !!state.binding && digest(state.custodyEvidence) &&
      (state.frozen || at < state.leaseExpires)
    return { ...state, op: c.op, nonce: c.nonce, at, provider: 'openai', drained,
      fallback: false, legacyVerified: !state.binding && state.frozen && drained,
      exclusive: verified, identityVerified: verified }
  }

  async execute(envelope) {
    try {
      const { command, signature } = structuredClone(envelope)
      need(matches(signature, /^[a-f0-9]{128}$/))
      const sig = Uint8Array.from(signature.match(/../g), h => parseInt(h, 16))
      need(await crypto.subtle.verify('Ed25519', this.#verifyKey, sig, identityBytes('command', command)))
      let receipt
      this.#storage.transactionSync(() => {
        receipt = this.#apply(command)
        // Leave room for the outer response and its signature. The gateway
        // refuses bodies beyond 16 KiB, including all later readbacks.
        need(identityBytes('receipt', receipt).length <= 15360)
      })
      // A lost signature or acknowledgement never rolls back an applied CAS.
      const signed = await this.#signReceipt(identityBytes('receipt', receipt))
      need(matches(signed, /^[a-f0-9]{128}$/))
      return { receipt, signature: signed }
    } catch { fail() }
  }
}
