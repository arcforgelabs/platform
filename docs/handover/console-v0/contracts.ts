// Arc Forge console V0, internal handoff revision 1. No runtime exports.
// Producers validate untrusted input. Consumers read authority from the server.
export type Id = string
export type Revision = string
export type UnixMs = number
export type Context = { version: 1; accountId: Id }
export type Host = { computerId: Id; gatewayId: Id; generation: number }
export type Agent = Host & { agentId: Id; upstreamAgentId: Id }
export type Target =
  | ({ scope: 'gateway' } & Host)
  | ({ scope: 'agent' } & Agent)
  | ({ scope: 'node'; nodeId: Id } & Host)
export type Inventory = Context & {
  inventoryRevision: Revision
  computer: Host
  agents: Agent[]
  pairedNodeIds: Id[]
  observedAt: UnixMs
}

export type Level = 'none' | 'guest' | 'viewer' | 'operator' | 'admin'
export type Assignment =
  | { mode: 'all'; defaultLevel: Exclude<Level, 'none'> }
  | { mode: 'restricted'; byComputer: Record<Id, Level> }
export type Capability =
  | 'discover' | 'telemetry' | 'agent.open' | 'agent.edit'
  | 'gateway.edit' | 'desktop.view' | 'desktop.control' | 'desktop.audio'
export type Access = Context & Host & {
  actorId: Id
  organisationRole: 'owner' | 'admin' | 'member'
  grantRevision: Revision
  capabilities: Capability[]
  expiresAt: UnixMs
}

export type Health = Context & {
  target: Target
  source: 'probe' | 'connector' | 'runtime' | 'maintenance'
  sequence: number
  observedAt: UnixMs
  expiresAt: UnixMs
  state: 'connected' | 'unknown' | 'stale' | 'offline' | 'updating' | 'missing' | 'disabled'
  allowedActions: Capability[]
  reason: string
  healthRevision: Revision
  incidentId: Id | null
}
export type Change = Context & {
  target: Exclude<Target, { scope: 'node' }>
  actorId: Id
  operationId: Id
  grantRevision: Revision
  healthRevision: Revision
  expectedRevision: Revision
  expiresAt: UnixMs
}
export type Applied = Context & {
  target: Change['target']
  operationId: Id
  appliedRevision: Revision
  verifiedAt: UnixMs
}

export type Placement =
  | { kind: 'new'; offerId: Id }
  | { kind: 'existing'; host: Host }
export type CreateRequest = Context & {
  requestId: Id
  actorId: Id
  placement: Placement
  source: { kind: 'template' | 'import'; id: Id; revision: Revision }
}
export type Quote = CreateRequest & {
  orderId: Id
  quoteRevision: Revision
  currency: string
  amountMinor: number
  validUntil: UnixMs
}
export type Payment = Quote & {
  eventId: Id
  paymentState: 'pending' | 'verified' | 'failed' | 'refunded'
  recordedAt: UnixMs
}
export type Fulfilment = Context & {
  orderId: Id
  jobId: Id
  state: 'accepted' | 'provisioning' | 'configuring' | 'verifying' | 'ready' | 'failed'
  target: Agent | null
}
export type SpendDay = {
  date: string
  tokensMinor: number | null
  computersMinor: number | null
  backupsMinor: number | null
  pending: boolean
}
export type Usage = Context & {
  currency: string
  timeZone: string
  through: UnixMs
  days: SpendDay[]
  nextCursor: string | null
}
export type Preference = Context & {
  recipientId: Id
  category: 'agent.ready' | 'backup.failed' | 'support.reply' | 'billing' | 'incident'
  channel: 'inbox' | 'email'
  enabled: boolean
  preferenceRevision: Revision
}
export type Delivery = Preference & {
  eventId: Id
  incidentId: Id | null
  target: Target | null
}
export type Failure = Context & {
  code: 'not_found' | 'denied' | 'conflict' | 'expired' | 'unavailable' | 'invalid'
  retryable: boolean
}
