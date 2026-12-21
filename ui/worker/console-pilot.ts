import { ACCOUNT_ID } from './access'
import { preferences } from './account/preferences'
import { sessionActivity } from './account/session-activity'
import { customizeRoute } from './customize/route'
import { resolveAgentOpen, visibleHosts } from './gateways/inventory'
import { memberGrants } from './pg/member-grants'
import { json, type RouteContext } from './routes/context'
import { notificationsRoute } from './signals/route'

type Read = Parameters<typeof visibleHosts>[0]
type Target = Parameters<typeof resolveAgentOpen>[1]

// Installed only by the trusted Worker composition root. A shadow comparison
// cannot supply these decisions. No request or environment JSON is a service.
export type ConsolePilot = {
  enabled(accountId: string): boolean
  snapshot(
    identity: RouteContext['identity'],
    accountId: string
  ): Promise<
    | (Pick<Read, 'inventory' | 'grants'> & {
        grantRevision: string
        expiresAt: number
        // Verified origin for this exact generation, never a browser URL.
        origin(target: Target): string | null
      })
    | null
  >
  customize?: Parameters<typeof customizeRoute>[0]
  grantPolicy?: RouteContext['grantPolicy']
  signals?: Omit<Parameters<typeof notificationsRoute>[0], 'load'>
  preferences?: boolean
  sessions?: Parameters<typeof sessionActivity>[0] & {
    // Independently authorized session visibility, never inferred from agent.open.
    choices(
      identity: RouteContext['identity'],
      accountId: string
    ): Promise<{ id: string; name: string }[] | null>
  }
}

export function pilotAccount(
  pilot: ConsolePilot | undefined,
  accounts: { id: string }[]
) {
  return accounts.length === 1 &&
    ACCOUNT_ID.test(accounts[0].id) &&
    pilot?.enabled(accounts[0].id)
    ? accounts[0].id
    : undefined
}

export async function consoleRoute(
  request: Request,
  ctx: RouteContext,
  pilot?: ConsolePilot
) {
  const path =
    /^\/api\/accounts\/([^/]+)\/(notifications(?:\/[^/]+\/receipt)?|preferences|agents|agents\/resolve|customize(?:\/[^/]+)?|session-activity)$/.exec(
      ctx.url.pathname
    )
  if (!path || !pilot) return null
  const [, accountId, action] = path
  const hidden = () => json({ code: 'not_found' }, 404)
  const unavailable = () => json({ code: 'unavailable' }, 503)
  const { dir, identity } = ctx
  const actorId = identity.uid
  if (
    !dir ||
    !actorId ||
    !ACCOUNT_ID.test(accountId) ||
    !pilot.enabled(accountId)
  )
    return hidden()
  if (pilotAccount(pilot, await dir.accountsOf(actorId)) !== accountId)
    return hidden()
  if (action.startsWith('notifications'))
    return pilot.signals && ctx.data && ctx.grantPolicy
      ? notificationsRoute({
          ...pilot.signals,
          load: memberGrants(ctx.data, dir, ctx.grantPolicy).load,
        })(request, ctx)
      : hidden()
  if (action === 'preferences')
    return preferences(pilot.preferences === true)(request, ctx)
  if (action.startsWith('customize'))
    return pilot.customize
      ? customizeRoute(pilot.customize)(request, ctx)
      : hidden()
  if (action === 'session-activity')
    return pilot.sessions
      ? sessionActivity(pilot.sessions)(request, ctx)
      : hidden()
  const opening = action === 'agents/resolve'
  if (request.method !== (opening ? 'POST' : 'GET')) return hidden()
  const body = opening
    ? await request
        .json<{ target: Target; grantRevision: string; actorId: string }>()
        .catch(() => null)
    : null
  if (opening && (!body?.target || body.actorId !== actorId)) return hidden()
  const snapshot = await pilot.snapshot(identity, accountId)
  const now = Date.now()
  if (
    !snapshot ||
    !snapshot.grantRevision ||
    !Number.isSafeInteger(snapshot.expiresAt) ||
    snapshot.expiresAt <= now
  )
    return unavailable()
  const { grantRevision, grants, inventory } = snapshot
  if (
    grants.some(
      (g) =>
        g.grantRevision !== grantRevision || g.expiresAt < snapshot.expiresAt
    )
  )
    return unavailable()
  const read = { enabled: true, accountId, actorId, now, grants, inventory }
  if (body) {
    if (body.grantRevision !== grantRevision) return hidden()
    const resolved = resolveAgentOpen(read, body.target)
    if (!('target' in resolved)) return hidden()
    const origin = snapshot.origin(resolved.target)
    if (!origin) return unavailable()
    let url: URL
    try {
      url = new URL(origin)
    } catch {
      return unavailable()
    }
    if (url.protocol !== 'https:' || url.origin !== origin) return unavailable()
    url.pathname = '/new'
    url.searchParams.set('agent', resolved.target.upstreamAgentId)
    return json({ href: url.href })
  }
  const hosts = Array.from(visibleHosts(read).values())
  const agents = hosts.flatMap(({ grant, agents }) =>
    agents.map((agent) => ({
      ...agent,
      label: agent.agentId,
      canOpen: grant.capabilities.includes('agent.open'),
    }))
  )
  return json({
    accountId,
    actorId,
    grantRevision,
    expiresAt: snapshot.expiresAt,
    agents,
    targets:
      ctx.grantPolicy && ctx.data && pilot.signals?.enabled
        ? hosts.flatMap(({ grant, agents }) => {
            const { computerId, gatewayId, generation } = grant
            const host = { accountId, computerId, gatewayId, generation }
            return [
              { ...host, label: computerId, agentId: null },
              ...agents.map((a) => ({
                ...host,
                agentId: a.agentId,
                label: a.agentId,
              })),
            ]
          })
        : undefined,
    customize: !!pilot.customize?.enabled(accountId),
  })
}
