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

export async function realChatwoot(load, data) {
  const { accountId, inboxId, token, identityKey, webhookSecret } = profile()
  const { createChatwootReader, platformContactIdentifier } =
    await load('chatwoot-api')
  const { processChatwootProvision } = await load('chatwoot-provision')
  const { processChatwootDelivery } = await load('chatwoot-delivery')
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
        `SELECT l.conversation_id,l.contact_id,t.account_id,t.opened_by
    FROM support_chatwoot_links l JOIN support_tickets t ON l.ticket_id=t.id WHERE l.ticket_id=? AND l.account_id=? AND l.inbox_id=? AND l.destination_blocked=0`
      )
      .bind(ticket, accountId, inboxId)
      .first()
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
    listen: (draft) =>
      listen({ load, db, reader, accountId, inboxId, webhookSecret, draft }),
    runtime(base) {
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
          // Re-seeding a desk must never attach its recycled numeric IDs to older transcripts.
          const key = (...parts) =>
            createHmac('sha256', identityKey)
              .update(JSON.stringify(parts))
              .digest('hex')
          const text = await generate({
            ...turn,
            thread: key('thread', accountId, inboxId, turn.conversation),
            owner: key(
              'owner',
              binding.staffAccount,
              binding.agent,
              conversationScope
            ),
          })
          if (typeof text !== 'string' || !text.trim()) return null
          if (/<[^>]+>|tool_calls|function_calls|tool_search/i.test(text))
            return 'Staff review needed.'
          return text
        },
      }
    },
    async syncTitle() {},
  }
}
