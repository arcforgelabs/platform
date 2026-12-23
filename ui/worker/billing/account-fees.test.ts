import { expect, it } from 'vitest'
import { quoteAccount, reconcilePurchase, verifyGrant } from './account-fees'
import { parseCreditAmount, quickCredits } from './credit-quote'

const pilot = { accountId: 'c12345', customer: 'cus_one', live: false }
const account = { ...pilot, complete: true, paid: [] }
const evidence = {
  kind: 'credit_purchase',
  currency: 'aud',
  paymentStatus: 'paid',
} as const
const paid = {
  ...evidence,
  ...pilot,
  topup: 'old',
  session: 'cs_old',
  payment: 'pi_old',
  face: 9000,
  fee: 2700,
  tax: 1170,
  total: 12870,
  refunded: 0,
  lost: 0,
  disputed: 0,
}
const quote = (face: number) => quoteAccount(account, 'new', face, 10)
it('quotes AUD cents, once, before Stripe Tax', () => {
  expect(quickCredits).toEqual([2000, 5000, 10000])
  expect(parseCreditAmount('5.05')).toBe(505)
  for (const n of [499, 500.5, NaN, 99999999]) expect(() => quote(n)).toThrow()
  expect(quote(500)).toMatchObject({ face: 500, fee: 150, subtotal: 650 })
  expect(quote(505).fee).toBe(152)
  for (const [n, bps] of [
    [10000, 2500],
    [100000, 2000],
    [10000000, 1500],
  ]) {
    expect(quote(n - 1).bps).toBe(bps + 500)
    expect(quote(n).bps).toBe(bps)
    expect(quote(n + 1).bps).toBe(bps)
  }
})
it('counts settled face once and holds only disputed or reversed principal', () => {
  const next = (p: typeof paid) =>
    quoteAccount({ ...account, paid: [p, { ...p }] }, 'next', 2000, 10)
  expect(next(paid)).toMatchObject({ prior: 9000, fee: 500 })
  for (const field of ['refunded', 'lost', 'disputed']) {
    expect(next({ ...paid, [field]: 1001 })).toMatchObject({
      prior: 7999,
      fee: 600,
    })
  }
  expect(next({ ...paid, refunded: 9000 }).prior).toBe(0)
  expect(() => next({ ...paid, lost: 8000, refunded: 2000 })).toThrow()
})
it('blocks incomplete history, mixed accounts and conflicting evidence', () => {
  expect(() =>
    quoteAccount({ ...account, complete: false }, 'next', 500, 10)
  ).toThrow()
  for (const changes of [
    { accountId: 'other' },
    { customer: 'cus_x' },
    { live: true },
    { total: 1 },
    { payment: 'pi_x' },
    { topup: 'other', session: 'cs_other' },
    { topup: 'other', payment: 'pi_other' },
    { lost: 1 },
  ]) {
    expect(() =>
      quoteAccount(
        { ...account, paid: [paid, { ...paid, ...changes }] },
        'next',
        500,
        10
      )
    ).toThrow()
  }
})
it('uses the better active paid plan or lifetime rate, then applies signed terms', () => {
  const subscription = {
    ...pilot,
    id: 'sub',
    status: 'active',
    paidUntil: 11,
    bps: 2200,
  }
  const deal = {
    accountId: pilot.accountId,
    id: 'sla',
    from: 10,
    until: 12,
    mode: 'cap' as const,
    bps: 2400,
  }
  const a = { ...account, subscription, deal }
  expect(quoteAccount(a, 'a', 500, 10).bps).toBe(2200)
  expect(quoteAccount(a, 'a', 100000, 10).bps).toBe(2000)
  expect(quoteAccount(a, 'a', 500, 11).bps).toBe(2400)
  expect(quoteAccount(a, 'a', 500, 12).bps).toBe(3000)
  expect(
    quoteAccount({ ...a, deal: { ...deal, mode: 'fixed' } }, 'a', 500, 10).bps
  ).toBe(2400)
  expect(
    quoteAccount(
      { ...a, subscription: { ...subscription, status: 'past_due' } },
      'a',
      500,
      10
    ).bps
  ).toBe(2400)
  expect(() =>
    quoteAccount(
      { ...a, subscription: { ...subscription, customer: 'cus_x' } },
      'a',
      500,
      10
    )
  ).toThrow()
})
it('keeps parallel quotes independent and settles against saved terms', () => {
  const a = { ...account, paid: [paid] }
  const first = quoteAccount(a, 'first', 500, 10)
  const second = quoteAccount(a, 'second', 500, 10)
  expect(Object.isFrozen(second)).toBe(true)
  const p = {
    ...evidence,
    ...pilot,
    topup: first.topup,
    payment: 'pi_1',
    session: 'cs_1',
    face: 500,
    fee: 150,
    tax: 65,
    total: 715,
    refunded: 0,
    lost: 0,
    disputed: 0,
  }
  expect(quoteAccount({ ...a, paid: [paid, p] }, 'third', 500, 11).fee).toBe(
    125
  )
  expect(second.fee).toBe(150)
  expect(reconcilePurchase(first, p.session, p)).toEqual({
    eligible: 500,
    originalFace: 500,
    reviewAdjustment: false,
  })
  expect(
    reconcilePurchase(first, p.session, { ...p, refunded: 100 })
      .reviewAdjustment
  ).toBe(true)
  for (const change of [
    { fee: 125, total: 690 },
    { tax: 64 },
    { session: 'wrong' },
    { customer: 'wrong' },
    { face: 650, fee: 0 },
  ])
    expect(() =>
      reconcilePurchase(first, p.session, { ...p, ...change })
    ).toThrow()
})
it('requires one matching original prepaid grant without a second invoice', () => {
  const pin = {
    accountId: pilot.accountId,
    customerId: 'mc',
    contractId: 'contract',
    product: 'product',
    creditType: 'credit',
  }
  const commit = {
    ...pin,
    name: 'Top-up new',
    type: 'PREPAID',
    id: 'commit',
    amountCents: 500,
    invoiced: false,
  }
  expect(verifyGrant(quote(500), pin, [commit])).toBe(commit.id)
  for (const rows of [
    [],
    [commit, commit],
    [{ ...commit, amountCents: 650 }],
    [{ ...commit, invoiced: true }],
    [{ ...commit, contractId: 'other' }],
  ])
    expect(() => verifyGrant(quote(500), pin, rows)).toThrow()
})
it('rejects gifts, staff awards, usage, foreign currencies and pending payments at runtime', () => {
  for (const change of [
    { kind: 'gift' },
    { kind: 'staff' },
    { kind: 'usage' },
    { currency: 'usd' },
    { paymentStatus: 'unpaid' },
  ]) {
    const row = Object.assign({}, paid, change)
    expect(() =>
      quoteAccount({ ...account, paid: [row] }, 'next', 500, 10)
    ).toThrow()
  }
})
