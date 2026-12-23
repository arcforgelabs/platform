import { minimumCredits } from './credit-quote'
import type { Pilot } from './reconcile'

// Offline policy only. All inputs come from verified server records, never
// request bodies. Money is AUD cents and rates are basis points.
type Purchase = Pilot & {
  kind: 'credit_purchase'
  currency: 'aud'
  paymentStatus: 'paid'
  topup: string
  session: string
  payment: string
  face: number
  fee: number
  tax: number
  total: number
  // Cumulative, disjoint face allocations from the latest provider snapshot.
  refunded: number
  lost: number
  disputed: number
}

type Account = Pilot & {
  complete: boolean
  paid: readonly Purchase[]
  subscription?: Pilot & {
    id: string
    status: string
    paidUntil: number
    bps: number
  }
  deal?: {
    accountId: string
    id: string
    from: number
    until: number
    mode: 'fixed' | 'cap'
    bps: number
  }
}

function check(ok: unknown): asserts ok {
  if (!ok) throw Error('Review account credit evidence')
}

function cents(n: number) {
  check(Number.isSafeInteger(n) && n >= 0)
  return n
}

function rate(bps: number) {
  check(cents(bps) <= 10000)
  return bps
}

function match(a: Pilot, b: Pilot) {
  check(
    a.accountId &&
      a.customer &&
      typeof a.live === 'boolean' &&
      a.accountId === b.accountId &&
      a.customer === b.customer &&
      a.live === b.live
  )
}

function net(p: Purchase) {
  check(
    p.kind === 'credit_purchase' &&
      p.currency === 'aud' &&
      p.paymentStatus === 'paid' &&
      cents(p.face) > 0 &&
      cents(p.total) === p.face + cents(p.fee) + cents(p.tax)
  )
  return cents(p.face - cents(p.refunded) - cents(p.lost) - cents(p.disputed))
}

function lifetime(a: Account) {
  check(a.complete === true)
  match(a, a)
  const seen = new Map<string, Purchase>()
  const sessions = new Set<string>()
  const payments = new Set<string>()
  let total = 0
  for (const p of a.paid) {
    match(a, p)
    const amount = net(p)
    const previous = seen.get(p.topup)
    if (previous) {
      for (const key of [
        'session',
        'payment',
        'face',
        'fee',
        'tax',
        'total',
        'refunded',
        'lost',
        'disputed',
      ] as const)
        check(previous[key] === p[key])
      continue
    }
    check(
      p.topup &&
        p.session &&
        p.payment &&
        !sessions.has(p.session) &&
        !payments.has(p.payment)
    )
    seen.set(p.topup, p)
    sessions.add(p.session)
    payments.add(p.payment)
    total = cents(total + amount)
  }
  return total
}

export function quoteAccount(
  a: Account,
  topup: string,
  face: number,
  now: number
) {
  check(
    topup &&
      !a.paid.some((p) => p.topup === topup) &&
      cents(now) > 0 &&
      cents(face) >= minimumCredits &&
      face <= 99999999
  )
  const prior = lifetime(a)
  const volume = cents(prior + face)
  const tier =
    volume >= 10000000
      ? 1500
      : volume >= 100000
        ? 2000
        : volume >= 10000
          ? 2500
          : 3000
  let bps = tier
  const sub = a.subscription
  if (sub) match(a, sub)
  const perk =
    sub?.status === 'active' && cents(sub.paidUntil) > now ? sub : undefined
  if (perk) {
    check(perk.id)
    bps = Math.min(bps, rate(perk.bps))
  }
  const d = a.deal
  if (d)
    check(
      d.id &&
        d.accountId === a.accountId &&
        cents(d.from) < cents(d.until) &&
        (d.mode === 'fixed' || d.mode === 'cap')
    )
  const deal = d && d.from <= now && now < d.until ? d : undefined
  if (deal)
    bps = deal.mode === 'fixed' ? rate(deal.bps) : Math.min(bps, rate(deal.bps))
  const fee = Math.round((face * bps) / 10000)
  check(face + fee <= 99999999)
  return Object.freeze({
    version: 1,
    accountId: a.accountId,
    customer: a.customer,
    live: a.live,
    topup,
    now,
    prior,
    face,
    tier,
    subscription: perk?.id,
    perkBps: perk?.bps,
    deal: deal?.id,
    mode: deal?.mode,
    dealBps: deal?.bps,
    bps,
    fee,
    subtotal: face + fee,
  })
}

// A verified complete, paid, AUD Checkout with exclusive tax and exact lines.
// Session ID comes from the stored binding. Never reprice at settlement.
export function reconcilePurchase(
  q: ReturnType<typeof quoteAccount>,
  session: string,
  p: Purchase
) {
  match(q, p)
  check(
    session &&
      p.session === session &&
      p.payment &&
      p.topup === q.topup &&
      p.face === q.face &&
      p.fee === q.fee &&
      p.total <= 99999999
  )
  const eligible = net(p)
  return {
    eligible,
    originalFace: q.face,
    reviewAdjustment: eligible !== q.face,
  }
}

type Contract = {
  accountId: string
  customerId: string
  contractId: string
  product: string
  creditType: string
}
type Commit = Contract & {
  id: string
  name: string
  type: string
  amountCents: number
  invoiced: boolean
}

// Compare the original access schedule, never remaining spendable balance.
export function verifyGrant(
  q: ReturnType<typeof quoteAccount>,
  pin: Contract,
  commits: readonly Commit[]
) {
  const matches = commits.filter((c) => c.name === 'Top-up ' + q.topup)
  check(matches.length === 1 && pin.accountId === q.accountId)
  const c = matches[0]
  for (const key of [
    'accountId',
    'customerId',
    'contractId',
    'product',
    'creditType',
  ] as const)
    check(pin[key] && c[key] === pin[key])
  check(
    c.id &&
      c.type === 'PREPAID' &&
      c.invoiced === false &&
      c.amountCents === q.face
  )
  return c.id
}
