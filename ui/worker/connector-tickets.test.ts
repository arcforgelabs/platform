import { Miniflare, convertV4MiniflareOptions } from 'miniflare'
import { readFileSync } from 'node:fs'
import { afterAll, beforeAll, beforeEach, describe, expect, it } from 'vitest'
import { handleConnectorTickets } from './connector-tickets'
import { consoleData } from './data'
import { handleApi, type Env } from './index'
import type { AccountsDirectory, Role } from './keycloak'
import {
  DEFAULT_ACCESS,
  levelFor,
  mayOpen,
  type TicketAccess,
} from './ticket-access'

const ACC = 'cqrs00'
// A, B and C are boxes of the account; Z is another account's box.
const A = 'bqrsa1'
const B = 'bqrsb2'
const C = 'bqrsc3'
const Z = 'bzzzz4'
const OWNER = '11111111-1111-4111-8111-111111111111'
const USER = '33333333-3333-4333-8333-333333333333'
const ORIGIN = 'https://platform.example'

const records = [
  { name: A, account: ACC, label: 'Reef', hostname: 'a.example' },
  { name: B, account: ACC, label: 'Ops', hostname: 'b.example' },
  { name: C, account: ACC, label: 'Sales', hostname: 'c.example' },
  { name: Z, account: 'cothr0', label: 'Other', hostname: 'z.example' },
]
const claws = {
  get: async () => JSON.stringify(records),
} as unknown as KVNamespace

const access = (over: Partial<TicketAccess>): TicketAccess => ({
  ...DEFAULT_ACCESS,
  own: 'none',
  ...over,
})

describe('agent ticket levels', () => {
  const t = (box: string | null, originBox: string | null) => ({
    box,
    originBox,
  })
  it('gives each level only the tickets it names', () => {
    // own: tickets A opened, whatever box they are for.
    const own = access({ own: 'write' })
    expect(levelFor(own, A, t(B, A))).toBe('write')
    expect(levelFor(own, A, t(A, null))).toBe('none')
    // for: tickets for A, whoever opened them.
    const forA = access({ for: 'read' })
    expect(levelFor(forA, A, t(A, B))).toBe('read')
    expect(levelFor(forA, A, t(B, A))).toBe('none')
    // boxes: opened by B, or for B, apart.
    const named = access({ boxes: { [B]: { opened: 'read', for: 'none' } } })
    expect(levelFor(named, A, t(C, B))).toBe('read')
    expect(levelFor(named, A, t(B, C))).toBe('none')
    const namedFor = access({
      boxes: { [B]: { opened: 'none', for: 'write' } },
    })
    expect(levelFor(namedFor, A, t(B, null))).toBe('write')
    // anyBox: every ticket for a box, not one for no box.
    const any = access({ anyBox: 'read' })
    expect(levelFor(any, A, t(C, null))).toBe('read')
    expect(levelFor(any, A, t(null, null))).toBe('none')
    // account: everything.
    expect(levelFor(access({ account: 'read' }), A, t(null, null))).toBe('read')
    // The highest match wins.
    expect(
      levelFor(access({ own: 'read', account: 'write' }), A, t(null, A))
    ).toBe('write')
  })

  it('opens tickets only with write on its own and on the target', () => {
    expect(mayOpen(DEFAULT_ACCESS, A, A)).toBe(true)
    expect(mayOpen(DEFAULT_ACCESS, A, null)).toBe(true)
    expect(mayOpen(DEFAULT_ACCESS, A, B)).toBe(false)
    expect(
      mayOpen(
        { ...DEFAULT_ACCESS, boxes: { [B]: { opened: 'none', for: 'write' } } },
        A,
        B
      )
    ).toBe(true)
    expect(mayOpen(access({ account: 'write' }), A, A)).toBe(false)
  })
})

let mf: Miniflare
let db: D1Database

beforeAll(async () => {
  mf = new Miniflare(
    convertV4MiniflareOptions({
      workers: [
        {
          name: 'agent-tickets',
          modules: true,
          compatibilityDate: '2026-10-01',
          script: 'export default { fetch() { return new Response("") } }',
          d1Databases: { CHECKOUT_DB: 'agent-tickets' },
        },
      ],
    })
  )
  db = (await mf.getD1Database(
    'CHECKOUT_DB',
    'agent-tickets'
  )) as unknown as D1Database
  for (const file of [
    '0003_account_audit.sql',
    '0020_support_tickets.sql',
    '0021_ticket_agent_access.sql',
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
}, 60000)
afterAll(async () => {
  await mf?.dispose()
})
beforeEach(async () => {
  await db.batch([
    db.prepare('DELETE FROM account_audit'),
    db.prepare('DELETE FROM support_messages'),
    db.prepare('DELETE FROM support_tickets'),
    db.prepare('DELETE FROM ticket_agent_access'),
  ])
})

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Wire = any
async function agent(
  box: string,
  method: string,
  path: string,
  body?: unknown
): Promise<{ status: number; data: Wire }> {
  const res = await handleConnectorTickets(
    new Request(`${ORIGIN}${path}`, {
      method,
      body: body === undefined ? undefined : JSON.stringify(body),
      headers: { 'content-type': 'application/json' },
    }),
    // As connector-api.ts does: the box's own account scope.
    await consoleData({ CHECKOUT_DB: db, CLAWS: claws })!.forAccount(
      records.find((r) => r.name === box)!.account
    ),
    box,
    claws
  )
  return { status: res.status, data: await res.json().catch(() => null) }
}

const roles: Record<string, Role> = { [OWNER]: 'owner', [USER]: 'member' }
const blockedB = `boxes/${B}/blocked`
const dir = {
  roleOf: async (account: string, uid: string) =>
    account === ACC ? (roles[uid] ?? null) : null,
  inGroup: async (account: string, uid: string, path: string) =>
    account === ACC && uid === USER && path === blockedB,
  memberGroupPaths: async (account: string, uid: string) =>
    new Set(account === ACC && uid === USER ? [`/${blockedB}`] : []),
} as unknown as AccountsDirectory

async function person(
  uid: string,
  method: string,
  path: string,
  body?: unknown
) {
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
    {
      ASSETS: {} as Fetcher,
      CLAWS: claws,
      ACCESS_TEAM_DOMAIN: 'https://team.cloudflareaccess.com',
      ACCESS_AUD: 'aud',
      CONSOLE_ORIGIN: ORIGIN,
      CHECKOUT_DB: db,
    } as unknown as Env,
    {
      verify: async () => ({
        email: 'p@q.example',
        name: 'p',
        uid,
        orgs: [ACC],
      }),
      directory: dir,
    }
  )
  return {
    status: res.status,
    data: (await res.json().catch(() => null)) as Wire,
  }
}

const accessPath = (box: string) => `/api/claws/${box}/ticket-access`

describe('agent tickets through the connector', () => {
  it('opens and follows its own tickets by default, and sees no others', async () => {
    const made = await agent(A, 'POST', '/api/connector/tickets', {
      title: 'WhatsApp link dropped',
      body: 'The channel stopped at 9 am.',
    })
    expect(made.status).toBe(201)
    expect(made.data.ticket).toMatchObject({
      box: A,
      originBox: A,
      source: 'agent',
      openedName: 'Reef',
    })
    const id = made.data.ticket.id
    // A person's ticket for A is not the agent's by default.
    await person(OWNER, 'POST', `/api/accounts/${ACC}/tickets`, {
      title: 'Reef is slow',
      body: 'x',
      box: A,
    })
    const list = await agent(A, 'GET', '/api/connector/tickets')
    expect(list.data.tickets.map((t: { id: string }) => t.id)).toEqual([id])
    // B sees none of A's tickets.
    expect((await agent(B, 'GET', `/api/connector/tickets/${id}`)).status).toBe(
      404
    )
    expect(
      (
        await agent(A, 'POST', `/api/connector/tickets/${id}/messages`, {
          body: 'Back now',
        })
      ).status
    ).toBe(201)
    expect(
      (
        await agent(A, 'PUT', `/api/connector/tickets/${id}`, {
          state: 'closed',
        })
      ).status
    ).toBe(200)
    // The Owner sees the agent's ticket and messages.
    const read = await person(
      OWNER,
      'GET',
      `/api/accounts/${ACC}/tickets/${id}`
    )
    expect(read.data.ticket.state).toBe('closed')
    expect(read.data.messages.map((m: { kind: string }) => m.kind)).toEqual([
      'agent',
      'agent',
    ])
  })

  it('shows each reply origin only to people who can see that box', async () => {
    const tickets = `/api/accounts/${ACC}/tickets`
    const made = await person(USER, 'POST', tickets, {
      title: 'Reef is slow',
      body: 'The channel is delayed.',
      box: A,
    })
    expect(made.status).toBe(201)
    const id = made.data.ticket.id
    const connector = `/api/connector/tickets/${id}`
    expect(
      (await person(OWNER, 'PUT', accessPath(A), { for: 'write' })).status
    ).toBe(200)
    expect(
      (
        await person(OWNER, 'PUT', accessPath(B), {
          boxes: { [A]: { for: 'write' } },
        })
      ).status
    ).toBe(200)
    expect(
      (
        await agent(A, 'POST', `${connector}/messages`, {
          body: 'Reef replied.',
        })
      ).status
    ).toBe(201)
    expect(
      (
        await agent(B, 'POST', `${connector}/messages`, {
          body: 'Ops replied.',
        })
      ).status
    ).toBe(201)

    const owner = await person(OWNER, 'GET', `${tickets}/${id}`)
    expect(
      owner.data.messages.map((m: { originBox?: string }) => m.originBox)
    ).toEqual([undefined, A, B])
    const member = await person(USER, 'GET', `${tickets}/${id}`)
    expect(
      member.data.messages.map((m: { originBox?: string }) => m.originBox)
    ).toEqual([undefined, A, undefined])
    expect(member.data.messages[2].author).toBe('OpenClaw')
    const agentRead = await agent(A, 'GET', connector)
    expect(agentRead.data.messages[1]).not.toHaveProperty('originBox')
  })

  it('follows the levels an Owner sets, read apart from write', async () => {
    const theirs = await person(OWNER, 'POST', `/api/accounts/${ACC}/tickets`, {
      title: 'For Ops',
      body: 'x',
      box: B,
    })
    const id = theirs.data.ticket.id
    expect((await agent(A, 'GET', `/api/connector/tickets/${id}`)).status).toBe(
      404
    )
    // A User may not set it; the Owner gives A read on tickets for B.
    expect(
      (await person(USER, 'PUT', accessPath(A), { own: 'write' })).status
    ).toBe(403)
    const set = await person(OWNER, 'PUT', accessPath(A), {
      own: 'write',
      boxes: { [B]: { for: 'read' } },
    })
    expect(set.status).toBe(200)
    expect(set.data.access.boxes).toEqual({
      [B]: { opened: 'none', for: 'read' },
    })
    expect((await agent(A, 'GET', `/api/connector/tickets/${id}`)).status).toBe(
      200
    )
    expect(
      (
        await agent(A, 'POST', `/api/connector/tickets/${id}/messages`, {
          body: 'hi',
        })
      ).status
    ).toBe(403)
    // Opening a ticket for B needs write there.
    expect(
      (
        await agent(A, 'POST', '/api/connector/tickets', {
          title: 't',
          body: 'b',
          box: B,
        })
      ).status
    ).toBe(403)
    // Another account's box is refused in the access and in a ticket.
    expect(
      (
        await person(OWNER, 'PUT', accessPath(A), {
          boxes: { [Z]: { for: 'read' } },
        })
      ).status
    ).toBe(400)
    expect(
      (
        await agent(A, 'POST', '/api/connector/tickets', {
          title: 't',
          body: 'b',
          box: Z,
        })
      ).status
    ).toBe(400)
    const audit = await db
      .prepare(
        "SELECT action, actor_uid FROM account_audit WHERE action = 'box.ticket-access'"
      )
      .all()
    expect(audit.results).toEqual([
      { action: 'box.ticket-access', actor_uid: OWNER },
    ])
  })

  it('refuses extra keys and large bodies', async () => {
    expect(
      (
        await agent(A, 'POST', '/api/connector/tickets', {
          title: 't',
          body: 'b',
          box: A,
          x: 1,
        })
      ).status
    ).toBe(400)
    expect(
      (
        await agent(A, 'POST', '/api/connector/tickets', {
          title: 't',
          body: 'b'.repeat(20000),
        })
      ).status
    ).toBe(400)
  })
})
