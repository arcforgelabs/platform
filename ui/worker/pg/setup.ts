// Set-up and copy for the move from D1 to PlanetScale Postgres (#1909,
// docs/plans/planetscale-postgres.md). The runner API calls these while
// tofu/console has console_pg_setup on: CONSOLE_PG_ADMIN is a Hyperdrive
// config with Cloudflare-managed PlanetScale credentials, and the two login
// passwords are Worker secrets. No person and no gateway file sees one.
//
//   setup  roles.ts, then schema.ts if the console schema has no tables,
//          then the two login passwords. It can run again.
//   copy   D1 to Postgres. Without "write" it only counts and compares.
//          With "write" it replaces every Postgres row with D1's, in one
//          transaction, then sets the identity sequences past the highest
//          copied id. It refuses once the Worker is on Postgres (CONSOLE_PG
//          bound), so it never overwrites rows written after the cutover.
//
// Answers hold names, counts and match flags only, never a row.
import type { ConsoleDb, Query, Row } from '../db'
import roles from './roles'
import schema from './schema'

// A transaction as the PlanetScale default role. exec runs a file of
// statements; query runs one with parameters.
export interface AdminPool {
  transaction<T>(
    fn: (tx: { query: Query; exec(sql: string): Promise<void> }) => Promise<T>
  ): Promise<T>
}

export type Passwords = { app: string; system: string }

// tofu random_password: 48 letters and digits. Checked, because ALTER ROLE
// takes no parameter and the value goes into the statement as a literal.
const PASSWORD = /^[A-Za-z0-9]{32,128}$/

export async function setup(admin: AdminPool, passwords: Passwords) {
  if (!PASSWORD.test(passwords.app) || !PASSWORD.test(passwords.system))
    throw new Error(
      'login passwords are missing or not 32 to 128 letters and digits'
    )
  return admin.transaction(async ({ query, exec }) => {
    await exec(roles)
    const [{ n }] = (
      await query(
        `SELECT count(*)::int AS n FROM pg_tables WHERE schemaname = 'console'`,
        []
      )
    ).rows as { n: number }[]
    const made = n === 0
    if (made) await exec(schema)
    await exec(
      `ALTER ROLE console_app_login PASSWORD '${passwords.app}';
       ALTER ROLE console_system_login PASSWORD '${passwords.system}';`
    )
    return { roles: 'ok', schema: made ? 'made' : 'present', passwords: 'set' }
  })
}

export type TableReport = {
  table: string
  d1: number
  postgres: number
  match: boolean
}

// The console tables, parents before children (foreign keys).
async function tables(query: Query): Promise<string[]> {
  const names = (
    await query(
      `SELECT tablename AS t FROM pg_tables WHERE schemaname = 'console' ORDER BY 1`,
      []
    )
  ).rows.map((r) => r.t as string)
  const links = (
    await query(
      `SELECT c.relname AS child, p.relname AS parent
         FROM pg_constraint k
         JOIN pg_class c ON c.oid = k.conrelid
         JOIN pg_class p ON p.oid = k.confrelid
        WHERE k.contype = 'f' AND k.connamespace = 'console'::regnamespace`,
      []
    )
  ).rows as { child: string; parent: string }[]
  const order: string[] = []
  const visit = (t: string, path: string[] = []) => {
    if (order.includes(t)) return
    if (path.includes(t)) throw new Error('foreign key loop')
    for (const l of links)
      if (l.child === t && l.parent !== t) visit(l.parent, [...path, t])
    order.push(t)
  }
  names.forEach((t) => visit(t))
  return order
}

const NAME = /^[a-z_][a-z0-9_]*$/

// The same rows give the same value on both engines: columns by name,
// rows sorted, numbers as numbers, NULL as null.
async function checksum(rows: Row[]): Promise<string> {
  const lines = rows
    .map((r) =>
      JSON.stringify(
        Object.keys(r)
          .sort()
          .map((k) => [k, r[k] ?? null])
      )
    )
    .sort()
  const digest = await crypto.subtle.digest(
    'SHA-256',
    new TextEncoder().encode(lines.join('\n'))
  )
  return [...new Uint8Array(digest)]
    .map((b) => b.toString(16).padStart(2, '0'))
    .join('')
}

async function pgRows(query: Query, table: string): Promise<Row[]> {
  return (await query(`SELECT * FROM console.${table}`, [])).rows
}

export class CopyRefused extends Error {}

// Rows per INSERT: one JSON parameter each, so only size limits a part.
const PART = 500

export async function copy(
  admin: AdminPool,
  d1: ConsoleDb,
  options: { write: boolean; onPostgres: boolean }
) {
  if (options.write && options.onPostgres)
    throw new CopyRefused(
      'the Worker is on Postgres (CONSOLE_PG bound): copy would overwrite newer rows'
    )
  return admin.transaction(async ({ query }) => {
    // The owner: TRUNCATE right, and every row (it is in console_system).
    await query(
      `SELECT set_config('role', 'console_owner', true), set_config('search_path', 'console', true)`,
      []
    )
    const order = await tables(query)
    const source = new Map<string, Row[]>()
    for (const t of order) {
      if (!NAME.test(t)) throw new Error('bad table name')
      source.set(t, (await d1.prepare(`SELECT * FROM ${t}`).all()).results)
    }
    if (options.write) {
      await query(`TRUNCATE ${order.join(', ')}`, [])
      for (const t of order) {
        const rows = source.get(t)!
        for (let i = 0; i < rows.length; i += PART)
          await query(
            `INSERT INTO ${t} SELECT * FROM jsonb_populate_recordset(NULL::${t}, $1::jsonb)`,
            [JSON.stringify(rows.slice(i, i + PART))]
          )
      }
      // An identity column keeps counting from 1 after explicit ids: move
      // it past the highest copied id, or the first new row fails.
      const identities = (
        await query(
          `SELECT table_name AS t, column_name AS c FROM information_schema.columns
            WHERE table_schema = 'console' AND is_identity = 'YES'`,
          []
        )
      ).rows as { t: string; c: string }[]
      for (const { t, c } of identities) {
        if (!NAME.test(t) || !NAME.test(c)) throw new Error('bad column name')
        await query(
          `SELECT setval(pg_get_serial_sequence('console.${t}', '${c}'),
                         coalesce((SELECT max(${c}) FROM ${t}), 0) + 1, false)`,
          []
        )
      }
    }
    const report: TableReport[] = []
    for (const t of order) {
      const from = source.get(t)!
      const to = await pgRows(query, t)
      report.push({
        table: t,
        d1: from.length,
        postgres: to.length,
        match:
          from.length === to.length &&
          (await checksum(from)) === (await checksum(to)),
      })
    }
    return {
      written: options.write,
      match: report.every((r) => r.match),
      tables: report,
    }
  })
}
