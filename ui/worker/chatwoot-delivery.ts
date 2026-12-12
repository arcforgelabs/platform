import {
  ChatwootRateLimit,
  recoverPlatformMessage,
  type ChatwootPlatformMessage,
  type createChatwootReader,
} from './chatwoot-api'
import type { chatwootBridgeScope } from './chatwoot-inbound'
import type { ConsoleDb } from './db'

type Reader = ReturnType<typeof createChatwootReader>
type Scope = NonNullable<ReturnType<typeof chatwootBridgeScope>>
const RECOVERY_DELAY = 60_000

type PendingMessage = {
  id: number
  account_id: number
  inbox_id: number
  conversation_id: number
  contact_id: number
  author_kind: string
  body: string
  channel: 'email' | 'sms' | null
}

export async function processChatwootDelivery(
  db: ConsoleDb,
  reader: Reader,
  scope: Scope,
  platformInboxId: number,
  now = Date.now()
) {
  const inboxes = [...scope.inboxIds]
  const pending = await db
    .prepare(
      `
    SELECT m.id, l.account_id, l.inbox_id, l.conversation_id, l.contact_id,
           m.author_kind, m.body, c.channel
      FROM support_chatwoot_links l JOIN support_messages m ON m.ticket_id = l.ticket_id
      LEFT JOIN support_chatwoot_delivery d ON d.message_id = m.id
      LEFT JOIN support_chatwoot_claims c ON c.account_id = l.account_id
        AND c.conversation_id = l.conversation_id AND c.inbox_id = l.inbox_id
        AND c.contact_id = l.contact_id AND c.claimed_ticket_id = l.ticket_id
     WHERE l.account_id = ? AND l.inbox_id IN (${inboxes.map(() => '?').join(', ')})
       AND (l.inbox_id = ? OR c.channel IS NOT NULL) AND m.chatwoot_message_id IS NULL
       AND d.remote_message_id IS NULL AND (d.check_at IS NULL OR d.check_at <= ?)
     ORDER BY CASE WHEN d.attempted_at IS NULL THEN 0 ELSE 1 END, m.id
     LIMIT 1
  `
    )
    .bind(
      scope.accountId,
      ...inboxes,
      scope.inboxIds.has(platformInboxId) ? platformInboxId : 0,
      now
    )
    .first<PendingMessage>()
  if (!pending) return 'idle'

  await db
    .prepare(
      `
    INSERT INTO support_chatwoot_delivery (message_id, source_id)
    VALUES (?, ?) ON CONFLICT (message_id) DO NOTHING
  `
    )
    .bind(pending.id, `arcforge-message:${crypto.randomUUID()}`)
    .run()
  const delivery = await db
    .prepare(
      `
    SELECT source_id, attempted_at FROM support_chatwoot_delivery
     WHERE message_id = ? AND remote_message_id IS NULL AND check_at <= ?
  `
    )
    .bind(pending.id, now)
    .first<{ source_id: string; attempted_at: number | null }>()
  if (!delivery) return 'idle'

  const link = {
    accountId: pending.account_id,
    inboxId: pending.inbox_id,
    conversationId: pending.conversation_id,
    contactId: pending.contact_id,
  }
  const message: ChatwootPlatformMessage = {
    sourceId: delivery.source_id,
    ...platformMessage(pending),
  }
  let remoteId: number | undefined
  let attempted = false
  try {
    remoteId =
      delivery.attempted_at === null
        ? await reader.sendPlatformMessage(link, message, async () => {
            const result = await db
              .prepare(
                `
            UPDATE support_chatwoot_delivery SET attempted_at = ?, check_at = ?
             WHERE message_id = ? AND attempted_at IS NULL AND remote_message_id IS NULL
          `
              )
              .bind(now, now + RECOVERY_DELAY, pending.id)
              .run()
            attempted = result.meta.changes === 1
            return attempted
          })
        : await recoverPlatformMessage(reader, link, message)
  } catch (error) {
    if (attempted && error instanceof ChatwootRateLimit) {
      await db
        .prepare(
          `
        UPDATE support_chatwoot_delivery SET attempted_at = NULL, check_at = ?
         WHERE message_id = ? AND attempted_at = ? AND remote_message_id IS NULL
      `
        )
        .bind(
          Math.max(now + RECOVERY_DELAY, error.retryAt ?? 0),
          pending.id,
          now
        )
        .run()
      return 'rate-limited'
    }
    await delayCheck(db, pending.id, now)
    throw error
  }

  if (remoteId === undefined) {
    await delayCheck(db, pending.id, now)
    return 'awaiting-receipt'
  }
  await db
    .prepare(
      `
    UPDATE support_chatwoot_delivery SET remote_message_id = ?
     WHERE message_id = ? AND remote_message_id IS NULL
  `
    )
    .bind(remoteId, pending.id)
    .run()
  return 'delivered'
}

function platformMessage(
  pending: PendingMessage
): Omit<ChatwootPlatformMessage, 'sourceId'> {
  if (!pending.channel)
    return {
      text: pending.body,
      direction: pending.author_kind === 'staff' ? 'outgoing' : 'incoming',
    }
  const label =
    pending.author_kind === 'agent'
      ? 'OpenClaw'
      : pending.author_kind === 'staff'
        ? 'Arc Forge Support'
        : 'Customer'
  // The customer already sees their message in Platform. Give staff the
  // context in Chatwoot without sending the customer a second copy.
  return {
    text: `${label} replied in Platform Support:\n\n${pending.body}`,
    direction: 'outgoing',
    noteChannel: pending.channel,
  }
}

async function delayCheck(db: ConsoleDb, messageId: number, now: number) {
  await db
    .prepare(
      `
    UPDATE support_chatwoot_delivery SET check_at = ?
     WHERE message_id = ? AND remote_message_id IS NULL AND check_at < ?
  `
    )
    .bind(now + RECOVERY_DELAY, messageId, now + RECOVERY_DELAY)
    .run()
}
