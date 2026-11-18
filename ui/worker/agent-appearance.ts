import shellColors from '../vendor/openclaw-lobsterdex/shell-colors.json'
import type { Claw, ClawRecord } from './claws'

const palettes = Object.keys(shellColors)

type StoredAppearance = {
  box_id: string
  style: 'lobster' | 'pixel'
  palette: string
}

// D1 owns the assignment across users and browsers. Existing agents need one
// read, no write. Prefer unused characters per account; after all 49 are used,
// choose randomly among the least-used ones. The batch runs in order.
export async function withAppearances(
  db: D1Database | undefined,
  claws: Claw[],
  records: ClawRecord[]
): Promise<Claw[]> {
  if (!db || claws.length === 0) return claws
  const select = () =>
    db
      .prepare(
        'SELECT box_id, style, palette FROM agent_appearance WHERE box_id IN (SELECT value FROM json_each(?))'
      )
      .bind(JSON.stringify(claws.map((c) => c.name)))
      .all<StoredAppearance>()
  let saved = await select()
  const known = new Set(saved.results.map((r) => r.box_id))
  const missing = claws.filter((c) => !known.has(c.name))
  if (missing.length) {
    await db.batch(
      missing.map((claw) =>
        db
          .prepare(
            `INSERT INTO agent_appearance (box_id, account_id, palette)
       SELECT ?1, ?2, value FROM json_each(?3)
       ORDER BY (SELECT COUNT(*) FROM agent_appearance WHERE account_id = ?2 AND palette = value), random()
       LIMIT 1 ON CONFLICT(box_id) DO NOTHING`
          )
          .bind(
            claw.name,
            records.find((r) => r.name === claw.name)?.account ?? 'legacy',
            JSON.stringify(palettes)
          )
      )
    )
    // Re-read the persisted winner if another first request assigned it too.
    saved = await select()
  }
  const appearances = new Map(
    saved.results.map(({ box_id, ...appearance }) => [box_id, appearance])
  )
  return claws.map((claw) => ({
    ...claw,
    appearance: appearances.get(claw.name),
  }))
}
