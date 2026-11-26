// The guard for #1909: only data.ts picks the database, and only db.ts
// knows D1's own type. Every other file asks for forAccount() or system(),
// so a new route cannot reach the database around row-level security.
import { readFileSync, readdirSync, statSync } from 'node:fs'
import path from 'node:path'
import { expect, it } from 'vitest'

const root = import.meta.dirname
const allowed = new Set(['data.ts', 'db.ts'])

function sources(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const file = path.join(dir, name)
    if (statSync(file).isDirectory()) return name === 'pg' ? [] : sources(file)
    return name.endsWith('.ts') && !name.endsWith('.test.ts') ? [file] : []
  })
}

it('reads the database bindings only in data.ts and db.ts', () => {
  const found: string[] = []
  for (const file of sources(root)) {
    const rel = path.relative(root, file)
    if (allowed.has(rel)) continue
    readFileSync(file, 'utf8')
      .split('\n')
      .forEach((line, i) => {
        const code = line.replace(/\/\/.*$/, '')
        if (
          /\b(CHECKOUT_DB|CONSOLE_PG\w*|D1Database|D1PreparedStatement)\b/.test(
            code
          )
        )
          found.push(`${rel}:${i + 1}`)
      })
  }
  expect(found).toEqual([])
})
