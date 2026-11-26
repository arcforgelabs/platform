// Every SQL statement the console sends (#1909) must parse and type-check
// on Postgres. The statements come from the source: each .prepare() with a
// plain string. PREPARE checks syntax, tables, columns and types without
// running anything. This also covers the code that only runs inside the
// bundled Worker (checkout.ts, credits.ts), which worker-pg cannot reach.
// Limit: PREPARE runs as the system role, and Postgres checks table rights
// and row-level security only when a statement runs. An account route that
// writes a table console_app may not write is caught by the worker-pg route
// tests (rls.test.ts holds the rights themselves), not here.
import { readFileSync, readdirSync, statSync } from 'node:fs'
import path from 'node:path'
import { beforeAll, expect, it } from 'vitest'
import { toPostgres } from '../db'
import { testPools, type TestPools } from './test-pool'

const root = path.join(import.meta.dirname, '..')

function sources(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const file = path.join(dir, name)
    if (statSync(file).isDirectory()) return name === 'pg' ? [] : sources(file)
    return name.endsWith('.ts') && !name.endsWith('.test.ts') ? [file] : []
  })
}

// The string literal right after ".prepare(", or null for a template with
// ${...} parts (those are listed and counted below).
function statements(text: string): { sql: string | null; at: number }[] {
  const out: { sql: string | null; at: number }[] = []
  const re = /\.prepare\(\s*/g
  for (let m; (m = re.exec(text));) {
    let i = re.lastIndex
    const q = text[i]
    if (q !== "'" && q !== '"' && q !== '`') continue
    let sql = ''
    let dynamic = false
    for (i++; i < text.length && text[i] !== q; i++) {
      if (text[i] === '\\') sql += text[++i]
      else if (q === '`' && text[i] === '$' && text[i + 1] === '{')
        dynamic = true
      else sql += text[i]
    }
    out.push({ sql: dynamic ? null : sql, at: m.index })
  }
  return out
}

let pools: TestPools
beforeAll(async () => {
  pools = await testPools()
}, 60000)

it('prepares every console statement on Postgres', async () => {
  const failures: string[] = []
  const dynamic: string[] = []
  let checked = 0
  for (const file of sources(root)) {
    const text = readFileSync(file, 'utf8')
    for (const { sql, at } of statements(text)) {
      const where = `${path.relative(root, file)}:${text.slice(0, at).split('\n').length}`
      if (sql === null) {
        dynamic.push(where)
        continue
      }
      checked++
      try {
        await pools.system.transaction(async (q) => {
          await q(
            "SELECT set_config('role', 'console_system', true), set_config('search_path', 'console', true)",
            []
          )
          await q(`PREPARE checked AS ${toPostgres(sql)}`, [])
          await q('DEALLOCATE checked', [])
        })
      } catch (e) {
        failures.push(`${where}: ${(e as Error).message}`)
      }
    }
  }
  expect(failures).toEqual([])
  expect(checked).toBeGreaterThan(100)
  // Statements built with ${...}: proven by the worker-pg tests instead.
  expect(dynamic.length).toBeLessThan(10)
}, 60000)
