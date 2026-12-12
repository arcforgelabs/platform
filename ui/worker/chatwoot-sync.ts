import {
  ChatwootApiError,
  createChatwootReader,
  readLinkedChatwootConversation,
} from './chatwoot-api'
import { processChatwootDelivery } from './chatwoot-delivery'
import {
  chatwootBridgeScope,
  claimChatwootConversation,
  completeChatwootConversation,
  enqueueChatwootConversation,
  retryChatwootConversation,
  type ChatwootInboundEnv,
  type ClaimedConversation,
} from './chatwoot-inbound'
import type { ChatwootSyncHint } from './chatwoot-webhook'
import type { ConsoleDb } from './db'

type Reader = ReturnType<typeof createChatwootReader>
type Snapshot = Awaited<ReturnType<typeof readLinkedChatwootConversation>>

export const CHATWOOT_INBOUND_CRON = '* * * * *'

export type ChatwootSyncEnv = ChatwootInboundEnv & {
  CHATWOOT_BRIDGE_URL?: string
  CHATWOOT_BRIDGE_API_TOKEN?: string
  CHATWOOT_BRIDGE_PLATFORM_INBOX_ID?: string
}

type TicketLink = {
  ticket_id: string
  contact_id: number
  ticket_updated_at: number
}

function referenceValues(ref: ChatwootSyncHint) {
  return [ref.accountId, ref.inboxId, ref.conversationId]
}

/** The caller supplies a verified contact and an already-authorized Platform account. */
export async function linkChatwootTicket(
  db: ConsoleDb,
  ref: ChatwootSyncHint,
  ticket: { id: string; account: string },
  verifiedContactId: number
) {
  if (!Number.isSafeInteger(verifiedContactId) || verifiedContactId < 1)
    throw new Error('Verified Chatwoot contact required')

  await db
    .prepare(
      `
    INSERT INTO support_chatwoot_links
      (ticket_id, account_id, inbox_id, conversation_id, contact_id)
    SELECT id, ?, ?, ?, ? FROM support_tickets
      WHERE id = ? AND account_id = ?
    ON CONFLICT DO NOTHING
  `
    )
    .bind(...referenceValues(ref), verifiedContactId, ticket.id, ticket.account)
    .run()

  const link = await db
    .prepare(
      `
    SELECT 1 AS linked
      FROM support_chatwoot_links l JOIN support_tickets t ON t.id = l.ticket_id
     WHERE l.account_id = ? AND l.inbox_id = ? AND l.conversation_id = ?
       AND l.contact_id = ? AND t.id = ? AND t.account_id = ?
  `
    )
    .bind(...referenceValues(ref), verifiedContactId, ticket.id, ticket.account)
    .first()
  if (!link)
    throw new Error('Chatwoot conversation cannot be linked to this ticket')
  await enqueueChatwootConversation(db, ref)
}

async function findLink(db: ConsoleDb, ref: ChatwootSyncHint) {
  return db
    .prepare(
      `
    SELECT l.ticket_id, l.contact_id, t.updated_at AS ticket_updated_at
      FROM support_chatwoot_links l JOIN support_tickets t ON t.id = l.ticket_id
     WHERE l.account_id = ? AND l.inbox_id = ? AND l.conversation_id = ?
  `
    )
    .bind(...referenceValues(ref))
    .first<TicketLink>()
}

async function applySnapshot(
  db: ConsoleDb,
  claim: ClaimedConversation,
  link: TicketLink,
  snapshot: Snapshot,
  now: number
) {
  const currentLease = `
    account_id = ? AND inbox_id = ? AND conversation_id = ?
    AND lease_token = ? AND revision = ? AND lease_until > ?
  `
  const leaseArgs = [
    ...referenceValues(claim),
    claim.leaseToken,
    claim.revision,
    now,
  ]
  const hasLease = `EXISTS (SELECT 1 FROM support_chatwoot_inbound WHERE ${currentLease})`
  const applied = `EXISTS (
    SELECT 1 FROM support_chatwoot_links
     WHERE ticket_id = ? AND applied_revision = ? AND remote_updated_at = ?
  ) AND ${hasLease}`
  const writeArgs = [
    link.ticket_id,
    claim.revision,
    snapshot.updatedAt,
    ...leaseArgs,
  ]
  const lastPublicMessageAt = snapshot.messages.reduce(
    (latest, message) => Math.max(latest, Math.round(message.createdAt * 1000)),
    0
  )

  await db.batch([
    // Hold the queue row through the batch so a new revision cannot interrupt
    // the write or make stale data eligible after an expired lease is reclaimed.
    db
      .prepare(
        `
      UPDATE support_chatwoot_inbound SET lease_until = lease_until WHERE ${currentLease}
    `
      )
      .bind(...leaseArgs),
    db
      .prepare(
        `
      UPDATE support_tickets SET state = ?, updated_at = ?
       WHERE id = ? AND updated_at = ? AND (state <> ? OR updated_at < ?)
         AND EXISTS (
           SELECT 1 FROM support_chatwoot_links
            WHERE ticket_id = ?
              AND (remote_updated_at IS NULL OR remote_updated_at < ?)
         )
         AND ${hasLease}
    `
      )
      .bind(
        snapshot.state,
        now,
        link.ticket_id,
        link.ticket_updated_at,
        snapshot.state,
        lastPublicMessageAt,
        link.ticket_id,
        snapshot.updatedAt,
        ...leaseArgs
      ),
    db
      .prepare(
        `
      UPDATE support_chatwoot_links SET remote_updated_at = ?, applied_revision = ?
       WHERE ticket_id = ? AND contact_id = ?
         AND (remote_updated_at IS NULL OR remote_updated_at <= ?) AND ${hasLease}
    `
      )
      .bind(
        snapshot.updatedAt,
        claim.revision,
        link.ticket_id,
        link.contact_id,
        snapshot.updatedAt,
        ...leaseArgs
      ),
    ...snapshot.messages.map((message) =>
      db
        .prepare(
          `
        INSERT INTO support_messages
          (ticket_id, author_uid, author_name, author_kind, body, at,
           chatwoot_message_id, chatwoot_seen_revision)
        SELECT ?, ?, ?, ?, ?, ?, ?, ? WHERE ${applied}
          AND NOT EXISTS (
            SELECT 1 FROM support_chatwoot_delivery d
              JOIN support_messages native ON native.id = d.message_id
             WHERE native.ticket_id = ?
               AND (
                 d.remote_message_id = ?
                 OR (d.source_id = ? AND native.body = ?
                     AND (CASE WHEN native.author_kind = 'staff'
                               THEN 'outgoing' ELSE 'incoming' END) = ?)
               )
          )
        ON CONFLICT (ticket_id, chatwoot_message_id) DO UPDATE SET
          body = excluded.body, chatwoot_seen_revision = excluded.chatwoot_seen_revision
      `
        )
        .bind(
          link.ticket_id,
          `chatwoot:${claim.accountId}:${claim.inboxId}`,
          message.direction === 'incoming' ? 'Customer' : 'Arc Forge Support',
          message.direction === 'incoming' ? 'customer' : 'staff',
          message.text,
          Math.round(message.createdAt * 1000),
          message.id,
          claim.revision,
          ...writeArgs,
          link.ticket_id,
          message.id,
          message.sourceId ?? null,
          message.text,
          message.direction
        )
    ),
    db
      .prepare(
        `
      DELETE FROM support_messages
       WHERE ticket_id = ? AND chatwoot_message_id IS NOT NULL
         AND chatwoot_seen_revision <> ?
         AND ${applied}
    `
      )
      .bind(link.ticket_id, claim.revision, ...writeArgs),
  ])
}

export async function processChatwootInbound(db: ConsoleDb, reader: Reader) {
  const claim = await claimChatwootConversation(db)
  if (!claim) return 'idle'
  try {
    const link = await findLink(db, claim)
    if (!link) {
      // Keep unmatched conversations available for staff association.
      await retryChatwootConversation(db, claim, Date.now() + 15 * 60_000)
      return 'unmatched'
    }
    const snapshot = await readLinkedChatwootConversation(reader, {
      ...claim,
      contactId: link.contact_id,
    })
    await applySnapshot(db, claim, link, snapshot, Date.now())
    await completeChatwootConversation(db, claim)
    return 'processed'
  } catch (error) {
    const delay =
      error instanceof ChatwootApiError && error.status === 409
        ? 60_000
        : 5 * 60_000
    await retryChatwootConversation(db, claim, Date.now() + delay)
    throw error
  }
}

export async function flushChatwootInbound(
  env: ChatwootSyncEnv,
  db: ConsoleDb
) {
  const scope = chatwootBridgeScope(env)
  const origin = env.CHATWOOT_BRIDGE_URL
  const token = env.CHATWOOT_BRIDGE_API_TOKEN
  if (!scope || !origin || !token) return
  const reader = createChatwootReader({ ...scope, origin, token })
  const platformInbox = Number(env.CHATWOOT_BRIDGE_PLATFORM_INBOX_ID)
  const outcomes = await Promise.allSettled([
    processChatwootInbound(db, reader),
    scope.inboxIds.has(platformInbox)
      ? processChatwootDelivery(db, reader, scope.accountId, platformInbox)
      : undefined,
  ])
  for (const result of outcomes)
    if (result.status === 'rejected') throw result.reason
}
