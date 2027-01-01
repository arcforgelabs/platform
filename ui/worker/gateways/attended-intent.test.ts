import { expect, it, vi } from 'vitest'
import { gatewayTransaction } from '../pg/operations'
import { testPools } from '../pg/test-pool'
import { attendedIntents } from './attended-intent'

it('saves one request for a freshly verified enrollment without granting access', async () => {
  const pools = await testPools()
  const clock = vi.spyOn(Date, 'now').mockReturnValue(1800000000000)
  try {
    const scope = {
      account: 'c00001',
      box: 'b00001',
      staff: crypto.randomUUID(),
      computerId: crypto.randomUUID(),
      instance: crypto.randomUUID(),
      boot: crypto.randomUUID(),
      level: 'box.root' as const,
    }
    const records = attendedIntents(pools.system, scope)
    const reason = 'Check an interrupted setup'
    for (const invalid of ['', '  ', 'two\nlines', 'a'.repeat(501), 'a\u0000b'])
      await expect(records.create(invalid)).rejects.toThrow()
    await expect(
      attendedIntents(pools.app, scope).create(reason)
    ).rejects.toThrow()
    const job = await records.create(reason)
    const expected = {
      target: { ...scope, job },
      reason,
      createdAt: Date.now(),
      until: new Date(Date.now() + 7200000).toISOString(),
    }
    expect(await attendedIntents(pools.system, scope).pending(job)).toEqual(
      expected
    )
    for (const change of [
      { account: 'c00002' },
      { box: 'b00002' },
      { staff: crypto.randomUUID() },
      { computerId: crypto.randomUUID() },
      { instance: crypto.randomUUID() },
      { boot: crypto.randomUUID() },
      { level: 'box.shell' as const },
    ]) {
      expect(
        await attendedIntents(pools.system, { ...scope, ...change }).pending(
          job
        )
      ).toBeNull()
    }
    expect(await records.pending(crypto.randomUUID())).toBeNull()
    const tx = gatewayTransaction(pools.system, scope.account)
    await tx(async (db) => {
      for (const [kind, id] of [
        ['attended', job],
        ['attended-attempt', job],
        ['active', scope.computerId],
      ])
        expect(
          await db.get(JSON.stringify([kind, scope.account, id]))
        ).toBeUndefined()
    })
    clock.mockReturnValue(expected.createdAt + 300000)
    expect(await records.pending(job)).toBeNull()
    clock.mockReturnValue(expected.createdAt - 1)
    expect(await records.pending(job)).toBeNull()
    clock.mockReturnValue(expected.createdAt)
    await tx((db) =>
      db.put(JSON.stringify(['attended-intent', scope.account, job]), {
        ...expected,
        until: new Date(expected.createdAt + 7200001).toISOString(),
      })
    )
    expect(await records.pending(job)).toBeNull()
  } finally {
    clock.mockRestore()
    await pools.pg.close()
  }
})
