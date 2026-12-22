// Postgres-backed subset of the Chatwoot API inbox. No network fallback.
import { createHmac, randomUUID } from 'node:crypto'

export async function localChatwoot(pg, load, data) {
  const { createChatwootReader, platformContactIdentifier } =
    await load('chatwoot-api')
  const { importContactSeen } = await load('support-read')
  const identityKey = randomUUID(),
    token = randomUUID()
  const accountId = 1,
    inboxId = 2
  await pg.exec(`CREATE SCHEMA IF NOT EXISTS chatwoot;
CREATE TABLE IF NOT EXISTS chatwoot.conversations(
 display_id bigint PRIMARY KEY,contact_id bigint NOT NULL,source_id text NOT NULL,
 ticket_id text UNIQUE NOT NULL,contact_last_seen_at timestamptz);
INSERT INTO chatwoot.conversations(display_id,contact_id,source_id,ticket_id)
 SELECT 51,81,'contact-local-81',id FROM console.support_tickets WHERE id='sa00000000'
 ON CONFLICT DO NOTHING;
INSERT INTO console.support_chatwoot_links(ticket_id,account_id,inbox_id,conversation_id,contact_id)
 SELECT ticket_id,1,2,display_id,contact_id FROM chatwoot.conversations ON CONFLICT DO NOTHING;
UPDATE console.support_messages SET chatwoot_message_id=id+1000 WHERE ticket_id='sa00000000' AND author_kind='staff' AND chatwoot_message_id IS NULL;`)
  const one = async (sql, args) => (await pg.query(sql, args)).rows[0]
  const reader = createChatwootReader(
    {
      origin: 'https://desk.invalid',
      token,
      accountId,
      inboxIds: new Set([inboxId]),
    },
    async (url, init) => {
      const path = url.pathname
      const denied = () => new Response(null, { status: 403 })
      if (
        path.startsWith('/api/') &&
        init.headers.Authorization !== 'Bearer ' + token
      )
        return denied()
      if (path === '/api/v1/accounts/1/inboxes/2')
        return Response.json({
          id: 2,
          channel_type: 'Channel::Api',
          hmac_mandatory: true,
          inbox_identifier: 'local-api',
        })
      const row = await one(
        `SELECT c.*,t.opened_by,t.account_id,coalesce(m.chatwoot_message_id,d.remote_message_id) as chatwoot_message_id FROM chatwoot.conversations c
 JOIN console.support_tickets t ON t.id=c.ticket_id JOIN console.support_messages m ON c.ticket_id=m.ticket_id LEFT JOIN console.support_chatwoot_delivery d on d.message_id=m.id
 WHERE display_id=$1 ORDER BY m.at DESC,m.id DESC LIMIT 1`,
        [Number(path.split('/').at(init.method === 'POST' ? -2 : -1))]
      )
      if (!row) return denied()
      const identifier = await platformContactIdentifier(
        row.account_id,
        row.opened_by
      )
      if (path === '/api/v1/accounts/1/conversations/' + row.display_id)
        return Response.json({
          account_id: 1,
          inbox_id: 2,
          id: row.display_id,
          status: 'open',
          updated_at: Math.floor(Date.now() / 1000),
          meta: {
            channel: 'Channel::Api',
            hmac_verified: true,
            sender: { id: row.contact_id, identifier },
          },
          contact_last_seen_at: Math.floor(
            Number(row.contact_last_seen_at) / 1000
          ),
          last_non_activity_message: {
            id: row.chatwoot_message_id,
            conversation: { contact_inbox: { source_id: row.source_id } },
          },
        })
      if (
        init.method !== 'POST' ||
        init.headers.Authorization ||
        path !==
          '/public/api/v1/inboxes/local-api/contacts/' +
            row.source_id +
            '/conversations/' +
            row.display_id +
            '/update_last_seen' ||
        JSON.parse(init.body).identifier_hash !==
          createHmac('sha256', identityKey).update(identifier).digest('hex')
      )
        return denied()
      await pg.query(
        'update chatwoot.conversations set contact_last_seen_at=now() where display_id=$1',
        [row.display_id]
      )
      return new Response(null, { status: 200 })
    }
  )
  return {
    config: () => ({
      reader,
      accountId,
      platformInboxId: inboxId,
      provision: { inboxId, identityKey },
    }),
    async reconcile() {
      const { rows } = await pg.query(
        'select c.*,t.opened_by from chatwoot.conversations c join console.support_tickets t on t.id=c.ticket_id where contact_last_seen_at is not null'
      )
      for (const row of rows) {
        const current = await reader.conversation({
          accountId,
          inboxId,
          conversationId: row.display_id,
        })
        if (current.contactLastSeen)
          await importContactSeen(
            data.system(),
            row.ticket_id,
            row.opened_by,
            current.contactLastSeen
          )
      }
    },
  }
}
