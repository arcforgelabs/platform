// Only the worker's separately enrolled target may acquire binding metadata.
// A box name/hostname is not a host instance ID.
export type ManagedTarget = {
  instance: string
  workload: string
  profile: string
}
export type ManagedBinding = ManagedTarget & {
  account: string
  box: string
  generation: string
}

type Enrollment = Omit<ManagedBinding, 'generation'>
const NAME = /^[a-z][a-z0-9-]{0,62}$/
const INSTANCE = /^[0-9a-f]{32}$/
const BOX = /^[bc][0-9a-hjkmnp-tv-z]{5}$/
const ACCOUNT = /^c[0-9a-hjkmnp-tv-z]{5}$/
export const managedGeneration = (value: unknown): value is string =>
  matches(value, INSTANCE)
export const SUPPORT_WINDOW_MS = 7 * 24 * 60 * 60 * 1000

function object(
  value: unknown,
  keys: string
): value is Record<string, unknown> {
  return (
    typeof value === 'object' &&
    value !== null &&
    !Array.isArray(value) &&
    Object.keys(value).sort().join(',') === keys
  )
}

function matches(value: unknown, pattern: RegExp): value is string {
  return typeof value === 'string' && pattern.test(value) && !/\s/.test(value)
}

export function managedTarget(value: unknown): value is ManagedTarget {
  return (
    object(value, 'instance,profile,workload') &&
    matches(value.instance, INSTANCE) &&
    matches(value.profile, NAME) &&
    matches(value.workload, NAME)
  )
}

export function enrolledTarget(value: string | undefined): Enrollment | null {
  let parsed: unknown
  try {
    parsed = JSON.parse(value ?? 'null')
  } catch {
    return null
  }
  if (!object(parsed, 'account,box,instance,profile,workload')) return null
  const { account, box, ...target } = parsed
  if (
    !matches(account, ACCOUNT) ||
    !matches(box, BOX) ||
    !managedTarget(target)
  )
    return null
  return { account, box, ...target }
}

export function sameTarget(a: ManagedTarget, b: ManagedTarget): boolean {
  return (
    a.instance === b.instance &&
    a.workload === b.workload &&
    a.profile === b.profile
  )
}

// No coercion, wildcard matching or JSON fallback for malformed metadata.
export function matchesBinding(
  raw: unknown,
  expected: ManagedBinding
): boolean {
  if (!Array.isArray(raw) || raw.length !== 1 || typeof raw[0] !== 'string')
    return false
  try {
    const value: unknown = JSON.parse(raw[0])
    if (!object(value, 'account,box,generation,instance,profile,workload'))
      return false
    const { account, box, generation, ...target } = value
    return (
      account === expected.account &&
      box === expected.box &&
      generation === expected.generation &&
      managedGeneration(generation) &&
      managedTarget(target) &&
      sameTarget(target, expected)
    )
  } catch {
    return false
  }
}

export function supportTime(value: unknown): number {
  if (typeof value !== 'string') return NaN
  const time = Date.parse(value)
  return Number.isFinite(time) && new Date(time).toISOString() === value
    ? time
    : NaN
}
