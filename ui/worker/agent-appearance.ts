import mascotSprites from '../src/components/mascots.json'
import shellColors from '../vendor/openclaw-lobsterdex/shell-colors.json'
import type { Claw, ClawRecord } from './claws'

const palettes = Object.keys(shellColors)
const mascots = Object.keys(mascotSprites)

type StoredAppearance = {
  box_id: string
  style: 'lobster' | 'pixel'
  palette: string
  mascot: string | null
  // The agent's own name (migration 0023), or null for the inventory name.
  label: string | null
}

// D1 owns the assignment across users and browsers. Existing agents need one
// read, no write. Prefer unused characters per account; after all 49 are used,
// choose randomly among the least-used ones. The pixel mascot (one of 20) is
// picked the same way, so a new box gets a random one that its account does
// not have yet. The batch runs in order.
export async function withAppearances(
  db: D1Database | undefined,
  claws: Claw[],
  records: ClawRecord[]
): Promise<Claw[]> {
  if (!db || claws.length === 0) return claws
  const select = () =>
    db
      .prepare(
        'SELECT box_id, style, palette, mascot, label FROM agent_appearance WHERE box_id IN (SELECT value FROM json_each(?))'
      )
      .bind(JSON.stringify(claws.map((c) => c.name)))
      .all<StoredAppearance>()
  let saved = await select()
  const known = new Set(saved.results.map((r) => r.box_id))
  const missing = claws.filter((c) => !known.has(c.name))
  // Agents saved before mascots existed (migration 0017).
  const bare = saved.results.filter((r) => !r.mascot).map((r) => r.box_id)
  if (missing.length || bare.length) {
    const account = (name: string) =>
      records.find((r) => r.name === name)?.account ?? 'legacy'
    await db.batch([
      ...missing.map((claw) =>
        db
          .prepare(
            `INSERT INTO agent_appearance (box_id, account_id, palette, mascot)
       SELECT ?1, ?2, value, (
         SELECT m.value FROM json_each(?4) m
         ORDER BY (SELECT COUNT(*) FROM agent_appearance WHERE account_id = ?2 AND mascot = m.value), random()
         LIMIT 1)
       FROM json_each(?3)
       ORDER BY (SELECT COUNT(*) FROM agent_appearance WHERE account_id = ?2 AND palette = value), random()
       LIMIT 1 ON CONFLICT(box_id) DO NOTHING`
          )
          .bind(
            claw.name,
            account(claw.name),
            JSON.stringify(palettes),
            JSON.stringify(mascots)
          )
      ),
      ...bare.map((box) =>
        db
          .prepare(
            `UPDATE agent_appearance SET mascot = (
         SELECT m.value FROM json_each(?2) m
         ORDER BY (SELECT COUNT(*) FROM agent_appearance a WHERE a.account_id = agent_appearance.account_id AND a.mascot = m.value), random()
         LIMIT 1)
       WHERE box_id = ?1 AND mascot IS NULL`
          )
          .bind(box, JSON.stringify(mascots))
      ),
    ])
    // Re-read the persisted winner if another first request assigned it too.
    saved = await select()
  }
  const appearances = new Map(
    saved.results.map(({ box_id, label, ...appearance }) => [
      box_id,
      { appearance, label },
    ])
  )
  return claws
    .map((claw) => {
      const saved = appearances.get(claw.name)
      return {
        ...claw,
        ...(saved?.label ? { label: saved.label } : {}),
        appearance: saved?.appearance,
      }
    })
    .sort((a, b) => a.label.localeCompare(b.label))
}
