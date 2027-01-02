import { json } from '../routes/context'

const services = ['ai', 'compute', 'storage', 'access'] as const
type Service = (typeof services)[number]
const DAY = 86400000
export type Totals = {
  currency: string
  asOf: number
  expiresAt: number
  prepaidE8: number
  heldE8: number
  settledNotPostedE8: number
  postedE8: number
  usage: [number, Service, number, number][]
  older?: [number, number, number]
}
const unsigned = (n: number) => Number.isSafeInteger(n) && n >= 0

export function validTotals(s: Totals, now: number, allowSummary = false) {
  return (
    s.currency === 'AUD' &&
    [
      s.asOf,
      s.expiresAt,
      s.prepaidE8,
      s.heldE8,
      s.settledNotPostedE8,
      s.postedE8,
      s.prepaidE8 + s.postedE8,
    ].every(unsigned) &&
    s.asOf <= now &&
    now < s.expiresAt &&
    s.expiresAt - s.asOf <= 30000 &&
    s.heldE8 + s.settledNotPostedE8 <= s.prepaidE8 &&
    (allowSummary || s.older === undefined) &&
    validUsage(s)
  )
}

// One compact row per UTC day and service, with pending and posted AUD E8.
// D1 only caches the private writer's view. It cannot authorize spending.
function validUsage(s: Totals) {
  if (!Array.isArray(s.usage) || s.usage.length > 512) return false
  if (
    s.older !== undefined &&
    (!Array.isArray(s.older) ||
      s.older.length !== 3 ||
      !s.older.every(unsigned) ||
      s.older[0] !== Math.floor(s.asOf / DAY) - 127)
  )
    return false
  const first = s.older?.[0] ?? 0
  let pending = s.older?.[1] ?? 0,
    posted = s.older?.[2] ?? 0
  const seen = new Set<string>()
  for (const row of s.usage) {
    if (!Array.isArray(row) || row.length !== 4) return false
    const [day, service, unposted, billed] = row
    if (
      !unsigned(day) ||
      day < first ||
      day > Math.floor(s.asOf / DAY) ||
      !services.includes(service) ||
      !unsigned(unposted) ||
      !unsigned(billed) ||
      !unsigned(unposted + billed) ||
      !(unposted + billed)
    )
      return false
    const key = day + '-' + service
    if (seen.has(key)) return false
    seen.add(key)
    pending += unposted
    posted += billed
  }
  return pending === s.settledNotPostedE8 && posted === s.postedE8
}

function dailyUsage(s: Totals, range: string, end: number) {
  const last = Math.floor(end / DAY)
  const first = range === 'all' ? 0 : last - Number(range) + 1
  type Day = { pending: boolean } & Partial<Record<Service, number>>
  const totals = new Map<number, Day>()
  for (const [day, service, pending, posted] of s.usage) {
    if (day < first || day > last) continue
    const row: Day = totals.get(day) ?? { pending: false }
    row.pending ||= pending > 0
    row[service] = (pending + posted) / 1000000
    totals.set(day, row)
  }
  return [...totals]
    .sort(([a], [b]) => a - b)
    .map(([day, row]) => ({
      date: new Date(day * DAY).toISOString().slice(0, 10),
      computersMinor: row.compute ?? null,
      tokensMinor: row.ai ?? null,
      backupsMinor: row.storage ?? null,
      accessMinor: row.access ?? null,
      tokenUnits: null,
      meters: [],
      pending: row.pending,
    }))
}

export function walletView(
  s: Totals,
  accountId: string,
  kind: string,
  range: string,
  through: number
) {
  const { currency, asOf, expiresAt, prepaidE8, heldE8, settledNotPostedE8 } = s
  if (kind === 'funding')
    return json({
      accountId,
      currency,
      asOf,
      expiresAt,
      revision: String(asOf),
      state: 'verified',
      prepaidE8,
      heldE8,
      settledNotPostedE8,
      availableE8: prepaidE8 - heldE8 - settledNotPostedE8,
    })
  const end = Math.min(through, asOf)
  if (
    s.older &&
    (range === 'all' || Math.floor(end / DAY) - Number(range) + 1 < s.older[0])
  )
    return json({ error: 'Usage history incomplete' }, 503)
  const days = dailyUsage(s, range, end)
  return json({
    version: 1,
    accountId,
    currency,
    timeZone: 'UTC',
    through: end,
    nextCursor: days.length > 365 ? days[days.length - 365].date : null,
    days: days.slice(-365),
  })
}
