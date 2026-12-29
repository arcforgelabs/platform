import type { ConsoleDb } from '../db'
import { json } from '../routes/context'

export const walletSchema =
  'CREATE TABLE IF NOT EXISTS dev_wallet (slot INTEGER PRIMARY KEY CHECK(slot=1), stamp INTEGER NOT NULL, body TEXT NOT NULL)'
type Scope = {
  account_id: string
  buyer_uid: string
  order_id: string
  box_id: string
}
type Snapshot = Scope & {
  currency: string
  asOf: number
  expiresAt: number
  prepaidE8: number
  heldE8: number
  settledNotPostedE8: number
  postedE8: number
  endedAt: number | null
}
const unsigned = (n: number) => Number.isSafeInteger(n) && n >= 0
const unavailable = () => json({ error: 'Wallet unavailable' }, 503)

function valid(s: Snapshot, p: Scope, now: number) {
  return (
    Object.keys(s).length === 12 &&
    s.account_id === p.account_id &&
    s.buyer_uid === p.buyer_uid &&
    s.order_id === p.order_id &&
    s.box_id === p.box_id &&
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
    (s.endedAt === null
      ? !s.postedE8 && !s.settledNotPostedE8
      : unsigned(s.endedAt) &&
        s.endedAt > 0 &&
        s.endedAt <= s.asOf &&
        !s.heldE8 &&
        !(s.postedE8 && s.settledNotPostedE8))
  )
}

export function wallet(db: ConsoleDb, p: Scope) {
  return {
    async publish(input: Record<string, unknown>) {
      const s = input as Snapshot
      if (!valid(s, p, Date.now()))
        return json({ error: 'Invalid snapshot' }, 400)
      const body = JSON.stringify(s)
      await db.batch([
        db.prepare(walletSchema),
        db
          .prepare(
            'INSERT INTO dev_wallet VALUES(1,?,?) ON CONFLICT(slot) DO UPDATE SET stamp=excluded.stamp, body=excluded.body WHERE excluded.stamp>dev_wallet.stamp'
          )
          .bind(s.asOf, body),
      ])
      const saved = await db
        .prepare('SELECT body FROM dev_wallet WHERE slot=1')
        .first<{ body: string }>()
      return saved?.body === body
        ? json({ asOf: s.asOf })
        : json({ error: 'Snapshot superseded' }, 409)
    },
    async view(uid: string, kind: string, range = '30', through = Date.now()) {
      if (uid !== p.buyer_uid) return json({ error: 'Forbidden' }, 403)
      const accountId = p.account_id
      if (kind === 'statement') return json({ state: 'wallet', accountId })
      try {
        const row = await db
          .prepare('SELECT body FROM dev_wallet WHERE slot=1')
          .first<{ body: string }>()
        if (!row) return unavailable()
        const s = JSON.parse(row.body) as Snapshot
        if (!valid(s, p, Date.now())) return unavailable()
        const {
          currency,
          asOf,
          expiresAt,
          prepaidE8,
          heldE8,
          settledNotPostedE8,
          postedE8,
          endedAt,
        } = s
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
        const day = (ms: number) => new Date(ms).toISOString().slice(0, 10)
        const date = endedAt && day(endedAt)
        const end = Math.min(through, asOf)
        const start =
          range === 'all'
            ? '0001-01-01'
            : day(end - (Number(range) - 1) * 86400000)
        return json({
          version: 1,
          accountId,
          currency,
          timeZone: 'UTC',
          through: end,
          nextCursor: null,
          days:
            date && date >= start && date <= day(end)
              ? [
                  {
                    date,
                    computersMinor: (postedE8 + settledNotPostedE8) / 1000000,
                    tokensMinor: null,
                    backupsMinor: null,
                    accessMinor: null,
                    tokenUnits: null,
                    meters: [],
                    pending: settledNotPostedE8 > 0,
                  },
                ]
              : [],
        })
      } catch {
        return unavailable()
      }
    },
  }
}
