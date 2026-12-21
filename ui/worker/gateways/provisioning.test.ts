import { expect, it } from 'vitest'
import { provisioning } from './provisioning'

const host = { computerId: 'b', gatewayId: 'g', generation: 2 }
const agent = { ...host, agentId: 'a', upstreamAgentId: 'writer' }
const existing = { kind: 'existing', host } as const
const dedicated = { kind: 'new', offerId: 'small' } as const
function setup(placement: typeof existing | typeof dedicated) {
  const offer = {
    version: 1,
    accountId: 'org',
    actorId: 'owner',
    requestId: 'request',
    source: { kind: 'template', id: 't', revision: 'v1' },
    placement,
    orderId: 'order',
    quoteRevision: 'q1',
    currency: 'AUD',
    amountMinor: 500,
    validUntil: 1000,
  } as const
  const store = new Map<string, unknown>()
  const calls: string[] = []
  let event = 0
  const policy = { allowed: true, paid: false, lost: false }
  let lostId: string | null = null
  const api = provisioning(true, {
    transaction: async (fn) =>
      fn({
        get: async <T>(key: string) => store.get(key) as T | undefined,
        put: async (k, v) => {
          store.set(k, structuredClone(v))
        },
      }),
    billing: {
      quote: async () => offer,
      accept: async () => offer,
      verified: async () =>
        policy.paid
          ? {
              ...offer,
              paymentState: 'verified',
              eventId: String(++event),
              recordedAt: 999,
            }
          : null,
    },
    allowed: async () => policy.allowed,
    dispatch: async (j) => {
      if (policy.lost) {
        lostId = j.operationId
        policy.lost = false
        throw new Error('not sent')
      }
      if (lostId) {
        expect(j.operationId).toBe(lostId)
        lostId = null
      }
      calls.push(j.state)
      if (j.state === 'provisioning') throw new Error('lost acknowledgement')
    },
    inspect: async (job) => {
      expect(job.operationId).toBeTruthy()
      if (lostId) return 'absent'
      return host
    },
    verify: async () => agent,
  })
  return { api, offer, calls, policy, tick: () => api.advance('org', 'order') }
}
it.each([existing, dedicated])(
  'reconciles one $kind job before exposing its verified agent',
  async (placement) => {
    const { api, offer, calls, policy, tick } = setup(placement)
    const q = await api.quote(offer)
    await expect(api.accept({ ...q, amountMinor: 1 })).rejects.toThrow(
      'conflict'
    )
    await api.accept(q)
    await expect(tick()).rejects.toThrow('denied')
    policy.paid = true
    const job = await tick()
    if (placement.kind === 'new') {
      await expect(tick()).rejects.toThrow('lost acknowledgement')
      expect((await tick()).state).toBe('configuring')
    }
    policy.allowed = false
    await expect(tick()).rejects.toThrow('denied')
    policy.allowed = true
    policy.lost = true
    await expect(tick()).rejects.toThrow('not sent')
    expect((await tick()).target).toBeNull()
    expect((await tick()).state).toBe('verifying')
    const ready = await tick()
    expect(ready).toMatchObject({
      state: 'ready',
      jobId: job.jobId,
      target: agent,
    })
    expect(await tick()).toEqual(ready)
    expect(calls).toEqual(
      placement.kind === 'new'
        ? ['provisioning', 'configuring']
        : ['configuring']
    )
  }
)
