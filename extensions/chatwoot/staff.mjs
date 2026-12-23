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
    content: input.text,
    timestamp: Date.now(),
    idempotencyKey: 'chatwoot:' + id,
    __openclaw: {
      senderName: 'Arc Forge · ' + input.name.trim(),
      senderIsOwner: false,
      senderId: 'chatwoot:' + input.staffId,
    },
  }
}

// Only a server-authorised run can label a customer message. Never trust a name in the text.
export function customerMessage(message, sessionKey, pending) {
  if (
    !pending ||
    message.role !== 'user' ||
    sessionKey !== pending.session_key ||
    message.idempotencyKey !== pending.run_id + ':user' ||
    typeof message.content !== 'string' ||
    createHash('sha256').update(message.content).digest('hex') !==
      pending.digest ||
    typeof pending.name !== 'string' ||
    !pending.name.trim() ||
    pending.name.length > 128 ||
    /[\p{Cc}\p{Cf}]/u.test(pending.name)
  )
    return
  const meta = {
    ...message.__openclaw,
    senderName: 'Customer · ' + pending.name.trim(),
    senderId: 'chatwoot:customer:' + pending.thread,
    senderIsOwner: false,
  }
  delete meta.senderIdentity
  return { message: { ...message, __openclaw: meta } }
}
