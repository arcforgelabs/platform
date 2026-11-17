// Box backups (platform#1052, docs/plans/agent-backup-import.md).
//
//   GET    /api/backups                       the boxes the person manages
//   POST   /api/backups/:box          {on}    turn the schedule on or off
//   POST   /api/backups/:box/now              back up now
//   POST   /api/backups/:box/restore          501 in V0: Arc Forge support
//                                             restores (V0.5); automatic in V1
//   DELETE /api/backups/:box[/:point]         501 in V0: stock OpenClaw has
//                                             no delete; retention prunes
//   POST   /api/claws/:box/export             a fresh plain archive
//   GET    /api/claws/:box/export/:request    download that archive
//   POST   /api/claws/:box/update             stock `openclaw update` on the
//                                             box, then its settings again
//
// The console only records the ask (migrations/0010_box_backups.sql). The
// gateway's backup runner pulls it (runner.ts) and runs the stock OpenClaw
// backup command on the box. Box keys stay on the box: an archive holds
// agent data only (platform#1452). An update is a box job of the same kind
// (migrations/0011_box_update_jobs.sql), so it never races a backup. Owners
// and Admins of the box's account may do this; a User may not.
import { audit } from '../audit'
import { authorize, HttpError } from '../authz'
import { parseClaws, type ClawRecord } from '../claws'
import { json, type Route, type RouteContext } from './context'

const BOX = '([bc][0-9a-hjkmnp-tv-z]{5})'
// A stock offsite key: UTC time, eight hex characters (docs/cli/backup.md).
export const POINT_KEY = /^\d{8}T\d{6}Z-[0-9a-f]{8}\.tar\.gz$/
const POINT = '(\\d{8}T\\d{6}Z-[0-9a-f]{8}\\.tar\\.gz)'
const UUID =
  '([0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})'
const LIST = /^\/api\/backups$/
const SCHEDULE = new RegExp(`^/api/backups/${BOX}$`)
const NOW = new RegExp(`^/api/backups/${BOX}/now$`)
const RESTORE = new RegExp(`^/api/backups/${BOX}/restore$`)
const ONE = new RegExp(`^/api/backups/${BOX}/${POINT}$`)
const EXPORT = new RegExp(`^/api/claws/${BOX}/export$`)
const DOWNLOAD = new RegExp(`^/api/claws/${BOX}/export/${UUID}$`)
const UPDATE = new RegExp(`^/api/claws/${BOX}/update$`)
// A download link works for one day after the archive is made.
export const EXPORT_LIFE_MS = 24 * 60 * 60 * 1000

export type Kind =
  'on' | 'off' | 'now' | 'restore' | 'delete' | 'export' | 'update'
type Point = { id: string; at: string; kind: string }

class BadRequest extends Error {}

async function body(request: Request): Promise<Record<string, unknown>> {
  let value: unknown
  try {
    value = await request.json()
  } catch {
    value = null
  }
  if (typeof value !== 'object' || value === null || Array.isArray(value))
    throw new BadRequest('send a JSON object')
  return value as Record<string, unknown>
}

function only(value: Record<string, unknown>, keys: string[]) {
  if (Object.keys(value).some((k) => !keys.includes(k)))
    throw new BadRequest('unknown field')
}

// The box and its account, if the person is an Owner or Admin there. An
// unknown box, or a box of an account the person is not in, is 404.
async function managedBox(
  ctx: RouteContext,
  boxId: string
): Promise<ClawRecord> {
  const record = parseClaws(await ctx.claws.get('claws')).find(
    (r) => r.name === boxId && r.account
  )
  if (!record || !ctx.dir) throw new HttpError(404, 'not found')
  await authorize(
    ctx.dir,
    ctx.identity,
    record.account!,
    'boxes.backups.manage'
  )
  return record
}

async function openRequest(db: D1Database, boxId: string) {
  return db
    .prepare(
      `SELECT id, kind, state FROM backup_requests
        WHERE box_id = ? AND state IN ('queued', 'running') LIMIT 1`
    )
    .bind(boxId)
    .first<{ id: string; kind: string; state: string }>()
}

async function ask(
  ctx: RouteContext,
  db: D1Database,
  record: ClawRecord,
  kind: Kind,
  point: string | null = null
): Promise<Response> {
  // One job at a time on a box: a restore must not race a backup.
  const open = await openRequest(db, record.name)
  if (open)
    return json(
      {
        error:
          'Another job (a backup or an update) is still running on this box. Try again when it ends.',
      },
      409
    )
  const id = crypto.randomUUID()
  const now = Date.now()
  await db
    .prepare(
      `INSERT INTO backup_requests
         (id, account_id, box_id, kind, point, state, requested_by, requested_at, updated_at)
       VALUES (?, ?, ?, ?, ?, 'queued', ?, ?, ?)`
    )
    .bind(
      id,
      record.account,
      record.name,
      kind,
      point,
      ctx.identity.uid ?? '',
      now,
      now
    )
    .run()
  await audit(
    ctx,
    record.account!,
    kind === 'update' ? 'box.update' : `backup.${kind}`,
    point ? `${record.name}/${point}` : record.name
  )
  return json({ request: id, state: 'queued' }, 202)
}

function points(text: string | null | undefined): Point[] {
  if (!text) return []
  try {
    const list = JSON.parse(text)
    return Array.isArray(list) ? (list as Point[]) : []
  } catch {
    return []
  }
}

async function list(ctx: RouteContext, db: D1Database): Promise<Response> {
  if (!ctx.dir || !ctx.identity.uid) return json({ error: 'not found' }, 404)
  const managed = new Set(
    (await ctx.dir.accountsOf(ctx.identity.uid))
      .filter((a) => a.role === 'owner' || a.role === 'admin')
      .map((a) => a.id)
  )
  const boxes = parseClaws(await ctx.claws.get('claws'))
    .filter((r) => r.account && managed.has(r.account))
    .sort((a, b) => (a.label || a.name).localeCompare(b.label || b.name))
  const out = []
  for (const r of boxes) {
    const seen = await db
      .prepare('SELECT state, points FROM box_backups WHERE box_id = ?')
      .bind(r.name)
      .first<{ state: 'on' | 'off'; points: string }>()
    const recent = await db
      .prepare(
        `SELECT id, kind, point, state, updated_at, object FROM backup_requests
          WHERE box_id = ? ORDER BY requested_at DESC LIMIT 20`
      )
      .bind(r.name)
      .all<{
        id: string
        kind: Kind
        point: string | null
        state: string
        updated_at: number
        object: string | null
      }>()
    const rows = recent.results
    const open = rows.find((q) => q.state === 'queued' || q.state === 'running')
    const restore = rows.find((q) => q.kind === 'restore')
    const exported = rows.find((q) => q.kind === 'export')
    const updated = rows.find((q) => q.kind === 'update')
    out.push({
      claw: r.name,
      label: r.label || r.name,
      // Every plan has backups, on by default (Samuel, 11 November 2026).
      state: seen?.state ?? 'on',
      every: '6 h',
      keeps: '7 daily, 4 weekly, 12 monthly',
      points: points(seen?.points),
      ...(open ? { job: { kind: open.kind, state: open.state } } : {}),
      ...(restore && restore.point
        ? {
            restore: {
              state:
                restore.state === 'done'
                  ? 'done'
                  : restore.state === 'failed'
                    ? 'failed'
                    : 'running',
              point: restore.point,
              at: new Date(restore.updated_at).toISOString(),
            },
          }
        : {}),
      ...(exported
        ? {
            export: {
              id: exported.id,
              state:
                exported.state === 'done' &&
                Date.now() - exported.updated_at > EXPORT_LIFE_MS
                  ? 'expired'
                  : exported.state,
              at: new Date(exported.updated_at).toISOString(),
            },
          }
        : {}),
      ...(updated
        ? {
            update: {
              state: updated.state,
              at: new Date(updated.updated_at).toISOString(),
            },
          }
        : {}),
    })
  }
  return json(out)
}

async function download(
  ctx: RouteContext,
  db: D1Database,
  record: ClawRecord,
  requestId: string
): Promise<Response> {
  const row = await db
    .prepare(
      `SELECT state, updated_at, object FROM backup_requests
        WHERE id = ? AND box_id = ? AND kind = 'export'`
    )
    .bind(requestId, record.name)
    .first<{ state: string; updated_at: number; object: string | null }>()
  if (
    !row ||
    row.state !== 'done' ||
    !row.object ||
    Date.now() - row.updated_at > EXPORT_LIFE_MS ||
    !ctx.exports
  )
    throw new HttpError(404, 'not found')
  const file = await ctx.exports.get(row.object)
  if (!file) throw new HttpError(404, 'not found')
  await audit(
    ctx,
    record.account!,
    'backup.download',
    `${record.name}/${requestId}`
  )
  return new Response(file.body, {
    headers: {
      'content-type': 'application/gzip',
      'content-disposition': `attachment; filename="${record.name}-openclaw-backup.tar.gz"`,
      'cache-control': 'no-store',
      'x-content-type-options': 'nosniff',
    },
  })
}

// Stock OpenClaw has no command that deletes one offsite backup; retention
// removes old ones after each backup. V0 says so instead of pretending.
const notYet = () =>
  json(
    {
      error:
        'Deleting backups is not available yet. Old backups are removed on schedule: 7 daily, 4 weekly, 12 monthly.',
    },
    501
  )

export const handleBackups: Route = async (request, ctx) => {
  const path = ctx.url.pathname
  const m = {
    list: LIST.exec(path),
    schedule: SCHEDULE.exec(path),
    now: NOW.exec(path),
    restore: RESTORE.exec(path),
    one: ONE.exec(path),
    exp: EXPORT.exec(path),
    dl: DOWNLOAD.exec(path),
    update: UPDATE.exec(path),
  }
  if (!Object.values(m).some(Boolean)) return null
  // Fail closed until the order database and the Keycloak bindings exist.
  if (!ctx.db || !ctx.dir) return json({ error: 'not connected' }, 404)
  const db = ctx.db
  const method = request.method
  try {
    if (m.list) {
      if (method !== 'GET') return json({ error: 'method not allowed' }, 405)
      return await list(ctx, db)
    }
    if (m.dl) {
      if (method !== 'GET') return json({ error: 'method not allowed' }, 405)
      return await download(ctx, db, await managedBox(ctx, m.dl[1]), m.dl[2])
    }
    if (m.schedule) {
      const record = await managedBox(ctx, m.schedule[1])
      if (method === 'DELETE') return notYet()
      if (method !== 'POST') return json({ error: 'method not allowed' }, 405)
      const value = await body(request)
      only(value, ['on'])
      if (typeof value.on !== 'boolean')
        throw new BadRequest('send {"on": true | false}')
      return await ask(ctx, db, record, value.on ? 'on' : 'off')
    }
    if (m.one) {
      if (method !== 'DELETE') return json({ error: 'method not allowed' }, 405)
      await managedBox(ctx, m.one[1])
      return notYet()
    }
    if (method !== 'POST') return json({ error: 'method not allowed' }, 405)
    if (m.now) return await ask(ctx, db, await managedBox(ctx, m.now[1]), 'now')
    if (m.exp)
      return await ask(ctx, db, await managedBox(ctx, m.exp[1]), 'export')
    if (m.update)
      return await ask(ctx, db, await managedBox(ctx, m.update[1]), 'update')
    // Restore (Samuel, 17 November 2026): not in V0. Arc Forge support
    // restores by hand in V0.5, through tested support lanes; automatic
    // restore is V1. The route stays, so the answer is clear.
    await managedBox(ctx, m.restore![1])
    return json(
      {
        error:
          'Restore is not in the console yet. Contact Arc Forge support and name the backup time; we restore it for you.',
      },
      501
    )
  } catch (e) {
    if (e instanceof BadRequest) return json({ error: e.message }, 400)
    throw e
  }
}
