import { authorizeBox, HttpError } from '../authz'
import { parseClaws } from '../claws'
import { authorizeStaff } from '../staff'
import { json, type Route } from './context'

const ZONE = 'arcforge.space'
const PATH = /^\/api\/claws\/([bc][0-9a-hjkmnp-tv-z]{5})\/address$/
const STAFF = '/api/staff/box-address-requests'
const VERIFY =
  /^\/api\/staff\/high\/box-address-requests\/([bc][0-9a-hjkmnp-tv-z]{5})$/

function inputName(input: unknown): string | null {
  return nameOf(
    input && typeof input === 'object' && 'name' in input ? input.name : null
  )
}

function nameOf(value: unknown): string | null {
  const name = typeof value === 'string' ? value.trim().toLowerCase() : ''
  return /^agent-[a-z0-9]+(?:-[a-z0-9]+)*$/.test(name) && name.length <= 63
    ? name
    : null
}

type Reservation = { name: string; verified_at: number | null }
const select =
  'SELECT name, verified_at FROM box_address_requests WHERE account_id = ? AND box_id = ? AND declined_at IS NULL'

export const handleAddresses: Route = async (request, ctx) => {
  const path = ctx.url.pathname
  const box = PATH.exec(path)
  const verify = VERIFY.exec(path)
  if (!box && !verify && path !== STAFF) return null
  if (!ctx.dir || !ctx.data) throw new HttpError(404, 'not found')
  if (!box) {
    if (!ctx.staffAccount) throw new HttpError(404, 'not found')
    await authorizeStaff(
      ctx.dir,
      ctx.staffAccount,
      ctx.identity,
      verify ? 'staff.addresses.verify' : 'staff.addresses.read'
    )
    const db = ctx.data.system()
    if (path === STAFF && request.method === 'GET') {
      const rows = await db
        .prepare(
          'SELECT name, box_id, account_id, requested_at FROM box_address_requests WHERE verified_at IS NULL AND declined_at IS NULL ORDER BY requested_at LIMIT 100'
        )
        .all()
      return json({ requests: rows.results })
    }
    if (!verify || !['PUT', 'DELETE'].includes(request.method))
      return json({ error: 'method not allowed' }, 405)
    const input = await request.json().catch(() => null)
    const name = inputName(input)
    if (!name) throw new HttpError(400, 'Give the exact verified name.')
    const record = parseClaws(await ctx.claws.get('claws')).find(
      (r) => r.name === verify[1] && r.address_alias === name && r.account
    )
    if (request.method === 'DELETE') {
      if (record)
        return json(
          { error: 'Remove the deployed alias before declining.' },
          409
        )
      const declined = await db
        .prepare(
          'UPDATE box_address_requests SET declined_at = ? WHERE name = ? AND box_id = ? AND verified_at IS NULL AND declined_at IS NULL'
        )
        .bind(Date.now(), name, verify[1])
        .run()
      return declined.meta.changes
        ? json({ declined: true })
        : json({ error: 'No pending request' }, 409)
    }
    if (!record)
      return json(
        { error: 'The address is not in the deployed console inventory.' },
        409
      )
    const result = await db
      .prepare(
        'UPDATE box_address_requests SET verified_at = ? WHERE name = ? AND box_id = ? AND account_id = ? AND verified_at IS NULL AND declined_at IS NULL'
      )
      .bind(Date.now(), name, record.name, record.account)
      .run()
    return result.meta.changes
      ? json({ verified: true })
      : json({ error: 'No pending request' }, 409)
  }

  const records = parseClaws(await ctx.claws.get('claws'))
  const record = records.find((r) => r.name === box[1])
  if (
    !record?.account ||
    record.address_pilot !== true ||
    record.hostname !== `${record.name}.${ZONE}`
  )
    throw new HttpError(404, 'not found')
  await authorizeBox(
    ctx.dir,
    ctx.identity,
    record.account,
    record.name,
    'boxes.addresses.manage'
  )
  const permanentUrl = `https://${record.hostname}/`
  const db = await ctx.data.forAccount(record.account)
  const read = () =>
    db.prepare(select).bind(record.account, record.name).first<Reservation>()
  const view = (row: Reservation | null) => {
    const name = row && nameOf(row.name)
    return {
      permanentUrl,
      request: name
        ? {
            name,
            url:
              row?.verified_at != null && record.address_alias === name
                ? `https://${name}.${ZONE}/`
                : null,
          }
        : null,
    }
  }
  if (request.method === 'GET') return json(view(await read()))
  if (request.method !== 'POST')
    return json({ error: 'method not allowed' }, 405)
  const input = await request.json().catch(() => null)
  const name = inputName(input)
  if (!name)
    throw new HttpError(
      400,
      'Start with agent-. Use letters, numbers and single dashes.'
    )
  const existing = await read()
  if (existing?.name === name) return json(view(existing))
  if (existing)
    return json({ error: 'This Gateway already has a name request.' }, 409)
  if (
    records.some(
      (r) => r.address_alias === name || r.hostname === `${name}.${ZONE}`
    )
  )
    return json({ error: 'This name is not available.' }, 409)
  await db
    .prepare(
      'INSERT INTO box_address_requests (name, box_id, account_id, requested_by, requested_at) VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING'
    )
    .bind(name, record.name, record.account, ctx.identity.uid, Date.now())
    .run()
  const saved = await read()
  if (saved?.name !== name)
    return json({ error: 'This name is not available.' }, 409)
  return json(view(saved))
}
