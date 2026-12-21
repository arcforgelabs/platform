import type { ConsoleDb } from '../db'
import { sandboxBilling } from './orders'
import { pilotFor } from './reconcile'

// Prepared by the integration owner with 0048/24. Never use a browser-provided
// account, key or payload. Global event/invoice keys may have one owner only.
const head = 'SELECT revision FROM billing_heads WHERE account_id=?'
const read =
  'SELECT payload FROM billing_records WHERE account_id=? AND record_key=?'
const claim = `INSERT INTO billing_heads(account_id,revision) VALUES(?,?)
ON CONFLICT(account_id) DO UPDATE SET revision=excluded.revision
WHERE billing_heads.revision=?`
const write = `INSERT INTO billing_records(account_id,record_key,payload)
SELECT account_id,?,? FROM billing_heads WHERE account_id=? AND revision=?
ON CONFLICT(account_id,record_key) DO UPDATE SET payload=excluded.payload`

type Services = Parameters<typeof sandboxBilling>[2]

// No external calls inside a retryable transaction. All writes run in one
// database batch and select the same winning revision. A losing writer inserts
// nothing. A cross-account event collision aborts the whole batch.
export function storedBilling(
  db: ConsoleDb,
  accountId: string,
  setting: string | undefined,
  services: Omit<Services, 'transaction'>
) {
  const pilot = pilotFor(accountId, setting)
  if (!pilot || pilot.live) throw new Error('unavailable')
  const revision = () =>
    db.prepare(head).bind(accountId).first<string>('revision')
  const transaction: Services['transaction'] = async (fn) => {
    for (let attempt = 0; attempt < 6; attempt++) {
      const before = await revision()
      const pending = new Map<string, string>()
      const value = await fn({
        async get<T>(key: string) {
          const payload =
            pending.get(key) ??
            (await db
              .prepare(read)
              .bind(accountId, key)
              .first<string>('payload'))
          if (payload === null) return undefined
          return JSON.parse(payload) as T
        },
        async put(key, value) {
          pending.set(key, JSON.stringify(value))
        },
      })
      if (!pending.size) {
        if ((await revision()) === before) return value
        continue
      }
      const next = crypto.randomUUID()
      const [result] = await db.batch([
        db.prepare(claim).bind(accountId, next, before),
        ...Array.from(pending, ([key, payload]) =>
          db.prepare(write).bind(key, payload, accountId, next)
        ),
      ])
      if (result.meta.changes === 1) return value
    }
    throw new Error('conflict')
  }
  return sandboxBilling(accountId, setting, { ...services, transaction })
}
