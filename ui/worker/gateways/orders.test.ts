import { expect, it } from 'vitest'
import { sandboxBilling } from '../billing/orders'
import { provisioning } from './provisioning'

it('recovers an accepted shared-host order after a lost Billing response without resubmitting', async () => {
  const rows = new Map<string, unknown>()
  const transaction: Parameters<
    typeof sandboxBilling
  >[2]['transaction'] = async (fn) =>
    fn({
      get: async <T>(k: string) => rows.get(k) as T | undefined,
      put: async (k, v) => {
        rows.set(k, structuredClone(v))
      },
    })
  const accountId = 'c00001',
    actorId = 'owner'
  const host = { computerId: 'computer', gatewayId: 'gateway', generation: 2 }
  let entitled = false
  const billing = sandboxBilling(accountId, 'test:c00001:cus_a', {
    transaction,
    authorized: async () => true,
    webhookSecret: crypto.randomUUID(),
    price: async () => ({
      priceId: 'shared',
      currency: 'AUD',
      amountMinor: 0,
      recurringMinor: 0,
      usageTerms: 'Shared host',
      validUntil: Date.now() + 60000,
    }),
    entitled: async () => entitled,
    settledInvoice: async () => null,
  })
  let calls = 0
  const jobs = provisioning(true, {
    transaction,
    billing: {
      ...billing,
      accept: async (...args) => {
        calls++
        await billing.accept(...args)
        throw new Error('lost response')
      },
    },
    allowed: async () => true,
    dispatch: async () => {},
    inspect: async () => host,
    verify: async () => null,
  })
  const quote = await jobs.quote({
    accountId,
    actorId,
    version: 1,
    requestId: 'req',
    source: { kind: 'template', id: 'template', revision: 'r1' },
    placement: { kind: 'existing', host },
  })
  const status = (actor: string) =>
    jobs.status(accountId, actor, quote.orderId, quote.quoteRevision)
  await expect(jobs.accept(quote)).rejects.toThrow('lost response')
  expect((await status(actorId)).state).toBe('unknown')
  await expect(status('other')).rejects.toThrow('not_found')
  await expect(jobs.advance(accountId, quote.orderId)).rejects.toThrow('denied')
  entitled = true
  const job = await jobs.advance(accountId, quote.orderId)
  expect(job.state).toBe('configuring')
  expect((await status(actorId)).job).toMatchObject({
    jobId: job.jobId,
    state: 'configuring',
  })
  expect(calls).toBe(1)
})
