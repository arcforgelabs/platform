import { createHmac } from 'node:crypto'
import { afterAll, beforeAll, beforeEach, expect, it } from 'vitest'
import {
  claimChatwootConversation,
  completeChatwootConversation,
  enqueueChatwootConversation,
  retryChatwootConversation,
} from './chatwoot-inbound'
import { consoleData } from './data'
import type { ConsoleDb } from './db'
import worker, { type Env } from './index'
import { migratedD1 } from './pg/d1-migrated'

const scope = { accountId: 42, inboxId: 7, conversationId: 113 }
const secret = 'fixture-signing-secret'
const event = {
  event: 'message_created',
  private: false,
  content: 'This message body must not be queued.',
  id: 53,
  account: { id: scope.accountId },
  inbox: { id: scope.inboxId },
  conversation: { id: scope.conversationId },
}

let fixture: Awaited<ReturnType<typeof migratedD1>>
let env: Env
let db: ConsoleDb

beforeAll(async () => {
  fixture = await migratedD1('chatwoot-inbound')
  env = {
    CHECKOUT_DB: fixture.d1,
    CHATWOOT_WEBHOOK_SECRET: secret,
    CHATWOOT_BRIDGE_ACCOUNT_ID: '42',
    CHATWOOT_BRIDGE_INBOX_IDS: '7,8',
  } as Env
  db = consoleData(env)!.system()
}, 60_000)

beforeEach(async () => {
  await db.prepare('DELETE FROM support_chatwoot_inbound').run()
})

afterAll(async () => {
  await fixture?.dispose()
})

function request(payload: unknown, signingKey = secret) {
  const timestamp = Math.floor(Date.now() / 1000)
  const body = JSON.stringify(payload)
  const signature = createHmac('sha256', signingKey)
    .update(`${timestamp}.${body}`)
    .digest('hex')
  return new Request('https://platform.example/webhooks/chatwoot', {
    method: 'POST',
    headers: {
      'X-Chatwoot-Timestamp': String(timestamp),
      'X-Chatwoot-Signature': `sha256=${signature}`,
      'Content-Type': 'application/json',
    },
    body,
  })
}

it('queues only a signed, configured conversation through the Worker entry point', async () => {
  expect((await worker.fetch(request(event, 'incorrect'), env)).status).toBe(
    401
  )
  expect(
    (await worker.fetch(request({ ...event, private: true }), env)).status
  ).toBe(204)
  expect(
    (await worker.fetch(request({ ...event, inbox: { id: 10 } }), env)).status
  ).toBe(204)
  expect(await claimChatwootConversation(db)).toBeNull()

  expect((await worker.fetch(request(event), env)).status).toBe(204)
  expect((await worker.fetch(request(event), env)).status).toBe(204)
  const rows = await db
    .prepare(
      'SELECT account_id, inbox_id, conversation_id FROM support_chatwoot_inbound'
    )
    .all()
  expect(rows.results).toEqual([
    { account_id: 42, inbox_id: 7, conversation_id: 113 },
  ])
  const first = await claimChatwootConversation(db)
  expect(first).toMatchObject(scope)
  expect(await claimChatwootConversation(db)).toBeNull()
})

it('leaves a signal arriving during reconciliation ready for another pass', async () => {
  await enqueueChatwootConversation(db, scope, 100)
  const first = await claimChatwootConversation(db, 100, 30)
  expect(first).toMatchObject(scope)
  await enqueueChatwootConversation(db, scope, 101)
  expect(await claimChatwootConversation(db, 101, 30)).toBeNull()
  await completeChatwootConversation(db, first!)
  const second = await claimChatwootConversation(db, 101, 30)
  expect(second).toMatchObject(scope)
  expect(second!.revision).not.toBe(first!.revision)
  await completeChatwootConversation(db, second!)
  expect(await claimChatwootConversation(db, 101, 30)).toBeNull()
})

it('recovers an expired lease and ignores stale completion and retry calls', async () => {
  await enqueueChatwootConversation(db, scope, 100)
  const expired = await claimChatwootConversation(db, 100, 30)
  expect(await claimChatwootConversation(db, 129, 30)).toBeNull()

  const current = await claimChatwootConversation(db, 130, 30)
  expect(current).toMatchObject(scope)
  expect(current!.leaseToken).not.toBe(expired!.leaseToken)
  await completeChatwootConversation(db, expired!)
  await retryChatwootConversation(db, expired!, 9_000)
  expect(await claimChatwootConversation(db, 131, 30)).toBeNull()

  await retryChatwootConversation(db, current!, 200)
  expect(await claimChatwootConversation(db, 199, 30)).toBeNull()
  expect(await claimChatwootConversation(db, 200, 30)).toMatchObject(scope)
})

it('grants exactly one lease to concurrent claimants', async () => {
  await enqueueChatwootConversation(db, scope, 100)
  const claims = await Promise.all([
    claimChatwootConversation(db, 100, 30),
    claimChatwootConversation(db, 100, 30),
  ])
  expect(claims.filter(Boolean)).toHaveLength(1)
})

it('preserves the availability of a newer webhook after a failed reconciliation', async () => {
  await enqueueChatwootConversation(db, scope, 100)
  const first = await claimChatwootConversation(db, 100, 30)
  await enqueueChatwootConversation(db, scope, 101)
  await retryChatwootConversation(db, first!, 3_000)
  const next = await claimChatwootConversation(db, 101, 30)
  expect(next?.revision).not.toBe(first?.revision)
  expect(next).toMatchObject(scope)
})
