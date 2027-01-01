import { createHash } from 'node:crypto'
import { expect, it } from 'vitest'
import current from '../legal-release.json'
import history from '../legal-versions.json'
import { nextVersion, versionOf } from './legal-versions'

// Bind the initial mapping independently of the changing website manifest (#3202).
it('preserves the original receipt lookup', () => {
  expect(
    createHash('sha256').update(JSON.stringify(history[0])).digest('hex')
  ).toBe('e02ec40d4a005338e8a59f1858af376d1a100b7e779248ad553b19b86db672b4')
})

it('numbers each monthly release starting at one', () => {
  expect(nextVersion(undefined, '2027.1')).toBe('2027.1.1')
  expect(nextVersion('2027.1.1', '2027.1')).toBe('2027.1.2')
  expect(nextVersion('2027.1.9', '2027.1')).toBe('2027.1.10')
  expect(nextVersion('2027.1.2', '2027.2')).toBe('2027.2.1')
  expect(nextVersion('2027.12.4', '2028.1')).toBe('2028.1.1')
  for (const month of ['2027.01', '2027.13', '2026.12'])
    expect(() => nextVersion('2027.1.1', month)).toThrow()
})

it('keeps contiguous numbers and covers every document in the approved release', () => {
  const routes = Object.keys(
    current.documents
  ) as (keyof typeof current.documents)[]
  let previous: string | undefined
  for (const { version, documents } of history) {
    expect(version).toBe(
      nextVersion(previous, version.split('.').slice(0, 2).join('.'))
    )
    expect(Object.keys(documents).sort()).toEqual([...routes].sort())
    for (const route of routes)
      expect(documents[route]).toMatch(/^[a-f0-9]{64}$/)
    previous = version
  }
  for (const route of routes)
    expect(versionOf(route, current.documents[route], history)).toBeTruthy()
})

it('retains existing numbers for unchanged or restored pages', () => {
  const a = { version: '2027.1.1', documents: current.documents }
  const b = {
    version: '2027.1.2',
    documents: { ...current.documents, terms: 'changed' },
  }
  const releases = [a, b]
  expect(versionOf('terms', 'changed', releases)).toBe(b.version)
  expect(versionOf('terms', a.documents.terms, releases)).toBe(a.version)
  expect(versionOf('legal/use', b.documents['legal/use'], releases)).toBe(
    a.version
  )
  expect(() => versionOf('terms', 'unknown', releases)).toThrow()
})
