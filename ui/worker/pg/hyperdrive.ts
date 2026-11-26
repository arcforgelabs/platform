// The production Pool for db.ts: postgres.js through a Hyperdrive binding.
// Hyperdrive keeps the connections to PlanetScale warm in Sydney, so a new
// client is cheap: each transaction opens one client with one connection and
// ends it, and no request leaves a connection open (or shares one with
// another request, which Workers does not allow).
import postgres from 'postgres'
import type { Pool, Query } from '../db'
import type { AdminPool } from './setup'

// BIGINT (20) and NUMERIC (1700) as JS numbers, as D1 returns them. Times
// are milliseconds and money is cents, so both stay well inside 2^53.
const numbers = {
  to: 20,
  from: [20, 1700],
  serialize: (v: number) => String(v),
  parse: (v: string) => Number(v),
}

export function hyperdrivePool(connectionString: string): Pool {
  return {
    async transaction<T>(fn: (query: Query) => Promise<T>): Promise<T> {
      const sql = postgres(connectionString, {
        max: 1,
        // Hyperdrive caches type lookups; skip the extra round trip.
        fetch_types: false,
        types: { bigint: numbers },
      })
      try {
        return (await sql.begin(async (tx) =>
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
        )) as T
      } finally {
        await sql.end({ timeout: 5 })
      }
    },
  }
}

// The set-up pool (pg/setup.ts) through CONSOLE_PG_ADMIN. exec runs a file
// of statements with the simple protocol.
export function hyperdriveAdmin(connectionString: string): AdminPool {
  return {
    async transaction<T>(
      fn: Parameters<AdminPool['transaction']>[0]
    ): Promise<T> {
      const sql = postgres(connectionString, {
        max: 1,
        fetch_types: false,
        types: { bigint: numbers },
      })
      try {
        return (await sql.begin(async (tx) =>
          fn({
            query: async (text, params) => {
              const rows = await tx.unsafe(
                text,
                params as postgres.ParameterOrJSON<never>[]
              )
              return {
                rows: [...rows] as Record<string, unknown>[],
                count: rows.command === 'SELECT' ? 0 : rows.count,
              }
            },
            exec: async (text) => {
              await tx.unsafe(text).simple()
            },
          })
        )) as T
      } finally {
        await sql.end({ timeout: 5 })
      }
    },
  }
}
