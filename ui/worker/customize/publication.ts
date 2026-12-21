import { decideConnectorHealth } from '../connector/health-decision'
import { checkWrite, type WriteFence } from '../signals/admission'
import {
  draftAgentName,
  readCustomize,
  type CustomizeContext,
} from './inventory'

type Draft = Extract<ReturnType<typeof draftAgentName>, { ok: true }>['draft']
type Change = Omit<Draft, 'patch'> & {
  operationId: string
  healthRevision: string
  expiresAt: number
}
type Evidence = Parameters<typeof decideConnectorHealth>[0]['evidence']
type Applied = Pick<
  Change,
  'version' | 'accountId' | 'operationId' | 'target'
> & { appliedRevision: string; verifiedAt: number }
type Operation = { change: Change; name: string }
type State = {
  ctx: CustomizeContext
  evidence: Evidence
  signalsEnabled: boolean
  exactAgentRename: boolean
}

// Persist the full canonical operation under (account,actor,operationId).
// Each transition must compare the stored operation AND the prior stage
// atomically. A lost dispatch result stays uncertain until reconciled.
export type PublicationStore = {
  lookup: (op: Operation) => Promise<'conflict' | Applied | null>
  transition: (
    op: Operation,
    stage: 'enqueue' | 'claim' | 'dispatch'
  ) => Promise<'accepted' | 'pending' | 'conflict' | Applied>
  confirm: (op: Operation, result: Applied) => Promise<Applied>
}

function authorize(state: State, op: Operation) {
  const { ctx, evidence } = state
  const { change: c } = op
  const view = readCustomize(ctx, c.target)
  if (!view.ok) return view.code
  if (
    !ctx.access ||
    ctx.actorId !== c.actorId ||
    ctx.accountId !== c.accountId ||
    c.version !== 1
  )
    return 'not_found'
  if (!Number.isSafeInteger(c.expiresAt) || c.expiresAt <= ctx.now)
    return 'expired'
  if (
    !state.exactAgentRename ||
    !ctx.access.capabilities.includes('agent.edit') ||
    !c.grantRevision ||
    ctx.access.grantRevision !== c.grantRevision
  )
    return 'denied'
  // This is an early read/replay lock. Only checkWrite may compare the
  // composite revision inside the transaction. A fresh read-back can have
  // newer health evidence than the operation it confirms.
  const decision = decideConnectorHealth({
    version: 1,
    accountId: ctx.accountId,
    enabled: state.signalsEnabled,
    now: ctx.now,
    target: view.target,
    access: ctx.access,
    evidence,
  })
  if (
    !decision.allowedActions.includes('agent.edit') ||
    !c.healthRevision ||
    c.expiresAt > decision.expiresAt
  )
    return 'denied'
  return null
}

// The transaction owner must hold the same snapshot and locks through
// commit, reject expired deadlines at commit and discard all writes on error.
// An external connector must also fence the actual compare-and-set on box.
export type RenameTransaction = {
  run<T>(
    execute: (scope: {
      store: PublicationStore
      fence: WriteFence
      limit: (expiresAt: number) => void
    }) => Promise<T>
  ): Promise<T>
}

// Internal only. approved must come from the server's immutable, explicitly
// confirmed preview. The connector independently checks at execution.
export async function advanceRename(
  state: State,
  approved: Draft,
  op: Operation,
  stage: 'enqueue' | 'claim' | 'dispatch',
  transaction: RenameTransaction | null
) {
  if (!transaction) return { ok: false, code: 'unavailable' } as const
  return transaction.run(async ({ store, fence, limit }) => {
    const error = authorize(state, op)
    if (error) return { ok: false, code: error } as const
    const { change: c, name } = op
    const { ctx } = state
    const t = approved.target
    if (
      !c.operationId ||
      approved.version !== 1 ||
      approved.accountId !== c.accountId ||
      approved.actorId !== c.actorId ||
      approved.expectedRevision !== c.expectedRevision ||
      approved.grantRevision !== c.grantRevision ||
      t.scope !== c.target.scope ||
      t.computerId !== c.target.computerId ||
      t.gatewayId !== c.target.gatewayId ||
      t.generation !== c.target.generation ||
      t.agentId !== c.target.agentId ||
      t.upstreamAgentId !== c.target.upstreamAgentId ||
      approved.patch['agent.name'] !== name
    )
      return { ok: false, code: 'conflict' } as const
    const replay = await store.lookup(op)
    if (replay === 'conflict') return { ok: false, code: 'conflict' } as const
    if (replay) return { ok: true, status: 'applied', result: replay } as const
    const draft = draftAgentName(ctx, { ...c, name })
    if (!draft.ok) return draft
    const admission = await checkWrite(
      fence,
      stage === 'dispatch' ? 'apply' : stage,
      c
    )
    if (!admission.ok) return admission
    limit(admission.expiresAt)
    const result = await store.transition(op, stage)
    if (result === 'conflict') return { ok: false, code: 'conflict' } as const
    if (typeof result === 'object')
      return { ok: true, status: 'applied', result } as const
    return {
      ok: true,
      status:
        result === 'accepted' && stage === 'dispatch' ? 'dispatch' : 'pending',
    } as const
  })
}

// A connector acknowledgement alone is never Applied. The receipt and a
// later verified profile must agree on operation, target, revision and name.
export async function confirmRename(
  state: State,
  op: Operation,
  receipt: { operationId: string; revision: string; completedAt: number },
  store: PublicationStore
) {
  const { ctx } = state
  const { change: c } = op
  const error = authorize(state, op)
  if (error) return { ok: false, code: error } as const
  const view = readCustomize(ctx, c.target)
  if (!view.ok) return view
  if (
    !view.profile ||
    view.profile.stale ||
    receipt.operationId !== c.operationId ||
    !Number.isSafeInteger(receipt.completedAt) ||
    receipt.completedAt < 0 ||
    view.profile.observedAt < receipt.completedAt ||
    receipt.revision === c.expectedRevision ||
    view.profile.revision !== receipt.revision ||
    view.profile.data.name !== op.name
  )
    return { ok: true, status: 'pending' } as const
  const result = await store.confirm(op, {
    version: 1,
    accountId: c.accountId,
    operationId: c.operationId,
    target: view.target,
    appliedRevision: view.profile.revision,
    verifiedAt: ctx.now,
  })
  return { ok: true, status: 'applied', result } as const
}
