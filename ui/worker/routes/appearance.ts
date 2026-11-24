// An agent's look (Samuel, 24 Nov 2026): an Owner or Admin may pick the
// agent's pixel mascot from the card's menu. Everyone on the box then sees it.
//
//   PUT /api/claws/:box/mascot  {mascot}   one of the 20 mascot names
//
// The Worker gives each box a mascot when it is first listed
// (agent-appearance.ts); this changes that saved choice.
import mascotSprites from '../../src/components/mascots.json'
import { audit } from '../audit'
import { authorizeBox, HttpError } from '../authz'
import { parseClaws } from '../claws'
import { json, type Route } from './context'

const MASCOT = /^\/api\/claws\/([bc][0-9a-hjkmnp-tv-z]{5})\/mascot$/
const names = new Set(Object.keys(mascotSprites))

export const handleAppearance: Route = async (request, ctx) => {
  const m = MASCOT.exec(ctx.url.pathname)
  if (!m) return null
  if (request.method !== 'PUT')
    return json({ error: 'method not allowed' }, 405)
  if (!ctx.db || !ctx.dir) return json({ error: 'not connected' }, 404)
  const record = parseClaws(await ctx.claws.get('claws')).find(
    (r) => r.name === m[1] && r.account
  )
  if (!record) throw new HttpError(404, 'not found')
  await authorizeBox(
    ctx.dir,
    ctx.identity,
    record.account!,
    record.name,
    'boxes.appearance.manage'
  )
  let value: unknown
  try {
    value = await request.json()
  } catch {
    value = null
  }
  const mascot =
    typeof value === 'object' &&
    value !== null &&
    !Array.isArray(value) &&
    Object.keys(value).length === 1
      ? (value as { mascot?: unknown }).mascot
      : undefined
  if (typeof mascot !== 'string' || !names.has(mascot))
    return json({ error: 'send {"mascot": <one of the mascot names>}' }, 400)
  // The row exists once the box has been listed, as it is before its card
  // (and this menu) can show.
  const done = await ctx.db
    .prepare('UPDATE agent_appearance SET mascot = ?1 WHERE box_id = ?2')
    .bind(mascot, record.name)
    .run()
  if (!done.meta.changes) return json({ error: 'not found' }, 404)
  await audit(ctx, record.account!, 'box.mascot', `${record.name}/${mascot}`)
  return json({ mascot })
}
