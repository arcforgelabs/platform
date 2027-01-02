// Trusted service boundary. The public API accepts a job ID only. Deployment
// adapters authenticate the operator, job issuer and host independently.
import type { Pool } from '../db'
import { gatewayTransaction } from '../pg/operations'
import {
  attendedStatus,
  checkAttendedGrant,
  type AttendedObservation,
  type AttendedTarget,
  type Grant,
} from '../support-grants'
import { eligibleUntil, type StaffRequest } from './staff-request'
import type { gatewayRecords } from './storage'

type Tx = ReturnType<typeof gatewayRecords>
type Binding = AttendedTarget & { computerId: string }
type Approval = { target: Binding; grant: Grant }
type Intent = {
  target: Binding
  reason: string
  until: string
  createdAt: number
}
type Entry = Approval & {
  requestedAt: number
  dispatchedAt: number | null
  openedAt: number | null
  closeRequestedAt: number | null
  closedAt: number | null
}

const id = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/
const valid = (s: string) =>
  typeof s === 'string' &&
  id.test(s) &&
  s !== '00000000-0000-0000-0000-000000000000'
class SessionError extends Error {}

// Never forward provider, storage or transport errors to the operator.
function guarded<R>(operation: (job: string) => Promise<R>) {
  return async (job: string) => {
    try {
      return await operation(job)
    } catch (error) {
      if (error instanceof SessionError) throw error
      throw new SessionError('attended session unverified')
    }
  }
}

function requireMatch(ok: boolean): asserts ok {
  if (!ok) throw new SessionError('attended session refused')
}

function deadline(grant: Grant) {
  return Math.min(Date.parse(grant.until!), Date.parse(grant.at) + 7200000)
}

function validate({ target, grant }: Approval, now: number) {
  checkAttendedGrant(grant, target, now)
  requireMatch(
    [
      target.staff,
      target.job,
      target.instance,
      target.boot,
      target.computerId,
    ].every(valid) &&
      Number.isSafeInteger(now) &&
      now < deadline(grant)
  )
}

// Do not persist arbitrary issuer fields, tokens or connection handles.
function snapshot({ target, grant }: Approval): Approval {
  const { account, box, staff, job, level, instance, boot, computerId } = target
  return {
    target: { account, box, staff, job, level, instance, boot, computerId },
    grant: {
      lane: 'deep',
      source: 'self',
      level,
      role: 'support-deep',
      scope: { kind: 'box', account, box },
      holders: [staff],
      at: grant.at,
      until: grant.until,
      reason: grant.reason.trim(),
      approval: { kind: 'yubikey-job', job, approver: staff },
    },
  }
}

function same(a: Binding, b: Binding) {
  return (
    a.account === b.account &&
    a.box === b.box &&
    a.computerId === b.computerId &&
    a.instance === b.instance &&
    a.boot === b.boot &&
    a.staff === b.staff &&
    a.job === b.job &&
    a.level === b.level
  )
}

type HostReport = AttendedObservation & {
  computerId: string
  publishing: boolean
  sealed: boolean
  localState: 'running' | 'stopped'
}

function verifiedHost(
  target: Binding,
  report: HostReport | null,
  expectedState: 'running' | 'stopped'
) {
  return (
    !!report &&
    report.computerId === target.computerId &&
    report.publishing === (expectedState === 'running') &&
    report.sealed === (expectedState === 'stopped') &&
    report.localState === expectedState
  )
}

// The supervisor serializes each machine locally. claim checks the live
// reservation and consumes the exact lease once. seal permanently fences
// even a delayed start. attach must enforce the absolute deadline locally,
// including when this process or its network connection disappears.
export type Supervisor<T> = {
  exclusive<R>(run: () => Promise<R>): Promise<R>
  enrollment(): Promise<
    Pick<Binding, 'account' | 'box' | 'computerId' | 'instance' | 'boot'>
  >
  claim(job: string): Promise<Approval | null>
  attach(target: Binding, hardStop: number, admitBefore: number): Promise<T>
  seal(target: Binding): Promise<void>
  terminate(target: Binding): Promise<void>
  observe(target: Binding): Promise<HostReport | null>
}

export function customerSessionManager<T>(
  host: Supervisor<T>,
  clock = Date.now
) {
  async function enrolled(t: Binding) {
    const h = await host.enrollment()
    requireMatch(
      h.account === t.account &&
        h.box === t.box &&
        h.computerId === t.computerId &&
        h.instance === t.instance &&
        h.boot === t.boot
    )
  }
  // Both operations are scoped to the same job and must be idempotent.
  // Run inside the host lock even when the caller loses its connection.
  async function shutdown(target: Binding) {
    await enrolled(target)
    try {
      await host.seal(target)
    } finally {
      await host.terminate(target)
    }
  }
  return {
    start(request: Approval, openUntil: number, consume: () => Promise<void>) {
      return host.exclusive(async () => {
        const { target, grant } = request
        requireMatch(clock() < openUntil)
        validate(request, clock())
        await enrolled(target)
        requireMatch(clock() < openUntil)
        await consume()
        requireMatch(clock() < openUntil)
        const lease = await host.claim(target.job)
        requireMatch(lease !== null && same(lease.target, target))
        try {
          validate(lease, clock())
          requireMatch(
            lease.grant.at === grant.at &&
              lease.grant.until === grant.until &&
              lease.grant.reason.trim() === grant.reason.trim()
          )
          await enrolled(target)
          validate(request, clock())
          const attaching = clock()
          requireMatch(attaching < openUntil)
          const hardStop = deadline(grant)
          const terminal = await host.attach(
            target,
            hardStop,
            Math.min(openUntil, hardStop)
          )
          requireMatch(terminal != null)
          const report = await host.observe(target)
          requireMatch(
            report !== null &&
              verifiedHost(target, report, 'running') &&
              report.observedAt >= attaching
          )
          requireMatch(
            attendedStatus(
              grant,
              { ...target, closeRequestedAt: null },
              report,
              clock()
            ) === 'open'
          )
          requireMatch(clock() < Math.min(openUntil, hardStop))
          return terminal
        } catch {
          await shutdown(target)
          throw new SessionError('attended session did not open')
        }
      })
    },
    stop(target: Binding) {
      return host.exclusive(async () => {
        await shutdown(target)
        return host.observe(target)
      })
    },
    inspect(target: Binding) {
      return host.exclusive(async () => {
        await enrolled(target)
        return host.observe(target)
      })
    },
  }
}

type Services<T> = {
  // Bound to the authenticated operator and tenant by the service owner.
  account: string
  staff: string
  // Return only a fresh hardware-approved job with device policy satisfied.
  eligibility(job: string): Promise<number>
  approved(job: string): Promise<Approval | null>
  recordReservation?(tx: Tx, target: Binding): Promise<void>
  transaction<R>(run: (tx: Tx) => Promise<R>): Promise<R>
  host: ReturnType<typeof customerSessionManager<T>>
  clock?: () => number
}

export function attendedGateway<T>(s: Services<T>) {
  const now = s.clock ?? Date.now
  const key = (job: string) => JSON.stringify(['attended', s.account, job])
  // Same key and serializable store as gateway lifecycle operations.
  const lock = (t: Binding) =>
    JSON.stringify(['active', s.account, t.computerId])
  const owner = (job: string) => 'attended:' + job

  async function read(tx: Tx, job: string) {
    requireMatch(valid(job))
    const row = await tx.get<Entry>(key(job))
    requireMatch(
      !!row &&
        row.target.account === s.account &&
        row.target.staff === s.staff &&
        row.target.job === job
    )
    if (row.closedAt === null)
      requireMatch((await tx.get(lock(row.target))) === owner(job))
    return row
  }

  async function close(job: string) {
    const row = await s.transaction(async (tx) => {
      const current = await read(tx, job)
      if (current.closeRequestedAt === null) {
        current.closeRequestedAt = now()
        await tx.put(key(job), current)
      }
      return current
    })
    if (row.closedAt !== null) return 'closed'
    const { target, grant, closeRequestedAt } = row
    const report = await s.host.stop(target)
    return s.transaction(async (tx) => {
      const latest = await read(tx, job)
      if (latest.closedAt !== null) return 'closed'
      const at = now()
      requireMatch(
        same(latest.target, target) &&
          latest.closeRequestedAt === closeRequestedAt &&
          verifiedHost(target, report, 'stopped') &&
          attendedStatus(grant, { ...target, closeRequestedAt }, report, at) ===
            'closed'
      )
      await tx.put(key(job), { ...latest, closedAt: at })
      await tx.put(lock(target), null)
      return 'closed'
    })
  }

  async function open(job: string): Promise<T> {
    requireMatch(valid(job))
    // Eligibility is only an admission deadline. Never store it or let it
    // block a later close. The persistent entry point always supplies it.
    const openUntil = await s.eligibility(job)
    requireMatch(Number.isSafeInteger(openUntil) && now() < openUntil)
    const approved = await s.approved(job)
    requireMatch(
      !!approved &&
        approved.target.job === job &&
        approved.target.account === s.account &&
        approved.target.staff === s.staff
    )
    validate(approved, now())
    const request = snapshot(approved)
    const { target, grant } = request
    await s.transaction(async (tx) => {
      if ((await tx.get(key(job))) || (await tx.get(lock(target))))
        throw new SessionError('conflict')
      const requestedAt = now()
      requireMatch(requestedAt < openUntil)
      validate(request, requestedAt)
      await s.recordReservation?.(tx, target)
      await tx.put(lock(target), owner(job))
      await tx.put<Entry>(key(job), {
        ...request,
        requestedAt,
        dispatchedAt: null,
        openedAt: null,
        closeRequestedAt: null,
        closedAt: null,
      })
    })
    try {
      // Consume only inside the original operator request, after the host
      // checks its enrollment. Never issue a second dispatch on lost replies.
      const consume = () =>
        s.transaction(async (tx) => {
          const row = await read(tx, job)
          const dispatchedAt = now()
          requireMatch(
            row.dispatchedAt === null &&
              row.openedAt === null &&
              row.closeRequestedAt === null &&
              row.closedAt === null &&
              row.requestedAt <= dispatchedAt &&
              dispatchedAt < openUntil &&
              same(row.target, target) &&
              row.grant.at === grant.at &&
              row.grant.until === grant.until &&
              row.grant.reason === grant.reason
          )
          validate(row, dispatchedAt)
          await tx.put(key(job), { ...row, dispatchedAt })
        })
      const terminal = await s.host.start(request, openUntil, consume)
      await s.transaction(async (tx) => {
        const row = await read(tx, job)
        const openedAt = now()
        requireMatch(openedAt < openUntil)
        validate({ grant, target }, openedAt)
        requireMatch(
          row.closeRequestedAt === null &&
            row.closedAt === null &&
            row.dispatchedAt !== null &&
            Number.isSafeInteger(row.dispatchedAt) &&
            row.dispatchedAt <= openedAt &&
            row.openedAt === null &&
            same(row.target, target)
        )
        await tx.put(key(job), { ...row, openedAt })
      })
      requireMatch(now() < Math.min(openUntil, deadline(grant)))
      return terminal
    } catch {
      // Never dispatch a second start. Unknown shutdown retains the lock.
      await close(job)
      throw new SessionError('attended session did not open')
    }
  }

  async function reconcile(job: string) {
    const row = await s.transaction((tx) => read(tx, job))
    if (row.closedAt !== null) return 'closed'
    if (
      row.closeRequestedAt !== null ||
      row.openedAt === null ||
      now() >= deadline(row.grant)
    )
      return close(job)
    let observed: HostReport | null
    try {
      observed = await s.host.inspect(row.target)
    } catch {
      return close(job)
    }
    const latest = await s.transaction((tx) => read(tx, job))
    if (latest.closedAt !== null) return 'closed'
    if (latest.closeRequestedAt !== null) return close(job)
    requireMatch(same(latest.target, row.target))
    const status = attendedStatus(
      row.grant,
      { ...row.target, closeRequestedAt: null },
      observed,
      now()
    )
    if (!verifiedHost(row.target, observed, 'running') || status !== 'open')
      return close(job)
    return 'open'
  }
  return {
    open: guarded(open),
    close: guarded(close),
    reconcile: guarded(reconcile),
  }
}

// Bind once per authenticated operator request, using the same system
// pool and account namespace as lifecycle.ts. No browser-facing route.
export function persistentAttendedGateway<T>(
  system: Pool,
  services: Omit<
    Services<T>,
    'transaction' | 'clock' | 'eligibility' | 'recordReservation' | 'approved'
  > & {
    approved(
      job: string
    ): Promise<(Approval & { decisionSha256: string }) | null>
    request: StaffRequest
    pending(job: string): Promise<Intent | null>
  }
) {
  const { account, staff, host } = services
  const transaction = gatewayTransaction(system, account)
  // A fresh closure per attempt. No authorization state survives a request.
  function attempt() {
    let intent: Intent | null = null
    let receipt: Reservation | null = null
    return attendedGateway<T>({
      account,
      staff,
      host,
      transaction,
      async eligibility(job) {
        if (!valid(staff)) return 0
        const pending = await services.pending(job)
        if (!pending) return 0
        const { target, reason, until, createdAt } = pending
        const now = Date.now()
        requireMatch(
          typeof target.account === 'string' &&
            /^c[0-9a-hjkmnp-tv-z]{5}$/.test(target.account) &&
            typeof target.box === 'string' &&
            /^[bc][0-9a-hjkmnp-tv-z]{5}$/.test(target.box) &&
            target.account === account &&
            target.staff === staff &&
            target.job === job &&
            [target.computerId, target.instance, target.boot].every(valid) &&
            (target.level === 'box.root' || target.level === 'box.shell') &&
            typeof reason === 'string' &&
            reason.length > 0 &&
            reason.length <= 500 &&
            reason === reason.trim() &&
            !/[\r\n]/.test(reason) &&
            Number.isSafeInteger(createdAt) &&
            createdAt <= now &&
            createdAt >= now - 300000 &&
            typeof until === 'string' &&
            new Date(until).toISOString() === until &&
            Date.parse(until) > now &&
            Date.parse(until) <= createdAt + 7200000
        )
        intent = { target: { ...target }, reason, until, createdAt }
        // Consume the attempt before any human interaction. A lost reply
        // requires a new job. This marker grants nothing and holds no lock.
        const selected = intent.target
        await transaction(async (tx) => {
          const marker = JSON.stringify(['attended-attempt', account, job])
          if (
            (await tx.get(marker)) !== undefined ||
            (await tx.get(JSON.stringify(['attended', account, job]))) !==
              undefined ||
            (await tx.get(
              JSON.stringify(['active', account, selected.computerId])
            ))
          )
            throw new SessionError('conflict')
          await tx.put(marker, createdAt)
        })
        const ready = Date.now()
        requireMatch(ready < Date.parse(until) && ready < createdAt + 300000)
        const eligible = await eligibleUntil(
          services.request,
          job,
          staff,
          createdAt
        )
        return Math.min(eligible, Date.parse(until), createdAt + 300000)
      },
      async approved(job) {
        const expected = intent
        intent = null
        requireMatch(expected !== null && expected.target.job === job)
        // This consumes the independent decision for the same ceremony. A
        // successful sign-in cannot stand in for the owner's job evidence.
        const decision = await services.approved(job)
        requireMatch(
          decision !== null &&
            validDigest(decision.decisionSha256) &&
            same(decision.target, expected.target) &&
            decision.grant.reason === expected.reason &&
            decision.grant.until === expected.until &&
            Date.parse(decision.grant.at) >= expected.createdAt
        )
        receipt = {
          target: snapshot(decision).target,
          revision: crypto.randomUUID(),
          decisionSha256: decision.decisionSha256,
        }
        return decision
      },
      async recordReservation(tx, target) {
        const key = reservationKey(target)
        requireMatch(
          receipt !== null &&
            same(receipt.target, target) &&
            valid(receipt.revision) &&
            (await tx.get(key)) === undefined
        )
        // Keep the hardware decision spent across closure and process restart.
        // A renewed eligibility check cannot authorize another job with it.
        const spent = JSON.stringify([
          'attended-decision',
          target.account,
          receipt.decisionSha256,
        ])
        requireMatch((await tx.get(spent)) === undefined)
        await tx.put(spent, target.job)
        await tx.put(key, receipt)
      },
    })
  }
  const { close, reconcile } = attempt()
  return { open: (job: string) => attempt().open(job), close, reconcile }
}

// Private adapters must authenticate both sources before returning values.
// The receipt binds a fresh challenge and the original grant to one enrolled
// host. Never construct this envelope by echoing fields from the caller.
type Reservation = {
  target: Binding
  revision: string
  decisionSha256: string
}
type ReportSources = {
  reservation(job: string, signal: AbortSignal): Promise<Reservation | null>
  read(
    job: string,
    challenge: string,
    signal: AbortSignal
  ): Promise<null | {
    reservation: Reservation
    challenge: string
    scope: string
    state: unknown
  }>
}

export function attendedReportReader(
  original: Reservation,
  sources: ReportSources
): Supervisor<unknown>['observe'] {
  // Snapshot the immutable dispatch receipt, independent of the live lock.
  const expected = { ...original.target }
  const { revision, decisionSha256 } = original
  return async (binding) => {
    const target = { ...binding }
    const observedAt = Date.now()
    const started = performance.now()
    const controller = new AbortController()
    const { signal } = controller
    async function observe(): Promise<HostReport | null> {
      const { job, staff, computerId, instance, boot, account, box, level } =
        target
      if (
        ![job, staff, computerId, instance, boot].every(valid) ||
        typeof account !== 'string' ||
        !/^c[0-9a-hjkmnp-tv-z]{5}$/.test(account) ||
        typeof box !== 'string' ||
        !/^[bc][0-9a-hjkmnp-tv-z]{5}$/.test(box) ||
        (level !== 'box.shell' && level !== 'box.root')
      )
        return null
      if (!same(target, expected)) return null
      if (
        !valid(revision) ||
        typeof decisionSha256 !== 'string' ||
        !/^[0-9a-f]{64}$/.test(decisionSha256)
      )
        return null
      const matches = (value: Reservation | null) =>
        !!value &&
        value.revision === revision &&
        value.decisionSha256 === decisionSha256 &&
        same(target, value.target)
      if (!matches(await sources.reservation(job, signal)) || signal.aborted)
        return null
      const challenge = crypto.randomUUID()
      const receipt = await sources.read(job, challenge, signal)
      if (
        signal.aborted ||
        !receipt ||
        receipt.challenge !== challenge ||
        receipt.scope !== 'maintenance-' + job.replaceAll('-', '') ||
        !matches(receipt.reservation)
      )
        return null
      const data = receipt.state
      if (
        !data ||
        typeof data !== 'object' ||
        Array.isArray(data) ||
        Object.keys(data).sort().join(',') !==
          'connected,grantActive,localState,publishing,sealed'
      )
        return null
      const { connected, grantActive, localState, publishing, sealed } =
        data as Record<string, unknown>
      if (
        typeof connected !== 'boolean' ||
        typeof grantActive !== 'boolean' ||
        typeof publishing !== 'boolean' ||
        typeof sealed !== 'boolean' ||
        (localState !== 'running' && localState !== 'stopped') ||
        sealed !== (localState === 'stopped')
      )
        return null
      if (!matches(await sources.reservation(job, signal))) return null
      const ended = Date.now()
      const elapsed = performance.now() - started
      if (
        signal.aborted ||
        !Number.isSafeInteger(observedAt) ||
        !Number.isSafeInteger(ended) ||
        ended < observedAt ||
        ended - observedAt >= 30000 ||
        !Number.isFinite(elapsed) ||
        elapsed < 0 ||
        elapsed >= 30000
      )
        return null
      return {
        account,
        box,
        staff,
        job,
        level,
        instance,
        boot,
        computerId,
        observedAt,
        connected,
        grantActive,
        localState,
        publishing,
        sealed,
      }
    }
    let timer: ReturnType<typeof setTimeout> | undefined
    try {
      const timeout = new Promise<null>((resolve) => {
        timer = setTimeout(() => {
          controller.abort()
          resolve(null)
        }, 30000)
      })
      return await Promise.race([observe(), timeout])
    } catch {
      return null
    } finally {
      clearTimeout(timer)
    }
  }
}

function validDigest(value: string) {
  return typeof value === 'string' && /^[0-9a-f]{64}$/.test(value)
}
function reservationKey(target: Binding) {
  return JSON.stringify(['attended-reservation', target.account, target.job])
}

// Private system pool only. A receipt is evidence of a reservation, never
// authority to start a session. Closure still needs fresh host evidence.
export function recordedAttendedReader(
  system: Pool,
  account: string,
  staff: string,
  sources: ReportSources
): Supervisor<unknown>['observe'] {
  const transaction = gatewayTransaction(system, account)
  return async (binding) => {
    const target = { ...binding }
    if (
      target.account !== account ||
      target.staff !== staff ||
      !valid(target.job)
    )
      return null
    try {
      const original = await transaction(async (tx) => {
        const row = await tx.get<Entry>(
          JSON.stringify(['attended', account, target.job])
        )
        const receipt = await tx.get<Reservation>(reservationKey(target))
        if (
          !row ||
          !receipt ||
          !same(row.target, target) ||
          !same(receipt.target, target) ||
          (row.dispatchedAt === null
            ? row.closeRequestedAt === null || row.openedAt !== null
            : !Number.isSafeInteger(row.dispatchedAt)) ||
          row.closedAt !== null ||
          (await tx.get(
            JSON.stringify(['active', account, target.computerId])
          )) !==
            'attended:' + target.job
        )
          return null
        return receipt
      })
      if (!original) return null
      return await attendedReportReader(original, sources)(target)
    } catch {
      return null
    }
  }
}
