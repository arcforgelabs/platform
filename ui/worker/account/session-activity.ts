import { ACCOUNT_ID } from '../access'
import { authorize } from '../authz'
import { json, type Route } from '../routes/context'
import type { Agent } from './contracts'
import { visible, type Scope } from './scope'

type Session = {
  accountId: string
  sessionId: string // Stable console ID, never an upstream key
  target: Agent & { scope: 'agent' }
  actor: { kind: 'member'; uid: string } | { kind: 'automation' | 'unknown' }
  lastActivity: number
  retainedUntil: number
  status: 'running' | 'completed' | 'failed' | 'unknown'
  currentUntil: number
}

// A bounded projection, one latest observation per console session after
// replay/deletion handling. null means no observation, not zero sessions.
type Source = {
  enabled: boolean
  read(
    account: string,
    uid: string,
    from: number,
    until: number
  ): Promise<{
    sessions: readonly Session[]
    observedAt: number
    // Explicit session permission for this viewer, independent of membership
    // administration. Unverified attribution must arrive as unknown.
    scopeFor(target: Session['target']): Scope | null
    canSeeMember(uid: string): boolean
  } | null>
}

const path = /^\/api\/accounts\/([a-z0-9]{6})\/session-activity$/
const day = 86400000
const pageSize = 50

// Only the position in this authorised result can resume a page. If it
// disappears, require a refresh rather than using an unscoped offset.
function cursor(key: string, row: { lastActivity: number; sessionId: string }) {
  const data = new TextEncoder().encode(
    JSON.stringify([key, row.lastActivity, row.sessionId])
  )

  return btoa(String.fromCharCode(...data))
    .replaceAll('+', '-')
    .replaceAll('/', '_')
    .replace(/=+$/, '')
}

// Register alongside the legacy account audit route only after the release
// owner supplies the projection. Never use audit rows as a session fallback.
export function sessionActivity(source: Source): Route {
  return async (request, ctx) => {
    const match = path.exec(ctx.url.pathname)
    if (!match) return null
    const account = match[1]
    if (!source.enabled || !ACCOUNT_ID.test(account) || !ctx.dir)
      return json({ error: 'not found' }, 404)
    await authorize(ctx.dir, ctx.identity, account, 'account.read')
    if (request.method !== 'GET')
      return json({ error: 'method not allowed' }, 405)
    const uid = ctx.identity.uid
    const params = ctx.url.searchParams
    const from = Number(params.get('from'))
    const until = Number(params.get('until'))
    const person = params.get('person')
    const agent = params.get('agent')
    const after = params.get('cursor')
    const current = params.get('current') ?? '0'
    if (
      !params.has('from') ||
      !Number.isSafeInteger(from) ||
      from < 0 ||
      !Number.isSafeInteger(until) ||
      until <= from ||
      until > 8640000000000000 ||
      until - from > 90 * day ||
      !['0', '1'].includes(current) ||
      (after !== null && !/^[\w-]{1,1024}$/.test(after))
    )
      return json({ error: 'invalid' }, 400)

    const snapshot = await source.read(account, uid, from, until)
    if (!snapshot) return json({ error: 'unavailable' }, 503)
    const now = Date.now()
    const sessions = []
    for (const row of snapshot.sessions) {
      if (
        !['member', 'automation', 'unknown'].includes(row.actor.kind) ||
        !['running', 'completed', 'failed', 'unknown'].includes(row.status) ||
        !row.sessionId ||
        row.sessionId.length > 128 ||
        row.accountId !== account ||
        row.target.scope !== 'agent' ||
        !Number.isSafeInteger(row.retainedUntil) ||
        row.retainedUntil <= now ||
        !Number.isSafeInteger(row.lastActivity) ||
        row.lastActivity > now ||
        row.lastActivity < from ||
        row.lastActivity >= until ||
        (agent !== null && row.target.agentId !== agent) ||
        !visible(snapshot.scopeFor(row.target), account, uid, row.target, now)
      )
        continue
      const memberId = row.actor.kind === 'member' ? row.actor.uid : null
      if (
        (memberId !== null && !snapshot.canSeeMember(memberId)) ||
        (person !== null && person !== memberId)
      )
        continue
      const status =
        row.status === 'running' &&
        (!Number.isSafeInteger(row.currentUntil) || row.currentUntil <= now)
          ? 'unknown'
          : row.status
      if (current === '1' && status !== 'running') continue
      // No producer text, subjects, upstream IDs, prompts or tool input.
      sessions.push({
        sessionId: row.sessionId,
        agentId: row.target.agentId,
        lastActivity: row.lastActivity,
        status,
        actor: row.actor.kind,
        memberId,
      })
    }
    sessions.sort(
      (a, b) =>
        b.lastActivity - a.lastActivity ||
        (a.sessionId < b.sessionId ? -1 : a.sessionId === b.sessionId ? 0 : 1)
    )
    const filters = JSON.stringify([
      account,
      uid,
      from,
      until,
      agent,
      person,
      current,
    ])
    const hash = await crypto.subtle.digest(
      'SHA-256',
      new TextEncoder().encode(filters)
    )
    const key = btoa(String.fromCharCode(...new Uint8Array(hash)))
    let start = 0
    if (after) {
      for (const row of sessions) {
        start++
        if (cursor(key, row) === after) break
      }
      if (start >= sessions.length) return json({ error: 'conflict' }, 409)
    }
    const counts: Record<string, number> = {}
    const present = new Set<string>()
    for (const row of sessions) {
      const date = new Date(row.lastActivity).toISOString().slice(0, 10)
      counts[date] = (counts[date] ?? 0) + 1
      if (row.status === 'running' && row.memberId) present.add(row.memberId)
    }
    const rows = sessions.slice(start, start + pageSize)
    const nextCursor =
      start + pageSize < sessions.length
        ? cursor(key, rows[rows.length - 1])
        : null
    return json({
      sessions: rows,
      total: sessions.length,
      counts,
      present: [...present],
      nextCursor,
      observedAt: snapshot.observedAt,
    })
  }
}
