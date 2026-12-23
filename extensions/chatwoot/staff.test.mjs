import test from 'node:test'
import assert from 'node:assert/strict'
import { staffMessage } from './staff.mjs'

const binding = {
  thread: '1'.repeat(64),
  owner: '2'.repeat(64),
  conversation: 24,
  last_message: 7,
  session_id: 'c1d22f44-c275-45a7-bcf4-ff6b56be2d68',
  session_key:
    'agent:support-lab:dashboard:3689cfcf-78cb-4eba-978d-e97f08779ce7',
}
const input = {
  thread: binding.thread,
  owner: binding.owner,
  conversation: 24,
  sessionId: binding.session_id,
  role: 'staff',
  staffId: 2,
  private: false,
  id: 8,
  name: 'Avery Lab',
  text: 'A public answer',
}

test('separate names and stable, conversation-specific message keys', () => {
  const first = staffMessage(input, binding)
  assert.equal(first.role, 'user')
  assert.equal(first.__openclaw.senderName, input.name)
  assert.equal(first.__openclaw.senderIsOwner, false)
  assert.match(first.content, /Avery Lab.*sent to customer\]\nA public answer/)
  assert.equal(
    first.idempotencyKey,
    staffMessage(input, binding).idempotencyKey,
  )
  const next = staffMessage(
    { ...input, id: 9, staffId: 3, name: 'Morgan Lab' },
    binding,
  )
  assert.notEqual(first.idempotencyKey, next.idempotencyKey)
  assert.notEqual(first.__openclaw.senderId, next.__openclaw.senderId)
  const thread = 'f'.repeat(64)
  assert.notEqual(
    first.idempotencyKey,
    staffMessage({ ...input, thread }, { ...binding, thread }).idempotencyKey,
  )
})

test('rejects private, mismatched, stale and malformed messages', () => {
  for (const change of [
    { private: true },
    { private: undefined },
    { role: 'customer' },
    { staffId: 0 },
    { id: 7 },
    { conversation: 23 },
    { sessionId: 'other' },
    { thread: '3'.repeat(64) },
    { owner: '4'.repeat(64) },
    { name: 'A\nB' },
    { text: ' ' },
    { text: 'a'.repeat(8001) },
  ])
    assert.throws(() => staffMessage({ ...input, ...change }, binding))
  assert.throws(() => staffMessage(input, null))
  assert.throws(() =>
    staffMessage(input, { ...binding, session_key: 'agent:support-lab:main' }),
  )
})
