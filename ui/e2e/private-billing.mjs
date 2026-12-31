import { randomBytes } from 'node:crypto'
import { DatabaseSync } from 'node:sqlite'
import { readSandboxProviders } from '../worker/billing/credit-sandbox'
import { handleCheckout } from '../worker/checkout'
import { chargeClawDay } from '../worker/claw-day'
import { creditEvent, ensureContract } from '../worker/credits'
import {purchaseFromSku, purchasePrefix} from '../src/lib/credit-purchase'
import migration from '../worker/migrations/0004_credit_topups.sql'
import usageMigration from '../worker/migrations/0006_credit_usage.sql'
import { topUpsFrom } from '../worker/routes/credits'

// Private local runner only. Bundle this with the reviewed Worker code
// and .sql as text. Neither browser requests nor preview code supply keys.
const card = 'cdf72c4a-ffd1-436c-8450-280717703301'
const product = 'b846d824-874b-4071-93c5-d276fc168314'
const aud = '876f700e-bb2a-48d4-85e6-aa30f23fa150'
const usageProduct = 'eb4743f0-04e1-4d47-ad7b-97faa1aa9281'
const completed = 'checkout.session.completed'
const succeeded = 'checkout.session.async_payment_succeeded'
const failed = 'checkout.session.async_payment_failed'
const expired = 'checkout.session.expired'

function requireMatch(ok) {
  if (!ok) throw new Error('Sandbox billing mismatch')
}

// Only the D1 operations used by the production credits port.
function adapter(db) {
  return {
    prepare(sql) {
      const statement = db.prepare(sql)
      return {
        bind(...args) {
          return {
            first: async (column) => {
              const row = statement.get(...args)
              return (column ? row?.[column] : row) ?? null
            },
            run: async () => ({ meta: statement.run(...args) }),
          }
        },
      }
    },
  }
}

// Reserve a fresh sandbox-only customer alias for this local installation.
// Never attach a preview identity to an existing remote customer.
async function bind(db, stripeAccount, metronome) {
  db.exec(
    'CREATE TABLE IF NOT EXISTS lab (id INTEGER PRIMARY KEY CHECK(id=1), stripe TEXT NOT NULL, alias TEXT NOT NULL)'
  )
  const existing = db.prepare('SELECT * FROM lab WHERE id=1').get()
  if (existing) {
    requireMatch(existing.stripe === stripeAccount)
    return existing.alias
  }
  const alias =
    'c' +
    Array.from(
      randomBytes(5),
      (b) => '0123456789abcdefghjkmnpqrstvwxyz'[b % 32]
    ).join('')
  requireMatch(alias !== 'c7k2mq' && alias !== 'c8g5zq')
  const found = await metronome('GET', '/v1/customers?ingest_alias=' + alias)
  requireMatch(
    found.status === 200 &&
      Array.isArray(found.data?.data) &&
      found.data.data.length === 0 &&
      found.data.next_page === null
  )
  db.exec('BEGIN IMMEDIATE')
  db.exec(migration)
  db.prepare('INSERT INTO lab VALUES (1,?,?)').run(stripeAccount, alias)
  db.exec('COMMIT')
  return alias
}

/** @param {{stripeAccount:string,stripeKey:string,metronomeSandboxKey:string,dbPath:string,priceId:string,origin:string}} config */
import {
  bedrockMeter,
  metronomeFunding,
  reconcileAccounts,
} from '../../scripts/billing/bedrock-meter.mjs'

export async function openBilling(config) {
  requireMatch(
    config.origin === 'http://127.0.0.1:32886' &&
      /^price_[A-Za-z0-9]+$/.test(config.priceId)
  )
  const { stripe, metronome } = await readSandboxProviders(config)
  const db = new DatabaseSync(config.dbPath)
  let alias
  try {
    alias = await bind(db, config.stripeAccount, metronome)
    if (
      !db
        .prepare(
          "SELECT 1 FROM sqlite_master WHERE type='table' AND name='credit_usage'"
        )
        .get()
    ) {
      db.exec('BEGIN IMMEDIATE')
      db.exec(usageMigration)
      db.exec('COMMIT')
    }
  } catch (e) {
    db.close()
    throw e
  }
  const env = {
    CHECKOUT_DB: adapter(db),
    CHECKOUT_ORIGIN: config.origin,
    CREDITS_MODE: 'sandbox',
    STRIPE_TAX: 'automatic',
    STRIPE_SECRET_KEY: config.stripeKey,
    // Replaced with the private CLI secret only on signed requests.
    STRIPE_WEBHOOK_SECRET: 'whsec_' + randomBytes(32).toString('hex'),
    METRONOME_API_KEY: config.metronomeSandboxKey,
    METRONOME_CONFIG: JSON.stringify({
      rate_card_id: card,
      credit_product_id: product,
      usage_product_id: usageProduct,
      credit_type_id: aud,
    }),
    CREDIT_PACKS: JSON.stringify([
      {
        sku: purchasePrefix + '5000',
        label: 'Pay as you go',
        price_id: config.priceId,
        price_cents: 5000,
        commit_cents: 5000,
      },
    ]),
  }
  db.exec(
    'CREATE TABLE IF NOT EXISTS router_usage(id TEXT PRIMARY KEY, tokens INTEGER NOT NULL, at TEXT NOT NULL, sent INTEGER NOT NULL DEFAULT 0, amount_e8 INTEGER NOT NULL)'
  )
  // Migrate the original one-cent receipts without changing their value.
  if (
    !db
      .prepare('PRAGMA table_info(router_usage)')
      .all()
      .some((row) => row.name === 'amount_e8')
  )
    db.exec(
      'ALTER TABLE router_usage ADD COLUMN amount_e8 INTEGER NOT NULL DEFAULT 1000000'
    )
  if (
    !db
      .prepare('PRAGMA table_info(router_usage)')
      .all()
      .some((r) => r.name === 'rating')
  )
    db.exec('ALTER TABLE router_usage ADD COLUMN rating TEXT')
  const port = topUpsFrom(env)
  async function settle() {
    const { first } = db
      .prepare(
        'SELECT min(created_at) AS first FROM credit_topups WHERE session_id IS NOT NULL AND commit_id IS NULL AND failed_at IS NULL'
      )
      .get()
    if (first === null) return
    const types = [completed, succeeded, failed, expired]
    for await (const event of stripe.events.list({
      types,
      created: { gte: Math.floor(first / 1000) - 300 },
      limit: 100,
    })) {
      const session = event.data?.object
      if (
        event.livemode !== false ||
        event.account ||
        !types.includes(event.type) ||
        session?.object !== 'checkout.session' ||
        session.livemode !== false ||
        !session.id?.startsWith('cs_test_') ||
        session.metadata?.account_id !== alias ||
        !session.metadata.topup_id
      )
        continue
      const row = db
        .prepare(
          'SELECT id FROM credit_topups WHERE id=? AND account_id=? AND session_id=? AND commit_id IS NULL AND failed_at IS NULL'
        )
        .get(session.metadata.topup_id, alias, session.id)
      if (!row) continue
      if (event.type === expired) {
        db.prepare(
          'UPDATE credit_topups SET failed_at=? WHERE id=? AND paid_at IS NULL'
        ).run(Date.now(), row.id)
        continue
      }
      await creditEvent(env, event)
    }
  }
  const invoices = new Map()
  async function receipt(sessionId) {
    if (invoices.has(sessionId)) return invoices.get(sessionId)
    const session = await stripe.checkout.sessions.retrieve(sessionId, {
      expand: ['invoice'],
    })
    const invoice = session.invoice
    requireMatch(
      session.id === sessionId &&
        session.livemode === false &&
        invoice?.livemode === false &&
        invoice.status === 'paid' &&
        invoice.currency === 'aud' &&
        invoice.amount_paid === session.amount_total &&
        typeof invoice.number === 'string' &&
        Number.isSafeInteger(invoice.created)
    )
    const value = {
      reference: invoice.number,
      issuedAt: invoice.created * 1000,
      amountPaidMinor: invoice.amount_paid,
    }
    invoices.set(sessionId, value)
    return value
  }
  let signed = 0
  let polling
  const metric = '78f6a7d5-1f23-4650-a768-9d2ed8c506e4'
  const linkFor = (id) =>
    db.prepare('SELECT * FROM credit_accounts WHERE account_id=?').get(id)
  function fundingFor(alias, commits) {
    return metronomeFunding({
      metronome,
      card,
      product,
      usageProduct,
      metric,
      commits,
      linkFor: () => linkFor(alias),
      ensureContract: () =>
        ensureContract(
          env.CHECKOUT_DB,
          metronome,
          JSON.parse(env.METRONOME_CONFIG),
          alias,
          Date.now()
        ),
    })
  }
  function meterFor(account, alias, commits, priorMicros = 0) {
    return bedrockMeter({
      account,
      db,
      metronome,
      metric,
      product: usageProduct,
      capMicros: config.capMicros ?? 225000,
      priorMicros,
      sharedAlias: account === 'c7k2mq' ? alias : undefined,
      toAudE8: config.toAudE8,
      ...fundingFor(alias, commits),
    })
  }
  const readFunds = (alias, ids) => fundingFor(alias, () => ids).balance()
  const purchased = () =>
    db
      .prepare(
        'SELECT commit_id FROM credit_topups WHERE account_id=? AND commit_id IS NOT NULL'
      )
      .all(alias)
      .map((r) => r.commit_id)
  const prior = db
    .prepare("SELECT 1 FROM sqlite_master WHERE name='scout_holds'")
    .get()
    ? db
        .prepare('SELECT coalesce(sum(micros),0) AS total FROM scout_holds')
        .get().total
    : 0
  const north = meterFor('c7k2mq', alias, purchased, prior)
  db.exec(
    'CREATE TABLE IF NOT EXISTS studio_binding (id INTEGER PRIMARY KEY CHECK(id=1), alias TEXT UNIQUE NOT NULL, commit_id TEXT)'
  )
  const studioRow = () =>
    db.prepare('SELECT * FROM studio_binding WHERE id=1').get()
  let studio
  function second() {
    const row = studioRow()
    requireMatch(row?.commit_id && row.alias !== alias)
    return (studio ??= meterFor('c2t2pv', row.alias, () => [row.commit_id]))
  }
  async function provisionStudio() {
    if (!studioRow()) {
      const name =
        'c' +
        Array.from(
          randomBytes(5),
          (b) => '0123456789abcdefghjkmnpqrstvwxyz'[b % 32]
        ).join('')
      requireMatch(![alias, 'c7k2mq', 'c2t2pv', 'c8g5zq'].includes(name))
      const found = await metronome('GET', '/v1/customers?ingest_alias=' + name)
      requireMatch(
        found.status === 200 &&
          found.data.data.length === 0 &&
          found.data.next_page === null
      )
      db.prepare('INSERT INTO studio_binding VALUES(1,?,NULL)').run(name)
    }
    const row = studioRow()
    if (row.commit_id) return
    const { customer, contract } = await ensureContract(
      env.CHECKOUT_DB,
      metronome,
      JSON.parse(env.METRONOME_CONFIG),
      row.alias,
      Date.now()
    )
    const primary = linkFor(alias)
    requireMatch(
      primary &&
        customer !== primary.metronome_customer_id &&
        contract !== primary.metronome_contract_id
    )
    const name = 'Sandbox reconciliation ' + row.alias
    const start = Math.floor(Date.now() / 3600000) * 3600000
    const edit = await metronome('POST', '/v2/contracts/edit', {
      customer_id: customer,
      contract_id: contract,
      uniqueness_key: 'studio-test-' + row.alias,
      add_commits: [
        {
          product_id: product,
          type: 'PREPAID',
          priority: 10,
          name,
          access_schedule: {
            credit_type_id: aud,
            schedule_items: [
              {
                amount: 1,
                starting_at: new Date(start).toISOString(),
                ending_before: new Date(start + 365 * 86400000).toISOString(),
              },
            ],
          },
        },
      ],
    })
    requireMatch([200, 409].includes(edit.status))
    const lookup = await metronome('POST', '/v2/contracts/get', {
      customer_id: customer,
      contract_id: contract,
    })
    const matches = lookup.data.data.commits.filter(
      (x) => x.name === name && x.product.id === product
    )
    requireMatch(matches.length === 1 && matches[0].id)
    db.prepare('UPDATE studio_binding SET commit_id=? WHERE id=1').run(
      matches[0].id
    )
  }
  async function recoverDays() {
    const unsent = db.prepare(`SELECT * FROM credit_usage WHERE account_id=?
      AND kind='claw_day' AND sent_at IS NULL ORDER BY created_at`).all(alias)
    for (const row of unsent) {
      const day = new Date(row.created_at).toISOString().slice(0, 10)
      requireMatch(row.transaction_id === 'clawday-lab-' + alias + '-' + day)
      requireMatch(Date.now() - row.created_at < 34 * 86400000)
      await chargeClawDay(env.CHECKOUT_DB, metronome, {
        accountId: alias, clawId: 'lab-' + alias, day, cents: row.cents, now: row.created_at,
      })
    }
  }
  async function recover() {
    return reconcileAccounts([
      north,
      ...(studioRow()?.commit_id ? [second()] : []),
      { reconcile: recoverDays },
    ])
  }
  return {
    packs: port.packs,
    async webhook(request, secret) {
      // Reject unrelated account traffic before invoking any production order logic.
      let body
      try {
        body = await request.clone().json()
      } catch {
        return 400
      }
      const session = body?.data?.object
      if (!secret || !request.headers.get('stripe-signature')) return 400
      if (
        ![completed, succeeded, failed].includes(body.type) ||
        body.account ||
        session?.mode !== 'payment' ||
        session.metadata?.account_id !== alias ||
        !session.metadata.topup_id ||
        !session.id?.startsWith('cs_test_')
      )
        return 400
      const response = await handleCheckout(request, {
        ...env,
        STRIPE_WEBHOOK_SECRET: secret,
      })
      if (response.ok) signed++
      return response.status
    },
    signed: () => signed,
    provisionStudio,
    north,
    second,
    recover,
    hasStudio: () => !!studioRow()?.commit_id,
    studioBalance: () => readFunds(studioRow().alias, [studioRow().commit_id]),
    receiptPage(studio, start, end, before) {
      const account = studio ? 'c2t2pv' : 'c7k2mq'
      return db.prepare(`
        SELECT * FROM (
          SELECT id,tokens,at,state='reflected' AS sent,amount_e8
          FROM inference_calls WHERE account=? AND rating IS NOT NULL
          UNION ALL
          SELECT id,tokens,at,sent,amount_e8 FROM router_usage WHERE ?=0
        ) WHERE at>=? AND at<? AND id<? ORDER BY id DESC LIMIT 64
      `).all(account, Number(studio), start, end+'Z', before)
    },
    receipts() {
      return [
        ...north.receipts(),
        ...db
          .prepare(
            'SELECT id,tokens,at,sent,amount_e8 FROM router_usage ORDER BY at DESC'
          )
          .all(),
      ]
    },
    reserve: north.reserve,
    release: north.release,
    flush: north.flush,
    async queue(turn, meter = north) {
      if (!meter.record(turn)) return { queued: false }
      meter.flush().catch(() => console.error('Inference delivery pending'))
      return { queued: true }
    },
    async inference(turn) {
      north.record(turn)
      await north.flush()
      return { accepted: true }
    },
    async usage() {
      const now = Date.now()
      const day = new Date(now).toISOString().slice(0, 10)
      const at = new Date(Math.floor(now / 3600000) * 3600000).toISOString()
      const prices = await metronome(
        'POST',
        '/v1/contract-pricing/rate-cards/getRates',
        { rate_card_id: card, at }
      )
      const item = prices.data?.data?.find(
        (r) => r.product_id === 'e4ffd4d3-956f-4ec7-97ef-bbfefd520d8d'
      )
      requireMatch(
        prices.status === 200 &&
          item?.entitled &&
          item.rate?.rate_type === 'FLAT' &&
          item.rate.credit_type?.id === aud &&
          item.rate.price === 10.91
      )
      const cents = Math.round(item.rate.price * 100)
      const { balanceE8 } = await this.balance()
      if (!north.holdDay({ day, cents, now, balanceE8 })) return { result: 'short' }
      const result = await chargeClawDay(env.CHECKOUT_DB, metronome, {
        accountId: alias,
        clawId: 'lab-' + alias,
        day,
        cents,
        now,
      })
      return { result, day, cents }
    },
    create({ accountId, uid, sku }) {
      requireMatch(
        accountId === 'c7k2mq' &&
          typeof uid === 'string' &&
          uid.length > 0 &&
          typeof sku === 'string' && purchaseFromSku(sku)
      )
      return port.create({ accountId: alias, uid, sku })
    },
    poll() {
      polling ??= settle()
        .then(recover)
        .finally(() => {
          polling = undefined
        })
      return polling
    },
    async balance() {
      const balanceE8 = linkFor(alias)
        ? (await readFunds(alias, purchased())).balanceE8
        : 0
      return { cents: Math.round(balanceE8 / 1e6), balanceE8 }
    },
    async statement() {
      const rows = db
        .prepare(
          'SELECT session_id FROM credit_topups WHERE commit_id IS NOT NULL ORDER BY paid_at DESC'
        )
        .all()
      const invoices = []
      for (const row of rows) invoices.push(await receipt(row.session_id))
      return { ...(await this.balance()), invoices }
    },
    async status() {
      const { events } = db
        .prepare('SELECT count(*) AS events FROM credit_events')
        .get()
      const totals = db
        .prepare(
          'SELECT count(*) AS granted, coalesce(sum(commit_cents),0) AS grantedCents FROM credit_topups WHERE commit_id IS NOT NULL'
        )
        .get()
      const last = db
        .prepare(
          'SELECT session_id FROM credit_topups WHERE commit_id IS NOT NULL ORDER BY paid_at DESC LIMIT 1'
        )
        .get()
      const session =
        last &&
        (await stripe.checkout.sessions.retrieve(last.session_id, {
          expand: ['invoice'],
        }))
      const invoicePaid =
        session?.livemode === false &&
        session.invoice?.livemode === false &&
        session.invoice.status === 'paid' &&
        session.invoice.currency === 'aud' &&
        session.invoice.amount_paid === session.amount_total
      return { events, ...totals, invoicePaid }
    },
    close: () => db.close(),
  }
}
