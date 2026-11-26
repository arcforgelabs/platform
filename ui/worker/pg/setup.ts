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
//          copied id. A write needs the console's write freeze (no D1 row
//          changes while it reads), and it rolls back unless every table
//          matches. It never overwrites a newer Postgres row: it refuses
//          while the Worker is on Postgres, and it refuses when Postgres no
//          longer holds exactly what the last copy wrote (its stamp, a
//          comment on the console schema), as after a cutover and rollback.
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

const b64 = (bytes: ArrayBuffer | Uint8Array) =>
  btoa(String.fromCharCode(...new Uint8Array(bytes)))

async function hmac(key: ArrayBuffer, text: string) {
  const k = await crypto.subtle.importKey(
    'raw',
    key,
    { name: 'HMAC', hash: 'SHA-256' },
    false,
    ['sign']
  )
  return crypto.subtle.sign('HMAC', k, new TextEncoder().encode(text))
}

// The SCRAM-SHA-256 verifier Postgres stores for a password (RFC 5802,
// RFC 7677), in Postgres's own form, which Postgres takes as it is.
export async function scram(password: string, iterations = 4096) {
  const salt = crypto.getRandomValues(new Uint8Array(16))
  const key = await crypto.subtle.importKey(
    'raw',
    new TextEncoder().encode(password),
    'PBKDF2',
    false,
    ['deriveBits']
  )
  const salted = await crypto.subtle.deriveBits(
    { name: 'PBKDF2', hash: 'SHA-256', salt, iterations },
    key,
    256
  )
  const stored = await crypto.subtle.digest(
    'SHA-256',
    await hmac(salted, 'Client Key')
  )
  const server = await hmac(salted, 'Server Key')
  return `SCRAM-SHA-256$${iterations}:${b64(salt)}$${b64(stored)}:${b64(server)}`
}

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
    // Only a SCRAM verifier reaches Postgres, never the password: a
    // statement in a server log or in statement stats shows no secret.
    await exec(
      `ALTER ROLE console_app_login PASSWORD '${await scram(passwords.app)}';
       ALTER ROLE console_system_login PASSWORD '${await scram(passwords.system)}';`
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

// A write that did not match: it is rolled back, and this carries the report.
class Mismatch extends Error {
  constructor(readonly report: TableReport[]) {
    super('copy did not match')
  }
}

// Rows per INSERT: one JSON parameter each, so only size limits a part.
const PART = 500

// The last copy's stamp: a hash of every table's checksum.
const STAMP = /^copy:[0-9a-f]{64}$/

async function sha256(text: string) {
  const digest = await crypto.subtle.digest(
    'SHA-256',
    new TextEncoder().encode(text)
  )
  return [...new Uint8Array(digest)]
    .map((b) => b.toString(16).padStart(2, '0'))
    .join('')
}

const stampOf = async (sums: string[]) =>
  'copy:' + (await sha256(sums.join('\n')))

export async function copy(
  admin: AdminPool,
  d1: ConsoleDb,
  options: { write: boolean; onPostgres: boolean; frozen: boolean }
) {
  if (options.write && options.onPostgres)
    throw new CopyRefused(
      'the Worker is on Postgres (CONSOLE_PG bound): copy would overwrite newer rows'
    )
  if (options.write && !options.frozen)
    throw new CopyRefused(
      'copy writes only during the write freeze (tofu/console console_write_freeze)'
    )
  try {
    return await admin.transaction(async ({ query }) => {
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
        // Postgres must hold nothing, or exactly what the last copy wrote.
        const before: string[] = []
        let held = 0
        for (const t of order) {
          const now = await pgRows(query, t)
          held += now.length
          before.push(await checksum(now))
        }
        const stamp = String(
          (
            await query(
              `SELECT coalesce(obj_description('console'::regnamespace, 'pg_namespace'), '') AS c`,
              []
            )
          ).rows[0].c
        )
        if (held > 0 && stamp !== (await stampOf(before)))
          throw new CopyRefused(
            'Postgres has rows the last copy did not write: copy would overwrite them'
          )
        await query(`TRUNCATE ${order.join(', ')}`, [])
        for (const t of order) {
          const rows = source.get(t)!
          try {
            for (let i = 0; i < rows.length; i += PART)
              // ::text first: postgres.js would encode a jsonb parameter again.
              await query(
                `INSERT INTO ${t} SELECT * FROM jsonb_populate_recordset(NULL::${t}, $1::text::jsonb)`,
                [JSON.stringify(rows.slice(i, i + PART))]
              )
          } catch {
            // The database's message can hold a row value: name the table only.
            throw new CopyRefused(
              `a row of ${t} did not fit its Postgres table`
            )
          }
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
      const after: string[] = []
      for (const t of order) {
        const from = source.get(t)!
        const to = await pgRows(query, t)
        const sum = await checksum(to)
        after.push(sum)
        report.push({
          table: t,
          d1: from.length,
          postgres: to.length,
          match: from.length === to.length && (await checksum(from)) === sum,
        })
      }
      const match = report.every((r) => r.match)
      if (options.write) {
        if (!match) throw new Mismatch(report)
        const stamp = await stampOf(after)
        if (!STAMP.test(stamp)) throw new Error('bad stamp')
        await query(`COMMENT ON SCHEMA console IS '${stamp}'`, [])
      }
      return { written: options.write, match, tables: report }
    })
  } catch (e) {
    if (e instanceof Mismatch)
      return { written: false, match: false, tables: e.report }
    throw e
  }
}
