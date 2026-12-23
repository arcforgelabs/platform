import assert from 'node:assert/strict'
import { test } from 'node:test'
import { smoke } from './billing-sandbox.mjs'

const args = ['--read-only']
const env = {
  TEST_STRIPE: 'rk_test_fixture',
  TEST_METRONOME: 'opaque-fixture',
  BILLING_SANDBOX_ACCOUNT: 'acct_fixture',
}

test('requires explicit isolated test bindings before any request', async (t) => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => {
    throw Error('unexpected request')
  })
  assert.match(await smoke([], env), /Usage/)
  for (const override of [
    { TEST_STRIPE: 'sk_live_fixture' },
    { TEST_METRONOME: ' ' },
    { TEST_METRONOME: env.TEST_STRIPE },
    { BILLING_SANDBOX_ACCOUNT: undefined },
    { STRIPE_SECRET_KEY: 'sk_live_fixture' },
    { METRONOME_API_KEY: 'opaque' },
  ]) {
    assert.ok(await smoke(args, { ...env, ...override }))
  }
  assert.equal(fetch.mock.callCount(), 0)
})

test('only reads the expected account and pinned active card, suppressing errors', async (t) => {
  const calls = []
  const card = 'cdf72c4a-ffd1-436c-8450-280717703301'
  let account = 'acct_other'
  let data
  t.mock.method(globalThis, 'fetch', async (url, init) => {
    calls.push([init.method, String(url), init.redirect, init.body])
    if (String(url) === 'https://api.stripe.com/v1/account')
      return Response.json({ id: account })
    if (!data) throw Error(env.TEST_METRONOME)
    return Response.json({ data })
  })
  const failed = 'Sandbox provider verification failed'
  assert.equal(await smoke(args, env), failed)
  assert.equal(calls.length, 1)
  account = env.BILLING_SANDBOX_ACCOUNT
  for (data of [
    undefined,
    { id: 'other' },
    { id: card, archived_at: '2026-01-01' },
  ]) {
    assert.equal(await smoke(args, env), failed)
  }
  calls.length = 0
  data = { id: card }
  assert.equal(await smoke(args, env), undefined)
  assert.deepEqual(calls, [
    ['GET', 'https://api.stripe.com/v1/account', 'error', undefined],
    [
      'POST',
      'https://api.metronome.com/v1/contract-pricing/rate-cards/get',
      'manual',
      JSON.stringify({ id: card }),
    ],
  ])
})
