// The production Pool for db.ts: postgres.js through a Hyperdrive binding.
// Hyperdrive keeps the connections to PlanetScale warm in Sydney; the Worker
// opens one client per request and closes it when the request ends.
import postgres from 'postgres'
import type { Pool, Query } from '../db'

// BIGINT (20) and NUMERIC (1700) as JS numbers, as D1 returns them. Times
// are milliseconds and money is cents, so both stay well inside 2^53.
const numbers = {
  to: 20,
  from: [20, 1700],
  serialize: (v: number) => String(v),
  parse: (v: string) => Number(v),
}

export function hyperdrivePool(connectionString: string): Pool & {
  end(): Promise<void>
} {
  const sql = postgres(connectionString, {
    max: 5,
    // Hyperdrive caches type lookups; skip the extra round trip.
    fetch_types: false,
    types: { bigint: numbers },
  })
  return {
    transaction<T>(fn: (query: Query) => Promise<T>): Promise<T> {
      return sql.begin(async (tx) =>
        fn(async (text, params) => {
          const rows = await tx.unsafe(
            text,
            params as postgres.ParameterOrJSON<never>[]
          )
          return {
            rows: [...rows] as Record<string, unknown>[],
            // D1 counts changed rows; a SELECT changes none.
            count: rows.command === 'SELECT' ? 0 : rows.count,
          }
        })
      ) as Promise<T>
    },
    end: () => sql.end({ timeout: 5 }),
  }
}
