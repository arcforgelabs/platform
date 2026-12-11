import { audit } from '../audit'
import { authorizeBox, HttpError } from '../authz'
import { parseClaws } from '../claws'
import type { ConsoleDb } from '../db'
import { archiveMfa, SIGN_IN } from '../signin'
import { authorizeStaff } from '../staff'
import { json, type Route, type RouteContext } from './context'

const BOX = '[bc][0-9a-hjkmnp-tv-z]{5}'
const ASK = new RegExp(
  `^/api/high/claws/(${BOX})/(archive|unarchive|cancel-archive)$`
)
const READY = new RegExp(`^/api/high/claws/(${BOX})/archive-ready$`)
const ARCHIVE_ID = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/
const FAST_TRACK = new RegExp(
  `^/api/staff/high/accounts/(c[0-9a-hjkmnp-tv-z]{5})/claws/(${BOX})/archives/([a-f0-9-]+)/fast-track$`
)
export const ARCHIVE_UNDO_MS = 30 * 60 * 1000

export function archiveBoxOnPath(path: string): string | undefined {
  return (ASK.exec(path) ?? READY.exec(path))?.[1]
}

type ArchiveRow = {
  id: string
  box_id: string
  state: 'requested' | 'verified' | 'archived' | 'restoring'
  start_after: number | null
  capture_claimed_at: number | null
  restore_requested_at: number | null
  retry_at: number | null
  blocked_at: number | null
  cancel_by: string | null
}

export function archiveStartsAt(
  row: ArchiveRow,
  now: number
): number | undefined {
  if (
    row.state === 'requested' &&
    row.cancel_by == null &&
    row.blocked_at == null &&
    row.capture_claimed_at == null &&
    row.start_after != null &&
    now < row.start_after
  )
    return row.start_after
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
      `SELECT id, box_id, state, start_after, capture_claimed_at, restore_requested_at, retry_at, blocked_at, cancel_by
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

type ArchiveActor = Pick<RouteContext, 'identity' | 'dir' | 'claws'>

async function archiveAccount(ctx: ArchiveActor, box: string): Promise<string> {
  if (!ctx.dir) throw new HttpError(404, 'not found')
  const record = parseClaws(await ctx.claws.get('claws')).find(
    (r) => r.name === box && r.account
  )
  if (!record?.account) throw new HttpError(404, 'not found')
  await authorizeBox(ctx.dir, ctx.identity, record.account, box, 'boxes.remove')
  return record.account
}

export async function authorizeArchiveSignIn(
  ctx: ArchiveActor & Pick<RouteContext, 'data' | 'archiveBoxes'>,
  box: string | null
): Promise<void> {
  if (!box || !ctx.data) throw new HttpError(404, 'not found')
  const account = await archiveAccount(ctx, box)
  if (
    !ctx.archiveBoxes?.has(box) &&
    !(await archiveConflict(await ctx.data.forAccount(account), box))
  )
    throw new HttpError(404, 'not found')
}

export const handleArchiveFastTrack: Route = async (request, ctx) => {
  const match = FAST_TRACK.exec(ctx.url.pathname)
  if (!match) return null
  if (!ctx.data) return json({ error: 'not found' }, 404)
  const [, account, box, id] = match
  await authorizeStaff(
    ctx.dir,
    ctx.staffAccount,
    ctx.identity,
    'staff.boxes.archive.fast-track'
  )
  if (!ARCHIVE_ID.test(id) || !ctx.archiveBoxes?.has(box))
    return json({ error: 'not found' }, 404)
  if (request.method !== 'POST')
    return json({ error: 'method not allowed' }, 405)
  const now = Date.now()
  const result = await ctx.data
    .system()
    .prepare(
      `UPDATE box_archives SET start_after = ?1, fast_tracked_by = ?2
       WHERE id = ?3 AND account_id = ?4 AND box_id = ?5 AND state = 'requested'
         AND cancel_by IS NULL AND blocked_at IS NULL AND capture_claimed_at IS NULL
         AND start_after > ?1`
    )
    .bind(now, ctx.identity.uid, id, account, box)
    .run()
  if (!result.meta.changes)
    return json({ error: 'This archive is no longer waiting.' }, 409)
  await audit(ctx, account, 'staff.box.archive.fast-track', `${box} ${id}`)
  return json({ status: 'archiving' }, 202)
}

export const handleArchives: Route = async (request, ctx) => {
  const path = ctx.url.pathname
  const ready = READY.exec(path)
  const action = ASK.exec(path) ?? ready
  if (!action) return null
  const [, box, verb] = action
  if (!ctx.data || !ctx.dir) return json({ error: 'not found' }, 404)
  if (request.method !== (ready ? 'GET' : 'POST'))
    return json({ error: 'method not allowed' }, 405)
  if (ready) {
    await authorizeArchiveSignIn(ctx, box)
    const undo = ctx.url.searchParams.get('undo')
    const query = new URLSearchParams({
      archive: box,
      fresh: '1',
      to: undo && ARCHIVE_ID.test(undo) ? `/agents?undo=${undo}` : '/agents',
    })
    return new Response(null, {
      status: 302,
      headers: { location: `${SIGN_IN}?${query}`, 'cache-control': 'no-store' },
    })
  }
  const account = await archiveAccount(ctx, box)
  if (
    !ctx.identity.fresh ||
    (ctx.consoleSignIn && !archiveMfa(ctx.identity.amr))
  )
    return json(
      { error: 'Sign in with a passkey or a two-step code.', reason: 'fresh' },
      401
    )

  const content = (await request.json().catch(() => null)) as {
    confirm?: unknown
    archiveId?: unknown
  } | null
  if (content?.confirm !== box)
    return json({ error: `Type the agent ID ${box} to continue.` }, 400)
  const db = await ctx.data.forAccount(account)
  const current = (await openArchives(db)).get(box)
  const status = current ? archiveStatus(current) : null
  const now = Date.now()
  if (content.archiveId !== undefined && content.archiveId !== current?.id)
    return json({ error: 'This archive request has ended.' }, 409)
  let cancelled = false
  let newArchiveId: string | undefined
  if (current) {
    if (
      verb === 'cancel-archive' &&
      (status === 'archiving' ||
        status === 'archive-blocked' ||
        status === 'archive-cancel-blocked')
    ) {
      if (current.start_after !== null && current.capture_claimed_at === null) {
        // The runner claims a request before it can touch the host. The
        // cancel wins instantly whenever that claim has yet to happen.
        const instant = await ctx.data
          .system()
          .prepare(
            `UPDATE box_archives SET state = 'cancelled', cancel_by = ?1
               WHERE id = ?2 AND state = 'requested' AND cancel_by IS NULL
                 AND blocked_at IS NULL AND capture_claimed_at IS NULL AND start_after IS NOT NULL
                 AND account_id = ?3 AND box_id = ?4`
          )
          .bind(ctx.identity.uid, current.id, account, box)
          .run()
        cancelled = instant.meta.changes > 0
      }
      if (!cancelled) {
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
      }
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
    newArchiveId = crypto.randomUUID()
    try {
      const queued = await db
        .prepare(
          `
      INSERT INTO box_archives (id, account_id, box_id, order_id, requested_by, requested_at, start_after)
      SELECT ?1, o.account_id, r.box_id, o.id, ?2, ?3, ?6
        FROM runner_orders r JOIN checkout_orders o ON o.id = r.order_id
       WHERE r.box_id = ?4 AND o.account_id = ?5 AND r.state = 'built'
         AND o.paid_at IS NOT NULL AND o.sku = 'team-server'
         AND NOT EXISTS (SELECT 1 FROM box_removals WHERE box_id = r.box_id)
         AND NOT EXISTS (SELECT 1 FROM box_resizes WHERE box_id = r.box_id AND state <> 'resized')
      ON CONFLICT DO NOTHING
    `
        )
        .bind(
          newArchiveId,
          ctx.identity.uid,
          now,
          box,
          account,
          now + ARCHIVE_UNDO_MS
        )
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
  await audit(ctx, account, `box.${verb}`, box)
  return json(
    {
      status:
        verb === 'cancel-archive'
          ? cancelled
            ? 'available'
            : 'archive-cancelling'
          : verb === 'archive'
            ? 'archiving'
            : 'unarchiving',
      ...(newArchiveId
        ? { archiveId: newArchiveId, archiveStartsAt: now + ARCHIVE_UNDO_MS }
        : {}),
    },
    202
  )
}
