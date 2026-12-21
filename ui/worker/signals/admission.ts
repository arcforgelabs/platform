import { decideConnectorHealth } from '../connector/health-decision'

type Input = Parameters<typeof decideConnectorHealth>[0]
type Change = Pick<Input, 'version' | 'accountId' | 'target'> & {
  actorId: string
  operationId: string
  grantRevision: string
  healthRevision: string
  expectedRevision: string
  expiresAt: number
}
type Snapshot = Input & {
  access: Input['access'] & { actorId: string; grantRevision: string }
  revision: string
  // Current, independently checked inventory and recovery confirmation.
  verifiedUntil: number
  maintenanceClear: boolean
}
type Stage = 'enqueue' | 'claim' | 'apply'

// The action owner must read and perform the operation inside the same
// authoritative transaction, respecting the returned deadline. A split
// store without an atomic fence cannot supply this interface.
export type WriteFence = {
  transaction<T>(
    stage: Stage,
    change: Change,
    check: (current: Snapshot | null) => T
  ): Promise<T>
}

// The fence owner calls this before its guarded mutation at each stage.
// A previous stage's result is never an input.
export async function checkWrite(
  fence: WriteFence | null,
  stage: Stage,
  change: Change
) {
  const deny = (
    code:
      | 'unavailable'
      | 'not_found'
      | 'expired'
      | 'conflict'
      | 'denied'
      | 'TARGET_READ_ONLY'
  ) => ({ ok: false as const, code })
  if (!fence) return deny('unavailable')
  try {
    return await fence.transaction(stage, change, (current) => {
      if (
        !current ||
        current.accountId !== change.accountId ||
        current.access.actorId !== change.actorId
      )
        return deny('not_found')
      const { target: t, access, now } = current
      const c = change.target
      if (
        change.version !== 1 ||
        !change.operationId ||
        !change.actorId ||
        !change.grantRevision ||
        !change.expectedRevision
      )
        return deny('denied')
      if (
        t.computerId !== c.computerId ||
        t.gatewayId !== c.gatewayId ||
        t.scope !== c.scope ||
        (t.scope === 'agent' &&
          (c.scope !== 'agent' ||
            t.agentId !== c.agentId ||
            t.upstreamAgentId !== c.upstreamAgentId))
      )
        return deny('not_found')
      if (
        t.generation !== c.generation ||
        current.revision !== change.expectedRevision ||
        access.grantRevision !== change.grantRevision
      )
        return deny('conflict')
      if (
        !Number.isSafeInteger(change.expiresAt) ||
        !Number.isSafeInteger(current.verifiedUntil) ||
        now >=
          Math.min(change.expiresAt, current.verifiedUntil, access.expiresAt)
      )
        return deny('expired')
      const edit = t.scope === 'agent' ? 'agent.edit' : 'gateway.edit'
      if (!access.capabilities.includes(edit)) return deny('denied')
      // A missing stream cannot silently turn a shadow result into permission.
      if (current.maintenanceClear !== true) return deny('TARGET_READ_ONLY')
      const present = (source: 'runtime' | 'probe') =>
        current.evidence.some(
          (s) =>
            s.version === 1 &&
            s.accountId === current.accountId &&
            s.source === source &&
            s.target.computerId === t.computerId &&
            s.target.gatewayId === t.gatewayId &&
            s.target.generation === t.generation &&
            (source === 'probe'
              ? s.target.scope === 'gateway'
              : s.target.scope === 'agent' &&
                t.scope === 'agent' &&
                s.target.agentId === t.agentId &&
                s.target.upstreamAgentId === t.upstreamAgentId)
        )
      if (!present('probe') || (t.scope === 'agent' && !present('runtime')))
        return deny('TARGET_READ_ONLY')
      const health = decideConnectorHealth(current)
      if (!health.allowedActions.includes(edit))
        return { ...deny('TARGET_READ_ONLY'), reason: health.reason }
      if (health.healthRevision !== change.healthRevision)
        return deny('conflict')
      return {
        ok: true as const,
        expiresAt: Math.min(
          change.expiresAt,
          current.verifiedUntil,
          health.expiresAt
        ),
      }
    })
  } catch {
    return deny('unavailable')
  }
}
