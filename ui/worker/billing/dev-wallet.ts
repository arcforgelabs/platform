import type { ConsoleDb } from '../db'
import { json } from '../routes/context'
import { type Totals, validTotals, walletView } from './wallet-view'

export const walletSchema =
  'CREATE TABLE IF NOT EXISTS dev_wallet (slot INTEGER PRIMARY KEY CHECK(slot=1), stamp INTEGER NOT NULL, body TEXT NOT NULL)'
type Scope = {
  account_id: string
  buyer_uid: string
  order_id: string
  box_id: string
}
type Snapshot = Scope & Totals
const unavailable = () => json({ error: 'Wallet unavailable' }, 503)
function valid(s: Snapshot, p: Scope, now: number) {
  return (
    Object.keys(s).length === 12 &&
    s.account_id === p.account_id &&
    s.buyer_uid === p.buyer_uid &&
    s.order_id === p.order_id &&
    s.box_id === p.box_id &&
    validTotals(s, now)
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
        return walletView(s, accountId, kind, range, through)
      } catch {
        return unavailable()
      }
    },
  }
}
