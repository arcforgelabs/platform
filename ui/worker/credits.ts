// Prepaid credits, build step 3 of the credits design (12 Nov 2026):
//   POST /api/accounts/:id/topups {sku} -> 201 {topup_id, url} (Owner)
// A top-up is paid once in Stripe Checkout (payment mode, no saved card,
// GST included in the price). The signed checkout event then adds one
// prepaid commit in Metronome that lasts 2 years. Metronome holds the
// balance and counts use; the ClawRouter budget and the claw day check stop
// use at zero (Metronome never blocks). Samuel approved the Metronome live
// plan on 14 Nov 2026; live waits for its key and the GST tax rates.
//
// Contract with the deploy (all or none; missing bindings fail closed):
//   CREDITS_MODE = "sandbox" (a rk_test_/sk_test_ key) or "live" (a
//     restricted rk_live_ key and GST_TAX_RATES); the mode and the key agree"
//   CREDIT_PACKS = JSON [{sku, label, price_id, price_cents, commit_cents}]
//   METRONOME_CONFIG = JSON {rate_card_id, credit_product_id, credit_type_id,
//     and from platform-console metronome-values: ai_product_id,
//     allowance_product_id}
//   secret METRONOME_API_KEY
// plus the checkout bindings (CHECKOUT_DB, STRIPE_*), shared with checkout.ts.
import Stripe from 'stripe'
import {
  Rejection,
  australiaRegistered,
  checkoutTax,
  gstRates,
  planAllowance,
  stripeTax,
  type CheckoutEnv,
} from './checkout'
import { consoleData } from './data'
import type { ConsoleDb } from './db'

// The Stripe mode the credits run in, or null when the mode, the key and
// the tax rates do not agree. A live top-up takes real money, so it needs
// the GST tax rate for its tax invoice.
export function creditsMode(env: CreditsEnv): boolean | null {
  const key = env.STRIPE_SECRET_KEY || ''
  if (env.CREDITS_MODE === 'sandbox' && /^(?:sk|rk)_test_.+/.test(key))
    return false
  if (
    env.CREDITS_MODE === 'live' &&
    /^rk_live_.+/.test(key) &&
    (stripeTax(env) || gstRates(env))
  )
    return true
  return null
}

export interface CreditsEnv extends CheckoutEnv {
  CREDITS_MODE?: string
  CREDIT_PACKS?: string
  METRONOME_CONFIG?: string
  METRONOME_API_KEY?: string
}
type Pack = {
  sku: string
  label: string
  price_id: string
  price_cents: number
  commit_cents: number
}
type MetronomeConfig = {
  rate_card_id: string
  credit_product_id: string
  credit_type_id: string
  // AI use (ClawRouter's router_usage at our cost) and the plan's monthly
  // AI allowance. Both or neither: with neither, no allowance is added.
  ai_product_id?: string
  allowance_product_id?: string
}
// One paid month of a plan: the Stripe invoice and its line's period (ms).
export type PaidMonth = { invoice: string; start: number; end: number }
type TopUp = {
  id: string
  account_id: string
  sku: string
  price_id: string
  price_cents: number
  commit_cents: number
  session_id: string | null
  paid_at: number | null
  commit_id: string | null
}

const METRONOME = 'https://api.metronome.com'
// Paid credits last 2 years (Samuel, 12 Nov 2026).
const LIFE_YEARS = 2
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/

const reject = (status: number, message: string): never => {
  throw new Rejection(status, message)
}

// Stored on each reservation. Never infer the pricing model from today's
// catalogue or the net value of an already paid inclusive purchase.
export const faceValueSku = 'credits-face-50'

export function packs(env: CreditsEnv): Pack[] {
  let rows: unknown
  try {
    rows = JSON.parse(env.CREDIT_PACKS || '[]')
  } catch {
    return reject(503, 'Credit packs unavailable')
  }
  const whole = (n: unknown) => Number.isSafeInteger(n) && (n as number) > 0
  if (
    !Array.isArray(rows) ||
    rows.some(
      (p) =>
        !p ||
        typeof p.sku !== 'string' ||
        typeof p.label !== 'string' ||
        !/^price_[a-zA-Z0-9]+$/.test(p.price_id) ||
        !whole(p.price_cents) ||
        !whole(p.commit_cents) ||
        p.commit_cents > p.price_cents
    ) ||
    new Set(rows.map((p) => p.sku)).size !== rows.length
  )
    reject(503, 'Credit packs unavailable')
  return rows as Pack[]
}

function configured(env: CreditsEnv) {
  let mc: MetronomeConfig | null
  try {
    mc = JSON.parse(env.METRONOME_CONFIG || 'null')
  } catch {
    mc = null
  }
  const live = creditsMode(env)
  const data = consoleData(env)
  if (
    live === null ||
    !data ||
    !env.STRIPE_WEBHOOK_SECRET ||
    !env.METRONOME_API_KEY ||
    !env.CHECKOUT_ORIGIN?.startsWith('https://') ||
    !mc ||
    !UUID.test(mc.rate_card_id) ||
    !UUID.test(mc.credit_product_id) ||
    !UUID.test(mc.credit_type_id) ||
    (mc.ai_product_id == null) !== (mc.allowance_product_id == null) ||
    (mc.ai_product_id != null && !UUID.test(mc.ai_product_id)) ||
    (mc.allowance_product_id != null && !UUID.test(mc.allowance_product_id))
  )
    reject(503, 'Credits are not configured')
  return {
    live: live!,
    db: data!.system(),
    mc: mc!,
    stripe: new Stripe(env.STRIPE_SECRET_KEY!, {
      httpClient: Stripe.createFetchHttpClient(),
      maxNetworkRetries: 0,
      timeout: 10000,
    }),
    metronome: metronomeClient(env.METRONOME_API_KEY!),
  }
}

// A thin Metronome client: one call, no retry, never echoes the body.
export function metronomeClient(key: string) {
  return async (
    method: 'GET' | 'POST',
    path: string,
    body?: unknown
  ): Promise<{ status: number; data: unknown }> => {
    const res = await fetch(METRONOME + path, {
      method,
      headers: {
        authorization: 'Bearer ' + key,
        'content-type': 'application/json',
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(10000),
    })
    const text = await res.text()
    let data: unknown
    try {
      data = text ? JSON.parse(text) : null
    } catch {
      data = null
    }
    return { status: res.status, data }
  }
}
type Metronome = ReturnType<typeof metronomeClient>

// Read one field from a provider answer without trusting its shape.
const at = (value: unknown, ...path: (string | number)[]): unknown =>
  path.reduce<unknown>(
    (o, k) =>
      o && typeof o === 'object'
        ? (o as Record<string | number, unknown>)[k]
        : undefined,
    value
  )
const text = (value: unknown) =>
  typeof value === 'string' && value ? value : undefined
const rows = (value: unknown) => (Array.isArray(value) ? value : [])

const hour = (ms: number) => {
  const d = new Date(ms)
  d.setUTCMinutes(0, 0, 0)
  return d
}

// One customer and contract for each account. The account ID is the
// customer's ingest alias, so use events name the account. Both calls are
// safe to repeat: a second create finds the first.
export async function ensureContract(
  db: ConsoleDb,
  metronome: Metronome,
  mc: MetronomeConfig,
  accountId: string,
  now: number
): Promise<{ customer: string; contract: string }> {
  const row = await db
    .prepare('SELECT * FROM credit_accounts WHERE account_id = ?')
    .bind(accountId)
    .first<{ metronome_customer_id: string; metronome_contract_id: string }>()
  if (row?.metronome_contract_id)
    return {
      customer: row.metronome_customer_id,
      contract: row.metronome_contract_id,
    }
  let customer = row?.metronome_customer_id
  if (!customer) {
    const found = await metronome(
      'GET',
      '/v1/customers?ingest_alias=' + encodeURIComponent(accountId)
    )
    if (found.status !== 200) reject(503, 'Credits provider unavailable')
    customer = text(at(found.data, 'data', 0, 'id'))
    if (!customer) {
      const made = await metronome('POST', '/v1/customers', {
        name: accountId,
        ingest_aliases: [accountId],
      })
      customer =
        made.status === 200 ? text(at(made.data, 'data', 'id')) : undefined
      if (!customer) reject(503, 'Credits provider unavailable')
    }
    await db
      .prepare(
        'INSERT INTO credit_accounts(account_id, metronome_customer_id) VALUES (?, ?) ON CONFLICT(account_id) DO NOTHING'
      )
      .bind(accountId, customer)
      .run()
  }
  let contract: string | undefined
  const made = await metronome('POST', '/v1/contracts/create', {
    customer_id: customer,
    rate_card_id: mc.rate_card_id,
    starting_at: hour(now).toISOString(),
    uniqueness_key: 'credits-' + accountId,
  })
  if (made.status === 200) contract = text(at(made.data, 'data', 'id'))
  else if (made.status === 409) {
    const list = await metronome('POST', '/v2/contracts/list', {
      customer_id: customer,
    })
    contract = text(
      at(
        rows(at(list.data, 'data')).find(
          (c) => at(c, 'rate_card_id') === mc.rate_card_id
        ),
        'id'
      )
    )
  }
  if (!contract) reject(503, 'Credits provider unavailable')
  await db
    .prepare(
      'UPDATE credit_accounts SET metronome_contract_id = ? WHERE account_id = ?'
    )
    .bind(contract!, accountId)
    .run()
  return { customer: customer!, contract: contract! }
}

// A paid plan order gives its account a Metronome customer and contract at once,
// not only at the first top-up: the ClawRouter meter names the account by
// its ingest alias, so a plan-only account needs a customer for its use.
// Not configured (no Metronome, or a Stripe key of the other mode): nothing.
// A Metronome failure of the contract never fails the plan's webhook; the
// next paid invoice or the first top-up makes them. Safe to repeat
// (ensureContract). An order with no account yet is skipped.
//
// A paid month of a plan with an AI allowance (catalogue
// router_budget_aud_month) also adds that month's allowance: one credit for
// the invoice's period, used only by AI use, and used before any top-up
// (priority 1; top-ups are 10). Metronome counts AI use at our cost, the
// same unit as the ClawRouter stop, so the two agree (Samuel, 16 Nov 2026:
// the customer sees only the share used). The invoice ID is the uniqueness
// key, so a repeat adds nothing. A paid month must not lose its allowance:
// if it cannot be added, this throws 503 and Stripe sends the event again.
export async function meterOrder(
  env: CreditsEnv,
  orderId: string,
  month?: PaidMonth,
  now = Date.now()
): Promise<'made' | 'skipped' | 'failed'> {
  let c: ReturnType<typeof configured>
  try {
    c = configured(env)
  } catch {
    return 'skipped'
  }
  let owner: { account_id: string | null; sku: string } | null = null
  try {
    owner = await c.db
      .prepare('SELECT account_id, sku FROM checkout_orders WHERE id = ?')
      .bind(orderId)
      .first<{ account_id: string | null; sku: string }>()
    if (!owner?.account_id) return 'skipped'
    const ids = await ensureContract(
      c.db,
      c.metronome,
      c.mc,
      owner.account_id,
      now
    )
    const amount = allowanceDue(env, c.mc, owner.sku)
    if (month && amount)
      await addAllowance(c.metronome, c.mc, ids, month, amount)
    return 'made'
  } catch {
    if (month && owner?.account_id && allowanceDue(env, c.mc, owner.sku))
      reject(503, 'AI allowance not added yet')
    return 'failed'
  }
}

function allowanceDue(env: CreditsEnv, mc: MetronomeConfig, sku: string) {
  return mc.ai_product_id && mc.allowance_product_id
    ? planAllowance(env, sku)
    : null
}

async function addAllowance(
  metronome: Metronome,
  mc: MetronomeConfig,
  ids: { customer: string; contract: string },
  month: PaidMonth,
  amount: number
) {
  const start = hour(month.start)
  const end = hour(month.end)
  if (end <= start) reject(502, 'The paid month has no period')
  const edit = await metronome('POST', '/v2/contracts/edit', {
    customer_id: ids.customer,
    contract_id: ids.contract,
    uniqueness_key: 'allowance-' + month.invoice,
    add_credits: [
      {
        product_id: mc.allowance_product_id,
        name: 'AI allowance ' + month.invoice,
        priority: 1,
        applicable_product_ids: [mc.ai_product_id],
        access_schedule: {
          credit_type_id: mc.credit_type_id,
          schedule_items: [
            {
              amount,
              starting_at: start.toISOString(),
              ending_before: end.toISOString(),
            },
          ],
        },
      },
    ],
  })
  // 409: this invoice's allowance is already there.
  if (edit.status !== 200 && edit.status !== 409)
    reject(503, 'AI allowance not added yet')
}

// The Owner starts a top-up. The row comes first, so a lost Stripe answer
// replays the same session (Stripe idempotency key) and never a second one.
export async function createTopUp(
  env: CreditsEnv,
  input: { accountId: string; uid: string; sku: string }
): Promise<{ topup_id: string; url: string }> {
  const { db, stripe, live } = configured(env)
  const pack = packs(env).find((p) => p.sku === input.sku)
  if (!pack) reject(400, 'Select an available credit pack')
  // Stripe Tax collects GST only where we are registered (checkout.ts).
  if (live && stripeTax(env) && !(await australiaRegistered(stripe)))
    reject(503, 'Credits are not configured')
  const face = pack!.sku === faceValueSku
  if (
    face &&
    (live !== false ||
      !stripeTax(env) ||
      pack!.price_cents !== 5000 ||
      pack!.commit_cents !== 5000)
  )
    reject(503, 'Credit price unavailable')
  const price = await stripe.prices.retrieve(pack!.price_id)
  if (
    price.livemode !== live ||
    !price.active ||
    price.type !== 'one_time' ||
    price.currency !== 'aud' ||
    price.unit_amount !== pack!.price_cents ||
    (face &&
      (price.id !== pack!.price_id || price.tax_behavior !== 'exclusive'))
  )
    reject(503, 'Credit price unavailable')
  const id = crypto.randomUUID()
  await db
    .prepare(
      'INSERT INTO credit_topups(id, account_id, created_by, sku, price_id, price_cents, commit_cents, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)'
    )
    .bind(
      id,
      input.accountId,
      input.uid,
      pack!.sku,
      pack!.price_id,
      pack!.price_cents,
      pack!.commit_cents,
      Date.now()
    )
    .run()
  const tax = checkoutTax(env, face ? 'exclusive' : 'inclusive')
  const session = await stripe.checkout.sessions.create(
    {
      mode: 'payment',
      line_items: [{ price: pack!.price_id, quantity: 1, ...tax.line }],
      ...tax.session,
      client_reference_id: id,
      metadata: { topup_id: id, account_id: input.accountId },
      payment_intent_data: {
        metadata: { topup_id: id, account_id: input.accountId },
      },
      // A tax invoice for the GST collected now (cash basis, Samuel).
      invoice_creation: { enabled: true },
      // Adaptive pricing showed US dollars in the sandbox proof.
      adaptive_pricing: { enabled: false },
      success_url: env.CHECKOUT_ORIGIN + '/?topup=' + id,
      cancel_url: env.CHECKOUT_ORIGIN + '/?topup=' + id,
    },
    { idempotencyKey: 'topup-v1-' + id }
  )
  if (
    session.livemode !== live ||
    !session.url ||
    new URL(session.url).origin !== 'https://checkout.stripe.com'
  )
    reject(502, 'Unexpected provider answer')
  await db
    .prepare('UPDATE credit_topups SET session_id = ? WHERE id = ?')
    .bind(session.id, id)
    .run()
  return { topup_id: id, url: session.url! }
}

// The webhook's top-up branch. The signed event only names the top-up:
// every fact is read again from Stripe before Metronome is told.
export async function creditEvent(
  env: CreditsEnv,
  event: Stripe.Event
): Promise<void> {
  const { db, stripe, metronome, mc, live: mode } = configured(env)
  const session = event.data.object as Stripe.Checkout.Session
  const topupId = session.metadata?.topup_id
  if (!topupId || !UUID.test(topupId)) reject(400, 'Missing top-up reference')
  const row = await db
    .prepare('SELECT * FROM credit_topups WHERE id = ?')
    .bind(topupId!)
    .first<TopUp>()
  if (!row || row.session_id !== session.id) reject(400, 'Unknown top-up')
  await db
    .prepare(
      'INSERT INTO credit_events(event_id, topup_id, type, received_at) VALUES (?, ?, ?, ?) ON CONFLICT(event_id) DO NOTHING'
    )
    .bind(event.id, topupId!, event.type, Date.now())
    .run()
  if (row!.commit_id) return
  const face = row!.sku === faceValueSku
  const live = await stripe.checkout.sessions.retrieve(
    row!.session_id!,
    face ? { expand: ['line_items'] } : {}
  )
  if (
    live.livemode !== mode ||
    live.mode !== 'payment' ||
    live.metadata?.topup_id !== row!.id ||
    live.currency !== 'aud' ||
    (!face && live.amount_total !== row!.price_cents)
  )
    reject(502, 'Provider top-up mismatch')
  if (live.payment_status !== 'paid') {
    if (event.type === 'checkout.session.async_payment_failed')
      await db
        .prepare(
          'UPDATE credit_topups SET failed_at = ? WHERE id = ? AND failed_at IS NULL'
        )
        .bind(Date.now(), row!.id)
        .run()
    return
  }
  const paidAt = row!.paid_at ?? Date.now()
  if (face) {
    const line = live.line_items?.data[0]
    const tax = live.total_details?.amount_tax
    if (
      mode !== false ||
      !stripeTax(env) ||
      row!.commit_cents !== 5000 ||
      row!.price_cents !== 5000 ||
      live.id !== row!.session_id ||
      live.client_reference_id !== row!.id ||
      live.metadata?.account_id !== row!.account_id ||
      live.status !== 'complete' ||
      live.automatic_tax?.enabled !== true ||
      live.automatic_tax.status !== 'complete' ||
      live.line_items?.has_more !== false ||
      live.line_items.data.length !== 1 ||
      line?.price?.id !== row!.price_id ||
      line.price.tax_behavior !== 'exclusive' ||
      line.quantity !== 1 ||
      line.amount_subtotal !== row!.price_cents ||
      live.amount_subtotal !== row!.price_cents ||
      live.total_details?.amount_discount !== 0 ||
      live.total_details.amount_shipping !== 0 ||
      tax == null ||
      !Number.isSafeInteger(tax) ||
      tax < 0 ||
      live.amount_total !== row!.price_cents + tax ||
      line.amount_total !== live.amount_total
    )
      reject(502, 'Provider top-up mismatch')
  }
  // Older inclusive purchases retain their original tax treatment.
  const commit = face
    ? row!.commit_cents
    : stripeTax(env)
      ? row!.price_cents - (live.total_details?.amount_tax ?? 0)
      : row!.commit_cents
  if (!Number.isInteger(commit) || commit <= 0 || commit > row!.price_cents)
    reject(502, 'Provider top-up mismatch')
  await db
    .prepare(
      'UPDATE credit_topups SET paid_at = ?, commit_cents = ? WHERE id = ? AND paid_at IS NULL'
    )
    .bind(paidAt, commit, row!.id)
    .run()
  await addCommit(db, metronome, mc, { ...row!, commit_cents: commit }, paidAt)
}

export async function addCommit(
  db: ConsoleDb,
  metronome: Metronome,
  mc: MetronomeConfig,
  row: TopUp,
  paidAt: number
) {
  const { customer, contract } = await ensureContract(
    db,
    metronome,
    mc,
    row.account_id,
    paidAt
  )
  const start = hour(paidAt)
  const end = new Date(start)
  end.setUTCFullYear(end.getUTCFullYear() + LIFE_YEARS)
  const name = 'Top-up ' + row.id
  // No invoice schedule: Stripe Checkout took the money, so Metronome must
  // not bill it again. The uniqueness key makes a repeat answer 409.
  const edit = await metronome('POST', '/v2/contracts/edit', {
    customer_id: customer,
    contract_id: contract,
    uniqueness_key: 'topup-' + row.id,
    add_commits: [
      {
        product_id: mc.credit_product_id,
        type: 'PREPAID',
        priority: 10,
        name,
        access_schedule: {
          credit_type_id: mc.credit_type_id,
          schedule_items: [
            {
              amount: row.commit_cents / 100,
              starting_at: start.toISOString(),
              ending_before: end.toISOString(),
            },
          ],
        },
      },
    ],
  })
  let commitId: string | undefined
  if (edit.status === 200)
    commitId = text(at(edit.data, 'data', 'edit', 'add_commits', 0, 'id'))
  else if (edit.status === 409) {
    const got = await metronome('POST', '/v2/contracts/get', {
      customer_id: customer,
      contract_id: contract,
    })
    commitId = text(
      at(
        rows(at(got.data, 'data', 'commits')).find(
          (c) => at(c, 'name') === name
        ),
        'id'
      )
    )
  }
  if (!commitId) reject(503, 'Credit not added yet')
  await db
    .prepare(
      'UPDATE credit_topups SET commit_id = ? WHERE id = ? AND commit_id IS NULL'
    )
    .bind(commitId!, row.id)
    .run()
}
