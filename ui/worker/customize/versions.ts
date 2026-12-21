import type { ConsoleDb } from '../db'
import { readCustomize, type CustomizeContext } from './inventory'
import { previewTemplate, contentDigest, ref } from './templates'

type Target = Parameters<typeof readCustomize>[1]
// Keep the actor and full target in every query, even on the scoped DB.
// Immutable versions retain the previous content. Restoring requires a
// new preview against the current target before any publication.
export async function saveVersion(
  db: ConsoleDb,
  ctx: CustomizeContext,
  target: Target,
  base: string,
  documentId: string,
  previous: number,
  source:
    | { kind: 'template'; mediaType: string; bytes: Uint8Array }
    | { kind: 'workshop'; notes: string }
) {
  if (
    !ref.test(documentId) ||
    !Number.isSafeInteger(previous) ||
    previous < 0 ||
    previous >= 2147483647
  )
    return { ok: false, code: 'invalid' } as const
  const view = readCustomize(ctx, target)
  if (!view.ok) return view
  if (!view.canDraftName || !view.profile)
    return { ok: false, code: 'denied' } as const
  if (base !== view.profile.revision)
    return {
      ok: false,
      code: 'conflict',
      currentRevision: view.profile.revision,
    } as const
  let content: string
  if (source.kind === 'template') {
    const plan = await previewTemplate(
      ctx,
      target,
      base,
      source.mediaType,
      source.bytes
    )
    if (!plan.ok) return plan
    content = plan.content
  } else {
    if (
      source.kind !== 'workshop' ||
      typeof source.notes !== 'string' ||
      !source.notes.trim() ||
      source.notes.length > 8192
    )
      return { ok: false, code: 'invalid' } as const
    content = source.notes
  }
  const digest = await contentDigest(content)
  const t = view.target
  const { key, filter } = versionScope(ctx, t, source.kind, documentId)
  await db
    .prepare(
      'INSERT INTO customize_versions (account_id,actor_id,computer_id,gateway_id,generation,agent_id,upstream_agent_id,kind,document_id,version,profile_revision,digest,content,created_at) SELECT ?,?,?,?,?,?,?,?,?,?,?,?,?,? WHERE (SELECT COALESCE(MAX(version),0) FROM customize_versions WHERE ' +
        filter +
        ') = ? ON CONFLICT DO NOTHING'
    )
    .bind(
      ...key,
      previous + 1,
      base,
      digest,
      content,
      ctx.now,
      ...key,
      previous
    )
    .run()
  const stored = await db
    .prepare(
      'SELECT version FROM customize_versions WHERE ' +
        filter +
        ' AND profile_revision = ? AND digest = ?'
    )
    .bind(...key, base, digest)
    .first<{ version: number }>()
  return stored
    ? ({ ok: true, version: stored.version, digest } as const)
    : ({ ok: false, code: 'conflict' } as const)
}

function versionScope(
  ctx: CustomizeContext,
  t: Target,
  kind: 'template' | 'workshop',
  documentId: string
) {
  const key = [
    ctx.accountId,
    ctx.actorId,
    t.computerId,
    t.gatewayId,
    t.generation,
    t.agentId,
    t.upstreamAgentId,
    kind,
    documentId,
  ]
  const filter =
    'account_id = ? AND actor_id = ? AND computer_id = ? AND gateway_id = ? AND generation = ? AND agent_id = ? AND upstream_agent_id = ? AND kind = ? AND document_id = ?'
  return { key, filter }
}
export async function restoreDraft(
  db: ConsoleDb,
  ctx: CustomizeContext,
  target: Target,
  kind: 'template' | 'workshop',
  documentId: string,
  version: number
) {
  const view = readCustomize(ctx, target)
  if (!view.ok) return view
  if (!view.canDraftName || !view.profile)
    return { ok: false, code: 'denied' } as const
  if (
    !Number.isSafeInteger(version) ||
    version < 1 ||
    !ref.test(documentId) ||
    !['template', 'workshop'].includes(kind)
  )
    return { ok: false, code: 'invalid' } as const
  const { key, filter } = versionScope(ctx, view.target, kind, documentId)
  const row = await db
    .prepare(
      'SELECT digest, content FROM customize_versions WHERE ' +
        filter +
        ' AND version = ?'
    )
    .bind(...key, version)
    .first<{ digest: string; content: string }>()
  if (!row || (await contentDigest(row.content)) !== row.digest)
    return { ok: false, code: 'not_found' } as const
  if (kind === 'workshop')
    return { ok: true, notes: row.content, version } as const
  return previewTemplate(
    ctx,
    target,
    view.profile.revision,
    'application/json',
    new TextEncoder().encode(row.content)
  )
}
