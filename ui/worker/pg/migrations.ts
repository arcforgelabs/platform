// Postgres migrations, numbered, applied in order by pg/setup and kept in
// console_meta.schema_version. Each one names the D1 migrations
// (ui/worker/migrations) it carries over: a D1 migration without a Postgres
// one fails migrations.test.ts.
//
// A migration lands in the same PR as its D1 one. The new Worker runs
// before console-pg-setup applies it, so a migration only adds (a table, a
// column with a default, an index); a removal waits for a later PR.
import base from './schema'

export type Migration = { version: number; d1: string[]; sql: string }

const range = (from: number, to: number, skip: number[] = []) =>
  Array.from({ length: to - from + 1 }, (_, i) => from + i)
    .filter((n) => !skip.includes(n))
    .map((n) => String(n).padStart(4, '0'))

export const migrations: Migration[] = [
  // D1 has no 0019.
  { version: 1, d1: range(1, 25, [19]), sql: base },
]
