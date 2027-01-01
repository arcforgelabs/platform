import type { Pool } from '../db'
import { gatewayTransaction } from '../pg/operations'
import type { AttendedTarget } from '../support-grants'
import { persistentAttendedGateway } from './attended'

type Target = AttendedTarget & { computerId: string }
type Enrollment = Omit<Target, 'job'>
type Pending = {
  target: Target
  reason: string
  createdAt: number
  until: string
}

function requireValid(condition: boolean): asserts condition {
  if (!condition) throw new Error('support request unavailable')
}

function uuid(value: string) {
  return (
    typeof value === 'string' &&
    /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(value) &&
    value !== '00000000-0000-0000-0000-000000000000'
  )
}

function cleanReason(value: string) {
  return (
    typeof value === 'string' &&
    value.length > 0 &&
    value.length <= 500 &&
    value === value.trim() &&
    !/[\p{Cc}\p{Zl}\p{Zp}]/u.test(value)
  )
}

// Private backend only. Rebuild this scope from authenticated Staff identity
// and the trusted current enrollment on every request. Never accept it from
// the browser. The transaction must use the uncached system pool.
export function attendedIntents(system: Pool, scope: Enrollment) {
  const { account, box, computerId, instance, boot, staff, level } = scope
  requireValid(
    typeof account === 'string' &&
      /^c[0-9a-hjkmnp-tv-z]{5}$/.test(account) &&
      typeof box === 'string' &&
      /^[bc][0-9a-hjkmnp-tv-z]{5}$/.test(box) &&
      [computerId, instance, boot, staff].every(uuid) &&
      (level === 'box.root' || level === 'box.shell')
  )
  const transaction = gatewayTransaction(system, account)
  const key = (kind: string, id: string) => JSON.stringify([kind, account, id])
  const target = (job: string): Target => ({
    account,
    box,
    computerId,
    instance,
    boot,
    staff,
    level,
    job,
  })

  // Only the server chooses the job and time. This creates no permission,
  // claim or reservation. A failed request must not be submitted again.
  async function create(reason: string) {
    requireValid(cleanReason(reason))
    const job = crypto.randomUUID()
    return transaction(async (tx) => {
      for (const kind of ['attended-intent', 'attended-attempt', 'attended'])
        requireValid((await tx.get(key(kind, job))) === undefined)
      const createdAt = Date.now()
      const record: Pending = {
        target: target(job),
        reason,
        createdAt,
        until: new Date(createdAt + 7_200_000).toISOString(),
      }
      await tx.put(key('attended-intent', job), record)
      return job
    })
  }

  // The existing gateway owns atomic single-use consumption. Reading the
  // original intent cannot extend either deadline or restart a closed job.
  async function pending(job: string): Promise<Pending | null> {
    if (!uuid(job)) return null
    return transaction(async (tx) => {
      const saved = await tx.get<Pending>(key('attended-intent', job))
      if (!saved || !saved.target) return null
      const expected = target(job)
      for (const field of Object.keys(expected) as (keyof Target)[])
        if (expected[field] !== saved.target[field]) return null
      const { createdAt, until, reason } = saved
      const now = Date.now()
      if (
        !Number.isSafeInteger(createdAt) ||
        createdAt > now ||
        now - createdAt >= 300_000 ||
        !cleanReason(reason) ||
        until !== new Date(createdAt + 7_200_000).toISOString()
      )
        return null
      return { target: expected, createdAt, until, reason }
    })
  }

  return { create, pending }
}

// Reconstruct for each request with current private bindings. Keep closure
// on the original gateway even when the enrollment no longer matches.
export function attendedRequest<T>(
  system: Pool,
  scope: Enrollment,
  adapters: Pick<
    Parameters<typeof persistentAttendedGateway<T>>[1],
    'request' | 'approved' | 'host'
  >
) {
  const { create, pending } = attendedIntents(system, scope)
  const { open } = persistentAttendedGateway(system, {
    ...adapters,
    account: scope.account,
    staff: scope.staff,
    pending,
  })
  return { create, open }
}
