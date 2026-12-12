import { HttpError } from './authz'
import type { chatwootClaimsConfig } from './chatwoot-claims'
import { processChatwootDelivery } from './chatwoot-delivery'
import { CHATWOOT_REVIEW_DELAY } from './chatwoot-inbound'
import { processChatwootProvision } from './chatwoot-provision'
import type { ConsoleDb } from './db'

type Desk = NonNullable<ReturnType<typeof chatwootClaimsConfig>>
type PendingReview = {
  id: string
  ticketId: string
  title: string
  kind: 'message' | 'conversation' | 'destination'
  attemptedAt: number
  conversationId: number | null
  contactId: number
  excerpt: string | null
}

export async function listChatwootRecovery(
  db: ConsoleDb,
  desk: Desk,
  now = Date.now()
) {
  const inboxes = [...desk.inboxIds]
  const due = now - CHATWOOT_REVIEW_DELAY
  const [messages, conversations, held] = await Promise.all([
    db
      .prepare(
        `
      SELECT CAST(d.message_id AS TEXT) AS id, t.id AS "ticketId", t.title,
             'message' AS kind, d.attempted_at AS "attemptedAt",
             l.conversation_id AS "conversationId", l.contact_id AS "contactId",
             SUBSTR(m.body, 1, 120) AS excerpt
        FROM support_chatwoot_delivery d
        JOIN support_messages m ON m.id = d.message_id
        JOIN support_tickets t ON t.id = m.ticket_id
        JOIN support_chatwoot_links l ON l.ticket_id = t.id
       WHERE d.remote_message_id IS NULL AND d.attempted_at <= ? AND l.destination_blocked = 0
         AND l.account_id = ? AND l.inbox_id IN (${inboxes.map(() => '?').join(', ')})
       ORDER BY d.attempted_at, d.message_id LIMIT 30
    `
      )
      .bind(due, desk.accountId, ...inboxes)
      .all<PendingReview>(),
    desk.provision
      ? db
          .prepare(
            `
      SELECT p.ticket_id AS id, p.ticket_id AS "ticketId", t.title,
             'conversation' AS kind, p.attempted_at AS "attemptedAt",
             NULL AS "conversationId", p.contact_id AS "contactId", NULL AS excerpt
        FROM support_chatwoot_provision p JOIN support_tickets t ON t.id = p.ticket_id
       WHERE p.attempted_at <= ?
         AND NOT EXISTS (SELECT 1 FROM support_chatwoot_links l WHERE l.ticket_id = p.ticket_id)
       ORDER BY p.attempted_at, p.ticket_id LIMIT 30
    `
          )
          .bind(due)
          .all<PendingReview>()
      : undefined,
    db
      .prepare(
        `
        SELECT t.id, t.id AS "ticketId", t.title,
               'destination' AS kind, l.destination_blocked AS "attemptedAt",
               l.conversation_id AS "conversationId", l.contact_id AS "contactId", NULL AS excerpt
          FROM support_chatwoot_links l JOIN support_tickets t ON t.id = l.ticket_id
         WHERE l.destination_blocked > 0
           AND l.account_id = ? AND l.inbox_id IN (${inboxes.map(() => '?').join(', ')})
         ORDER BY l.destination_blocked DESC, l.ticket_id LIMIT 30
      `
      )
      .bind(desk.accountId, ...inboxes)
      .all<PendingReview>(),
  ])
  const uncertainSends = [
    ...messages.results,
    ...(conversations?.results ?? []),
  ]
    .sort((a, b) => a.attemptedAt - b.attemptedAt)
    .slice(0, 30)
  return [...held.results, ...uncertainSends]
}

export async function retryChatwootSend(
  db: ConsoleDb,
  desk: Desk,
  kind: unknown,
  id: unknown,
  attemptedAt: unknown,
  now = Date.now()
) {
  if (
    typeof id !== 'string' ||
    typeof attemptedAt !== 'number' ||
    !Number.isSafeInteger(attemptedAt) ||
    attemptedAt <= 0
  )
    throw new HttpError(400, 'Select a send to review.')
  if (
    kind === 'message' &&
    /^[1-9]\d{0,15}$/.test(id) &&
    Number.isSafeInteger(Number(id))
  )
    return processChatwootDelivery(
      db,
      desk.reader,
      desk,
      desk.platformInboxId,
      now,
      { id: Number(id), attemptedAt }
    )
  if (
    kind === 'conversation' &&
    /^s[0-9a-hjkmnp-tv-z]{9}$/.test(id) &&
    desk.provision
  )
    return processChatwootProvision(db, desk.reader, desk.provision, now, {
      id,
      attemptedAt,
    })
  throw new HttpError(400, 'Select a send to review.')
}
