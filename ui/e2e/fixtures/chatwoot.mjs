// Postgres-backed subset of the Chatwoot API inbox. No network fallback.
import { createHmac, randomUUID } from 'node:crypto'

export async function localChatwoot(pg, load, data) {
  const { createChatwootReader, platformContactIdentifier } =
    await load('chatwoot-api')
  const { importContactSeen } = await load('support-read')
  const {processChatwootDelivery}=await load('chatwoot-delivery')
  const identityKey = randomUUID(),
    token = randomUUID()
  const accountId = 1,
    inboxId = 2
  await pg.exec(`CREATE SCHEMA IF NOT EXISTS chatwoot;
CREATE SEQUENCE IF NOT EXISTS chatwoot.local_id START 10000;
CREATE TABLE IF NOT EXISTS chatwoot.messages(
 id serial primary key, conversation_id integer, source_id text unique, content text, mime text, attachment bytea
);
ALTER TABLE chatwoot.messages ADD COLUMN IF NOT EXISTS private boolean NOT NULL DEFAULT false;
ALTER TABLE chatwoot.messages ADD COLUMN IF NOT EXISTS direction integer NOT NULL DEFAULT 0;
CREATE TABLE IF NOT EXISTS chatwoot.conversations(
 display_id bigint PRIMARY KEY,contact_id bigint NOT NULL,source_id text NOT NULL,
 ticket_id text UNIQUE NOT NULL,contact_last_seen_at timestamptz);
ALTER TABLE chatwoot.conversations ADD COLUMN IF NOT EXISTS custom_attributes jsonb NOT NULL DEFAULT '{}';
ALTER TABLE chatwoot.conversations ADD COLUMN IF NOT EXISTS additional_attributes jsonb NOT NULL DEFAULT '{}';
INSERT INTO chatwoot.conversations(display_id,contact_id,source_id,ticket_id)
 SELECT 51,81,'contact-local-81',id FROM console.support_tickets WHERE id='sa00000000'
 ON CONFLICT DO NOTHING;
INSERT INTO console.support_chatwoot_links(ticket_id,account_id,inbox_id,conversation_id,contact_id)
 SELECT ticket_id,1,2,display_id,contact_id FROM chatwoot.conversations ON CONFLICT DO NOTHING;
UPDATE console.support_messages SET chatwoot_message_id=id+1000 WHERE ticket_id='sa00000000' AND author_kind='staff' AND chatwoot_message_id IS NULL;`)
  const one = async (sql, args) => (await pg.query(sql, args)).rows[0]
  const pending = new Map()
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
      if (init.method === 'POST' && path === '/api/v1/accounts/1/conversations') {
        const input = JSON.parse(init.body)
        const ticket = pending.get(input.source_id)
        if (!ticket || input.inbox_id !== inboxId) return denied()
        const created = await one(`INSERT INTO chatwoot.conversations
          (display_id,contact_id,source_id,ticket_id,additional_attributes)
          VALUES(nextval('chatwoot.local_id'),$1,$2,$3,$4::jsonb)
          ON CONFLICT (ticket_id) DO NOTHING RETURNING *`,
          [input.contact_id,input.source_id,ticket,JSON.stringify(input.additional_attributes)])
        if (!created) return Response.json({}, {status:409})
        return Response.json({
          account_id:accountId,inbox_id:inboxId,id:created.display_id,
          additional_attributes:created.additional_attributes,
          meta:{channel:'Channel::Api',hmac_verified:true,
            sender:{id:created.contact_id,identifier:input.identifier}}
        })
      }
      if (init.method === 'GET' && path === '/api/v1/accounts/1/portals/lab/articles' &&
        url.searchParams.get('locale') === 'en' && url.searchParams.get('status') === 'published' && url.searchParams.get('page') === '1')
        return Response.json({meta:{published_count:1,current_page:'1'},payload:[
          {account_id:1,id:1,locale:'en',status:'published',slug:'pair',title:'Pairing code',
           updated_at:1797089000,content:'Open Devices and select Pair. Enter LAB-765432.'}
        ]})
      const page = /^\/api\/v1\/accounts\/1\/conversations\/(\d+)\/messages$/.exec(path)
      if (init.method === 'GET' && page) {
        const result = await pg.query(`SELECT id,conversation_id,source_id,content,private,direction as message_type,
          1 AS account_id,2 AS inbox_id,'text' AS content_type,1797089000 AS created_at
          FROM chatwoot.messages WHERE conversation_id=$1 ORDER BY id DESC LIMIT 20`,[Number(page[1])])
        return Response.json({payload:result.rows})
      }
      const row = await one(
        `SELECT c.*,t.opened_by,t.account_id,coalesce(m.chatwoot_message_id,d.remote_message_id) as chatwoot_message_id FROM chatwoot.conversations c
 JOIN console.support_tickets t ON t.id=c.ticket_id JOIN console.support_messages m ON c.ticket_id=m.ticket_id LEFT JOIN console.support_chatwoot_delivery d on d.message_id=m.id
 WHERE display_id=$1 ORDER BY m.at DESC,m.id DESC LIMIT 1`,
        [Number(path.split('/').at(init.method === 'POST' ? -2 : -1))]
      )
      if (!row) return denied()
      if(init.method==='POST' && path==='/api/v1/accounts/1/conversations/'+row.display_id+'/custom_attributes'){
        const body=JSON.parse(init.body)
        if(body.merge!==true||typeof body.custom_attributes?.arcforge_ticket_title!=='string')return denied()
        await pg.query('UPDATE chatwoot.conversations SET custom_attributes=custom_attributes || $1::jsonb WHERE display_id=$2',[JSON.stringify(body.custom_attributes),row.display_id])
        return new Response(null,{status:204})
      }
      if(init.method==='POST' && path==='/api/v1/accounts/1/conversations/'+row.display_id+'/messages'){
        const multipart=init.body instanceof FormData
        const fields=multipart?Object.fromEntries(init.body):JSON.parse(init.body)
        const file=fields['attachments[]']
        const saved=await one('INSERT INTO chatwoot.messages(conversation_id,source_id,content,mime,attachment,private,direction) VALUES ($1,$2,$3,$4,$5,$6,$7) RETURNING id',[row.display_id,fields.source_id??null,fields.content,file?.type??null,file?Buffer.from(await file.arrayBuffer()):null,String(fields.private)==='true',fields.message_type==='incoming'?0:1])
        return Response.json({id:saved.id,source_id:fields.source_id,content:fields.content,content_type:fields.content_type,
          account_id:1,inbox_id:2,conversation_id:row.display_id,created_at:Math.floor(Date.now()/1000),
          private:String(fields.private)==='true',message_type:fields.message_type==='incoming'?0:1,
          attachments:file?[{file_type:'image'}]:[]})
      }
      const identifier = await platformContactIdentifier(
        row.account_id,
        row.opened_by
      )
      if (path === '/api/v1/accounts/1/conversations/' + row.display_id)
        return Response.json({
          account_id: 1,
          inbox_id: 2,
          id: row.display_id,
          custom_attributes: row.custom_attributes,
          additional_attributes: row.additional_attributes,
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
    async syncTitle(ticket){
      const row=await one('SELECT c.display_id,c.contact_id,t.account_id,t.opened_by,t.title FROM chatwoot.conversations c JOIN console.support_tickets t ON t.id=c.ticket_id WHERE t.id=$1',[ticket])
      if(!row)return
      await reader.syncPlatformTitle({accountId,inboxId,conversationId:row.display_id,contactId:row.contact_id,
        expectedIdentifier:await platformContactIdentifier(row.account_id,row.opened_by)},row.title,
        async()=>!!await one('SELECT 1 FROM console.support_tickets WHERE id=$1 AND title=$2',[ticket,row.title]))
    },
    async deliver(ticket, agent) {
      const record = await one(`SELECT account_id,opened_by,title,state FROM console.support_tickets
        WHERE id=$1 AND source='console' AND NOT EXISTS
          (SELECT 1 FROM chatwoot.conversations WHERE ticket_id=$1)`, [ticket])
      if (record) {
        const reference = 'arcforge-ticket:' + randomUUID()
        const {contact} = await one("SELECT nextval('chatwoot.local_id') AS contact", [])
        const identifier = await platformContactIdentifier(record.account_id,record.opened_by)
        pending.set(reference,ticket)
        try {
          await reader.createPlatformConversation(
            {inboxId,contactId:contact,identifier,reference,agent},
            identityKey,record.title,record.state,async()=>true)
        } finally {
          pending.delete(reference)
        }
      }
      await pg.query(`INSERT INTO console.support_chatwoot_links(ticket_id,account_id,inbox_id,conversation_id,contact_id)
        SELECT ticket_id,1,2,display_id,contact_id FROM chatwoot.conversations WHERE ticket_id=$1 ON CONFLICT DO NOTHING`,[ticket])
      for(let i=0;i<20;i++){
        const result=await processChatwootDelivery(data.system(),reader,{accountId,inboxIds:new Set([inboxId])},inboxId)
        if(result==='idle') break
      }
    },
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
