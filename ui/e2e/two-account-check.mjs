import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { setTimeout as wait } from 'node:timers/promises'
import { model } from '../../scripts/clawrouter/bedrock-au.mjs'

// Provider-side sandbox only. No inbound test route and no live Stripe transaction.
export async function verifyTwoAccounts(billing) {
  await billing.provisionStudio()
  const handles = [billing.north, billing.second()]
  const funds = () =>
    Promise.all([billing.balance(), billing.studioBalance()]).then((xs) =>
      xs.map((x) => x.balanceE8)
    )
  await billing.recover()
  const before = await funds()
  const turns = [
    [1200, 40],
    [3100, 120],
  ].map(([inputTokens, outputTokens]) => {
    const usdNanos = inputTokens * 110 + outputTokens * 550
    return {
      id: 'scout-' + randomUUID(),
      model,
      tokens: inputTokens + outputTokens,
      inputTokens,
      outputTokens,
      usdNanos,
      costMicros: Math.ceil(usdNanos / 1000),
    }
  })
  for (const [i, m] of handles.entries()) {
    assert.equal((await m.reserve(turns[i])).funded, true)
    assert.throws(() => handles[1 - i].record(turns[i]))
    assert.equal(handles[1 - i].release(turns[i]).released, false)
    m.record(turns[i])
    m.record(turns[i])
  }
  const rows = () =>
    handles.map((m, i) => {
      const all = m.receipts()
      assert.ok(!all.some((r) => r.id === turns[1 - i].id))
      const own = all.filter((r) => r.id === turns[i].id)
      assert.equal(own.length, 1)
      return own[0]
    })
  const expected = rows().map((r, i) => before[i] - r.amount_e8)
  console.log('E8 before', before, 'expected', expected)
  await Promise.all(handles.map((m) => m.flush()))
  for (let i = 0; i < 15; i++) {
    await wait(2500)
    try {
      await billing.recover()
    } catch (error) {
      if (i === 14) throw error
    }
    if (rows().every((r) => r.sent)) break
  }
  console.log(
    'states',
    rows().map((r) => r.state)
  )
  assert.ok(rows().every((r) => r.sent))
  for (const [i, m] of handles.entries()) m.record(turns[i])
  await billing.recover()
  for (const m of handles)
    assert.deepEqual(m.outstanding(), { heldE8: 0, settledNotPostedE8: 0 })
  const after = await funds()
  assert.deepEqual(after, expected)
  console.log('Verified isolated debits and replay. E8 after', after)
}
