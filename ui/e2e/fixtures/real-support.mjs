import {handoff,startCopilot} from './support-handoff.mjs'
import { createHmac, randomBytes } from 'node:crypto'
// Linux test profile. Fixed loopback endpoints and no .env or cloud URL fallback.
import { readFileSync } from 'node:fs'
import postgres from 'postgres'
import { listen, generate } from './lab-hooks.mjs'

const profile = () =>
  JSON.parse(readFileSync('/run/arc-support-lab/client.json', 'utf8'))
export async function localPools(load) {
  const { postgres: password } = profile()
  if (!/^[a-f0-9]{64}$/.test(password)) throw Error('Missing lab database')
  const { setup, LOGINS } = await load('pg/setup')
  const { hyperdrivePool, hyperdriveAdmin } = await load('pg/hyperdrive')
  const url = (login, pass) =>
    'postgres://' + login + ':' + pass + '@127.0.0.1:32901/platform'
  const admin = url('postgres', password)
  const keys = Object.fromEntries(
    LOGINS.map((name) => [name, randomBytes(24).toString('hex')])
  )
  await setup(hyperdriveAdmin(admin), keys)
  const sql = postgres(admin, {
    max: 1,
    onnotice: () => {},
    types: {
      numbers: { to: 20, from: [20, 1700], serialize: String, parse: Number },
    },
  })
  // Only seed and fixture queries run as the lab owner. Worker calls use the two production pools.
  const adapter = (client) => ({
    exec: (text) => client.unsafe(text).simple(),
    query: async (text, args = []) => ({
      rows: [...(await client.unsafe(text, args))],
    }),
  })
  return {
    pg: {
      ...adapter(sql),
      transaction: (fn) => sql.begin((tx) => fn(adapter(tx))),
      close: () => sql.end(),
    },
    app: hyperdrivePool(url('console_app_login_a', keys.app_a)),
    system: hyperdrivePool(url('console_system_login_a', keys.system_a)),
  }
}

export async function realChatwoot(load, data, profilePhoto) {
  const { accountId, inboxId, token, identityKey, webhookSecret } = profile()
  const {
    createChatwootReader,
    platformContactIdentifier,
    readLinkedChatwootConversation,
  } = await load('chatwoot-api')
  const { processChatwootProvision } = await load('chatwoot-provision')
  const { processChatwootDelivery } = await load('chatwoot-delivery')
  const { processChatwootStatus } = await load('chatwoot-status')
  const scope = { accountId, inboxIds: new Set([inboxId]) }
  const provision = { inboxId, identityKey }
  const transport = async (url, init) => {
    if (
      url.origin !== 'https://desk.invalid' ||
      !url.pathname.startsWith('/api/v1/accounts/' + accountId + '/')
    )
      throw Error('Lab destination refused')
    const dest = new URL('http://127.0.0.1:32900')
    dest.pathname = url.pathname
    dest.search = url.search
    const response = await fetch(dest, { ...init, redirect: 'error' })
    if (!response.ok)
      console.warn('Lab API', init.method, dest.pathname, response.status)
    return response
  }
  const reader = createChatwootReader(
    { ...scope, token, origin: 'https://desk.invalid' },
    transport
  )
  const { publishedGuides } = await load('support-guides')
  reader.publishedGuide = async (portal, locale, question) => {
    const guides = await publishedGuides(
      async (path) => {
        const response = await transport(
          new URL(path, 'https://desk.invalid'),
          { method: 'GET', headers: { Authorization: 'Bearer ' + token } }
        )
        if (!response.ok) throw Error('Guide fetch failed')
        return response.json()
      },
      'http://127.0.0.1:32900',
      accountId,
      portal,
      locale
    )
    if (!guides?.length) return null
    const words = (s) =>
      new Set(
        s
          .toLowerCase()
          .match(/[a-z0-9]{3,}/g)
          ?.map((w) => w.replace(/(ing|s)$/, ''))
      )
    const query = words(question)
    const score = (s) => [...words(s)].filter((w) => query.has(w)).length
    const rank = (g) => score(g.title) * 3 + score(g.text)
    const top = guides
      .sort((a, b) => rank(b) - rank(a) || a.id - b.id)
      .slice(0, 4)
    // Supply a bounded snapshot even for paraphrases with no title match.
    const selected =
      top.length === 1 || rank(top[0]) > rank(top[1]) + 2
        ? top.slice(0, 1)
        : top
    const text = JSON.stringify(
      selected.map(({ id, title, text, revision }) => ({
        id,
        title,
        text,
        revision,
      }))
    )
    if (text.length > 16000) return null
    return { ...top[0], text, url: selected.map((g) => g.url).join('\n') }
  }
  const db = data.system()
  const link = async (ticket) =>
    db
      .prepare(
        `SELECT l.conversation_id,l.contact_id,t.account_id,t.opened_by,t.opened_name,t.box_id
    FROM support_chatwoot_links l JOIN support_tickets t ON l.ticket_id=t.id WHERE l.ticket_id=? AND l.account_id=? AND l.inbox_id=? AND l.destination_blocked=0`
      )
      .bind(ticket, accountId, inboxId)
      .first()
  function target(binding, conversation, conversationScope) {
    const key = (...parts) =>
      createHmac('sha256', identityKey)
        .update(JSON.stringify(parts))
        .digest('hex')
    return {
      conversation,
      thread: key('thread', accountId, inboxId, conversation),
      owner: key(
        'owner',
        binding.staffAccount,
        binding.agent,
        conversationScope
      ),
    }
  }
  async function ticketScope(ticket, row) {
    const scope = await platformContactIdentifier(
      row.account_id,
      JSON.stringify([row.opened_by, row.box_id])
    )
    return platformContactIdentifier(
      scope,
      JSON.stringify([
        ticket,
        accountId,
        inboxId,
        row.conversation_id,
        row.contact_id,
      ])
    )
  }
  // Only accept a complete public transcript of this verified Platform ticket.
  // The signed event triggers the read but contributes no text or identities.
  async function publicHistory(ticket, input) {
    const row = await link(ticket)
    if (!row || row.conversation_id !== input.conversation) return null
    if (input.conversationScope !== (await ticketScope(ticket, row)))
      return null
    const snapshot = await readLinkedChatwootConversation(reader, {
      accountId,
      inboxId,
      conversationId: row.conversation_id,
      contactId: row.contact_id,
      expectedIdentifier: await platformContactIdentifier(
        row.account_id,
        row.opened_by
      ),
    })
    const latest = snapshot.messages.at(-1)
    if (
      snapshot.channel !== 'Channel::Api' ||
      snapshot.state !== 'open' ||
      (!input.mirror &&
        (latest?.id !== input.message ||
          latest.direction !== 'incoming' ||
          latest.text !== input.question))
    )
      return null
    const { results } = await db
      .prepare(
        `SELECT d.remote_message_id,d.source_id,m.body FROM support_messages m
        JOIN support_chatwoot_delivery d ON d.message_id=m.id
        WHERE m.ticket_id=? AND m.author_kind='customer' AND m.author_uid=? AND d.remote_message_id IS NOT NULL`
      )
      .bind(ticket, row.opened_by)
      .all()
    const delivered = new Map(results.map((m) => [m.remote_message_id, m]))
    const history = []
    for (const m of snapshot.messages) {
      if (m.direction === 'incoming') {
        const record = delivered.get(m.id)
        if (
          !record ||
          record.source_id !== m.sourceId ||
          record.body !== m.text
        )
          return null
        if (m.id !== input.message)
          history.push({ role: 'customer', id:m.id, name:row.opened_name, observed:true, private:false, text: m.text })
      } else {
        if (!m.staffName?.trim()) return null
        history.push({
          role: 'staff',
          private: false,
          id: m.id,
          staffId: m.staffId,
          name: m.staffName,
          text: m.text,
        })
      }
    }
    // Never silently drop a correction from a long conversation.
    return Buffer.byteLength(JSON.stringify(history)) <= 20000
      ? { history, customer: row.opened_name, photo: await profilePhoto(row.account_id, row.opened_by) }
      : null
  }
  // Production runs this queue on a schedule. A failed sync stays queued for
  // the next run and must not fail the customer's saved change.
  async function syncStatus() {
    try {
      for (let i = 0; i < 20; i++) {
        const result = await processChatwootStatus(db, reader, scope, inboxId)
        if (result === 'idle') break
        console.log('Local status', result)
      }
    } catch (error) {
      console.warn('Local status deferred', error.name)
    }
  }
  let control
  async function context(base,conversation) {
    const binding=await base.binding('cstaf0')
    if(binding?.agent!=='blab01'||binding.staffAccount!=='cstaf0') throw Error('Binding')
    const ticket=(await db.prepare('SELECT ticket_id FROM support_chatwoot_links WHERE account_id=? AND inbox_id=? AND conversation_id=? AND destination_blocked=0')
      .bind(accountId,inboxId,conversation).first())?.ticket_id
    const row=ticket && await link(ticket)
    if(!row||row.conversation_id!==conversation) throw Error('Ticket')
    const conversationScope=await ticketScope(ticket,row)
    const snapshot=await publicHistory(ticket,{conversation,conversationScope,mirror:true})
    if(!snapshot?.history.length) throw Error('Timeline')
    return {...target(binding,conversation,conversationScope),...snapshot}
  }
  return {
    config: () => ({ reader, accountId, platformInboxId: inboxId, provision }),
    async deliver(ticket) {
      for (let i = 0; i < 10 && !(await link(ticket)); i++) {
        const result = await processChatwootProvision(db, reader, provision)
        if (result === 'idle') break
        console.log('Local provision', result)
      }
      if (!(await link(ticket))) throw Error('Local Chatwoot link unavailable')
      for (let i = 0; i < 20; i++) {
        const result = await processChatwootDelivery(db, reader, scope, inboxId)
        if (result === 'idle') break
        console.log('Local delivery', result)
      }
    },
    async details(ticket, base) {
      const binding = await base.binding('cstaf0')
      if (binding?.agent !== 'blab01' || binding.staffAccount !== 'cstaf0') return
      const row = await link(ticket)
      if (!row) return
      const scope = await ticketScope(ticket, row)
      const ref = {
        accountId, inboxId, conversationId: row.conversation_id, contactId: row.contact_id,
        expectedIdentifier: await platformContactIdentifier(row.account_id, row.opened_by),
      }
      await reader.verifyLinkedContact(ref, await reader.conversation(ref))
      const result = await generate({
        ...target(binding, row.conversation_id, scope), details: true,
        photo: await profilePhoto(row.account_id, row.opened_by),
      })
      const current = await link(ticket)
      if (!current || scope !== await ticketScope(ticket, current) ||
          result?.conversation !== row.conversation_id || result.privateOnly !== true) return
      return result
    },
    async note(ticket) {
      const row = await link(ticket)
      if (!row) return
      const ref = {
        accountId,
        inboxId,
        conversationId: row.conversation_id,
        contactId: row.contact_id,
        expectedIdentifier: await platformContactIdentifier(
          row.account_id,
          row.opened_by
        ),
      }
      await reader.verifyLinkedContact(ref, await reader.conversation(ref))
      const receipt = await db
        .prepare(
          `SELECT d.draft_note_id FROM support_chatwoot_delivery d JOIN support_messages m ON m.id=d.message_id WHERE m.ticket_id=? AND d.draft_note_id IS NOT NULL ORDER BY m.id DESC LIMIT 1`
        )
        .bind(ticket)
        .first()
      if (!receipt) return
      const url = new URL(
        'https://desk.invalid/api/v1/accounts/' +
          accountId +
          '/conversations/' +
          ref.conversationId +
          '/messages'
      )
      const page = await (
        await transport(url, {
          method: 'GET',
          headers: { Authorization: 'Bearer ' + token },
        })
      ).json()
      const found = page.payload.find(
        (m) =>
          m.id === receipt.draft_note_id &&
          m.private === true &&
          m.conversation_id === ref.conversationId &&
          m.inbox_id === inboxId
      )
      if (found)
        return {
          id: found.id,
          content: found.content,
          conversation: ref.conversationId,
          account: accountId,
        }
    },
    async listen(draft, base) {
      control=handoff({accountId,inboxId,token,context:c=>context(base,c),generate,reader})
      await startCopilot(control.ask)
      setInterval(syncStatus, 15000).unref()
      return listen({
        mention:control.mention,
        async observe(conversation,id) {
          if(!await control.assignment(conversation)) return false
          const snapshot=await context(base,conversation)
          if(snapshot.history.some(m=>m.id===id && m.role==='customer')) {
            const ok=await generate({...snapshot,mirror:true,observe:true,message:id})
            console.log('Local observed',conversation,id,ok===true?'ok':'withheld')
          }
          return true
        },
        load,
        db,
        reader,
        accountId,
        inboxId,
        webhookSecret,
        draft,
        async mirror(conversation, id) {
          const binding = await base.binding('cstaf0')
          if (binding?.agent !== 'blab01' || binding.staffAccount !== 'cstaf0')
            return
          const ticket = (
            await db
              .prepare(
                'SELECT ticket_id FROM support_chatwoot_links WHERE account_id=? AND inbox_id=? AND conversation_id=? AND destination_blocked=0'
              )
              .bind(accountId, inboxId, conversation)
              .first()
          )?.ticket_id
          if (!ticket) return
          const row = await link(ticket)
          if (!row || row.conversation_id !== conversation) return
          const conversationScope = await ticketScope(ticket, row)
          const snapshot = await publicHistory(ticket, {
            conversation,
            conversationScope,
            mirror: true,
          })
          if (!snapshot?.history.some((m) => m.role === 'staff' && m.id === id))
            return
          const ok = await generate({
            ...target(binding, conversation, conversationScope),
            history: snapshot.history,
            mirror: true,
          })
          console.log(
            'Local staff mirror',
            conversation,
            id,
            ok === true ? 'ok' : 'withheld'
          )
        },
      })
    },
    runtime(base, ticket) {
      return {
        ...base,
        async guidedDraft(binding, input) {
          const current = await base.binding('cstaf0')
          if (
            !current ||
            current.revision !== binding.revision ||
            current.agent !== binding.agent
          )
            return null
          const { conversationScope, ...turn } = input
          if (!/^arcforge-[0-9a-f]{64}$/.test(conversationScope)) return null
          if(await control.assignment(turn.conversation)) return null
          const snapshot = await publicHistory(ticket, input)
          if (!snapshot) return null
          const text = await generate({
            ...snapshot,
            ...turn,
            ...target(binding, turn.conversation, conversationScope),
          })
          if (
            await control.assignment(turn.conversation) ||
            JSON.stringify(snapshot) !==
            JSON.stringify(await publicHistory(ticket, input))
          )
            return null
          if (typeof text !== 'string' || !text.trim() || text.trim() === 'NO_REPLY') return null
          if (/<[^>]+>|tool_calls|function_calls|tool_search/i.test(text))
            return 'Staff review needed.'
          return text
        },
      }
    },
    syncStatus,
    async syncTitle() {},
  }
}
