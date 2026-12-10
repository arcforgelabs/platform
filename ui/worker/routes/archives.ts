import { audit } from '../audit'
import { authorizeBox, HttpError } from '../authz'
import { parseClaws } from '../claws'
import type { ConsoleDb } from '../db'
import { json, type Route } from './context'

const BOX = '[bc][0-9a-hjkmnp-tv-z]{5}'
const ASK = new RegExp(
  `^/api/high/claws/(${BOX})/(archive|unarchive|cancel-archive)$`
)

type ArchiveRow = {
  id: string
  box_id: string
  state: 'requested' | 'verified' | 'archived' | 'restoring'
  restore_requested_at: number | null
  retry_at: number | null
  blocked_at: number | null
  cancel_by: string | null
}

export function archiveBoxes(value?: string): ReadonlySet<string> {
  const valid = new RegExp(`^${BOX}$`)
  return new Set((value ?? '').split(',').filter((box) => valid.test(box)))
}

export function archiveStatus(row: ArchiveRow) {
  const blocked =
    row.blocked_at != null && (row.retry_at ?? 0) <= row.blocked_at
  if (row.state === 'restoring' || row.restore_requested_at != null)
    return blocked ? 'restore-blocked' : 'unarchiving'
  if (row.state === 'archived') return 'archived'
  if (row.cancel_by)
    return blocked ? 'archive-cancel-blocked' : 'archive-cancelling'
  return blocked ? 'archive-blocked' : 'archiving'
}

export async function openArchives(db: ConsoleDb) {
  const { results } = await db
    .prepare(
      `SELECT id, box_id, state, restore_requested_at, retry_at, blocked_at, cancel_by
                FROM box_archives WHERE state NOT IN ('restored', 'cancelled')`
    )
    .all<ArchiveRow>()
  return new Map(results.map((row) => [row.box_id, row]))
}

export async function archiveConflict(
  db: ConsoleDb,
  box: string
): Promise<boolean> {
  return Boolean(
    await db
      .prepare(
        "SELECT id FROM box_archives WHERE box_id = ? AND state NOT IN ('restored', 'cancelled')"
      )
      .bind(box)
      .first()
  )
}

export const handleArchives: Route = async (request, ctx) => {
  const action = ASK.exec(ctx.url.pathname)
  if (!action) return null
  const [, box, verb] = action
  if (!ctx.data || !ctx.dir) return json({ error: 'not found' }, 404)
  if (request.method !== 'POST')
    return json({ error: 'method not allowed' }, 405)
  const record = parseClaws(await ctx.claws.get('claws')).find(
    (r) => r.name === box && r.account
  )
  if (!record?.account) throw new HttpError(404, 'not found')
  await authorizeBox(ctx.dir, ctx.identity, record.account, box, 'boxes.remove')
  if (!ctx.identity.fresh)
    return json({ error: 'Sign in again to continue.', reason: 'fresh' }, 401)

  const content = (await request.json().catch(() => null)) as {
    confirm?: unknown
  } | null
  if (content?.confirm !== box)
    return json({ error: `Type the agent ID ${box} to continue.` }, 400)
  const db = await ctx.data.forAccount(record.account)
  const current = (await openArchives(db)).get(box)
  const status = current ? archiveStatus(current) : null
  const now = Date.now()
  if (current) {
    if (
      verb === 'cancel-archive' &&
      (status === 'archiving' ||
        status === 'archive-blocked' ||
        status === 'archive-cancel-blocked')
    ) {
      const cancellation = await db
        .prepare(
          `UPDATE box_archives SET cancel_by = ?1, retry_by = ?1, retry_at = ?2
          WHERE id = ?3 AND state IN ('requested', 'verified')
            AND (blocked_at = ?4 OR (blocked_at IS NULL AND ?4 IS NULL))`
        )
        .bind(
          ctx.identity.uid,
          Math.max(now, (current.blocked_at ?? 0) + 1),
          current.id,
          current.blocked_at
        )
        .run()
      if (!cancellation.meta.changes)
        return json(
          { error: 'The archive state changed. Refresh and try again.' },
          409
        )
    } else if (
      (status === 'archive-blocked' && verb === 'archive') ||
      (status === 'restore-blocked' && verb === 'unarchive')
    ) {
      await db
        .prepare(
          `UPDATE box_archives SET retry_at = ?1, retry_by = ?4
                          WHERE id = ?2 AND state NOT IN ('restored', 'cancelled') AND blocked_at = ?3`
        )
        .bind(
          Math.max(now, (current.blocked_at ?? 0) + 1),
          current.id,
          current.blocked_at,
          ctx.identity.uid
        )
        .run()
    } else if (status === 'archived' && verb === 'unarchive') {
      await db
        .prepare(
          `UPDATE box_archives SET restore_requested_at = ?1, restore_requested_by = ?2,
                                 retry_at = NULL, retry_by = NULL
                          WHERE id = ?3 AND state = 'archived' AND restore_requested_at IS NULL`
        )
        .bind(now, ctx.identity.uid, current.id)
        .run()
    } else {
      return json(
        { error: 'An archive or unarchive request already exists.', status },
        409
      )
    }
  } else {
    if (verb !== 'archive')
      return json({ error: 'This agent has no archive.' }, 409)
    if (!ctx.archiveBoxes?.has(box)) return json({ error: 'not found' }, 404)
    try {
      const queued = await db
        .prepare(
          `
      INSERT INTO box_archives (id, account_id, box_id, order_id, requested_by, requested_at)
      SELECT ?1, o.account_id, r.box_id, o.id, ?2, ?3
        FROM runner_orders r JOIN checkout_orders o ON o.id = r.order_id
       WHERE r.box_id = ?4 AND o.account_id = ?5 AND r.state = 'built'
         AND o.paid_at IS NOT NULL AND o.sku = 'team-server'
         AND NOT EXISTS (SELECT 1 FROM box_removals WHERE box_id = r.box_id)
         AND NOT EXISTS (SELECT 1 FROM box_resizes WHERE box_id = r.box_id AND state <> 'resized')
      ON CONFLICT DO NOTHING
    `
        )
        .bind(crypto.randomUUID(), ctx.identity.uid, now, box, record.account)
        .run()
      if (!queued.meta.changes)
        return json(
          {
            error:
              'This agent cannot be archived while another change is pending.',
          },
          409
        )
    } catch (error) {
      if (String(error).includes('box lifecycle conflict'))
        return json({ error: 'This agent has another change pending.' }, 409)
      throw error
    }
  }
  await audit(ctx, record.account, `box.${verb}`, box)
  return json(
    {
      status:
        verb === 'cancel-archive'
          ? 'archive-cancelling'
          : verb === 'archive'
            ? 'archiving'
            : 'unarchiving',
    },
    202
  )
}
