import type current from '../legal-release.json'

type Documents = typeof current.documents
type Route = keyof Documents
type Release = { version: string; documents: Documents }

// A number belongs to the first Platform release of that exact document.
// A rollback or a change to another document keeps its existing number.
export function versionOf(route: Route, hash: string, releases: Release[]) {
  const record = releases.find((r) => r.documents[route] === hash)
  if (!record) throw new Error('Missing Platform legal version for ' + route)
  return record.version
}

export function nextVersion(previous: string | undefined, month: string) {
  if (!/^[1-9]\d{3}\.([1-9]|1[0-2])$/.test(month))
    throw new Error('Expected year.month')
  if (!previous) return month + '.1'
  const [year, m, n] = previous.split('.').map(Number)
  const [nextYear, nextMonth] = month.split('.').map(Number)
  if (nextYear < year || (year === nextYear && nextMonth < m))
    throw new Error('Release month went backwards')
  return month + '.' + (year === nextYear && m === nextMonth ? n + 1 : 1)
}
