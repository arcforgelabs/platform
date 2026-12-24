// Single-writer Bedrock billing. Create one handle per authenticated payer.
// The caller binds the account from its verified policy, never from a chat payload.
import { pricing, ratedUsage } from '../clawrouter/bedrock-au.mjs'

function check(ok) {
  if (!ok) throw Error('Unverified inference billing evidence')
}
function units(n) {
  check(Number.isSafeInteger(n) && n >= 0)
  return n
}
const e8 = (n) => {
  check(Number.isFinite(n))
  return units(Math.round(n * 1e8))
}
const maxNanos =
  (pricing.maxInputTokens * pricing.inputMicrosPerMillion +
    pricing.defaultMaxOutputTokens * pricing.outputMicrosPerMillion) /
  1000

export function bedrockMeter({
  db,
  account,
  payer,
  balance,
  validate,
  toAudE8,
  metronome,
  metric,
  product,
  capMicros,
  priorMicros = 0,
}) {
  check(account && product && metric && units(capMicros) > 0)
  db.exec(`
    CREATE TABLE IF NOT EXISTS inference_payers(
      account TEXT PRIMARY KEY, customer TEXT UNIQUE NOT NULL, contract TEXT UNIQUE NOT NULL
    ) STRICT;
    CREATE TABLE IF NOT EXISTS inference_calls(
      id TEXT PRIMARY KEY, account TEXT NOT NULL REFERENCES inference_payers(account),
      at TEXT NOT NULL, micros INTEGER NOT NULL, amount_e8 INTEGER NOT NULL,
      tokens INTEGER, rating TEXT, state TEXT NOT NULL CHECK(state IN
      ('reserved','released','queued','accepted','reflected'))
    ) STRICT;
    CREATE INDEX IF NOT EXISTS inference_scope ON inference_calls(account,state);
    CREATE TABLE IF NOT EXISTS inference_checkpoint(
      account TEXT PRIMARY KEY, period TEXT NOT NULL, invoiced INTEGER NOT NULL,
      remaining INTEGER NOT NULL
    ) STRICT;
  `)
  const get = (id) =>
    db
      .prepare('SELECT * FROM inference_calls WHERE account=? AND id=?')
      .get(account, id)
  function write(fn) {
    db.exec('BEGIN IMMEDIATE')
    try {
      const value = fn()
      db.exec('COMMIT')
      return value
    } catch (error) {
      db.exec('ROLLBACK')
      throw error
    }
  }
  function binding() {
    const { customer, contract } = payer()
    check(customer && contract)
    db.prepare('INSERT OR IGNORE INTO inference_payers VALUES(?,?,?)').run(
      account,
      customer,
      contract
    )
    check(
      db
        .prepare(
          'SELECT 1 FROM inference_payers WHERE account=? AND customer=? AND contract=?'
        )
        .get(account, customer, contract)
    )
    return { customer, contract }
  }
  let cache, refreshing, draining
  const checkpoint = () =>
    db
      .prepare('SELECT * FROM inference_checkpoint WHERE account=?')
      .get(account)
  async function snapshot() {
    const { customer, contract } = binding()
    const [funds, invoices] = await Promise.all([
      balance(),
      metronome(
        'GET',
        '/v1/customers/' +
          encodeURIComponent(customer) +
          '/invoices?status=DRAFT'
      ),
    ])
    check(invoices.status === 200 && !invoices.data.next_page)
    const drafts = invoices.data.data.filter((i) => i.contract_id === contract)
    check(drafts.length <= 1)
    const invoice = drafts[0]
    let billed = 0,
      applied = 0
    if (invoice) {
      check(
        invoice.customer_id === customer &&
          invoice.status === 'DRAFT' &&
          invoice.id
      )
      for (const line of invoice.line_items.filter(
        (x) => x.product_id === product
      )) {
        if (line.type === 'usage') {
          check(e8(line.quantity) === e8(line.total))
          billed += e8(line.total)
        } else {
          check(
            line.type === 'applied_commit_or_credit' &&
              line.commit_id &&
              funds.commits.includes(line.commit_id)
          )
          applied += e8(-line.total)
        }
      }
    }
    if (units(billed) !== applied) return null
    return {
      period: invoice?.id ?? '',
      invoiced: billed,
      remaining: units(funds.balanceE8),
    }
  }
  const save = (s) =>
    db
      .prepare('INSERT OR REPLACE INTO inference_checkpoint VALUES(?,?,?,?)')
      .run(account, s.period, s.invoiced, s.remaining)
  const pending = () =>
    db
      .prepare(
        "SELECT * FROM inference_calls WHERE account=? AND state IN ('queued','accepted') ORDER BY at"
      )
      .all(account)
  async function refresh() {
    await validate(binding())
    const snap = await snapshot()
    check(snap)
    if (!pending().length) save(snap)
    cache = { remaining: snap.remaining, until: Date.now() + 30000 }
  }
  async function reserve({ id }) {
    check(
      typeof id === 'string' && /^(?:scout-|inference-)[a-f0-9-]{36}$/.test(id)
    )
    if (!cache || Date.now() >= cache.until) {
      refreshing ??= refresh().finally(() => {
        refreshing = undefined
      })
      await refreshing
    }
    return write(() => {
      binding()
      check(
        !db.prepare('SELECT 1 FROM inference_calls WHERE id=?').get(id) &&
          checkpoint()
      )
      const held = db
        .prepare(
          `SELECT coalesce(sum(micros),0) spend,
        coalesce(sum(CASE WHEN state != 'reflected' THEN amount_e8 ELSE 0 END),0) outstanding
        FROM inference_calls WHERE account=? AND state!='released'`
        )
        .get(account)
      const limit = units(toAudE8(maxNanos)),
        micros = Math.ceil(maxNanos / 1000)
      check(limit > 0)
      if (
        !cache ||
        units(held.spend + priorMicros + micros) > capMicros ||
        units(held.outstanding + limit) > cache.remaining
      )
        return { funded: false }
      db.prepare(
        "INSERT INTO inference_calls(id,account,at,micros,amount_e8,state) VALUES(?,?,?,?,?,'reserved')"
      ).run(id, account, new Date().toISOString(), micros, limit)
      return { funded: true }
    })
  }
  function release({ id }) {
    const result = db
      .prepare(
        "UPDATE inference_calls SET state='released' WHERE account=? AND id=? AND state='reserved'"
      )
      .run(account, id)
    return { released: result.changes === 1 }
  }
  function record(turn) {
    const {
      id,
      tokens,
      inputTokens,
      outputTokens,
      costMicros,
      usdNanos,
      model,
    } = turn
    const rated = ratedUsage(inputTokens, outputTokens, costMicros)
    check(
      model === rated.model &&
        rated.usdNanos === usdNanos &&
        tokens === inputTokens + outputTokens
    )
    const rating = JSON.stringify(rated)
    write(() => {
      binding()
      const row = get(id)
      check(row && row.state !== 'released')
      if (row.rating)
        return check(row.rating === rating && row.tokens === tokens)
      const amount = units(toAudE8(usdNanos))
      check(amount > 0 && amount <= row.amount_e8 && costMicros <= row.micros)
      db.prepare(
        "UPDATE inference_calls SET state='queued',tokens=?,rating=?,amount_e8=?,micros=? WHERE account=? AND id=?"
      ).run(tokens, rating, amount, costMicros, account, id)
    })
  }
  function event(row) {
    return {
      customer_id: binding().customer,
      transaction_id: row.id,
      timestamp: row.at,
      event_type: 'shared_aud_usage',
      properties: { service: 'ai', amount_aud_1e8: String(row.amount_e8) },
    }
  }
  async function drain() {
    while (true) {
      const row = db
        .prepare(
          "SELECT * FROM inference_calls WHERE account=? AND state='queued' ORDER BY at LIMIT 1"
        )
        .get(account)
      if (!row) return
      await validate(binding())
      check(Date.now() - Date.parse(row.at) < 34 * 86400000)
      const result = await metronome('POST', '/v1/ingest', [event(row)])
      check(result.status === 200)
      db.prepare(
        "UPDATE inference_calls SET state='accepted' WHERE account=? AND id=? AND state='queued'"
      ).run(account, row.id)
    }
  }
  function flush() {
    draining ??= drain().finally(() => {
      draining = undefined
    })
    return draining
  }
  async function reconcile() {
    await flush()
    const rows = pending()
    if (!rows.length) return 0
    const prior = checkpoint()
    let delta = 0
    if (rows.some((row) => row.state !== 'accepted')) return 0
    // A tool turn produces several calls. Match by transaction, never by response order.
    const events = new Map()
    for (let i = 0; i < rows.length; i += 10) {
      const transactionIds = rows.slice(i, i + 10).map((row) => row.id)
      const result = await metronome('POST', '/v1/events/search', { transactionIds })
      check(result.status === 200 && Array.isArray(result.data))
      for (const event of result.data) {
        if (event.is_duplicate !== false) continue
        check(transactionIds.includes(event.transaction_id) && !events.has(event.transaction_id))
        events.set(event.transaction_id, event)
      }
    }
    for (const row of rows) {
      const expected = event(row)
      const e = events.get(row.id)
      if (!e) return 0
      check(
          e.id &&
          e.transaction_id === row.id &&
          e.customer_id === expected.customer_id &&
          e.matched_customer?.id === expected.customer_id &&
          e.event_type === expected.event_type &&
          Date.parse(e.timestamp) === Date.parse(row.at) &&
          Date.parse(e.processed_at) >= Date.parse(row.at) &&
          e.properties.service === 'ai' &&
          e.properties.amount_aud_1e8 === expected.properties.amount_aud_1e8 &&
          e.billable_metrics.some(
            (m) =>
              m.id === metric &&
              m.aggregation_key === 'amount_aud_1e8' &&
              m.aggregation_type === 'sum'
          )
      )
      delta = units(delta + row.amount_e8)
    }
    const now = await snapshot()
    if (
      !now ||
      (prior.period && prior.period !== now.period) ||
      now.invoiced !== prior.invoiced + delta ||
      now.remaining !== prior.remaining - delta
    )
      return 0
    return write(() => {
      binding()
      if (
        JSON.stringify(prior) !== JSON.stringify(checkpoint()) ||
        pending().length !== rows.length
      )
        return 0
      for (const row of rows)
        check(
          db
            .prepare(
              "UPDATE inference_calls SET state='reflected' WHERE account=? AND id=? AND state='accepted'"
            )
            .run(account, row.id).changes === 1
        )
      save(now)
      cache = {
        remaining: now.remaining,
        until: Math.min(cache?.until ?? 0, Date.now() + 30000),
      }
      return rows.length
    })
  }
  function receipts() {
    return db
      .prepare(
        "SELECT id,at,tokens,amount_e8,state='reflected' AS sent,state FROM inference_calls WHERE account=? AND rating IS NOT NULL ORDER BY at DESC"
      )
      .all(account)
  }
  function outstanding() {
    const r = db
      .prepare(
        `SELECT
      coalesce(sum(CASE WHEN state='reserved' THEN amount_e8 ELSE 0 END),0) heldE8,
      coalesce(sum(CASE WHEN state IN ('queued','accepted') THEN amount_e8 ELSE 0 END),0) settledNotPostedE8
      FROM inference_calls WHERE account=?`
      )
      .get(account)
    return {
      heldE8: units(r.heldE8),
      settledNotPostedE8: units(r.settledNotPostedE8),
    }
  }
  return { reserve, release, record, flush, reconcile, receipts, outstanding }
}

// The same provider checks run for every environment. Credentials stay in the transport.
export function metronomeFunding({
  metronome,
  card,
  product,
  usageProduct,
  metric,
  ensureContract,
  linkFor,
  commits,
}) {
  function payer() {
    const link = linkFor()
    check(link?.metronome_customer_id && link.metronome_contract_id)
    return {
      customer: link.metronome_customer_id,
      contract: link.metronome_contract_id,
    }
  }
  async function validate({ customer: customer_id, contract: contract_id }) {
    await ensureContract()
    const product_id = usageProduct
    const read = await metronome('POST', '/v2/contracts/get', {
      customer_id,
      contract_id,
    })
    const contract = read.data?.data
    check(
      contract?.id === contract_id &&
        contract.customer_id === customer_id &&
        contract.rate_card_id === card &&
        contract.overrides.some(
          (o) => o.product?.id === product_id && o.entitled === true
        )
    )
    const details = await metronome(
      'POST',
      '/v1/contract-pricing/products/get',
      { id: product_id }
    )
    const current = details.data?.data?.current
    check(
      current?.billable_metric_id === metric &&
        current.quantity_conversion?.conversion_factor === 100000000 &&
        current.quantity_conversion.operation === 'divide'
    )
  }
  async function balance() {
    const link = linkFor()
    const ids = commits()
    check(link?.metronome_contract_id && new Set(ids).size === ids.length)
    const result = await metronome('POST', '/v2/contracts/get', {
      customer_id: link.metronome_customer_id,
      contract_id: link.metronome_contract_id,
      include_balance: true,
    })
    const contract = result.data?.data
    check(
      result.status === 200 &&
        contract?.id === link.metronome_contract_id &&
        contract.customer_id === link.metronome_customer_id &&
        contract.rate_card_id === card &&
        !contract.archived_at &&
        !contract.has_more?.commits &&
        Array.isArray(contract.commits)
    )
    const byId = new Map(contract.commits.map((c) => [c.id, c]))
    let balanceE8 = 0
    for (const id of ids) {
      const commit = byId.get(id)
      check(
        commit?.type === 'PREPAID' &&
          commit.product?.id === product &&
          Number.isFinite(commit.balance) &&
          commit.balance >= 0
      )
      balanceE8 = units(balanceE8 + e8(commit.balance))
    }

    return { balanceE8, commits: ids }
  }

  return { payer, balance, validate }
}

export async function reconcileAccounts(meters) {
  const results = await Promise.allSettled(meters.map((m) => m.reconcile()))
  if (results.some((x) => x.status === 'rejected'))
    throw Error('Inference reconciliation pending')
  return results.map((x) => x.value)
}
