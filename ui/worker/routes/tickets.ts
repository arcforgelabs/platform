// Support tickets (support-tickets.ts holds the store).
//
// Customer, any role in the account (authz.ts: support.tickets):
//   GET  /api/accounts/:id/tickets                  -> {tickets, role}
//   POST /api/accounts/:id/tickets  {title, body, box?}
//   GET  /api/accounts/:id/tickets/:t               -> {ticket, messages}
//   POST /api/accounts/:id/tickets/:t/messages  {body}
//   PUT  /api/accounts/:id/tickets/:t  {state: 'open' | 'closed'}
//   PUT  /api/accounts/:id/tickets/:t  {box: <box ID> | null}  Owner, Admin
// A User sees and answers only the tickets they opened. A ticket for, or
// opened by, a box the person is blocked from is gone for them, as the box
// is.
//
// Staff, Admin or Support (staff.ts: staff.tickets):
//   GET  /api/staff/tickets?state=open|waiting|closed  -> {tickets}
//   GET  /api/staff/tickets/:t                      -> {ticket, messages}
//   POST /api/staff/tickets/:t/messages  {body, state?}
//   PUT  /api/staff/tickets/:t  {state} or {box: <box ID> | null}
// Each staff change is also written to the customer's audit list.
import { audit } from '../audit'
import { authorize, blockedFrom, blockedPath, HttpError } from '../authz'
import { parseClaws } from '../claws'
import { authorizeStaff } from '../staff'
import {
  BODY_MAX,
  createTicket,
  getTicket,
  listTickets,
  readBody,
  reply,
  setBox,
  setState,
  STATES,
  text,
  type Ticket,
  ticketMessages,
  type TicketState,
  TITLE_MAX,
} from '../support-tickets'
import { json, type Route, type RouteContext } from './context'

const T = 's[0-9a-hjkmnp-tv-z]{9}'
const ACCOUNT = new RegExp(
  `^/api/accounts/(c[0-9a-hjkmnp-tv-z]{5})/tickets(?:/(${T})(/messages)?)?$`
)
const STAFF = new RegExp(`^/api/staff/tickets(?:/(${T})(/messages)?)?$`)
const BOX_ID = /^[bc][0-9a-hjkmnp-tv-z]{5}$/
const PICK_BOX = "Pick one of the account's agents, or none."

// The box a request names, checked to be one of the account's boxes; null
// for none.
async function accountBox(
  ctx: RouteContext,
  account: string,
  value: unknown
): Promise<string | null> {
  if (value === undefined || value === null || value === '') return null
  if (typeof value !== 'string' || !BOX_ID.test(value))
    throw new HttpError(400, PICK_BOX)
  const record = parseClaws(await ctx.claws.get('claws')).find(
    (r) => r.name === value && r.account === account
  )
  if (!record) throw new HttpError(400, PICK_BOX)
  return record.name
}

export const handleTickets: Route = async (request, ctx) => {
  const path = ctx.url.pathname
  const staff = STAFF.exec(path)
  if (staff) return staffRoute(request, ctx, staff[1], !!staff[2])
  const m = ACCOUNT.exec(path)
  if (!m) return null
  return customerRoute(request, ctx, m[1], m[2], !!m[3])
}

async function customerRoute(
  request: Request,
  ctx: RouteContext,
  account: string,
  ticketId: string | undefined,
  messages: boolean
): Promise<Response> {
  if (!ctx.dir || !ctx.data) return json({ error: 'not connected' }, 404)
  const role = await authorize(
    ctx.dir,
    ctx.identity,
    account,
    'support.tickets'
  )
  const uid = ctx.identity.uid
  const db = await ctx.data.forAccount(account)
  // Owners see every box; others lose the boxes they are blocked from.
  const blocked = new Map<string, Promise<boolean>>()
  let groupPaths: Promise<ReadonlySet<string>> | undefined
  const hidden = async (box: string | null) => {
    if (!box || role === 'owner') return false
    if (uid && ctx.dir?.memberGroupPaths) {
      groupPaths ??= ctx.dir.memberGroupPaths(account, uid)
      return (await groupPaths).has(`/${blockedPath(box)}`)
    }
    const check = blocked.get(box) ?? blockedFrom(ctx.dir!, account, box, uid)
    blocked.set(box, check)
    return check
  }
  const gone = async (t: Ticket) =>
    (await hidden(t.box)) || (await hidden(t.originBox))
  const mayRead = async (t: Ticket) =>
    t.account === account &&
    (role !== 'member' || t.openedBy === uid) &&
    !(await gone(t))

  if (!ticketId) {
    if (request.method === 'GET') {
      const all = await listTickets(db, {
        account,
        by: role === 'member' ? uid : undefined,
      })
      const tickets: Ticket[] = []
      for (const t of all) if (!(await gone(t))) tickets.push(t)
      return json({ tickets, role })
    }
    if (request.method !== 'POST')
      return json({ error: 'method not allowed' }, 405)
    const v = await readBody(
      request,
      ['title', 'body', 'box'],
      'send {title, body, box?}'
    )
    const box = await accountBox(ctx, account, v.box)
    if (await hidden(box)) throw new HttpError(400, PICK_BOX)
    const ticket = await createTicket(db, {
      account,
      box,
      originBox: null,
      title: text(v.title, TITLE_MAX, 'a title'),
      body: text(v.body, BODY_MAX, 'the details'),
      by: uid,
      name: ctx.identity.name || 'Customer',
      kind: 'customer',
    })
    await audit(ctx, account, 'support.ticket', ticket.id)
    return json({ ticket }, 201)
  }

  const ticket = await getTicket(db, ticketId)
  if (!ticket || !(await mayRead(ticket))) throw new HttpError(404, 'not found')
  if (messages) {
    if (request.method !== 'POST')
      return json({ error: 'method not allowed' }, 405)
    const v = await readBody(request, ['body'], 'send {body}')
    await reply(db, ticket, {
      by: uid,
      name: ctx.identity.name || 'Customer',
      kind: 'customer',
      body: text(v.body, BODY_MAX, 'a reply'),
      // A customer's reply hands the ticket back to Arc Forge.
      state: 'open',
    })
    return json({ ok: true }, 201)
  }
  if (request.method === 'GET')
    return json({
      ticket,
      messages: await ticketMessages(
        db,
        ticket.id,
        async (box) => !(await hidden(box))
      ),
    })
  if (request.method !== 'PUT')
    return json({ error: 'method not allowed' }, 405)
  const v = await readBody(request, ['state', 'box'], 'send {state} or {box}')
  if ('box' in v) {
    if (role === 'member' || 'state' in v) throw new HttpError(403, 'forbidden')
    const box = await accountBox(ctx, account, v.box)
    if (await hidden(box)) throw new HttpError(400, PICK_BOX)
    await setBox(db, ticket.id, box)
    await audit(ctx, account, 'support.box', `${ticket.id}/${box ?? '-'}`)
    return json({ ok: true })
  }
  if (v.state !== 'open' && v.state !== 'closed')
    throw new HttpError(400, 'A customer can close or open a ticket again.')
  await setState(db, ticket.id, v.state)
  await audit(ctx, account, `support.${v.state}`, ticket.id)
  return json({ ok: true })
}

async function staffRoute(
  request: Request,
  ctx: RouteContext,
  ticketId: string | undefined,
  messages: boolean
): Promise<Response> {
  await authorizeStaff(ctx.dir, ctx.staffAccount, ctx.identity, 'staff.tickets')
  if (!ctx.data) return json({ error: 'not connected' }, 404)
  // Staff work across accounts.
  const db = ctx.data.system()
  if (!ticketId) {
    if (request.method !== 'GET')
      return json({ error: 'method not allowed' }, 405)
    const s = ctx.url.searchParams.get('state')
    const state = STATES.find((x) => x === s)
    return json({ tickets: await listTickets(db, { state }) })
  }
  const ticket = await getTicket(db, ticketId)
  if (!ticket) throw new HttpError(404, 'not found')
  const pickState = (value: unknown, fallback?: TicketState) => {
    if (value === undefined && fallback) return fallback
    const state = STATES.find((x) => x === value)
    if (!state) throw new HttpError(400, 'state is open, waiting or closed')
    return state
  }
  if (messages) {
    if (request.method !== 'POST')
      return json({ error: 'method not allowed' }, 405)
    const v = await readBody(request, ['body', 'state'], 'send {body, state?}')
    const state = pickState(v.state, 'waiting')
    await reply(db, ticket, {
      by: ctx.identity.uid,
      name: ctx.identity.name || 'Arc Forge support',
      kind: 'staff',
      body: text(v.body, BODY_MAX, 'a reply'),
      state,
    })
    await audit(ctx, ticket.account, 'support.staff.reply', ticket.id)
    return json({ ok: true }, 201)
  }
  if (request.method === 'GET')
    return json({
      ticket,
      messages: await ticketMessages(db, ticket.id, () => true),
    })
  if (request.method !== 'PUT')
    return json({ error: 'method not allowed' }, 405)
  const v = await readBody(request, ['state', 'box'], 'send {state} or {box}')
  if ('box' in v) {
    if ('state' in v) throw new HttpError(400, 'send {state} or {box}')
    const box = await accountBox(ctx, ticket.account, v.box)
    await setBox(db, ticket.id, box)
    await audit(
      ctx,
      ticket.account,
      'support.staff.box',
      `${ticket.id}/${box ?? '-'}`
    )
    return json({ ok: true })
  }
  const state = pickState(v.state)
  await setState(db, ticket.id, state)
  await audit(ctx, ticket.account, `support.staff.${state}`, ticket.id)
  return json({ ok: true })
}
