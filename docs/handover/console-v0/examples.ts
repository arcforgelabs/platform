// Synthetic examples for tests only. Never load these as fallback product data.
import type { Access, Applied, Assignment, Change, Context, Delivery, Fulfilment, Health,
  Inventory, Payment, Preference, Quote, Target, Usage } from './contracts'

export const now = 1800000000000
const org = { version: 1, accountId: 'c00001' } as const satisfies Context
const host = { computerId: 'b00001', gatewayId: 'gw-a', generation: 2 }
const first = { ...host, agentId: 'a1', upstreamAgentId: 'main' }
const second = { ...host, agentId: 'a2', upstreamAgentId: 'writer' }
export const writer = { ...second, scope: 'agent' } as const satisfies Target
export const node = { ...host, scope: 'node', nodeId: 'node-1' } as const satisfies Target
export const inventory: Inventory = {
  ...org, computer: host, agents: [first, second], pairedNodeIds: [node.nodeId],
  inventoryRevision: 'i1', observedAt: now - 1000
}
const other = { computerId: 'b00002', gatewayId: 'gw-b', generation: 1 }
export const foreign: Inventory = {
  ...inventory, accountId: 'c00002', computer: other, pairedNodeIds: [],
  agents: [{ ...other, agentId: 'a3', upstreamAgentId: 'writer' }]
}
export const assignments: Assignment[] = [
  { mode: 'all', defaultLevel: 'viewer' },
  { mode: 'restricted', byComputer: { b00001: 'admin' } },
  { mode: 'restricted', byComputer: {} }
]
export const access: Access = {
  ...org, ...host, actorId: 'user-a', organisationRole: 'owner', grantRevision: 'g1',
  capabilities: ['discover', 'agent.open', 'agent.edit', 'desktop.view'],
  expiresAt: now + 60000
}
export const revoked: Access = { ...access, grantRevision: 'g2', capabilities: [] }
export const healthy: Health = {
  ...org, target: writer, observedAt: now - 1000, expiresAt: now + 179000,
  state: 'connected', source: 'connector', sequence: 21, healthRevision: 'h1',
  allowedActions: ['agent.edit'], reason: 'fresh_report', incidentId: null
}
export const stale: Health = {
  ...healthy, observedAt: now - 180000, expiresAt: now,
  state: 'stale', healthRevision: 'h2', allowedActions: [],
  incidentId: 'incident-1', reason: 'report_expired'
}
export const previousGeneration: Health = {
  ...healthy, target: { ...writer, generation: 1 }, sequence: 55
}
export const change: Change = {
  ...org, actorId: access.actorId, target: writer, operationId: 'op1',
  grantRevision: 'g1', healthRevision: 'h1', expectedRevision: 'r4', expiresAt: now + 30000
}
export const applied: Applied = {
  ...org, operationId: 'op1', target: writer, appliedRevision: 'r5', verifiedAt: now + 1
}
export const quote: Quote = {
  ...org, requestId: 'req1', source: { kind: 'template', id: 'template1', revision: 't1' }, orderId: 'o1', actorId: access.actorId, placement: { kind: 'existing', host },
  quoteRevision: 'q1', currency: 'AUD', amountMinor: 500, validUntil: now + 60000
}
export const payment: Payment = {
  ...quote, eventId: 'evt1', paymentState: 'verified', recordedAt: now
}
export const retry: Payment = { ...payment, eventId: 'evt2' }
export const job: Fulfilment = {
  ...org, orderId: 'o1', jobId: 'job1', state: 'ready', target: second
}
export const usage: Usage = {
  ...org, currency: 'AUD', timeZone: 'UTC', through: now, nextCursor: null,
  days: [{ date: '2027-01-14', tokensMinor: null, computersMinor: 500,
    backupsMinor: 0, pending: true }]
}
export const preference: Preference = {
  ...org, recipientId: access.actorId, category: 'incident', channel: 'email',
  enabled: true, preferenceRevision: 'p1'
}
export const delivery: Delivery = {
  ...preference, eventId: 'notice1', incidentId: stale.incidentId, target: writer
}
