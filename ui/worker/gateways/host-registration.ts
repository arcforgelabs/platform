import type { ConsoleData } from '../db'
import { verifyLocalProof } from '../local-gateway-proof'
import { ENROLLMENT_ID, type Pilot, remoteReadyFor } from '../self-hosted'
import type { connectHost } from './host-delivery'

type Job = Parameters<Parameters<typeof connectHost>[0]['verify']>[0]

// The allocator owns the immutable job -> pairing and public key assignment.
// No account, URL or connector key comes from a browser or a Host receipt.
export type HostRegistration = {
  data: ConsoleData
  // Resolve against the same active configuration as the Console browser.
  routes(): readonly Pilot[]
  // Renew only the short-lived proof for an existing, still-authorized
  // reservation. Never replace the enrollment or connector during renewal.
  renew(job: Job, enrollment: string, key: string): Promise<void>
  assignment(job: Job): Promise<{
    jobId: string
    gatewayId: string
    ownerId: string
    route: Pilot
    key: string
    signature: string
    expiresAt: number
  } | null>
}

export async function registerHostAgent(
  registry: HostRegistration,
  job: Job,
  current: () => Promise<boolean>
) {
  const { accountId, actorId, placement } = job.quote
  if (
    job.state !== 'verifying' ||
    !job.host ||
    placement.kind !== 'local' ||
    job.host.computerId !== placement.computerId ||
    job.host.generation !== placement.generation
  )
    throw new Error('denied')
  const binding = await registry.assignment(job)
  if (!binding) return null
  const { route, key, signature, expiresAt } = binding
  const name = placement.draft?.name || job.host.gatewayId
  if (
    binding.jobId !== job.jobId ||
    binding.gatewayId !== job.host.gatewayId ||
    binding.ownerId !== actorId ||
    route.account !== accountId ||
    !ENROLLMENT_ID.test(route.id) ||
    !(await verifyLocalProof(key, signature, [
      'arcforge-local-v1',
      accountId,
      route.id,
      name,
    ]))
  )
    throw new Error('denied')

  const published = registry
    .routes()
    .find((r) => r.account === accountId && r.id === route.id)
  if (!published) return null
  if (
    published.hostname !== route.hostname ||
    published.email !== route.email ||
    published.audience !== route.audience ||
    published.reportAudience !== route.reportAudience ||
    published.reportClientId !== route.reportClientId
  )
    throw new Error('denied')
  const db = await registry.data.forAccount(accountId)
  const read = () =>
    db
      .prepare(
        `SELECT g.name, g.connector_key, g.revoked_at, g.remote_owner, g.rpc_seen_at, g.tunnel_seen_at,
            p.owner_id FROM local_gateways g JOIN local_gateway_pairings p
            ON p.id = g.id AND p.account_id = g.account_id
           WHERE g.account_id = ? AND g.id = ?`
      )
      .bind(accountId, route.id)
      .first<
        Parameters<typeof remoteReadyFor>[0] & {
          name: string
          connector_key: string
          revoked_at: number | null
          owner_id: string
        }
      >()
  let row = await read()
  if (!(await current())) throw new Error('denied')
  if (!row) {
    const now = Date.now()
    if (!Number.isSafeInteger(expiresAt) || expiresAt > now + 300000)
      throw new Error('conflict')
    if (expiresAt <= now) {
      await registry.renew(job, route.id, key)
      return null
    }
    // New pairings start disconnected. Only the existing owner action may
    // enable remote access. Never update or resurrect an existing row.
    await db.batch([
      db
        .prepare(
          'INSERT INTO local_gateway_pairings (id, account_id, owner_id, expires_at) VALUES (?, ?, ?, ?) ON CONFLICT DO NOTHING'
        )
        .bind(route.id, accountId, actorId, expiresAt),
      db
        .prepare(
          `INSERT INTO local_gateways (id, account_id, name, connector_key, paired_at)
        SELECT id, account_id, ?, ?, ? FROM local_gateway_pairings
        WHERE id = ? AND account_id = ? AND owner_id = ? AND expires_at = ? AND expires_at > ?
        ON CONFLICT DO NOTHING`
        )
        .bind(name, key, now, route.id, accountId, actorId, expiresAt, now),
    ])
    row = await read()
  }
  if (
    !row ||
    row.owner_id !== actorId ||
    row.connector_key !== key ||
    row.name !== name ||
    row.revoked_at !== null
  )
    throw new Error('conflict')
  if (row.remote_owner !== actorId || !remoteReadyFor(row)) return null
  return { ...job.host, agentId: route.id, upstreamAgentId: 'main' }
}
