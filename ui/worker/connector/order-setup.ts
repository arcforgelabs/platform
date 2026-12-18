import type { ConsoleDb } from '../db'
import { json } from '../routes/context'
import { parseChange, type FieldName, type Fields } from './contract'
import { signalConnector } from './push'
import { changeWanted, readReported, readWanted, StaleError } from './store'

export type OrderProfile = {
  template?: { ref: string; version: string }
  fields: Pick<Fields, 'agent.name' | 'agent.voice' | 'agent.picture'>
}
type Phase =
  | 'pending'
  | 'review'
  | 'approved'
  | 'applying'
  | 'installed'
  | 'complete'
  | 'blocked'
type SetupRow = {
  order_id: string
  account_id: string
  created_by: string
  profile: string
  state: Phase
  review_id: string | null
  review: string | null
  agent_id: string | null
  wanted_version: number | null
  issue: string | null
}
const ref = /^@[a-z0-9][a-z0-9._-]{0,63}\/[a-z0-9][a-z0-9._-]{0,100}$/
const semver =
  /^(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)(?:-[\da-z.-]+)?(?:\+[\da-z.-]+)?$/i
const digest = /^sha256:[a-f0-9]{64}$/
const issues = new Set([
  'native-blocked',
  'partial',
  'interrupted',
  'agent-missing',
])
const REVIEW_LIMIT = 48 * 1024

function object(input: unknown): Record<string, unknown> | null {
  return input && typeof input === 'object' && !Array.isArray(input)
    ? (input as Record<string, unknown>)
    : null
}

function isReview(
  input: unknown,
  template: NonNullable<OrderProfile['template']>
) {
  const details = object(input)
  if (!details) return false
  const source = object(details.template)
  const rows = (value: unknown, keys: string[]) =>
    Array.isArray(value) &&
    value.every((row) => {
      const item = object(row)
      return item && keys.every((key) => typeof item[key] === 'string')
    })
  return (
    source?.ref === template.ref &&
    source.version === template.version &&
    Array.isArray(details.files) &&
    details.files.every((path) => typeof path === 'string') &&
    rows(details.actions, ['id', 'kind', 'action']) &&
    rows(details.plugins, ['pluginId', 'ownerAction']) &&
    rows(details.skillWarnings, ['riskWarning']) &&
    (details.capabilities === undefined ||
      rows(details.capabilities, ['id', 'action', 'reason'])) &&
    (details.trustWarning === undefined ||
      typeof details.trustWarning === 'string')
  )
}

export function parseOrderProfile(
  input: unknown,
  name: string
): OrderProfile | null {
  const value = object(input)
  if (
    !value ||
    Object.keys(value).some(
      (key) => !['template', 'voice', 'picture'].includes(key)
    )
  )
    return null
  let template: OrderProfile['template']
  if ('template' in value) {
    const source = object(value.template)
    if (
      !source ||
      Object.keys(source).length !== 2 ||
      typeof source.ref !== 'string' ||
      !ref.test(source.ref) ||
      typeof source.version !== 'string' ||
      source.version.length > 64 ||
      !semver.test(source.version)
    )
      return null
    template = { ref: source.ref, version: source.version }
  }
  // An order can select a bundled mascot. Custom pictures use the existing box upload route.
  if ('picture' in value && object(value.picture)?.source !== 'mascot')
    return null
  try {
    const fields = parseChange({
      'agent.name': name,
      ...('voice' in value && { 'agent.voice': value.voice }),
      ...('picture' in value && { 'agent.picture': value.picture }),
    })
    if (Object.values(fields).some((item) => item == null)) return null
    return {
      ...(template && { template }),
      fields: fields as OrderProfile['fields'],
    }
  } catch {
    return null
  }
}

export function saveOrderSetup(
  db: ConsoleDb,
  order: string,
  profile: OrderProfile,
  now: number
) {
  return db
    .prepare(
      `INSERT INTO order_agent_setup (order_id, profile, updated_at)
     SELECT id, ?, ? FROM checkout_orders WHERE id = ?
     ON CONFLICT(order_id) DO NOTHING`
    )
    .bind(JSON.stringify(profile), now, order)
}

export async function orderSetupStatus(db: ConsoleDb, order: string) {
  const setup = await db
    .prepare(
      'SELECT state, review_id, review, issue FROM order_agent_setup WHERE order_id = ?'
    )
    .bind(order)
    .first<Pick<SetupRow, 'state' | 'review_id' | 'review' | 'issue'>>()
  if (!setup) return { setup: 'in_progress' }
  if (setup.state === 'complete')
    return setup.issue
      ? { setup: 'stopped', setup_issue: setup.issue }
      : { setup: 'ready' }
  if (setup.state === 'blocked')
    return { setup: 'stopped', setup_issue: setup.issue }
  if (setup.state === 'review' && setup.review) {
    return {
      setup: 'review',
      setup_review: {
        id: setup.review_id!,
        details: JSON.parse(setup.review) as unknown,
      },
    }
  }
  return { setup: 'in_progress' }
}

export async function approveOrderSetup(
  db: ConsoleDb,
  order: string,
  buyer: string,
  account: string | undefined,
  id: unknown,
  now: number
) {
  if (typeof id !== 'string' || !digest.test(id)) return false
  const result = await db
    .prepare(
      `UPDATE order_agent_setup SET state = 'approved', updated_at = ?
      WHERE order_id = ? AND state IN ('review', 'approved') AND review_id = ?
        AND EXISTS (
          SELECT 1 FROM checkout_orders AS o JOIN runner_orders r ON r.order_id = o.id
           WHERE o.id = order_agent_setup.order_id AND o.paid_at IS NOT NULL AND r.state = 'built'
             AND o.created_by = ? ${account ? 'AND o.account_id = ?' : ''}
        )`
    )
    .bind(now, order, id, buyer, ...(account ? [account] : []))
    .run()
  return result.meta.changes === 1
}

async function forBox(db: ConsoleDb, account: string, box: string) {
  return db
    .prepare(
      `SELECT s.*, o.account_id, o.created_by FROM order_agent_setup s
       JOIN checkout_orders o ON o.id = s.order_id JOIN runner_orders r ON r.order_id = o.id
      WHERE r.box_id = ? AND r.state = 'built' AND o.account_id = ? AND o.paid_at IS NOT NULL
      LIMIT 1`
    )
    .bind(box, account)
    .first<SetupRow>()
}

function fieldsMatch(
  actual: object | undefined,
  expected: OrderProfile['fields']
) {
  return Boolean(
    actual &&
    Object.entries(expected).every(
      ([field, value]) =>
        JSON.stringify((actual as Record<string, unknown>)[field]) ===
        JSON.stringify(value)
    )
  )
}

async function seedWanted(
  db: ConsoleDb,
  box: string,
  row: SetupRow,
  profile: OrderProfile,
  now: number
) {
  const existing = await readWanted(db, box)
  try {
    const wanted = fieldsMatch(existing?.fields, profile.fields)
      ? existing!
      : await changeWanted(
          db,
          row.account_id,
          box,
          profile.fields,
          row.created_by,
          now,
          existing?.version
        )
    await db
      .prepare(
        `UPDATE order_agent_setup SET state = 'installed', wanted_version = ?, updated_at = ?
        WHERE order_id = ? AND state IN ('pending', 'installed') AND wanted_version IS NULL`
      )
      .bind(wanted.version, now, row.order_id)
      .run()
  } catch (error) {
    if (!(error instanceof StaleError)) throw error
    // The connector pulls again. The setup cannot advance without an exact receipt.
  }
}

export async function handleOrderSetup(
  request: Request,
  db: ConsoleDb,
  account: string,
  box: string,
  now: number,
  events?: DurableObjectNamespace
): Promise<Response> {
  const row = await forBox(db, account, box)
  if (!row) return new Response(null, { status: 204 })
  const profile = JSON.parse(row.profile) as OrderProfile
  const agentId = `order-${row.order_id}`
  if (request.method === 'GET') {
    let current = row
    if (
      !row.wanted_version &&
      (row.state === 'installed' ||
        (row.state === 'pending' && !profile.template))
    ) {
      await seedWanted(db, box, row, profile, now)
      current = (await forBox(db, account, box)) ?? row
    }
    return json({
      state: current.state,
      template: profile.template,
      agent_id: profile.template ? agentId : undefined,
      review_id: current.review_id,
      wanted_version: current.wanted_version,
    })
  }
  if (request.method !== 'POST')
    return json({ error: 'method not allowed' }, 405)
  if (
    !(request.headers.get('content-type') ?? '').startsWith('application/json')
  )
    return json({ error: 'unsupported media type' }, 415)
  const len = Number(request.headers.get('content-length') ?? 'NaN')
  if (!Number.isSafeInteger(len) || len < 0 || len > REVIEW_LIMIT)
    return json({ error: 'setup report too large' }, 413)
  let input: ReturnType<typeof object>
  try {
    const body = await request.text()
    if (body.length > REVIEW_LIMIT)
      return json({ error: 'setup report too large' }, 413)
    input = object(JSON.parse(body))
  } catch {
    return json({ error: 'invalid setup report' }, 400)
  }
  if (!input) return json({ error: 'invalid setup report' }, 400)
  const { action, id, details, issue } = input
  async function updated(changes: number, wakeGateway = false) {
    if (changes)
      await signalConnector(
        events,
        account,
        'setup',
        wakeGateway ? box : undefined
      )
  }
  if (
    action === 'review' &&
    profile.template &&
    typeof id === 'string' &&
    digest.test(id) &&
    isReview(details, profile.template)
  ) {
    const result = await db
      .prepare(
        `UPDATE order_agent_setup SET state = 'review', review_id = ?, review = ?, updated_at = ?
        WHERE order_id = ? AND (state = 'pending' OR (state = 'approved' AND review_id <> ?))`
      )
      .bind(id, JSON.stringify(details), now, row.order_id, id)
      .run()
    await updated(result.meta.changes)
    return json({ ok: true })
  }
  if (
    action === 'claim' &&
    profile.template &&
    typeof id === 'string' &&
    digest.test(id)
  ) {
    const result = await db
      .prepare(
        `UPDATE order_agent_setup SET state = 'applying', agent_id = ?, updated_at = ?
        WHERE order_id = ? AND state = 'approved' AND review_id = ?`
      )
      .bind(agentId, now, row.order_id, id)
      .run()
    await updated(result.meta.changes)
    return json({ claimed: result.meta.changes === 1 })
  }
  if (action === 'installed' && profile.template && id === row.review_id) {
    const result = await db
      .prepare(
        `UPDATE order_agent_setup SET state = 'installed', issue = ?, updated_at = ?
        WHERE order_id = ? AND state = 'applying' AND review_id = ?`
      )
      .bind(issue === 'partial' ? issue : null, now, row.order_id, id)
      .run()
    await updated(result.meta.changes, true)
    return json({ ok: true })
  }
  if (action === 'blocked' && typeof issue === 'string' && issues.has(issue)) {
    const result = await db
      .prepare(
        `UPDATE order_agent_setup SET state = 'blocked', issue = ?, updated_at = ?
        WHERE order_id = ? AND state IN ('pending', 'approved', 'applying', 'installed')`
      )
      .bind(issue, now, row.order_id)
      .run()
    await updated(result.meta.changes)
    return json({ ok: true })
  }
  if (
    action === 'complete' &&
    row.state === 'installed' &&
    row.wanted_version !== null
  ) {
    const [wanted, reported] = await Promise.all([
      readWanted(db, box),
      readReported(db, box),
    ])
    if (
      !wanted ||
      !reported ||
      reported.applied_version !== wanted.version ||
      reported.applied_version < row.wanted_version ||
      !fieldsMatch(wanted.fields, profile.fields) ||
      !fieldsMatch(reported.fields, profile.fields) ||
      (Object.keys(profile.fields) as FieldName[]).some(
        (field) => reported.results[field] !== 'applied'
      )
    )
      return json({ waiting: true })
    // The wanted revision must still match when the completion is committed.
    const result = await db
      .prepare(
        `UPDATE order_agent_setup SET state = 'complete', updated_at = ?
        WHERE order_id = ? AND state = 'installed' AND wanted_version = ?
          AND EXISTS (SELECT 1 FROM box_wanted_state WHERE box_id = ? AND version = ?)
          AND EXISTS (SELECT 1 FROM box_reported_state WHERE box_id = ? AND
                       applied_version = ? AND reported_at = ? AND fields = ? AND results = ?)`
      )
      .bind(
        now,
        row.order_id,
        row.wanted_version,
        box,
        wanted.version,
        box,
        reported.applied_version,
        reported.reported_at,
        JSON.stringify(reported.fields),
        JSON.stringify(reported.results)
      )
      .run()
    await updated(result.meta.changes)
    return json({ waiting: result.meta.changes !== 1 })
  }
  return json({ error: 'setup state changed' }, 409)
}
