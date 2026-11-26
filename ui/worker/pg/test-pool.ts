// A Pool for tests: PGlite, a real Postgres in WebAssembly, with the console
// roles, schema and row-level security from roles.sql and schema.sql.
import { PGlite } from '@electric-sql/pglite'
import { readFileSync } from 'node:fs'
import path from 'node:path'
import type { Pool, Query } from '../db'

const here = (file: string) =>
  readFileSync(path.join(import.meta.dirname, file), 'utf8')

export async function testPool(): Promise<
  Pool & { pg: PGlite; reset(): Promise<void> }
> {
  const pg = new PGlite({ parsers: { 20: Number, 1700: Number } })
  await pg.exec(here('./roles.sql'))
  await pg.exec(here('./schema.sql'))
  // Tests connect as the login role, as the Worker does through Hyperdrive.
  await pg.exec('SET ROLE console_login')
  return {
    pg,
    transaction<T>(fn: (query: Query) => Promise<T>): Promise<T> {
      return pg.transaction(async (tx) =>
        fn(async (text, params) => {
          const r = await tx.query<Record<string, unknown>>(text, params)
          return { rows: r.rows, count: r.affectedRows ?? 0 }
        })
      )
    },
    async reset() {
      await pg.exec(`RESET ROLE;
        DO $$ DECLARE t text; BEGIN
          FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'console' LOOP
            EXECUTE format('TRUNCATE console.%I CASCADE', t);
          END LOOP; END $$;
        SET ROLE console_login;`)
    },
  }
}
