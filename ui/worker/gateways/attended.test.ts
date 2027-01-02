import { exportJWK, generateKeyPair, SignJWT, type JWTPayload } from 'jose'
import { readFileSync } from 'node:fs'
import path from 'node:path'
import { DatabaseSync } from 'node:sqlite'
import { afterEach, expect, it, vi } from 'vitest'
import { gatewayTransaction } from '../pg/operations'
import { testPools } from '../pg/test-pool'
import type { AttendedTarget, Grant } from '../support-grants'
import {
  recordedAttendedReader,
  attendedGateway,
  attendedReportReader,
  customerSessionManager,
  persistentAttendedGateway,
  type Supervisor,
} from './attended'
import { attendedRequest } from './attended-intent'
import { eligibleUntil, type StaffRequest } from './staff-request'
import { gatewayRecords } from './storage'

const start = Date.parse('2026-01-01T00:00:00Z')
const hour = 3600000
const uid = (n: number) =>
  '00000000-0000-4000-8000-' + String(n).padStart(12, '0')
const target = {
  account: 'c00001',
  box: 'b00001',
  computerId: uid(1),
  instance: uid(2),
  boot: uid(3),
  job: uid(4),
  staff: uid(5),
  level: 'box.shell',
} as const
function grant(t: AttendedTarget): Grant {
  return {
    lane: 'deep',
    role: 'support-deep',
    source: 'self',
    level: t.level,
    scope: { kind: 'box', account: t.account, box: t.box },
    holders: [t.staff],
    at: new Date(start).toISOString(),
    until: new Date(start + 4 * hour).toISOString(),
    reason: 'Check storage',
    approval: { kind: 'yubikey-job', approver: t.staff, job: t.job },
  }
}
const databases: DatabaseSync[] = []
afterEach(() => {
  for (const db of databases.splice(0)) db.close()
})
function setup() {
  const db = new DatabaseSync(':memory:')
  databases.push(db)
  db.exec(readFileSync(path.join(import.meta.dirname, 'schema.sql'), 'utf8'))
  const tx = gatewayRecords(target.account, {
    read: async (sql, args) =>
      db.prepare(sql).get(...args) as { payload: string } | null,
    write: async (sql, args) => {
      db.prepare(sql).run(...args)
    },
  })
  let queue = Promise.resolve()
  function transaction<R>(run: (records: typeof tx) => Promise<R>) {
    const result = queue.then(async () => {
      db.exec('BEGIN IMMEDIATE')
      try {
        const value = await run(tx)
        db.exec('COMMIT')
        return value
      } catch (error) {
        db.exec('ROLLBACK')
        throw error
      }
    })
    queue = result.then(
      () => {},
      () => {}
    )
    return result
  }
  const state = {
    now: start,
    connected: false,
    grantActive: false,
    sealed: false,
  }
  const clock = () => state.now
  const approved = async (job: string) => {
    const t = { ...target, job }
    return { target: t, grant: { ...grant(t), extra: 'never store this' } }
  }
  const supervisor: Supervisor<string> = {
    exclusive: async (run) => run(),
    enrollment: async () => target,
    claim: vi.fn(async (job: string) => {
      if (state.sealed) return null
      state.grantActive = true
      return approved(job)
    }),
    attach: vi.fn(async () => {
      state.connected = true
      return 'terminal'
    }),
    seal: vi.fn(async () => {
      state.sealed = true
      state.grantActive = false
    }),
    terminate: vi.fn(async () => {
      state.connected = false
    }),
    observe: async (t) => ({
      ...t,
      observedAt: clock(),
      publishing: state.grantActive,
      sealed: state.sealed,
      localState: state.sealed && !state.connected ? 'stopped' : 'running',
      grantActive: state.grantActive,
      connected: state.connected,
    }),
  }
  const host = customerSessionManager(supervisor, clock)
  const services = {
    account: target.account,
    staff: target.staff,
    approved,
    eligibility: async () => state.now + 300000,
    transaction,
    host,
    clock,
  }
  const gateway = attendedGateway(services)
  const key = JSON.stringify(['attended', target.account, target.job])
  const lock = JSON.stringify(['active', target.account, target.computerId])
  return { supervisor, services, gateway, state, tx, key, lock }
}

it('records only job metadata, closes across a restart and refuses replay', async () => {
  const { gateway, services, tx, key, lock, state, supervisor } = setup()
  expect(await gateway.open(target.job)).toBe('terminal')
  expect(supervisor.attach).toHaveBeenCalledWith(
    target,
    start + 2 * hour,
    start + 300000
  )
  expect(await gateway.reconcile(target.job)).toBe('open')
  const row = await tx.get(key)
  expect(row).toMatchObject({
    grant: { reason: 'Check storage' },
    openedAt: start,
    closedAt: null,
  })
  expect(JSON.stringify(row)).not.toMatch(/terminal|never store this/)
  expect(await tx.get(lock)).toBeTruthy()
  state.now += 1000
  const fresh = attendedGateway(services)
  expect(await fresh.close(target.job)).toBe('closed')
  expect(await tx.get(key)).toMatchObject({ closedAt: state.now })
  expect(await tx.get(lock)).toBeNull()
  expect(await fresh.close(target.job)).toBe('closed')
  expect(supervisor.terminate).toHaveBeenCalledTimes(1)
  await expect(fresh.open(target.job)).rejects.toThrow('conflict')
})
it('honors the existing lifecycle reservation and keeps unrelated computers independent', async () => {
  const { tx, lock, gateway, supervisor } = setup()
  await tx.put(lock, uid(9))
  await expect(gateway.open(target.job)).rejects.toThrow('conflict')
  expect(supervisor.claim).not.toHaveBeenCalled()
  await tx.put(lock, null)
  await tx.put(JSON.stringify(['active', target.account, uid(8)]), uid(7))
  const results = await Promise.allSettled([
    gateway.open(target.job),
    gateway.open(uid(10)),
  ])
  expect(results.map((r) => r.status).sort()).toEqual(['fulfilled', 'rejected'])
  expect(supervisor.attach).toHaveBeenCalledTimes(1)
})
it.each(['account', 'staff', 'job', 'level'] as const)(
  'refuses an unrelated %s before reservation',
  async (field) => {
    const { services, supervisor, tx, key } = setup()
    const a = await services.approved(target.job)
    const gateway = attendedGateway({
      ...services,
      approved: async () => ({
        ...a,
        target: {
          ...target,
          [field]: field === 'level' ? 'box.root' : uid(10),
        },
      }),
    })
    await expect(gateway.open(target.job)).rejects.toThrow()
    expect(await tx.get(key)).toBeUndefined()
    expect(supervisor.claim).not.toHaveBeenCalled()
  }
)
it('does not trust the gateway to supply a host lease', async () => {
  const { supervisor, gateway, state } = setup()
  supervisor.claim = async () => null
  await expect(gateway.open(target.job)).rejects.toThrow()
  expect(supervisor.attach).not.toHaveBeenCalled()
  expect(state.sealed).toBe(true)
})
it.each(['computerId', 'instance', 'boot', 'box', 'account'])(
  'refuses a replacement %s and holds for reconciliation',
  async (field) => {
    const { gateway, supervisor, tx, lock } = setup()
    supervisor.enrollment = async () => ({ ...target, [field]: uid(10) })
    await expect(gateway.open(target.job)).rejects.toThrow()
    expect(supervisor.attach).not.toHaveBeenCalled()
    expect(supervisor.terminate).not.toHaveBeenCalled()
    expect(await tx.get(lock)).toBeTruthy()
  }
)
it('rechecks the boot after claiming the lease', async () => {
  const { supervisor, services, gateway } = setup()
  supervisor.claim = async (job) => {
    supervisor.enrollment = async () => ({ ...target, boot: uid(20) })
    return services.approved(job)
  }
  await expect(gateway.open(target.job)).rejects.toThrow()
  expect(supervisor.attach).not.toHaveBeenCalled()
})
it('cleans up a partial start without replay or leaking a transport error', async () => {
  const { gateway, supervisor, state, tx, lock } = setup()
  supervisor.attach = vi.fn(async () => {
    state.connected = true
    throw new Error('transport detail')
  })
  await expect(gateway.open(target.job)).rejects.toThrow('did not open')
  expect(state).toMatchObject({
    connected: false,
    grantActive: false,
    sealed: true,
  })
  expect(await tx.get(lock)).toBeNull()
  expect(supervisor.attach).toHaveBeenCalledTimes(1)
})
it('withdraws access at the two-hour deadline even if approval lasts longer', async () => {
  const { gateway, state } = setup()
  await gateway.open(target.job)
  state.now += 2 * hour
  expect(await gateway.reconcile(target.job)).toBe('closed')
  expect(state.connected).toBe(false)
})
it('tries termination even if withdrawal fails and keeps the reservation', async () => {
  const { gateway, supervisor, tx, lock } = setup()
  await gateway.open(target.job)
  supervisor.seal = async () => {
    throw new Error('unconfirmed')
  }
  await expect(gateway.close(target.job)).rejects.toThrow()
  expect(supervisor.terminate).toHaveBeenCalledTimes(1)
  expect(await tx.get(lock)).toBeTruthy()
})
it('only releases after a matching fresh report verifies shutdown', async () => {
  const { gateway, supervisor, tx, lock, state } = setup()
  await gateway.open(target.job)
  const observe = supervisor.observe
  state.now += 1000
  supervisor.observe = async (t) => ({
    ...t,
    observedAt: start,
    publishing: false,
    sealed: true,
    localState: 'stopped',
    connected: false,
    grantActive: false,
  })
  await expect(gateway.close(target.job)).rejects.toThrow()
  expect(await tx.get(lock)).toBeTruthy()
  supervisor.observe = observe
  expect(await gateway.reconcile(target.job)).toBe('closed')
  expect(await tx.get(lock)).toBeNull()
})
it('cannot close another operator’s job or release a replacement reservation', async () => {
  const { gateway, services, supervisor, tx, lock } = setup()
  await gateway.open(target.job)
  await expect(
    attendedGateway({ ...services, staff: uid(6) }).close(target.job)
  ).rejects.toThrow()
  expect(supervisor.seal).not.toHaveBeenCalled()
  await tx.put(lock, uid(7))
  await expect(gateway.close(target.job)).rejects.toThrow()
  expect(await tx.get(lock)).toBe(uid(7))
})

it('seals a delayed start if manual closure wins the race', async () => {
  const { services, gateway, supervisor, state, tx, key } = setup()
  let release!: () => void
  let notify!: () => void
  const waiting = new Promise<void>((resolve) => {
    notify = resolve
  })
  const delivery = new Promise<void>((resolve) => {
    release = resolve
  })
  const handler = attendedGateway({
    ...services,
    host: {
      ...services.host,
      async start(request, until, consume) {
        notify()
        await delivery
        return services.host.start(request, until, consume)
      },
    },
  })
  const opening = handler.open(target.job)
  await waiting
  expect(await gateway.close(target.job)).toBe('closed')
  release()
  await expect(opening).rejects.toThrow()
  expect(state.sealed).toBe(true)
  expect(supervisor.attach).not.toHaveBeenCalled()
  expect(await tx.get(key)).toMatchObject({ openedAt: null, closedAt: start })
})

it('keeps the shorter grant deadline and never extends it on restart', async () => {
  const { services, supervisor, state } = setup()
  const current = await services.approved(target.job)
  current.grant.until = new Date(start + hour).toISOString()
  const approved = async () => current
  supervisor.claim = async () => {
    state.grantActive = true
    return approved()
  }
  const handler = () => attendedGateway({ ...services, approved })
  await handler().open(target.job)
  expect(supervisor.attach).toHaveBeenCalledWith(
    target,
    start + hour,
    start + 300000
  )
  state.now += hour
  expect(await handler().reconcile(target.job)).toBe('closed')
})

it('requires the same privilege on both sides, including for a root job', async () => {
  const { services, supervisor } = setup()
  const elevated = { ...target, level: 'box.root' as const }
  const approved = async () => ({ target: elevated, grant: grant(elevated) })
  await expect(
    attendedGateway({ ...services, approved }).open(target.job)
  ).rejects.toThrow()
  expect(supervisor.attach).not.toHaveBeenCalled()
})

it('does not start a job when the approval service refuses it', async () => {
  const { services, supervisor, tx, key } = setup()
  const handler = attendedGateway({ ...services, approved: async () => null })
  await expect(handler.open(target.job)).rejects.toThrow()
  expect(await tx.get(key)).toBeUndefined()
  expect(supervisor.claim).not.toHaveBeenCalled()
})

it('fails closed when inspection throws', async () => {
  const { gateway, state, services } = setup()
  await gateway.open(target.job)
  services.host.inspect = async () => {
    throw new Error('internal failure')
  }
  expect(await gateway.reconcile(target.job)).toBe('closed')
  expect(state).toMatchObject({ connected: false, grantActive: false })
})

it('keeps a failed cleanup reserved and hides both transport errors', async () => {
  const { gateway, supervisor, tx, lock, key } = setup()
  supervisor.attach = async () => {
    throw new Error('internal attach')
  }
  supervisor.terminate = async () => {
    throw new Error('internal transport')
  }
  await expect(gateway.open(target.job)).rejects.toThrow(
    /^attended session unverified$/
  )
  await expect(gateway.close(target.job)).rejects.toThrow(
    /^attended session unverified$/
  )
  expect(await tx.get(lock)).toBeTruthy()
  expect(await tx.get(key)).toMatchObject({
    openedAt: null,
    closeRequestedAt: start,
    closedAt: null,
  })
})

it('never reports open from an observation overtaken by closure', async () => {
  const { services, gateway } = setup()
  await gateway.open(target.job)
  const inspect = services.host.inspect
  services.host.inspect = async (t) => {
    const old = await inspect(t)
    await gateway.close(target.job)
    return old
  }
  expect(await gateway.reconcile(target.job)).toBe('closed')
})

it('cleans up on the host if attachment fails before the gateway receives a reply', async () => {
  const { supervisor, services, state } = setup()
  supervisor.attach = async () => {
    state.connected = true
    throw new Error('interrupted')
  }
  await expect(
    services.host.start(
      await services.approved(target.job),
      start + 300000,
      async () => {}
    )
  ).rejects.toThrow('did not open')
  expect(state).toMatchObject({
    sealed: true,
    connected: false,
    grantActive: false,
  })
})

it('withholds the handle when the connection report predates attachment', async () => {
  const { supervisor, gateway, state } = setup()
  state.now += 1000
  const observe = supervisor.observe
  supervisor.observe = async (t) =>
    state.connected
      ? {
          ...t,
          observedAt: start,
          publishing: true,
          sealed: false,
          localState: 'running',
          grantActive: true,
          connected: true,
        }
      : observe(t)
  await expect(gateway.open(target.job)).rejects.toThrow('did not open')
  expect(state.connected).toBe(false)
})

it.each(['reservation', 'claim', 'attach', 'commit'])(
  'refuses expired Staff eligibility at %s',
  async (phase) => {
    const { services, state, supervisor, tx, lock } = setup()
    const until = state.now + 500
    const expire = () => {
      state.now = until
    }
    const claim = supervisor.claim
    supervisor.claim = async (job) => {
      const approval = await claim(job)
      if (phase === 'claim') expire()
      return approval
    }
    const attach = supervisor.attach
    supervisor.attach = vi.fn(async (...args: Parameters<typeof attach>) => {
      const channel = await attach(...args)
      if (phase === 'attach') expire()
      return channel
    })
    const transaction = services.transaction
    let commits = 0
    services.transaction = async (run) => {
      const value = await transaction(run)
      commits++
      if (
        (phase === 'reservation' && commits === 1) ||
        (phase === 'commit' && commits === 3)
      )
        expire()
      return value
    }
    const instance = attendedGateway({
      ...services,
      eligibility: async () => until,
    })
    await expect(instance.open(target.job)).rejects.toThrow()
    expect(supervisor.attach).toHaveBeenCalledTimes(
      ['reservation', 'claim'].includes(phase) ? 0 : 1
    )
    expect(state.connected).toBe(false)
    expect(state.grantActive).toBe(false)
    expect(await tx.get(lock)).toBeFalsy()
  }
)

async function device() {
  const issuer = 'https://staff.example.invalid/realms/staff'
  const keys = await generateKeyPair('ES256')
  const now = Math.floor(Date.now() / 1000)
  const body = {
    iss: issuer,
    sub: target.staff,
    aud: 'staff-support-deep-request',
    azp: 'staff-support-deep-request',
    auth_time: now - 1,
    iat: now,
    exp: now + 300,
    support_roles: ['support-deep'],
  }
  async function sign(changes: JWTPayload = {}, signer = keys.privateKey) {
    return new SignJWT({ ...body, ...changes })
      .setProtectedHeader({ alg: 'ES256' })
      .sign(signer)
  }
  const startedAt = (now - 2) * 1000
  const accessToken = await sign()
  const request: StaffRequest = {
    issuer,
    holder: target.staff,
    keys: { keys: [await exportJWK(keys.publicKey)] },
    exchange: async (job) =>
      job === target.job ? { accessToken, startedAt } : null,
  }
  return { request, sign, now, startedAt }
}

it('accepts only the signed, fresh, single-holder Staff request for the pending job', async () => {
  const { request, sign, now, startedAt } = await device()
  const check = (r: StaffRequest) => eligibleUntil(r, target.job, target.staff)
  expect(await check(request)).toBe((now + 299) * 1000)
  expect(await eligibleUntil(request, uid(7), target.staff)).toBe(0)
  expect(await check({ ...request, holder: uid(8) })).toBe(0)
  expect(await check({ ...request, keys: (await device()).request.keys })).toBe(
    0
  )
  expect(
    await check({
      ...request,
      exchange: async () => {
        throw new Error('private detail')
      },
    })
  ).toBe(0)
  for (const changes of [
    { iss: 'https://customer.example.invalid/realms/staff' },
    { sub: uid(7) },
    { aud: 'gateway' },
    { azp: 'gateway' },
    { aud: ['staff-support-deep-request', 'other'] },
    { support_roles: ['support-deep', 'second'] },
    { support_roles: [] },
    { support_roles: 'support-deep' },
    { auth_time: now - 2 },
    { auth_time: undefined },
    { iat: now + 90 },
    { exp: now - 1 },
    { exp: now + 301 },
  ]) {
    const accessToken = await sign(changes)
    expect(
      await check({
        ...request,
        exchange: async () => ({ accessToken, startedAt }),
      })
    ).toBe(0)
  }
})

it('persists a single approved session across service instances with the system Postgres pool', async () => {
  const pools = await testPools()
  try {
    const { supervisor, state } = setup()
    const at = Date.now() - 1000
    const approved = async () => ({
      target,
      decisionSha256: 'a'.repeat(64),
      grant: {
        ...grant(target),
        at: new Date(at).toISOString(),
        until: original.until,
      },
    })
    supervisor.claim = async () => {
      state.grantActive = true
      return approved()
    }
    supervisor.observe = async (t) => ({
      ...t,
      observedAt: Date.now(),
      publishing: state.grantActive,
      sealed: state.sealed,
      localState: state.sealed && !state.connected ? 'stopped' : 'running',
      connected: state.connected,
      grantActive: state.grantActive,
    })
    const { request, startedAt } = await device()
    const createdAt = startedAt - 1000
    const original = {
      target,
      reason: grant(target).reason,
      until: new Date(createdAt + 2 * hour).toISOString(),
      createdAt,
    }
    const services = {
      request,
      pending: async () => original,
      account: target.account,
      staff: target.staff,
      host: customerSessionManager(supervisor),
      approved,
    }
    const gateway = () => attendedRequest(pools.system, target, services)
    // Match the signed test device's known job and pre-exchange timestamp.
    const now = vi.spyOn(Date, 'now').mockReturnValue(createdAt)
    const random = vi
      .spyOn(crypto, 'randomUUID')
      .mockReturnValue(target.job as ReturnType<typeof crypto.randomUUID>)
    try {
      expect(await gateway().create('Check storage')).toBe(target.job)
      await expect(gateway().create('Changed reason')).rejects.toThrow()
    } finally {
      random.mockRestore()
      now.mockRestore()
    }
    const unauthorized = persistentAttendedGateway(pools.system, {
      ...services,
      request: { ...request, exchange: async () => null },
    })
    // A request persists across instances. A changed boot must never
    // reach the exchange. A rejected exchange cannot run a second time.
    const rejected = vi.fn(async () => null)
    const adapters = {
      ...services,
      request: { ...request, exchange: rejected },
    }
    const requestFor = (boot: string) =>
      attendedRequest(pools.system, { ...target, boot }, adapters)
    const savedJob = await requestFor(target.boot).create('Check storage')
    await expect(requestFor(uid(99)).open(savedJob)).rejects.toThrow()
    expect(rejected).not.toHaveBeenCalled()
    await expect(requestFor(target.boot).open(savedJob)).rejects.toThrow()
    await expect(requestFor(target.boot).open(savedJob)).rejects.toThrow()
    expect(rejected).toHaveBeenCalledExactlyOnceWith(savedJob)
    let attempt = 20
    async function refused(
      change: Partial<Omit<typeof original, 'target'>> & {
        target?: AttendedTarget & { computerId: string }
      },
      options: { deny?: boolean; missing?: boolean; malformed?: boolean } = {}
    ) {
      const job = uid(++attempt)
      const pending = {
        ...original,
        ...change,
        target: { ...(change.target ?? target), job },
      }
      const exchange = vi.fn(async () =>
        options.deny ? null : request.exchange(target.job)
      )
      const decision = vi.fn(async () =>
        options.missing
          ? null
          : {
              target: { ...target, job },
              decisionSha256: 'a'.repeat(64),
              grant: {
                ...grant({ ...target, job }),
                at: new Date(at).toISOString(),
                until: original.until,
              },
            }
      )
      const client = persistentAttendedGateway(pools.system, {
        ...services,
        request: { ...request, exchange },
        approved: decision,
        pending: async () => pending,
      })
      await expect(client.open(job)).rejects.toThrow()
      await expect(client.open(job)).rejects.toThrow()
      expect(exchange).toHaveBeenCalledTimes(options.malformed ? 0 : 1)
      expect(decision.mock.calls.length).toBeLessThanOrEqual(1)
    }
    await refused({}, { deny: true })
    await refused({}, { missing: true })
    await refused({ reason: '' }, { malformed: true })
    await refused(
      { target: { ...target, box: 'invalid' } },
      { malformed: true }
    )
    await refused(
      { target: { ...target, account: 'invalid' } },
      { malformed: true }
    )
    await refused({ target: { ...target, staff: uid(7) } }, { malformed: true })
    await refused({ reason: 'other' })
    await refused({ until: new Date(at + hour + 1).toISOString() })
    await refused({ createdAt: startedAt + 1 })
    for (const k of ['instance', 'boot', 'computerId'] as const)
      await refused({ target: { ...target, [k]: uid(9) } })
    await refused({ target: { ...target, box: 'b00009' } })
    await refused({ target: { ...target, level: 'box.root' } })
    await expect(
      persistentAttendedGateway(pools.app, services).open(target.job)
    ).rejects.toThrow()
    expect(state.grantActive).toBe(false)
    expect(supervisor.attach).not.toHaveBeenCalled()
    const exchange = vi.spyOn(request, 'exchange')
    const decision = vi.spyOn(services, 'approved')
    const results = await Promise.allSettled([
      gateway().open(target.job),
      gateway().open(target.job),
    ])
    expect(results.filter((r) => r.status === 'fulfilled')).toEqual([
      { status: 'fulfilled', value: 'terminal' },
    ])
    expect(exchange).toHaveBeenCalledTimes(1)
    expect(decision).toHaveBeenCalledTimes(1)
    const tx = gatewayTransaction(pools.system, target.account)
    const key = JSON.stringify([
      'attended-reservation',
      target.account,
      target.job,
    ])
    const readOriginal = () =>
      tx((db) =>
        db.get<{
          target: typeof target
          revision: string
          decisionSha256: string
        }>(key)
      )
    const receipt = await readOriginal()
    if (!receipt) throw new Error('missing dispatch')
    expect(receipt).toEqual({
      target,
      revision: expect.any(String),
      decisionSha256: 'a'.repeat(64),
    })
    const sources = {
      reservation: vi.fn(async () => receipt),
      read: vi.fn(async (_job: string, challenge: string) => ({
        challenge,
        scope: 'maintenance-00000000000040008000000000000004',
        reservation: receipt,
        state: {
          publishing: false,
          sealed: true,
          localState: 'stopped',
          grantActive: false,
          connected: false,
        },
      })),
    }
    const observe = recordedAttendedReader(
      pools.system,
      target.account,
      target.staff,
      sources
    )
    expect(await observe({ ...target, boot: uid(44) })).toBeNull()
    expect(
      await recordedAttendedReader(
        pools.app,
        target.account,
        target.staff,
        sources
      )(target)
    ).toBeNull()
    expect(sources.read).not.toHaveBeenCalled()
    supervisor.observe = observe
    expect(await unauthorized.close(target.job)).toBe('closed')
    expect(sources.read).toHaveBeenCalledTimes(1)
    expect(await observe(target)).toBeNull()
    expect(await readOriginal()).toEqual(receipt)
    expect(sources.read).toHaveBeenCalledTimes(1)
    await expect(gateway().open(target.job)).rejects.toThrow('conflict')
    expect(exchange).toHaveBeenCalledTimes(1)
    expect(decision).toHaveBeenCalledTimes(1)
    // Fail before consume, then reconcile from a fresh service instance.
    const interrupted = { ...target, job: uid(91) }
    const abandoned = JSON.stringify([
      'attended-reservation',
      target.account,
      interrupted.job,
    ])
    const interruptedHost = setup().supervisor
    const originalEnrollment = interruptedHost.enrollment
    interruptedHost.enrollment = async () => {
      throw new Error('offline')
    }
    const interruptedServices = {
      ...services,
      host: customerSessionManager(interruptedHost),
      request: {
        ...request,
        exchange: async () => request.exchange(target.job),
      },
      pending: async () => ({ ...original, target: interrupted }),
      approved: async () => ({
        ...(await approved()),
        target: interrupted,
        decisionSha256: 'b'.repeat(64),
        grant: {
          ...grant(interrupted),
          at: new Date(at).toISOString(),
          until: original.until,
        },
      }),
    }
    await expect(
      persistentAttendedGateway(pools.system, interruptedServices).open(
        interrupted.job
      )
    ).rejects.toThrow()
    const recoveryReceipt = await tx((db) => db.get<typeof receipt>(abandoned))
    if (!recoveryReceipt) throw new Error('no recovery receipt')
    const interruptedKey = JSON.stringify([
      'attended',
      target.account,
      interrupted.job,
    ])
    expect(await tx((db) => db.get(interruptedKey))).toMatchObject({
      dispatchedAt: null,
      closedAt: null,
    })
    interruptedHost.enrollment = originalEnrollment
    const recovery = persistentAttendedGateway(
      pools.system,
      interruptedServices
    )
    interruptedHost.observe = recordedAttendedReader(
      pools.system,
      target.account,
      target.staff,
      {
        reservation: async () => recoveryReceipt,
        read: async (_, challenge) => ({
          ...(await sources.read(_, challenge)),
          reservation: recoveryReceipt,
          scope: 'maintenance-' + interrupted.job.replaceAll('-', ''),
        }),
      }
    )
    expect(await recovery.reconcile(interrupted.job)).toBe('closed')
    expect(interruptedHost.attach).not.toHaveBeenCalled()
    expect(await tx((db) => db.get(interruptedKey))).toMatchObject({
      dispatchedAt: null,
      closedAt: expect.any(Number),
    })
    expect(supervisor.attach).toHaveBeenCalledTimes(1)
  } finally {
    await pools.pg.close()
  }
}, 30000)

it('requires a distinct decision after closing, even on the same enrolled host', async () => {
  const pools = await testPools()
  try {
    async function attempt(job: string, digest: string | null) {
      const { request, startedAt } = await device()
      const { state, supervisor } = setup()
      const selected = { ...target, job, level: 'box.root' as const }
      const until = new Date(startedAt + hour).toISOString()
      const approval = {
        target: selected,
        grant: {
          ...grant(selected),
          at: new Date().toISOString(),
          until,
        },
      }
      supervisor.claim = async () => {
        state.grantActive = true
        return approval
      }
      supervisor.observe = async (t) => ({
        ...t,
        observedAt: Date.now(),
        publishing: state.grantActive,
        sealed: state.sealed,
        localState: state.sealed && !state.connected ? 'stopped' : 'running',
        connected: state.connected,
        grantActive: state.grantActive,
      })
      const gateway = persistentAttendedGateway(pools.system, {
        account: target.account,
        staff: target.staff,
        host: customerSessionManager(supervisor),
        request: {
          ...request,
          exchange: async (id) =>
            id === job ? request.exchange(target.job) : null,
        },
        pending: async () => ({
          target: selected,
          reason: approval.grant.reason,
          createdAt: startedAt - 1,
          until,
        }),
        approved: async () =>
          digest === null ? null : { ...approval, decisionSha256: digest },
      })
      return { gateway, supervisor, state }
    }
    const first = await attempt(uid(80), 'c'.repeat(64))
    expect(await first.gateway.open(uid(80))).toBe('terminal')
    expect(await first.gateway.close(uid(80))).toBe('closed')
    expect(first.state.connected).toBe(false)
    expect(first.state.grantActive).toBe(false)
    for (const [job, digest] of [
      [uid(81), null],
      [uid(82), 'c'.repeat(64)],
    ] as const) {
      const next = await attempt(job, digest)
      await expect(next.gateway.open(job)).rejects.toThrow()
      expect(next.supervisor.attach).not.toHaveBeenCalled()
    }
    const second = await attempt(uid(83), 'd'.repeat(64))
    expect(await second.gateway.open(uid(83))).toBe('terminal')
    expect(await second.gateway.close(uid(83))).toBe('closed')
    expect(second.state.connected).toBe(false)
    expect(second.state.grantActive).toBe(false)
  } finally {
    await pools.pg.close()
  }
}, 30000)

it('only one dispatch can claim the same reserved job', async () => {
  const { services, supervisor, tx, key } = setup()
  const gateway = attendedGateway({
    ...services,
    host: {
      ...services.host,
      async start(request, until, consume) {
        const terminal = await services.host.start(request, until, consume)
        await expect(
          services.host.start(request, until, consume)
        ).rejects.toThrow()
        return terminal
      },
    },
  })
  expect(await gateway.open(target.job)).toBe('terminal')
  expect(supervisor.claim).toHaveBeenCalledTimes(1)
  expect(supervisor.attach).toHaveBeenCalledTimes(1)
  expect(supervisor.terminate).not.toHaveBeenCalled()
  expect(await tx.get(key)).toMatchObject({
    dispatchedAt: start,
    openedAt: start,
  })
  expect(await gateway.close(target.job)).toBe('closed')
})

it('a lost dispatch reply closes without reopening', async () => {
  const { services, supervisor, tx, key } = setup()
  const gateway = attendedGateway({
    ...services,
    host: {
      ...services.host,
      async start(_request, _until, consume) {
        await consume()
        throw new Error('lost reply')
      },
    },
  })
  await expect(gateway.open(target.job)).rejects.toThrow()
  await expect(gateway.open(target.job)).rejects.toThrow()
  expect(supervisor.attach).not.toHaveBeenCalled()
  expect(await tx.get(key)).toMatchObject({
    dispatchedAt: start,
    openedAt: null,
    closedAt: start,
  })
})

it('cannot report a terminal without consuming the reservation', async () => {
  const { services, tx, key } = setup()
  const gateway = attendedGateway({
    ...services,
    host: { ...services.host, start: async () => 'unverified' },
  })
  await expect(gateway.open(target.job)).rejects.toThrow()
  expect(await tx.get(key)).toMatchObject({
    dispatchedAt: null,
    openedAt: null,
    closedAt: start,
  })
})

it.each([
  { publishing: true },
  { sealed: false },
  { localState: 'running' },
  { computerId: uid(9) },
  { publishing: undefined },
  { sealed: 1 },
  { localState: 'unknown' },
])(
  'holds a stopped job until the host proves closure despite %j',
  async (change) => {
    const { gateway, supervisor, tx, lock, key } = setup()
    await gateway.open(target.job)
    const observe = supervisor.observe
    supervisor.observe = async (t) =>
      Object.assign({}, await observe(t), change) as Awaited<
        ReturnType<typeof observe>
      >
    await expect(gateway.close(target.job)).rejects.toThrow()
    expect(await tx.get(lock)).toBeTruthy()
    expect(await tx.get(key)).toMatchObject({ closedAt: null })
    supervisor.observe = observe
    expect(await gateway.reconcile(target.job)).toBe('closed')
    expect(await tx.get(lock)).toBeNull()
    expect(supervisor.attach).toHaveBeenCalledTimes(1)
  }
)

it('ends an attached job when publication stops', async () => {
  const { gateway, supervisor, tx, lock } = setup()
  await gateway.open(target.job)
  const observe = supervisor.observe
  supervisor.observe = async (t) => {
    const report = await observe(t)
    return report && { ...report, publishing: false }
  }
  expect(await gateway.reconcile(target.job)).toBe('closed')
  expect(await tx.get(lock)).toBeNull()
  expect(supervisor.terminate).toHaveBeenCalledTimes(1)
})

it('shuts down on an absent inspection response', async () => {
  const { gateway, supervisor, tx, lock } = setup()
  await gateway.open(target.job)
  const observe = supervisor.observe
  supervisor.observe = async () => undefined as unknown as null
  await expect(gateway.reconcile(target.job)).rejects.toThrow()
  expect(supervisor.terminate).toHaveBeenCalledTimes(1)
  expect(await tx.get(lock)).toBeTruthy()
  supervisor.observe = observe
  expect(await gateway.reconcile(target.job)).toBe('closed')
})

it('withholds the terminal if the shorter grant expires during commit', async () => {
  const { services, supervisor, state } = setup()
  const current = await services.approved(target.job)
  const until = start + 1000
  current.grant.until = new Date(until).toISOString()
  supervisor.claim = async () => {
    state.grantActive = true
    return current
  }
  const transaction = services.transaction
  let commits = 0
  services.transaction = async (run) => {
    const value = await transaction(run)
    if (++commits === 3) state.now = until
    return value
  }
  const gateway = attendedGateway({
    ...services,
    approved: async () => current,
  })
  await expect(gateway.open(target.job)).rejects.toThrow()
  expect(supervisor.attach).toHaveBeenCalledWith(target, until, until)
  expect(state.connected).toBe(false)
  expect(state.grantActive).toBe(false)
})

it('keeps the reservation until the same host and decision report a fresh stop', async () => {
  const { gateway, supervisor, tx, lock, key, state } = setup()
  await gateway.open(target.job)
  const first = { target, revision: uid(7), decisionSha256: 'a'.repeat(64) }
  const stopped = {
    grantActive: false,
    connected: false,
    publishing: false,
    sealed: true,
    localState: 'stopped',
  }
  const reply = {
    reservation: first,
    scope: 'maintenance-00000000000040008000000000000004',
    state: stopped,
  }
  const owner = await tx.get(lock)
  expect(owner).toBe('attended:' + target.job)
  const now = vi.spyOn(Date, 'now').mockImplementation(() => state.now)
  try {
    for (const change of [
      { reservation: { ...first, target: { ...target, boot: uid(9) } } },
      { reservation: { ...first, target: { ...target, instance: uid(9) } } },
      { reservation: { ...first, target: { ...target, staff: uid(9) } } },
      { reservation: { ...first, decisionSha256: 'b'.repeat(64) } },
      { scope: 'maintenance-' + '0'.repeat(32) },
      { challenge: uid(9) },
      { state: { ...stopped, publishing: true } },
      { state: { ...stopped, grantActive: true } },
      { state: { ...stopped, connected: true } },
      { state: { ...stopped, sealed: false } },
      { state: { ...stopped, observedAt: state.now } },
      { state: { ...stopped, connected: 0 } },
    ]) {
      supervisor.observe = attendedReportReader(first, {
        reservation: async () => first,
        read: async (_, challenge) => ({ ...reply, challenge, ...change }),
      })
      await expect(gateway.close(target.job)).rejects.toThrow()
      expect(await tx.get(lock)).toBe(owner)
      expect(await tx.get(key)).toMatchObject({ closedAt: null })
    }
    for (const replacement of [
      { ...first, revision: uid(9) },
      { ...first, decisionSha256: 'b'.repeat(64) },
    ]) {
      const read = vi.fn(async () => null)
      supervisor.observe = attendedReportReader(first, {
        reservation: async () => replacement,
        read,
      })
      await expect(gateway.close(target.job)).rejects.toThrow()
      expect(read).not.toHaveBeenCalled()
      expect(await tx.get(lock)).toBe(owner)
    }
    let current = first
    const observe = attendedReportReader(first, {
      reservation: async () => current,
      read: async (_, challenge) => {
        current = { ...first, revision: uid(8) }
        return { ...reply, challenge }
      },
    })
    expect(await observe(target)).toBeNull()
    const observedAt = state.now
    supervisor.observe = attendedReportReader(first, {
      reservation: async () => first,
      read: async (_, challenge) => {
        state.now += 5
        return { ...reply, challenge }
      },
    })
    expect(await supervisor.observe(target)).toEqual({
      ...target,
      observedAt,
      ...stopped,
    })
    expect(await gateway.close(target.job)).toBe('closed')
    expect(await tx.get(lock)).toBeNull()
  } finally {
    now.mockRestore()
  }
})
it('bounds report reads and refuses a stale, missing or replayed reply', async () => {
  vi.useFakeTimers()
  try {
    const receipt = { target, revision: uid(7), decisionSha256: 'a'.repeat(64) }
    const reservation = async () => receipt
    let saved = ''
    const reader = attendedReportReader(receipt, {
      reservation,
      read: async (_, challenge) => {
        saved ||= challenge
        return {
          reservation: receipt,
          challenge: saved,
          scope: 'maintenance-00000000000040008000000000000004',
          state: {
            grantActive: true,
            connected: false,
            publishing: true,
            sealed: false,
            localState: 'running',
          },
        }
      },
    })
    expect(await reader(target)).toMatchObject({
      connected: false,
      localState: 'running',
    })
    expect(await reader(target)).toBeNull()
    const read = vi.fn(async () => null)
    expect(
      await attendedReportReader(receipt, {
        reservation: async () => null,
        read,
      })(target)
    ).toBeNull()
    expect(read).not.toHaveBeenCalled()
    let aborted = false
    const waiting = attendedReportReader(receipt, {
      reservation,
      read: async (_, __, signal) =>
        new Promise<null>(() => {
          signal.addEventListener('abort', () => {
            aborted = true
          })
        }),
    })(target)
    await vi.advanceTimersByTimeAsync(30000)
    expect(await waiting).toBeNull()
    expect(aborted).toBe(true)
    expect(vi.getTimerCount()).toBe(0)
  } finally {
    vi.useRealTimers()
  }
})
