// One audit row per change a person makes in a customer account
// (platform#821). The table is migrations/0003_account_audit.sql. With no
// database bound (tests, or before the D1 binding exists) nothing is
// written: the change itself must not fail because the log is missing.
import type { RouteContext } from './routes/context'

export async function audit(
  ctx: Pick<RouteContext, 'db' | 'identity'>,
  accountId: string,
  action: string,
  target: string
): Promise<void> {
  if (!ctx.db) return
  await ctx.db
    .prepare(
      'INSERT INTO account_audit (account_id, actor_uid, action, target, at) VALUES (?, ?, ?, ?, ?)'
    )
    .bind(accountId, ctx.identity.uid ?? '', action, target, Date.now())
    .run()
}
