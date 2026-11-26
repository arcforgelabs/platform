// Pools for tests: PGlite, a real Postgres in WebAssembly, with the console
// roles, schema and row-level security from roles.sql and schema.sql. Each
// transaction runs as its login (console_app_login or console_system_login),
// as the Worker does through its two Hyperdrive configs.
import { PGlite } from '@electric-sql/pglite'
import { readFileSync } from 'node:fs'
import path from 'node:path'
import type { Pool, Query } from '../db'

const here = (file: string) =>
  readFileSync(path.join(import.meta.dirname, file), 'utf8')

export type TestPools = {
  pg: PGlite
  app: Pool
  system: Pool
  reset(): Promise<void>
}

export async function testPools(): Promise<TestPools> {
  const pg = new PGlite({ parsers: { 20: Number, 1700: Number } })
  await pg.exec(here('./roles.sql'))
  await pg.exec(here('./schema.sql'))
  const as = (login: string): Pool => ({
    async transaction<T>(fn: (query: Query) => Promise<T>): Promise<T> {
      try {
        return await pg.transaction(async (tx) => {
          await tx.exec(`SET LOCAL SESSION AUTHORIZATION ${login}`)
          return fn(async (text, params) => {
            const r = await tx.query<Record<string, unknown>>(text, params)
            return { rows: r.rows, count: r.affectedRows ?? 0 }
          })
        })
      } finally {
        // PGlite keeps the session user after COMMIT; Postgres does not.
        await pg.exec('SET SESSION AUTHORIZATION postgres')
      }
    },
  })
  return {
    pg,
    app: as('console_app_login'),
    system: as('console_system_login'),
    async reset() {
      await pg.exec(`DO $$ DECLARE t text; BEGIN
          FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'console' LOOP
            EXECUTE format('TRUNCATE console.%I RESTART IDENTITY CASCADE', t);
          END LOOP; END $$;`)
    },
  }
}
