// What every account route gets. index.ts builds it once per request; each
// part of the account model keeps its routes in its own file.
import type { Identity } from '../access'
import type { CheckoutEnv } from '../checkout'
import type { HubSpotConfig } from '../hubspot'
import type { AccountsDirectory } from '../keycloak'

export type RouteContext = {
  url: URL
  identity: Identity
  // Null until the Keycloak bindings exist: routes then answer 404.
  dir: AccountsDirectory | null
  // The account audit table (0003_account_audit.sql); audit.ts writes it.
  db?: D1Database
  // The box list (KV key "claws", written by tofu/console).
  claws: KVNamespace
  // Plain box exports (routes/backups.ts), written by the gateway's backup
  // runner. Absent: export downloads answer 404.
  exports?: R2Bucket
  // Hints for the gateway jobs (box.users, box.build, box.destroy).
  queue?: Queue<unknown>
  // Stripe and order bindings, for the order routes (Part 1).
  checkout?: CheckoutEnv
  // The Arc Forge account ID (tofu/keycloak output internal_account_id).
  // Its members are staff; the staff roster owns its member list.
  staffAccount?: string
  // The person's own account pages (routes/me-account.ts): the public
  // issuer of the arcforge realm, and the Worker secret its cookie key is
  // derived from. Absent: those routes answer 404.
  meAccount?: { issuer: string; keySource: string }
  // The Arc Forge HubSpot app (hubspot.ts). Absent: its routes answer 404.
  hubspot?: HubSpotConfig | null
  // Outbound calls to HubSpot and to box hooks hosts; tests pass a fake.
  fetcher?: typeof fetch
}

// A route answers with a Response, or null when the path is not its own.
export type Route = (
  request: Request,
  ctx: RouteContext
) => Promise<Response | null>

const headers = {
  'content-type': 'application/json; charset=utf-8',
  'cache-control': 'no-store',
  'x-content-type-options': 'nosniff',
}

export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers })
}
