// The console's two documents per box (migrations/0022_box_connector.sql):
// the wanted state that people change in the console, and the last report
// of the box connector. Both sides use these helpers: routes/connector.ts
// for people, connector-api.ts for the connector.
import type { ConsoleDb } from '../db'
import {
  CONTRACT_VERSION,
  ownerOf,
  type FieldName,
  type Fields,
  type Report,
  type ReportedFields,
} from './contract'

export type Wanted = {
  version: number
  fields: Fields
  updated_by: string
  updated_at: number
}

export type Reported = {
  applied_version: number
  fields: ReportedFields
  results: Report['results']
  status: Report['status']
  reported_at: number
}

export class StaleError extends Error {}

export async function readWanted(
  db: ConsoleDb,
  boxId: string
): Promise<Wanted | null> {
  const row = await db
    .prepare(
      'SELECT version, fields, updated_by, updated_at FROM box_wanted_state WHERE box_id = ?'
    )
    .bind(boxId)
    .first<{
      version: number
      fields: string
      updated_by: string
      updated_at: number
    }>()
  return row ? { ...row, fields: JSON.parse(row.fields) as Fields } : null
}

export async function readReported(
  db: ConsoleDb,
  boxId: string
): Promise<Reported | null> {
  const row = await db
    .prepare(
      'SELECT applied_version, fields, results, status, reported_at FROM box_reported_state WHERE box_id = ?'
    )
    .bind(boxId)
    .first<{
      applied_version: number
      fields: string
      results: string
      status: string
      reported_at: number
    }>()
  return row
    ? {
        applied_version: row.applied_version,
        fields: JSON.parse(row.fields) as ReportedFields,
        results: JSON.parse(row.results) as Report['results'],
        status: JSON.parse(row.status) as Report['status'],
        reported_at: row.reported_at,
      }
    : null
}

// Write the next version: the current fields with the change merged in
// (null drops a field). Two writers at once: the second sees a newer
// version than it read and gets StaleError, so no change is lost.
export async function changeWanted(
  db: ConsoleDb,
  accountId: string,
  boxId: string,
  change: Partial<Record<FieldName, Fields[FieldName] | null>>,
  by: string,
  now: number,
  expectedVersion?: number
): Promise<Wanted> {
  const current = await readWanted(db, boxId)
  if (expectedVersion !== undefined && current?.version !== expectedVersion)
    throw new StaleError('wanted state changed')
  const fields: Record<string, unknown> = { ...(current?.fields ?? {}) }
  for (const [name, value] of Object.entries(change)) {
    if (value === null) delete fields[name]
    else fields[name] = value
  }
  const version = (current?.version ?? 0) + 1
  const text = JSON.stringify(fields)
  const result = current
    ? await db
        .prepare(
          `UPDATE box_wanted_state SET version = ?, fields = ?, updated_by = ?, updated_at = ?
            WHERE box_id = ? AND version = ?`
        )
        .bind(version, text, by, now, boxId, current.version)
        .run()
    : await db
        .prepare(
          `INSERT INTO box_wanted_state (box_id, account_id, version, fields, updated_by, updated_at)
           VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(box_id) DO NOTHING`
        )
        .bind(boxId, accountId, version, text, by, now)
        .run()
  if (result.meta.changes !== 1) throw new StaleError('wanted state changed')
  return { version, fields: fields as Fields, updated_by: by, updated_at: now }
}

// Keep the connector's report. A user-owned field that the box reports as
// "kept" (the user changed it in the box after the console's version) is
// the user's choice: it becomes the new wanted value, so the console never
// sets it back. A picture the console cannot copy (a web address, an emoji,
// none) drops the console's wish for the picture instead.
export async function keepReport(
  db: ConsoleDb,
  boxId: string,
  report: Report,
  now: number
): Promise<void> {
  const wanted = await readWanted(db, boxId)
  if (report.applied_version > (wanted?.version ?? 0))
    throw new StaleError('applied a version the console never wrote')
  // The wanted version orders config writes. The observation time orders
  // reports of that same version. Older connectors send no observation time
  // and can only replace an equal-version report while that version is current.
  const observed = report.status.observed_at
  const stored = await db
    .prepare(
      `INSERT INTO box_reported_state (box_id, applied_version, fields, results, status, reported_at)
       VALUES (?, ?, ?, ?, ?, ?)
       ON CONFLICT(box_id) DO UPDATE SET applied_version = excluded.applied_version,
         fields = excluded.fields, results = excluded.results,
         status = excluded.status, reported_at = excluded.reported_at
       WHERE box_reported_state.applied_version < excluded.applied_version
          OR (box_reported_state.applied_version = excluded.applied_version
              AND box_reported_state.reported_at <= excluded.reported_at
              AND CASE WHEN ? = 1
                    THEN box_reported_state.reported_at < excluded.reported_at
                    ELSE COALESCE((SELECT version FROM box_wanted_state
                                   WHERE box_id = excluded.box_id), 0) = excluded.applied_version
                  END)`
    )
    .bind(
      boxId,
      report.applied_version,
      JSON.stringify(report.fields),
      JSON.stringify(report.results),
      JSON.stringify(report.status),
      Math.min(observed ?? now, now),
      Number(observed !== undefined)
    )
    .run()
  if (
    !stored.meta.changes ||
    !wanted ||
    report.applied_version !== wanted.version
  )
    return
  const adopt: Partial<Record<FieldName, Fields[FieldName] | null>> = {}
  for (const [name, result] of Object.entries(report.results) as [
    FieldName,
    string,
  ][]) {
    if (result !== 'kept' || ownerOf(name) !== 'user') continue
    const value = report.fields[name]
    if (name === 'agent.picture') {
      const source = (value as { source?: string } | undefined)?.source
      adopt[name] =
        source === 'mascot' || source === 'custom'
          ? (value as Fields['agent.picture'])
          : null
    } else
      adopt[name] = value === undefined ? null : (value as Fields[FieldName])
  }
  const changed = Object.entries(adopt).filter(
    ([name, value]) =>
      JSON.stringify(wanted.fields[name as FieldName] ?? null) !==
      JSON.stringify(value)
  )
  if (!changed.length) return
  try {
    await changeWanted(
      db,
      '',
      boxId,
      Object.fromEntries(changed),
      'box',
      now,
      wanted.version
    )
  } catch (e) {
    // A person changed the same box a moment ago: their newer version wins,
    // and the connector reports again after it applies it.
    if (!(e instanceof StaleError)) throw e
  }
}

export function publicWanted(wanted: Wanted | null) {
  return wanted
    ? {
        contract: CONTRACT_VERSION,
        version: wanted.version,
        fields: wanted.fields,
      }
    : { contract: CONTRACT_VERSION, version: 0, fields: {} }
}
