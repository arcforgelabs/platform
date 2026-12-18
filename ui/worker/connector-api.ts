// The box connector API: the box side of the connector contract
// (connector/contract.ts). Each box's connector, an Arc Forge OpenClaw
// plugin, dials out here. The console never calls into a box.
//
//   GET  /api/connector/wanted?after=<version>  the box's wanted state, or
//                                               204 when it has nothing newer
//   POST /api/connector/report                  what the box has now
//   /api/connector/tickets*                     the agent's ticket tools
//                                               (connector-tickets.ts)
//
// Each box has its own Cloudflare Access service token on the connector
// Access app. The Worker checks the token (access.ts serviceClientId) and
// finds the box by its client ID in box_connectors. A token reaches only
// its own box: the box is never in the path. No row, no box.
import { AccessError, serviceClientId } from './access'
import {
  chatwootProvisionConfig,
  type ChatwootProvisionEnv,
} from './chatwoot-provision'
import { chatwootStatusConfigured } from './chatwoot-status'
import { parseClaws } from './claws'
import { handleConnectorTickets } from './connector-tickets'
import {
  CONTRACT_VERSION,
  ContractError,
  LEGACY_CONTRACT_VERSION,
  parseReport,
} from './connector/contract'
import { handleOrderSetup } from './connector/order-setup'
import { signalConnector, watchConnector } from './connector/push'
import {
  keepReport,
  publicWanted,
  readWanted,
  StaleError,
} from './connector/store'
import { consoleData, type DataEnv } from './data'
import { json } from './routes/context'

export interface ConnectorEnv extends DataEnv, ChatwootProvisionEnv {
  ACCESS_TEAM_DOMAIN: string
  // The connector Access app's audience. Unset: the API answers 404.
  CONNECTOR_ACCESS_AUD?: string
  CONNECTOR_EVENTS?: DurableObjectNamespace
  CLAWS: KVNamespace
}

// A report is a few short fields and a heartbeat.
const MAX_REPORT = 16 * 1024

export async function handleConnector(
  request: Request,
  env: ConnectorEnv,
  deps: { clientId?: typeof serviceClientId; now?: () => number } = {}
): Promise<Response> {
  const data = consoleData(env)
  if (!env.CONNECTOR_ACCESS_AUD || !data)
    return json({ error: 'not found' }, 404)
  let clientId
  try {
    clientId = await (deps.clientId ?? serviceClientId)(request, {
      teamDomain: env.ACCESS_TEAM_DOMAIN,
      audience: env.CONNECTOR_ACCESS_AUD,
    })
  } catch (e) {
    if (e instanceof AccessError) return json({ error: 'forbidden' }, 403)
    throw e
  }
  // Which box this connector key belongs to: a lookup across all boxes.
  const row = await data
    .system()
    .prepare('SELECT box_id FROM box_connectors WHERE client_id = ?')
    .bind(clientId)
    .first<{ box_id: string }>()
  if (!row) return json({ error: 'forbidden' }, 403)
  const box = row.box_id
  // From here on the box sees only its own account's rows.
  const account = parseClaws(await env.CLAWS.get('claws')).find(
    (r) => r.name === box
  )?.account
  if (!account) return json({ error: 'forbidden' }, 403)
  const url = new URL(request.url)
  if (url.pathname === '/api/connector/events')
    return watchConnector(env.CONNECTOR_EVENTS, request, account, box)
  if (url.pathname === '/api/connector/setup')
    return handleOrderSetup(
      request,
      data.system(),
      account,
      box,
      (deps.now ?? Date.now)(),
      env.CONNECTOR_EVENTS
    )
  const db = await data.forAccount(account)
  if (url.pathname.startsWith('/api/connector/tickets'))
    return handleConnectorTickets(
      request,
      db,
      box,
      env.CLAWS,
      Boolean(chatwootProvisionConfig(env)),
      chatwootStatusConfigured(env)
    )

  if (url.pathname === '/api/connector/wanted') {
    if (request.method !== 'GET')
      return json({ error: 'method not allowed' }, 405)
    const after = Number(url.searchParams.get('after') ?? '0')
    if (!Number.isSafeInteger(after) || after < 0)
      return json({ error: 'bad after' }, 400)
    const contract =
      url.searchParams.get('contract') === String(CONTRACT_VERSION)
        ? CONTRACT_VERSION
        : LEGACY_CONTRACT_VERSION
    const wanted = await readWanted(db, box)
    const refreshContract =
      contract === CONTRACT_VERSION &&
      url.searchParams.get('refresh_contract') === '1'
    if ((wanted?.version ?? 0) <= after && !refreshContract)
      return new Response(null, { status: 204 })
    return json({
      box,
      ...publicWanted(wanted, contract),
      ...(url.searchParams.get('name_revision') === '1' && wanted?.name_revision
        ? { name_revision: wanted.name_revision }
        : {}),
    })
  }

  if (url.pathname === '/api/connector/report') {
    if (request.method !== 'POST')
      return json({ error: 'method not allowed' }, 405)
    if (
      !(request.headers.get('content-type') ?? '').startsWith(
        'application/json'
      )
    )
      return json({ error: 'unsupported media type' }, 415)
    const length = Number(request.headers.get('content-length') ?? 'NaN')
    if (!Number.isFinite(length) || length > MAX_REPORT)
      return json({ error: 'too large' }, 413)
    const text = await request.text()
    if (text.length > MAX_REPORT) return json({ error: 'too large' }, 413)
    let report
    try {
      report = parseReport(JSON.parse(text))
    } catch (e) {
      if (e instanceof ContractError || e instanceof SyntaxError)
        return json({ error: 'bad report' }, 400)
      throw e
    }
    try {
      const changed = await keepReport(
        db,
        box,
        report,
        (deps.now ?? Date.now)()
      )
      if (changed)
        await signalConnector(env.CONNECTOR_EVENTS, account, 'reported')
    } catch (e) {
      if (e instanceof StaleError)
        return json({ error: 'unknown version' }, 409)
      throw e
    }
    return json({ ok: true })
  }

  return json({ error: 'not found' }, 404)
}
