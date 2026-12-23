import { createHash } from 'node:crypto'

export function staffMessage(input, binding) {
  if (
    !binding ||
    !/^[a-f0-9]{64}$/.test(input.thread) ||
    !/^[a-f0-9]{64}$/.test(input.owner) ||
    binding.thread !== input.thread ||
    binding.owner !== input.owner ||
    binding.conversation !== input.conversation ||
    binding.session_id !== input.sessionId ||
    !/^agent:support-lab:dashboard:[a-f0-9-]{36}$/.test(binding.session_key) ||
    !Number.isSafeInteger(input.id) ||
    input.id <= binding.last_message ||
    !Number.isSafeInteger(input.staffId) ||
    input.staffId < 1 ||
    input.role !== 'staff' ||
    input.private !== false ||
    typeof input.name !== 'string' ||
    !input.name.trim() ||
    input.name.length > 128 ||
    /[\p{Cc}\p{Cf}]/u.test(input.name) ||
    typeof input.text !== 'string' ||
    !input.text.trim() ||
    input.text.length > 8000
  )
    throw Error('Invalid public staff event')
  const id = createHash('sha256')
    .update(input.thread + ':' + input.id)
    .digest('hex')
  return {
    role: 'user',
    content:
      '[Chatwoot · ' + input.name + ' · sent to customer]\n' + input.text,
    timestamp: Date.now(),
    idempotencyKey: 'chatwoot:' + id,
    __openclaw: {
      senderName: input.name,
      senderIsOwner: false,
      senderId: 'chatwoot:' + input.staffId,
    },
  }
}
