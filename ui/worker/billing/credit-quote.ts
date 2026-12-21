// AUD cents throughout. The operator supplies the schedule, never the buyer.
// Each point sets a fee at that amount. Join the fee amounts between points
// so buying one cent more can never reduce the bill.
export type CreditTier = {
  from: number
  feeBps: number
  bonusBps: number
}

export const quickCredits = [2000, 5000, 10000] as const
export const minimumCredits = 500

export function parseCreditAmount(input: string) {
  if (!/^(0|[1-9][0-9]{0,5})(\.[0-9]{1,2})?$/.test(input)) return null
  const [whole, fraction = ''] = input.split('.')
  const cents = Number(whole) * 100 + Number(fraction.padEnd(2, '0'))
  return cents >= minimumCredits ? cents : null
}

export function quoteCredits(amount: number, tiers: readonly CreditTier[]) {
  const limit = 99999999
  const valid = (v: number, max: number) =>
    Number.isSafeInteger(v) && v >= 0 && v <= max
  if (
    !valid(amount, limit) ||
    amount < minimumCredits ||
    tiers[0]?.from !== minimumCredits
  )
    throw Error('Invalid credit purchase')
  const portion = (n: number, bps: number) => Math.round((n * bps) / 10000)
  let index = 0
  for (const [i, t] of tiers.entries()) {
    const prev = tiers[i - 1]
    if (
      !valid(t.from, limit) ||
      !valid(t.feeBps, 10000) ||
      !t.feeBps ||
      !valid(t.bonusBps, 10000) ||
      (prev &&
        (prev.from >= t.from ||
          prev.feeBps < t.feeBps ||
          prev.bonusBps > t.bonusBps ||
          prev.from * prev.feeBps > t.from * t.feeBps))
    )
      throw Error('Invalid credit tiers')
    if (t.from <= amount) index = i
  }
  const tier = tiers[index]
  const next = tiers[index + 1]
  const base = portion(tier.from, tier.feeBps)
  const fee = next
    ? base +
      Math.round(
        ((portion(next.from, next.feeBps) - base) * (amount - tier.from)) /
          (next.from - tier.from)
      )
    : portion(amount, tier.feeBps)
  const bonus = portion(amount, tier.bonusBps)
  const subtotal = amount + fee
  const credits = amount + bonus
  if (!fee || !valid(subtotal, limit) || !valid(credits, limit))
    throw Error('Invalid credit totals')
  return { amount, fee, bonus, subtotal, credits }
}
