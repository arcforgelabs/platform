import { authorize, HttpError } from '../authz'
import { pilotFor } from '../billing/reconcile'
import type { ConsoleDb } from '../db'
import { json, type Route } from './context'

// Use the charged UTC day in the idempotency key. The insert timestamp
// can belong to a later day after a retry.
export async function computerDays(
  db: ConsoleDb,
  account: string,
  range: string,
  now: number
) {
  const end = new Date(now).toISOString().slice(0, 10)
  const start =
    range === 'all'
      ? '0001-01-01'
      : new Date(now - (Number(range) - 1) * 86400000)
          .toISOString()
          .slice(0, 10)
  const day = 'substr(transaction_id, length(transaction_id) - 9, 10)'
  const rows = await db
    .prepare(
      'SELECT ' +
        day +
        ' AS day, SUM(cents) AS cents, SUM(CASE WHEN sent_at IS NULL THEN 1 ELSE 0 END) AS pending FROM credit_usage WHERE account_id = ? AND kind = ? AND ' +
        day +
        ' BETWEEN ? AND ? GROUP BY ' +
        day +
        ' ORDER BY ' +
        day +
        ' DESC LIMIT 366'
    )
    .bind(account, 'claw_day', start, end)
    .all<{ day: string; cents: number; pending: number }>()
  const entries = rows.results.slice(0, 365).map((r) => ({
    date: r.day,
    computerCents: Number(r.cents),
    pending: Number(r.pending) > 0,
  }))
  if (
    entries.some(
      (e) =>
        !Number.isSafeInteger(e.computerCents) ||
        !/^\d{4}-\d{2}-\d{2}$/.test(e.date)
    )
  )
    throw new Error('Invalid computer usage')
  return {
    currency: 'AUD',
    days: entries.reverse(),
    through: end,
    more: rows.results.length > 365,
  }
}
export const handleSpend: Route = async (request, ctx) => {
  const m =
    /^\/api\/accounts\/(c[0-9a-hjkmnp-tv-z]{5})\/(spend|billing\/usage)$/.exec(
      ctx.url.pathname
    )
  if (!m) return null
  if (!ctx.dir) throw new HttpError(404, 'not found')
  await authorize(ctx.dir, ctx.identity, m[1], 'billing.manage')
  const usage = m[2] === 'billing/usage'
  if (usage && !pilotFor(m[1], ctx.checkout?.BILLING_SHADOW))
    throw new HttpError(404, 'not found')
  if (request.method !== 'GET')
    return json({ error: 'method not allowed' }, 405)
  if (!ctx.data) return json({ error: 'Usage unavailable' }, 503)
  const range = ctx.url.searchParams.get('range') ?? '30'
  if (!['7', '30', '90', 'all'].includes(range))
    return json({ error: 'Invalid range' }, 400)
  const before = ctx.url.searchParams.get('before')
  let now = Date.now()
  if (before !== null) {
    const cursor = Date.parse(before)
    if (
      range !== 'all' ||
      !/^\d{4}-\d{2}-\d{2}$/.test(before) ||
      !Number.isFinite(cursor) ||
      cursor > now ||
      new Date(cursor).toISOString().slice(0, 10) !== before
    )
      return json({ error: 'Invalid cursor' }, 400)
    now = cursor - 1
  }
  const page = await computerDays(
    await ctx.data.forAccount(m[1]),
    m[1],
    range,
    now
  )
  if (!usage) return json(page)
  return json({
    version: 1,
    accountId: m[1],
    currency: page.currency,
    timeZone: 'UTC',
    through: now,
    nextCursor: page.more ? page.days[0].date : null,
    days: page.days.map(({ date, computerCents, pending }) => ({
      date,
      computersMinor: computerCents,
      tokensMinor: null,
      backupsMinor: null,
      pending,
    })),
  })
}
