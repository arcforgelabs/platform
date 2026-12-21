import type { ConsoleDb } from '../db'
import type { PublicationStore } from './publication'

type Operation = Parameters<PublicationStore['lookup']>[0]

function key({ change: c }: Operation) {
  return [c.accountId, c.actorId, c.operationId]
}

function canonical({ change: c, name }: Operation) {
  const t = c.target
  return JSON.stringify([
    'agent.name',
    t.computerId,
    t.gatewayId,
    t.generation,
    t.agentId,
    t.upstreamAgentId,
    c.expectedRevision,
    c.grantRevision,
    c.healthRevision,
    c.expiresAt,
    name,
  ])
}

// Access integrates the paired schema and row policies before this is wired.
// Only call with the current account-scoped database after authorization.
export function publicationStore(db: ConsoleDb): PublicationStore {
  const lookup = async (op: Operation, missing: 'conflict' | null = null) => {
    const row = await db
      .prepare(
        'SELECT payload, receipt, stage FROM customize_operations WHERE account_id = ? AND actor_id = ? AND operation_id = ?'
      )
      .bind(...key(op))
      .first<{ payload: string; receipt: string | null; stage: string }>()
    if (!row) return missing
    if (
      row.stage === 'cancelled' ||
      row.stage === 'superseded' ||
      row.payload !== canonical(op)
    )
      return 'conflict' as const
    return row.receipt
      ? (JSON.parse(row.receipt) as Exclude<
          Awaited<ReturnType<PublicationStore['lookup']>>,
          string | null
        >)
      : null
  }
  return {
    lookup,
    async transition(op, stage) {
      const { computerId, gatewayId, generation, agentId } = op.change.target
      const statement =
        stage === 'enqueue'
          ? db
              .prepare(
                "INSERT INTO customize_operations (account_id, actor_id, operation_id, computer_id, gateway_id, generation, agent_id, payload, stage) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'queued') ON CONFLICT DO NOTHING"
              )
              .bind(
                ...key(op),
                computerId,
                gatewayId,
                generation,
                agentId,
                canonical(op)
              )
          : db
              .prepare(
                'UPDATE customize_operations SET stage = ? WHERE account_id = ? AND actor_id = ? AND operation_id = ? AND payload = ? AND stage = ?'
              )
              .bind(
                stage === 'claim' ? 'claimed' : 'dispatched',
                ...key(op),
                canonical(op),
                stage === 'claim' ? 'queued' : 'claimed'
              )
      const result = await statement.run()
      if (result.meta.changes === 1) return 'accepted'
      return (await lookup(op, 'conflict')) ?? 'pending'
    },
    async confirm(op, result) {
      const updated = await db
        .prepare(
          "UPDATE customize_operations SET stage = 'applied', receipt = ? WHERE account_id = ? AND actor_id = ? AND operation_id = ? AND payload = ? AND stage = 'dispatched'"
        )
        .bind(JSON.stringify(result), ...key(op), canonical(op))
        .run()
      if (updated.meta.changes === 1) return result
      const existing = await lookup(op)
      if (!existing || existing === 'conflict')
        throw new Error('Unconfirmed Customize operation')
      return existing
    },
  }
}

// Service-side reconciliation only. The transport verifies the terminal
// result against this exact operation and obtains a fresh, authenticated
// profile before supplying evidence. Never free an uncertain dispatch on
// timeout alone. This function cannot dispatch or return a customer receipt.
export async function reconcileExpired(
  db: ConsoleDb,
  op: Operation,
  now: number,
  evidence?: {
    accountId: string
    actorId: string
    operationId: string
    target: Operation['change']['target']
    outcome: { status: 'not_applied' } | { status: 'applied'; revision: string }
    completedAt: number
    observedAt: number
    revision: string
    name: string
  }
) {
  const c = op.change
  if (
    !Number.isSafeInteger(now) ||
    !Number.isSafeInteger(c.expiresAt) ||
    now < c.expiresAt
  )
    return false
  const cancelled = await db
    .prepare(
      "UPDATE customize_operations SET stage = 'cancelled' WHERE account_id = ? AND actor_id = ? AND operation_id = ? AND payload = ? AND stage IN ('queued','claimed')"
    )
    .bind(...key(op), canonical(op))
    .run()
  if (cancelled.meta.changes === 1) return true
  if (!evidence) return false
  const { target: t, observedAt, completedAt, outcome } = evidence
  if (
    evidence.accountId !== c.accountId ||
    evidence.actorId !== c.actorId ||
    evidence.operationId !== c.operationId ||
    t.scope !== 'agent' ||
    t.computerId !== c.target.computerId ||
    t.gatewayId !== c.target.gatewayId ||
    t.generation !== c.target.generation ||
    t.agentId !== c.target.agentId ||
    t.upstreamAgentId !== c.target.upstreamAgentId ||
    !Number.isSafeInteger(completedAt) ||
    completedAt < 0 ||
    !Number.isSafeInteger(observedAt) ||
    observedAt < completedAt ||
    observedAt < c.expiresAt ||
    observedAt > now ||
    now - observedAt >= 180000 ||
    !evidence.revision
  )
    return false
  const superseded =
    outcome.status === 'applied' &&
    !!outcome.revision &&
    outcome.revision !== c.expectedRevision &&
    outcome.revision !== evidence.revision &&
    observedAt > completedAt
  if (outcome.status === 'not_applied' || superseded) {
    const released = await db
      .prepare(
        "UPDATE customize_operations SET stage = ? WHERE account_id = ? AND actor_id = ? AND operation_id = ? AND payload = ? AND stage = 'dispatched'"
      )
      .bind(superseded ? 'superseded' : 'cancelled', ...key(op), canonical(op))
      .run()
    return released.meta.changes === 1
  }
  if (
    outcome.status !== 'applied' ||
    outcome.revision !== evidence.revision ||
    evidence.revision === c.expectedRevision ||
    evidence.name !== op.name
  )
    return false
  await publicationStore(db).confirm(op, {
    version: 1,
    accountId: c.accountId,
    operationId: c.operationId,
    target: c.target,
    appliedRevision: evidence.revision,
    verifiedAt: now,
  })
  return true
}
