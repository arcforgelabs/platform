import { Miniflare, convertV4MiniflareOptions } from 'miniflare'
import { readFileSync } from 'node:fs'
import { afterAll, beforeAll, beforeEach, describe, expect, it } from 'vitest'
import { notifications } from '../account/delivery'
import {
  noticeStore,
  readPreference,
  savePreference,
} from '../account/notice-store'
import { supportNotices } from '../account/support-notices'
import { d1Data } from '../db'
import { handleApi, type Env } from '../index'
import type { AccountsDirectory, Role } from '../keycloak'

const OWNER = '11111111-1111-4111-8111-111111111111'
const ADMIN = '22222222-2222-4222-8222-222222222222'
const USER = '33333333-3333-4333-8333-333333333333'
const USER2 = '44444444-4444-4444-8444-444444444444'
const STAFF = '55555555-5555-4555-8555-555555555555'
const OUTSIDER = '66666666-6666-4666-8666-666666666666'
const ORIGIN = 'https://platform.example'
const ACC = 'cqrs00'
const STAFF_ACC = 'cstaf0'

const records = [
  { name: 'cqrs00', account: ACC, label: 'Quarry', hostname: 'q.example' },
  { name: 'bqrs01', account: ACC, label: 'Ops', hostname: 'o.example' },
  { name: 'bzzz02', account: 'cothr0', label: 'Other', hostname: 'z.example' },
]

let mf: Miniflare
let db: D1Database

beforeAll(async () => {
  mf = new Miniflare(
    convertV4MiniflareOptions({
      workers: [
        {
          name: 'tickets-d1',
          modules: true,
          compatibilityDate: '2026-10-01',
          script: 'export default { fetch() { return new Response("") } }',
          d1Databases: { CHECKOUT_DB: 'tickets' },
        },
      ],
    })
  )
  db = (await mf.getD1Database(
    'CHECKOUT_DB',
    'tickets-d1'
  )) as unknown as D1Database
  for (const file of [
    '0003_account_audit.sql',
    '0020_support_tickets.sql',
    '0031_chatwoot_ticket_links.sql',
  ]) {
    const sql = readFileSync(`worker/migrations/${file}`, 'utf8').replace(
      /--.*$/gm,
      ''
    )
    await db.batch(
      sql
        .split(';')
        .filter((s) => s.trim())
        .map((s) => db.prepare(s))
    )
  }
  const schema = readFileSync('worker/account/0049.sql', 'utf8')
  const pg = db as unknown as {
    alterTestSchema?: (sql: string) => Promise<void>
  }
  if (pg.alterTestSchema)
    await pg.alterTestSchema(
      'BEGIN; SET LOCAL ROLE console_owner; SET LOCAL search_path=console;' +
        schema +
        readFileSync('worker/account/25-policy.sql', 'utf8') +
        'COMMIT;'
    )
  else
    await db.batch(
      schema
        .replace(/--.*$/gm, '')
        .split(';')
        .filter((q) => q.trim())
        .map((q) => db.prepare(q))
    )
}, 60000)
afterAll(async () => {
  await mf?.dispose()
})
beforeEach(async () => {
  await db.batch([
    db.prepare('DELETE FROM account_audit'),
    db.prepare('DELETE FROM support_messages'),
    db.prepare('DELETE FROM support_tickets'),
  ])
})

const roles: Record<string, Role> = {
  [OWNER]: 'owner',
  [ADMIN]: 'admin',
  [USER]: 'member',
  [USER2]: 'member',
}
// USER2 is on the no-access list of box bqrs01.
const dir = {
  roleOf: async (account: string, uid: string) =>
    account === ACC
      ? (roles[uid] ?? null)
      : account === STAFF_ACC && uid === STAFF
        ? 'owner'
        : null,
  inGroup: async (account: string, uid: string, group: string) =>
    account === ACC && uid === USER2 && group === 'boxes/bqrs01/blocked',
} as unknown as AccountsDirectory

const env = (): Env =>
  ({
    ASSETS: {} as Fetcher,
    CLAWS: {
      get: async () => JSON.stringify(records),
    } as unknown as KVNamespace,
    ACCESS_TEAM_DOMAIN: 'https://team.cloudflareaccess.com',
    ACCESS_AUD: 'aud',
    CONSOLE_ORIGIN: ORIGIN,
    CHECKOUT_DB: db,
    STAFF_ACCOUNT_ID: STAFF_ACC,
  }) as unknown as Env

async function call(
  uid: string,
  method: string,
  path: string,
  body?: unknown
): Promise<{ status: number; data: Wire }> {
  const text = body === undefined ? undefined : JSON.stringify(body)
  const res = await handleApi(
    new Request(`${ORIGIN}${path}`, {
      method,
      body: text,
      headers: text
        ? {
            origin: ORIGIN,
            'content-type': 'application/json',
            'content-length': String(text.length),
          }
        : { origin: ORIGIN },
    }),
    env(),
    {
      verify: async () => ({
        email: `${uid.slice(0, 4)}@quarry.example`,
        name: uid.slice(0, 4),
        uid,
        orgs: [ACC],
      }),
      directory: dir,
    }
  )
  return { status: res.status, data: await res.json().catch(() => null) }
}

// The JSON the routes send, loosely: the test reads fields by name.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Wire = any

const base = `/api/accounts/${ACC}/tickets`

it('checks account and staff grants before looking up external support claims', async () => {
  expect(
    (
      await call(USER, 'POST', '/api/staff/tickets/issue-claim', {
        inboxId: 7,
        conversationId: 113,
      })
    ).status
  ).toBe(404)
  expect(
    (await call(OUTSIDER, 'POST', `${base}/claim`, { code: 'fixture' })).status
  ).toBe(404)
  expect(
    (
      await call(STAFF, 'POST', '/api/staff/tickets/issue-claim', {
        inboxId: 7,
        conversationId: 113,
      })
    ).data.error
  ).toBe('Support inbox is not connected.')
})

describe('support tickets, customer side', () => {
  it('saves one preference revision and claims one public reply across consumers', async () => {
    const system = d1Data(db).system()
    const scoped = await d1Data(db).forAccount(ACC)
    const pref = await readPreference(scoped, {
      accountId: ACC,
      recipientId: USER,
      channel: 'email',
      category: 'support.reply',
    })
    const first = await savePreference(scoped, { ...pref, enabled: true })
    expect(first).toBeTruthy()
    expect(await savePreference(scoped, pref)).toBeNull()
    const calls: string[] = []
    const q = notifications({
      enabled: true,
      directory: dir,
      store: noticeStore(system, ACC),
      preference: (d) => readPreference(system, d),
      audience: async () => ({ scope: null }),
      destination: async () => ({
        email: 'recipient@example.test',
        verified: true,
        bounced: false,
      }),
      send: async (n) => {
        calls.push(n.key)
        return 'sent'
      },
    })
    const d = {
      ...first!,
      eventId: 'public-reply',
      target: null,
      incidentId: null,
    }
    const [a, b] = await Promise.all([q.enqueue(d), q.enqueue(d)])
    expect(a).toBeTruthy()
    await Promise.all([q.dispatch(a!), q.dispatch(b!)])
    expect(calls).toEqual([a])
    expect(
      await savePreference(system, { ...first!, enabled: false })
    ).toBeTruthy()
    expect(await q.enqueue({ ...d, eventId: 'later' })).toBeNull()
  })
  it('delivers a public staff reply once and rechecks the box when sending', async () => {
    const system = d1Data(db).system()
    const pref = await readPreference(system, {
      accountId: ACC,
      recipientId: USER2,
      channel: 'inbox',
      category: 'support.reply',
    })
    await savePreference(system, { ...pref, enabled: true })
    const calls: unknown[] = []
    const lane = supportNotices({
      enabled: true,
      since: Date.now() - 1000,
      directory: dir,
      db: system,
      account: ACC,
      destination: async () => null,
      send: async (n) => {
        calls.push(n)
        return 'sent'
      },
    })
    const made = await call(USER2, 'POST', base, { body: 'Help' })
    const path = '/api/staff/tickets/' + made.data.ticket.id
    const post = async (body: string) =>
      expect(
        (await call(STAFF, 'POST', path + '/messages', { body })).status
      ).toBeLessThan(300)
    await post('Private details excluded')
    await Promise.all([lane.publish(), lane.publish()])
    await Promise.all([lane.drain(), lane.drain()])
    expect(calls).toHaveLength(1)
    expect(JSON.stringify(calls)).not.toContain('Private details')
    await post(
      'Helper asks to check channel connections on cw42km for 15 minutes to find missed replies. No messages or SSH access. Chat #111'
    )
    await lane.publish()
    expect(await lane.drain()).toBe(0)
    await post('Another reply')
    await lane.publish()
    expect(
      (await call(STAFF, 'PUT', path, { box: 'bqrs01' })).status
    ).toBeLessThan(300)
    expect(await lane.drain()).toBe(1)
    expect(calls).toHaveLength(1)
  })
  it('creates one request on concurrent sends and checks the original payload on retry', async () => {
    const data = {
      body: 'Something stopped',
      requestId: 'create-request-original',
    }
    const post = () => call(USER, 'POST', base, data)
    const [a, b] = await Promise.all([post(), post()])
    expect([a.status, b.status].sort()).toEqual([200, 201])
    expect(a.data.ticket.id).toBe(b.data.ticket.id)
    expect((await post()).data.ticket.title).toBe('Support request')
    expect(
      (await call(USER, 'POST', base, { ...data, title: 'Changed' })).status
    ).toBe(409)
    const list = await call(USER, 'GET', base)
    expect(list.data.creationKeys).toBe(true)
    expect(list.data.tickets).toHaveLength(1)
    expect((await call(USER2, 'POST', base, data)).data.ticket.id).not.toBe(
      a.data.ticket.id
    )
  })
  it('persists a safe fallback when a customer supplies only a description', async () => {
    const made = await call(USER, 'POST', base, {
      body: 'Private text stays out of the title',
    })
    expect(made.status).toBe(201)
    const saved = await call(USER, 'GET', base + '/' + made.data.ticket.id)
    expect(saved.data.ticket.title).toBe('Support request')
    expect(saved.data.messages).toHaveLength(1)
  })
  it('replays the accepted reply without reopening the ticket or allowing changed input', async () => {
    const made = await call(USER, 'POST', base, { body: 'Hello' })
    const path = base + '/' + made.data.ticket.id
    const payload = { body: 'Follow up', requestId: 'same-message-key' }
    const send = () => call(USER, 'POST', path + '/messages', payload)
    const [first, second] = await Promise.all([send(), send()])
    expect(first.data.messageId).toBeTypeOf('number')
    expect(second.data.messageId).toBe(first.data.messageId)
    await call(USER, 'PUT', path, { state: 'closed' })
    expect((await send()).data.messageId).toBe(first.data.messageId)
    expect(
      (
        await call(USER, 'POST', path + '/messages', {
          ...payload,
          body: 'Changed',
        })
      ).status
    ).toBe(409)
    expect(
      (await call(USER2, 'POST', path + '/messages', payload)).status
    ).toBe(404)
    const read = await call(USER, 'GET', path)
    expect(read.data.ticket.state).toBe('closed')
    expect(read.data.messages).toHaveLength(2)
  })
  it('opens, lists, reads, answers and closes a ticket', async () => {
    const made = await call(USER, 'POST', base, {
      title: 'Agent stopped answering',
      body: 'Since 9 am it does not reply on WhatsApp.',
      box: 'cqrs00',
    })
    expect(made.status).toBe(201)
    const id = made.data.ticket.id as string
    expect(id).toMatch(/^s[0-9a-hjkmnp-tv-z]{9}$/)
    expect(made.data.ticket).toMatchObject({
      box: 'cqrs00',
      state: 'open',
      source: 'console',
    })

    // The Owner sees it; another User does not.
    const owner = await call(OWNER, 'GET', base)
    expect(owner.data.tickets.map((t: { id: string }) => t.id)).toEqual([id])
    expect((await call(USER2, 'GET', base)).data.tickets).toEqual([])
    expect((await call(USER2, 'GET', `${base}/${id}`)).status).toBe(404)

    // Staff answer: the ticket waits on the customer.
    expect(
      (
        await call(STAFF, 'POST', `/api/staff/tickets/${id}/messages`, {
          body: 'We restarted the WhatsApp link. Try now.',
        })
      ).status
    ).toBe(201)
    let read = await call(USER, 'GET', `${base}/${id}`)
    expect(read.data.ticket.state).toBe('waiting')
    expect(read.data.messages.map((m: { kind: string }) => m.kind)).toEqual([
      'customer',
      'staff',
    ])

    // The customer's reply hands it back to Arc Forge.
    await call(USER, 'POST', `${base}/${id}/messages`, {
      body: 'Works, thanks',
    })
    read = await call(USER, 'GET', `${base}/${id}`)
    expect(read.data.ticket.state).toBe('open')

    expect(
      (await call(USER, 'PUT', `${base}/${id}`, { state: 'closed' })).status
    ).toBe(200)
    expect(
      (await call(USER, 'PUT', `${base}/${id}`, { state: 'waiting' })).status
    ).toBe(400)
    read = await call(USER, 'GET', `${base}/${id}`)
    expect(read.data.ticket.state).toBe('closed')
    expect(
      (
        await call(USER, 'PUT', base + '/' + id, {
          state: 'open',
          expectedUpdated: 'stale',
        })
      ).status
    ).toBe(409)

    const audit = await db
      .prepare('SELECT action FROM account_audit ORDER BY id')
      .all<{ action: string }>()
    expect(audit.results.map((r) => r.action)).toEqual([
      'support.ticket',
      'support.staff.reply',
      'support.closed',
    ])
  })

  it('hides a ticket about a box the person is blocked from', async () => {
    const made = await call(ADMIN, 'POST', base, {
      title: 'Ops box slow',
      body: 'It takes a minute to answer.',
      box: 'bqrs01',
    })
    expect(made.status).toBe(201)
    // USER2 is blocked from bqrs01, so cannot name it either.
    expect(
      (
        await call(USER2, 'POST', base, {
          title: 'x',
          body: 'y',
          box: 'bqrs01',
        })
      ).status
    ).toBe(400)
    expect((await call(OWNER, 'GET', base)).data.tickets).toHaveLength(1)
  })

  it('lets an Owner or Admin change the box a ticket is for, not a User', async () => {
    const made = await call(USER, 'POST', base, { title: 'x', body: 'y' })
    const id = made.data.ticket.id
    expect(made.data.ticket).toMatchObject({ box: null, originBox: null })
    expect(
      (await call(USER, 'PUT', `${base}/${id}`, { box: 'cqrs00' })).status
    ).toBe(403)
    expect(
      (await call(ADMIN, 'PUT', `${base}/${id}`, { box: 'bzzz02' })).status
    ).toBe(400)
    expect(
      (await call(ADMIN, 'PUT', `${base}/${id}`, { box: 'cqrs00' })).status
    ).toBe(200)
    const read = await call(USER, 'GET', `${base}/${id}`)
    expect(read.data.ticket).toMatchObject({ box: 'cqrs00', originBox: null })
    expect(
      (await call(STAFF, 'PUT', `/api/staff/tickets/${id}`, { box: null }))
        .status
    ).toBe(200)
    expect((await call(USER, 'GET', `${base}/${id}`)).data.ticket.box).toBe(
      null
    )
  })

  it('refuses bad input, other accounts and outsiders', async () => {
    expect(
      (await call(USER, 'POST', base, { title: '', body: 'y' })).status
    ).toBe(400)
    expect(
      (await call(USER, 'POST', base, { title: 'x', body: 'y', extra: 1 }))
        .status
    ).toBe(400)
    expect(
      (await call(USER, 'POST', base, { title: 'x', body: 'y', box: 'bzzz02' }))
        .status
    ).toBe(400)
    expect((await call(OUTSIDER, 'GET', base)).status).toBe(404)
    expect((await call(USER, 'GET', '/api/staff/tickets')).status).toBe(404)
  })
})

describe('support tickets, staff side', () => {
  it('lists every account by state and sets a state', async () => {
    const a = await call(USER, 'POST', base, { title: 'One', body: 'b' })
    await call(OWNER, 'POST', base, { title: 'Two', body: 'b' })
    const id = a.data.ticket.id
    expect(
      (
        await call(STAFF, 'PUT', `/api/staff/tickets/${id}`, {
          state: 'closed',
        })
      ).status
    ).toBe(200)
    const open = await call(STAFF, 'GET', '/api/staff/tickets?state=open')
    expect(open.data.tickets.map((t: { title: string }) => t.title)).toEqual([
      'Two',
    ])
    const all = await call(STAFF, 'GET', '/api/staff/tickets')
    expect(all.data.tickets).toHaveLength(2)
    expect(
      (await call(STAFF, 'PUT', `/api/staff/tickets/${id}`, { state: 'done' }))
        .status
    ).toBe(400)
  })
})
