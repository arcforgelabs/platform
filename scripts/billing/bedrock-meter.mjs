// Single-writer prepaid inference billing. Create one handle per authenticated payer.
// One handle serves every provider, so all of a payer's calls share one cap and balance.
// The caller binds the account from its verified policy, never from a chat payload.
import * as bedrock from '../clawrouter/bedrock-au.mjs'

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
const maxNanos = ({ pricing }) =>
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
  sharedAlias,
  // Each route supplies { model, pricing, ratedUsage }. The first is the default.
  routes = [bedrock],
}) {
  const routeFor = (model = routes[0].model) => {
    const route = routes.find((r) => r.model === model)
    check(route)
    return route
  }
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
    CREATE TABLE IF NOT EXISTS inference_evidence(
      id TEXT PRIMARY KEY REFERENCES inference_calls(id),
      native TEXT, wire TEXT
    ) STRICT;
    CREATE INDEX IF NOT EXISTS inference_scope ON inference_calls(account,state);
    CREATE TABLE IF NOT EXISTS inference_adjustments(
      account TEXT PRIMARY KEY, bought INTEGER NOT NULL, days INTEGER NOT NULL, draft_days INTEGER NOT NULL
    ) STRICT;
    CREATE TABLE IF NOT EXISTS inference_checkpoint(
      account TEXT PRIMARY KEY, period TEXT NOT NULL, invoiced INTEGER NOT NULL,
      remaining INTEGER NOT NULL
    ) STRICT;
  `)
  // Rows written before these columns existed are Bedrock calls with no supplier ID.
  const columns = db
    .prepare('PRAGMA table_info(inference_calls)')
    .all()
    .map((c) => c.name)
  for (const name of ['model', 'supplier_id'])
    if (!columns.includes(name))
      db.exec(`ALTER TABLE inference_calls ADD COLUMN ${name} TEXT`)
  // One supplier record can settle only one call.
  db.exec(`CREATE UNIQUE INDEX IF NOT EXISTS inference_supplier
    ON inference_calls(model,supplier_id) WHERE supplier_id IS NOT NULL`)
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
      .prepare(`SELECT c.*,a.bought,a.days,a.draft_days FROM inference_checkpoint c
        LEFT JOIN inference_adjustments a USING(account) WHERE c.account=?`)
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
    let bought = 0, days = 0, draftDays = 0
    if (sharedAlias) {
      const topups = db.prepare(`SELECT commit_id,commit_cents FROM credit_topups
        WHERE account_id=? AND commit_id IS NOT NULL`).all(sharedAlias)
      check(topups.length === funds.commits.length)
      for (const topup of topups) {
        check(funds.commits.includes(topup.commit_id))
        bought = units(bought + units(topup.commit_cents) * 1000000)
      }
      const sent = db.prepare(`SELECT coalesce(sum(cents),0) cents FROM credit_usage
        WHERE account_id=? AND kind='claw_day' AND sent_at IS NOT NULL`).get(sharedAlias)
      let dayUsage = 0
      for (const line of invoice?.line_items ?? []) {
        if (line.product_id !== 'e4ffd4d3-956f-4ec7-97ef-bbfefd520d8d') continue
        if (line.type === 'usage') dayUsage = units(dayUsage + e8(line.total))
        else {
          check(line.type === 'applied_commit_or_credit' && funds.commits.includes(line.commit_id))
          days = units(days + e8(-line.total))
        }
      }
      draftDays = days
      if (dayUsage !== draftDays) return null
      const prior = checkpoint()
      if (prior?.days != null) {
        const samePeriod = prior.period === (invoice?.id ?? '')
        if (samePeriod && draftDays < prior.draft_days) return null
        days = units(prior.days - (samePeriod ? prior.draft_days : 0) + draftDays)
      }
      if (days > units(sent.cents * 1000000)) return null
    }
    return {
      bought, days, draftDays,
      period: invoice?.id ?? '',
      invoiced: billed,
      remaining: units(funds.balanceE8),
    }
  }
  const save = (s) => {
    db.prepare('INSERT OR REPLACE INTO inference_adjustments VALUES(?,?,?,?)')
      .run(account, s.bought, s.days, s.draftDays)
    db
      .prepare('INSERT OR REPLACE INTO inference_checkpoint VALUES(?,?,?,?)')
      .run(account, s.period, s.invoiced, s.remaining)
  }
  const pending = () =>
    db
      .prepare(
        "SELECT * FROM inference_calls WHERE account=? AND state IN ('queued','accepted') ORDER BY at"
      )
      .all(account)
  // The original unscoped router_usage table belongs only to Scout.
  // Keep historical debits out of the inference outbox and never resend them.
  function legacyE8() {
    if (!sharedAlias || account !== 'c7k2mq') return 0
    const { total, invalid } = db.prepare(`
      SELECT coalesce(sum(r.amount_e8),0) total,
        count(*) FILTER (WHERE r.sent IS NOT 1 OR typeof(r.amount_e8) != 'integer'
          OR r.amount_e8 <= 0 OR i.id IS NOT NULL) invalid
      FROM router_usage r LEFT JOIN inference_calls i ON i.id=r.id
    `).get()
    check(invalid === 0)
    return units(total)
  }
  async function refresh() {
    await validate(binding())
    const prior = JSON.stringify(checkpoint())
    const snap = await snapshot()
    check(snap && prior === JSON.stringify(checkpoint()))
    if (!db.prepare("SELECT 1 FROM inference_calls WHERE account=? AND state IN ('queued','accepted') LIMIT 1").get(account)) {
      if (sharedAlias) {
        // Reject mixed generations of the independent balance and invoice reads.
        const { posted } = db.prepare(`SELECT coalesce(sum(amount_e8),0) posted
          FROM inference_calls WHERE account=? AND state='reflected'`).get(account)
        check(snap.bought - snap.days - legacyE8() - units(posted) === snap.remaining)
      }
      write(() => save(snap))
    }
    cache = { remaining: snap.remaining, until: Date.now() + 30000 }
  }
  // The local credit ledger includes sent AND unsent days. Subtract every AI
  // charge here (including reflected ones), since topups are gross purchases.
  function localFree(now) {
    if (!sharedAlias) return Number.MAX_SAFE_INTEGER
    const { bought, spent, ai } = db.prepare(`
      SELECT
      (SELECT coalesce(sum(commit_cents),0) FROM credit_topups
        WHERE account_id=? AND commit_id IS NOT NULL AND paid_at>?) bought,
      (SELECT coalesce(sum(cents),0) FROM credit_usage WHERE account_id=?) spent,
      (SELECT coalesce(sum(amount_e8),0) FROM inference_calls
        WHERE account=? AND state!='released') ai
    `).get(sharedAlias, now - 729.5 * 86400000, sharedAlias, account)
    return units(units(bought) * 1000000) - units(units(spent) * 1000000) - units(ai) - legacyE8()
  }
  function holdDay({ day, cents, now, balanceE8 }) {
    return write(() => {
      check(sharedAlias && units(cents) > 0 && new Date(now).toISOString().slice(0, 10) === day)
      const id = 'clawday-lab-' + sharedAlias + '-' + day
      const prior = db.prepare('SELECT * FROM credit_usage WHERE transaction_id=?').get(id)
      if (prior) {
        check(prior.account_id === sharedAlias && prior.cents === cents && prior.kind === 'claw_day')
        return true
      }
      const { heldE8, settledNotPostedE8 } = outstanding()
      const limit = units(cents * 1000000)
      if (limit > localFree(now) || limit > units(balanceE8) - heldE8 - settledNotPostedE8) return false
      db.prepare(`INSERT INTO credit_usage(transaction_id,account_id,kind,cents,created_at)
        VALUES(?,?,'claw_day',?,?)`).run(id, sharedAlias, cents, now)
      cache = undefined
      return true
    })
  }
  async function reserve({ id, paired = false, model }) {
    const route = routeFor(model)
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
      const before = Date.now()
      const limit = units(toAudE8(maxNanos(route))),
        micros = Math.ceil(maxNanos(route) / 1000)
      const at = new Date()
      check(limit > 0 && Math.floor(before / 86400000) === Math.floor(at.getTime() / 86400000))
      if (
        !cache || Date.now() >= cache.until || limit > localFree(Date.now()) ||
        units(held.spend + priorMicros + micros) > capMicros ||
        units(held.outstanding + limit) > Math.min(cache.remaining, checkpoint().remaining)
      )
        return { funded: false }
      db.prepare(
        "INSERT INTO inference_calls(id,account,at,micros,amount_e8,state,model) VALUES(?,?,?,?,?,'reserved',?)"
      ).run(id, account, at.toISOString(), micros, limit, route.model)
      if (paired) {
        db.prepare('INSERT INTO inference_evidence(id) VALUES(?)').run(id)
        return { funded: true, paired: true }
      }
      return { funded: true }
    })
  }
  function release({ id }) {
    const result = db
      .prepare(
        "UPDATE inference_calls SET state='released' WHERE account=? AND id=? AND state='reserved' AND NOT EXISTS (SELECT 1 FROM inference_evidence e WHERE e.id=inference_calls.id AND (e.native IS NOT NULL OR e.wire IS NOT NULL))"
      )
      .run(account, id)
    return { released: result.changes === 1 }
  }
  function record(turn) {
    return write(() => {
      binding()
      const row = get(turn.id)
      check(row && row.state !== 'released')
      const evidence = db.prepare('SELECT * FROM inference_evidence WHERE id=?').get(turn.id)
      if (!evidence) {
        check(!turn.part)
        settle(turn, row)
        return true
      }
      // Only the second matching half can move a paired reservation to the outbox.
      const { id, part, inputTokens, outputTokens, costMicros } = turn
      const cached = units(turn.cachedInputTokens ?? 0)
      const { model, pricing, ratedUsage } = routeFor(row.model ?? undefined)
      check(turn.model === undefined || turn.model === model)
      check(part === 'native' || part === 'wire')
      check(units(inputTokens) > 0 && units(outputTokens) <= pricing.defaultMaxOutputTokens)
      check(inputTokens <= pricing.maxInputTokens)
      check(cached <= inputTokens)
      if (part === 'native') ratedUsage(inputTokens, outputTokens, costMicros, cached)
      if (turn.supplierId !== undefined) {
        check(part === 'wire' && /^[\w.:-]{8,128}$/.test(turn.supplierId))
        check(!row.supplier_id || row.supplier_id === turn.supplierId)
        db.prepare('UPDATE inference_calls SET supplier_id=? WHERE account=? AND id=?').run(
          turn.supplierId,
          account,
          id
        )
      }
      const data = JSON.stringify([
        inputTokens,
        outputTokens,
        part === 'native' ? costMicros : null,
        ...(cached ? [cached] : []),
      ])
      check(!evidence[part] || evidence[part] === data)
      db.prepare('UPDATE inference_evidence SET ' + part + '=? WHERE id=?').run(data, id)
      evidence[part] = data
      if (!evidence.native || !evidence.wire) return false
      const [i, o, micros, c = 0] = JSON.parse(evidence.native)
      const [wi, wo, , wc = 0] = JSON.parse(evidence.wire)
      check(i === wi && o === wo && c === wc)
      settle({ id, tokens: i + o, ...ratedUsage(i, o, micros, c) }, row)
      return true
    })
  }
  function settle(turn, row) {
    const {
      id,
      tokens,
      inputTokens,
      outputTokens,
      costMicros,
      usdNanos,
      model,
      cachedInputTokens,
    } = turn
    // The model was fixed when the money was held. A receipt cannot change it.
    const { ratedUsage } = routeFor(row.model ?? undefined)
    const rated = ratedUsage(
      inputTokens,
      outputTokens,
      costMicros,
      cachedInputTokens
    )
    check(
      model === rated.model &&
        rated.usdNanos === usdNanos &&
        tokens === inputTokens + outputTokens
    )
    const rating = JSON.stringify(rated)
    if (row.rating)
      return check(row.rating === rating && row.tokens === tokens)
    const amount = units(toAudE8(usdNanos, Date.parse(row.at)))
    check(amount > 0 && amount <= row.amount_e8 && costMicros <= row.micros)
    db.prepare(
      "UPDATE inference_calls SET state='queued',tokens=?,rating=?,amount_e8=?,micros=? WHERE account=? AND id=?"
    ).run(tokens, rating, amount, costMicros, account, id)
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
      (prior.bought != null && (now.bought < prior.bought || now.days < prior.days)) ||
      now.remaining !== prior.remaining - delta +
        (now.bought - (prior.bought ?? now.bought)) - (now.days - (prior.days ?? now.days))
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
  // Input for supplier-check.mjs, in a half-open UTC time range. Held calls are included.
  const supplierCalls = (model, from, to) =>
    db
      .prepare(
        `SELECT id,supplier_id,rating FROM inference_calls WHERE account=? AND state<>'released'
        AND coalesce(model,?)=? AND at>=? AND at<? ORDER BY at`
      )
      .all(account, routes[0].model, routeFor(model).model, from, to)
      .map((r) => ({
        id: r.id,
        model: routeFor(model).model,
        supplierId: r.supplier_id,
        rating: r.rating ? JSON.parse(r.rating) : null,
      }))
  return { holdDay, reserve, release, record, flush, reconcile, receipts, outstanding, supplierCalls }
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
