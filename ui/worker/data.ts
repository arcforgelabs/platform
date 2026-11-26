// Which console database a request uses (#1909). D1 today. When both
// Hyperdrive bindings exist (tofu/console, step 3 of
// docs/plans/planetscale-postgres.md), PlanetScale Postgres with row-level
// security instead: CONSOLE_PG logs in as console_app_login,
// CONSOLE_PG_SYSTEM as console_system_login. This is the only file that
// reads those bindings or CHECKOUT_DB; everything else asks it for
// system() or forAccount().
import { parseClaws } from './claws'
import { d1Data, pgData, type ConsoleData } from './db'
import { hyperdrivePool } from './pg/hyperdrive'

export type DataEnv = {
  CHECKOUT_DB?: D1Database
  CONSOLE_PG?: Hyperdrive
  CONSOLE_PG_SYSTEM?: Hyperdrive
  CLAWS?: KVNamespace
}

// One per request: a Postgres client must not be shared across requests.
export function consoleData(env: DataEnv): ConsoleData | undefined {
  if (env.CONSOLE_PG && env.CONSOLE_PG_SYSTEM) {
    const claws = env.CLAWS
    let list: Promise<ReturnType<typeof parseClaws>> | undefined
    const pools = {
      app: hyperdrivePool(env.CONSOLE_PG.connectionString),
      system: hyperdrivePool(env.CONSOLE_PG_SYSTEM.connectionString),
    }
    return pgData(pools, async (account) => {
      if (!claws) return []
      list ??= claws.get('claws').then(parseClaws)
      return (await list)
        .filter((r) => r.account === account)
        .map((r) => r.name)
    })
  }
  return env.CHECKOUT_DB ? d1Data(env.CHECKOUT_DB) : undefined
}
