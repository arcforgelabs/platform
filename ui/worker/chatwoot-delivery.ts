import {
  findPlatformMessage,
  readLinkedChatwootConversation,
  type ChatwootPlatformMessage,
  type createChatwootReader,
} from './chatwoot-api'
import type { ConsoleDb } from './db'

type Reader = ReturnType<typeof createChatwootReader>
const RECOVERY_DELAY = 60_000

type PendingMessage = {
  id: number
  account_id: number
  inbox_id: number
  conversation_id: number
  contact_id: number
  author_kind: string
  body: string
}

export async function processChatwootDelivery(
  db: ConsoleDb,
  reader: Reader,
  accountId: number,
  platformInboxId: number,
  now = Date.now()
) {
  const pending = await db
    .prepare(
      `
    SELECT m.id, l.account_id, l.inbox_id, l.conversation_id, l.contact_id,
           m.author_kind, m.body
      FROM support_chatwoot_links l JOIN support_messages m ON m.ticket_id = l.ticket_id
      LEFT JOIN support_chatwoot_delivery d ON d.message_id = m.id
     WHERE l.account_id = ? AND l.inbox_id = ? AND m.chatwoot_message_id IS NULL
       AND d.remote_message_id IS NULL AND (d.check_at IS NULL OR d.check_at <= ?)
     ORDER BY CASE WHEN d.attempted_at IS NULL THEN 0 ELSE 1 END, m.id
     LIMIT 1
  `
    )
    .bind(accountId, platformInboxId, now)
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
    text: pending.body,
    direction: pending.author_kind === 'staff' ? 'outgoing' : 'incoming',
  }
  let remoteId: number | undefined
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
            return result.meta.changes === 1
          })
        : findPlatformMessage(
            await readLinkedChatwootConversation(reader, link),
            message
          )
  } catch (error) {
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
