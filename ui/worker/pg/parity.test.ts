// The Postgres schema must keep every D1 table and column (#1909). A new D1
// migration without the same change in schema.sql fails here.
import { Miniflare, convertV4MiniflareOptions } from 'miniflare'
import { readFileSync, readdirSync } from 'node:fs'
import { afterAll, expect, it } from 'vitest'
import { testPool } from './test-pool'

let mf: Miniflare | undefined
afterAll(async () => {
  await mf?.dispose()
})

it('has the same tables and columns as the D1 migrations', async () => {
  mf = new Miniflare(
    convertV4MiniflareOptions({
      workers: [
        {
          name: 'parity',
          modules: true,
          compatibilityDate: '2026-10-01',
          script: 'export default { fetch() { return new Response("") } }',
          d1Databases: { DB: 'parity' },
        },
      ],
    })
  )
  const d1 = (await mf.getD1Database('DB', 'parity')) as unknown as D1Database
  for (const file of readdirSync('worker/migrations')
    .filter((f) => f.endsWith('.sql'))
    .sort()) {
    const sql = readFileSync(`worker/migrations/${file}`, 'utf8').replace(
      /^\s*--.*$/gm,
      ''
    )
    // A trigger body holds ";" inside BEGIN ... END: keep it as one statement.
    const parts = sql.split(/;\s*(?=\n|$)/).reduce<string[]>((acc, part) => {
      const last = acc[acc.length - 1]
      if (
        last !== undefined &&
        /\bBEGIN\b/i.test(last) &&
        !/\bEND$/i.test(last.trim())
      )
        acc[acc.length - 1] = `${last};${part}`
      else acc.push(part)
      return acc
    }, [])
    for (const part of parts.filter((p) => p.trim()))
      await d1.prepare(part).run()
  }
  const tables = (
    await d1
      .prepare(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '_cf_%' ORDER BY name"
      )
      .all<{ name: string }>()
  ).results.map((r) => r.name)
  const d1Columns: Record<string, string[]> = {}
  for (const t of tables)
    d1Columns[t] = (
      await d1.prepare(`PRAGMA table_info(${t})`).all<{ name: string }>()
    ).results
      .map((c) => c.name)
      .sort()

  const pool = await testPool()
  await pool.pg.exec('RESET ROLE')
  const pgRows = (
    await pool.pg.query<{ table_name: string; column_name: string }>(
      "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'console'"
    )
  ).rows
  const pgColumns: Record<string, string[]> = {}
  for (const r of pgRows) (pgColumns[r.table_name] ??= []).push(r.column_name)
  for (const t of Object.keys(pgColumns)) pgColumns[t].sort()
  expect(pgColumns).toEqual(d1Columns)
}, 60000)
